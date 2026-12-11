"""Business services for vendor onboarding lifecycle, documents, and approval."""

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.text import slugify

from apps.accounts.models import RBACScope, Role

from .models import (
    ApplicationStatus,
    DocumentReviewStatus,
    MembershipStatus,
    Vendor,
    VendorApplication,
    VendorApplicationDocument,
    VendorApplicationHistory,
    VendorMembership,
    VendorStatus,
)
from .selectors import get_admin_application, get_applicant_application, get_application_document
from .validators import validate_uploaded_document

REQUIRED_SUBMISSION_FIELDS = (
    ("legal_name", "Legal business name"),
    ("store_name", "Display/store name"),
    ("business_type", "Business type"),
    ("business_email", "Business email"),
    ("business_phone", "Business phone number"),
    ("country", "Country"),
    ("state", "State"),
    ("city", "City"),
    ("address_line", "Business address"),
    ("postal_code", "Postal code"),
    ("applicant_designation", "Applicant designation"),
)

EDITABLE_APPLICATION_STATUSES = {
    ApplicationStatus.DRAFT,
    ApplicationStatus.INFO_REQUESTED,
}

APPLICATION_MUTABLE_FIELDS = (
    "legal_name",
    "store_name",
    "desired_slug",
    "business_type",
    "registration_number",
    "business_email",
    "business_phone",
    "country",
    "state",
    "city",
    "address_line",
    "postal_code",
    "business_description",
    "applicant_designation",
)


class VendorServiceError(Exception):
    """Domain error raised by vendor onboarding services."""

    def __init__(self, message, code="vendor_error", status_code=400, field=None, details=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.field = field
        self.details = details or ({field: [message]} if field else {})


def _record_history(application, *, actor, from_status, to_status, action, note="", metadata=None):
    """Append an immutable VendorApplicationHistory record."""
    VendorApplicationHistory.objects.create(
        application=application,
        actor=actor,
        from_status=from_status,
        to_status=to_status,
        action=action,
        note=note,
        metadata=metadata or {},
    )


def _send_onboarding_email(recipient_email, subject, message):
    """Send onboarding notification email via Django's configured email backend."""
    if not recipient_email:
        return
    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[recipient_email],
        fail_silently=False,
    )


def _generate_unique_vendor_slug(application):
    """Generate a unique slug from desired_slug or store_name without collisions."""
    base = slugify(application.desired_slug or application.store_name or application.legal_name)
    base = (base or "vendor")[:180]
    candidate = base
    suffix = 1
    while Vendor.objects.filter(slug=candidate).exists():
        suffix += 1
        candidate = f"{base[:185]}-{suffix}"
    return candidate


def _require_applicant_application(applicant, application_uuid):
    application = get_applicant_application(applicant, application_uuid)
    if application is None:
        raise VendorServiceError(
            "Vendor application not found.",
            code="application_not_found",
            status_code=404,
        )
    return application


def create_vendor_application(*, applicant, **data):
    """Create a new DRAFT vendor application (or controlled reapplication after rejection)."""
    if VendorApplication.objects.filter(
        applicant=applicant,
        status__in=[
            ApplicationStatus.DRAFT,
            ApplicationStatus.SUBMITTED,
            ApplicationStatus.UNDER_REVIEW,
            ApplicationStatus.INFO_REQUESTED,
        ],
    ).exists():
        raise VendorServiceError(
            "You already have an active vendor application in progress.",
            code="active_application_exists",
            status_code=409,
        )

    if VendorApplication.objects.filter(
        applicant=applicant,
        status=ApplicationStatus.APPROVED,
    ).exists():
        raise VendorServiceError(
            "You already have an approved vendor application.",
            code="vendor_already_approved",
            status_code=409,
        )

    previous_rejected = (
        VendorApplication.objects.filter(
            applicant=applicant,
            status=ApplicationStatus.REJECTED,
        )
        .order_by("-created_at")
        .first()
    )

    payload = {field: data[field] for field in APPLICATION_MUTABLE_FIELDS if field in data}
    try:
        with transaction.atomic():
            application = VendorApplication.objects.create(
                applicant=applicant,
                previous_application=previous_rejected,
                status=ApplicationStatus.DRAFT,
                **payload,
            )
            _record_history(
                application,
                actor=applicant,
                from_status="",
                to_status=ApplicationStatus.DRAFT,
                action="reapplied" if previous_rejected else "created",
                note=(
                    f"Reapplication referencing {previous_rejected.public_id}"
                    if previous_rejected
                    else ""
                ),
            )
    except IntegrityError as exc:
        raise VendorServiceError(
            "An active vendor application already exists.",
            code="active_application_exists",
            status_code=409,
        ) from exc

    return get_applicant_application(applicant, application.public_id)


def update_vendor_application(*, applicant, application_uuid, **data):
    """Update business information on a DRAFT or INFO_REQUESTED application."""
    application = _require_applicant_application(applicant, application_uuid)
    if application.status not in EDITABLE_APPLICATION_STATUSES:
        raise VendorServiceError(
            f"Applications in '{application.status}' status cannot be edited.",
            code="application_not_editable",
            status_code=400,
        )

    updated_fields = []
    for field in APPLICATION_MUTABLE_FIELDS:
        if field in data:
            setattr(application, field, data[field])
            updated_fields.append(field)

    if updated_fields:
        with transaction.atomic():
            application.save(update_fields=[*updated_fields, "updated_at"])
            _record_history(
                application,
                actor=applicant,
                from_status=application.status,
                to_status=application.status,
                action="updated",
                metadata={"updated_fields": updated_fields},
            )

    return get_applicant_application(applicant, application.public_id)


def submit_vendor_application(*, applicant, application_uuid):
    """Validate required business fields, verify email status, and submit application."""
    if not applicant.is_email_verified:
        raise VendorServiceError(
            "Email verification is required before submitting a vendor application.",
            code="email_verification_required",
            status_code=403,
        )

    application = _require_applicant_application(applicant, application_uuid)
    if application.status not in EDITABLE_APPLICATION_STATUSES:
        raise VendorServiceError(
            f"Cannot submit application from '{application.status}' status.",
            code="invalid_state_transition",
            status_code=400,
        )

    missing = {}
    for field, label in REQUIRED_SUBMISSION_FIELDS:
        value = getattr(application, field, "")
        if not str(value).strip():
            missing[field] = [f"{label} is required before submission."]
    if missing:
        raise VendorServiceError(
            "Complete all required business details before submitting.",
            code="incomplete_application",
            status_code=400,
            details=missing,
        )

    from_status = application.status
    action = "resubmitted" if from_status == ApplicationStatus.INFO_REQUESTED else "submitted"
    with transaction.atomic():
        application.status = ApplicationStatus.SUBMITTED
        application.submitted_at = timezone.now()
        application.save(update_fields=["status", "submitted_at", "updated_at"])
        _record_history(
            application,
            actor=applicant,
            from_status=from_status,
            to_status=ApplicationStatus.SUBMITTED,
            action=action,
        )

    _send_onboarding_email(
        applicant.email,
        "ClickBuy vendor application submitted",
        (
            f"Hello {applicant.get_full_name()},\n\n"
            f"Your vendor application for '{application.store_name}' "
            f"(Reference: {application.public_id}) has been submitted for review.\n"
        ),
    )
    return get_applicant_application(applicant, application.public_id)


def upload_application_document(*, applicant, application_uuid, document_type, uploaded_file):
    """Validate and privately store an application document without erasing history."""
    application = _require_applicant_application(applicant, application_uuid)
    if application.status not in EDITABLE_APPLICATION_STATUSES:
        raise VendorServiceError(
            f"Documents cannot be uploaded while application is '{application.status}'.",
            code="application_not_editable",
            status_code=400,
        )

    try:
        meta = validate_uploaded_document(uploaded_file)
    except DjangoValidationError as exc:
        raise VendorServiceError(
            "; ".join(exc.messages),
            code="invalid_document",
            status_code=400,
            field="file",
        ) from exc

    with transaction.atomic():
        latest_version = (
            VendorApplicationDocument.objects.filter(
                application=application,
                document_type=document_type,
            ).aggregate(max_ver=Max("version"))["max_ver"]
            or 0
        )
        previous_active = list(
            VendorApplicationDocument.objects.select_for_update(of=("self",)).filter(
                application=application,
                document_type=document_type,
                is_active=True,
            )
        )

        new_doc = VendorApplicationDocument.objects.create(
            application=application,
            uploaded_by=applicant,
            document_type=document_type,
            file=uploaded_file,
            original_filename=meta["original_filename"],
            content_type=meta["content_type"],
            file_size=meta["file_size"],
            version=latest_version + 1,
            is_active=True,
        )

        for prev in previous_active:
            prev.is_active = False
            prev.replaced_by = new_doc
            if prev.review_status == DocumentReviewStatus.PENDING:
                prev.review_status = DocumentReviewStatus.SUPERSEDED
            prev.save(update_fields=["is_active", "replaced_by", "review_status", "updated_at"])

        _record_history(
            application,
            actor=applicant,
            from_status=application.status,
            to_status=application.status,
            action="document_uploaded",
            metadata={
                "document_public_id": str(new_doc.public_id),
                "document_type": document_type,
                "version": new_doc.version,
            },
        )

    return new_doc


def remove_application_document(*, applicant, application_uuid, document_uuid):
    """Remove an unreviewed draft document while preserving reviewed document history."""
    application = _require_applicant_application(applicant, application_uuid)
    if application.status not in EDITABLE_APPLICATION_STATUSES:
        raise VendorServiceError(
            f"Documents cannot be removed while application is '{application.status}'.",
            code="application_not_editable",
            status_code=400,
        )

    document = get_application_document(application, document_uuid, active_only=True)
    if document is None:
        raise VendorServiceError(
            "Document not found.",
            code="document_not_found",
            status_code=404,
        )

    if document.review_status in {DocumentReviewStatus.ACCEPTED, DocumentReviewStatus.REJECTED}:
        raise VendorServiceError(
            "Reviewed documents cannot be deleted; upload a replacement instead.",
            code="reviewed_document_locked",
            status_code=400,
        )

    with transaction.atomic():
        doc_id = str(document.public_id)
        doc_type = document.document_type
        storage = document.file.storage
        file_name = document.file.name
        document.delete()
        if file_name:
            storage.delete(file_name)
        _record_history(
            application,
            actor=applicant,
            from_status=application.status,
            to_status=application.status,
            action="document_removed",
            metadata={"document_public_id": doc_id, "document_type": doc_type},
        )


def start_application_review(*, admin_user, application_uuid, review_notes=""):
    """Transition a SUBMITTED application into UNDER_REVIEW."""
    with transaction.atomic():
        application = (
            VendorApplication.objects.select_for_update(of=("self",))
            .select_related("applicant")
            .filter(public_id=application_uuid)
            .first()
        )
        if application is None:
            raise VendorServiceError(
                "Vendor application not found.",
                code="application_not_found",
                status_code=404,
            )
        if application.status != ApplicationStatus.SUBMITTED:
            raise VendorServiceError(
                f"Cannot start review from '{application.status}' status.",
                code="invalid_state_transition",
                status_code=400,
            )

        application.status = ApplicationStatus.UNDER_REVIEW
        application.reviewed_by = admin_user
        application.reviewed_at = timezone.now()
        if review_notes:
            application.review_notes = review_notes
        application.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "review_notes", "updated_at"]
        )
        _record_history(
            application,
            actor=admin_user,
            from_status=ApplicationStatus.SUBMITTED,
            to_status=ApplicationStatus.UNDER_REVIEW,
            action="review_started",
            note=review_notes,
        )

    _send_onboarding_email(
        application.applicant.email,
        "ClickBuy vendor application is under review",
        (
            f"Hello {application.applicant.get_full_name()},\n\n"
            f"Your vendor application for '{application.store_name}' "
            f"(Reference: {application.public_id}) is now under review.\n"
        ),
    )
    return get_admin_application(application.public_id)


def request_application_information(*, admin_user, application_uuid, message, review_notes=""):
    """Request additional details from the applicant without rejecting the application."""
    cleaned_message = (message or "").strip()
    if not cleaned_message:
        raise VendorServiceError(
            "An information request message is required.",
            code="message_required",
            status_code=400,
            field="message",
        )

    with transaction.atomic():
        application = (
            VendorApplication.objects.select_for_update(of=("self",))
            .select_related("applicant")
            .filter(public_id=application_uuid)
            .first()
        )
        if application is None:
            raise VendorServiceError(
                "Vendor application not found.",
                code="application_not_found",
                status_code=404,
            )
        if application.status not in {ApplicationStatus.SUBMITTED, ApplicationStatus.UNDER_REVIEW}:
            raise VendorServiceError(
                f"Cannot request information from '{application.status}' status.",
                code="invalid_state_transition",
                status_code=400,
            )

        from_status = application.status
        application.status = ApplicationStatus.INFO_REQUESTED
        application.info_requested_message = cleaned_message
        application.reviewed_by = admin_user
        application.reviewed_at = timezone.now()
        if review_notes:
            application.review_notes = review_notes
        application.save(
            update_fields=[
                "status",
                "info_requested_message",
                "reviewed_by",
                "reviewed_at",
                "review_notes",
                "updated_at",
            ]
        )
        _record_history(
            application,
            actor=admin_user,
            from_status=from_status,
            to_status=ApplicationStatus.INFO_REQUESTED,
            action="info_requested",
            note=cleaned_message,
        )

    _send_onboarding_email(
        application.applicant.email,
        "Additional information requested for your ClickBuy vendor application",
        (
            f"Hello {application.applicant.get_full_name()},\n\n"
            f"Additional information has been requested for '{application.store_name}' "
            f"(Reference: {application.public_id}):\n\n{cleaned_message}\n"
        ),
    )
    return get_admin_application(application.public_id)


def approve_vendor_application(*, admin_user, application_uuid, review_notes=""):
    """Atomically and idempotently approve a vendor application and grant vendor_owner."""
    notify_applicant = False

    with transaction.atomic():
        application = (
            VendorApplication.objects.select_for_update(of=("self",))
            .select_related("applicant", "approved_vendor")
            .filter(public_id=application_uuid)
            .first()
        )
        if application is None:
            raise VendorServiceError(
                "Vendor application not found.",
                code="application_not_found",
                status_code=404,
            )

        vendor_owner_role = Role.objects.filter(
            code="vendor_owner",
            scope=RBACScope.VENDOR,
            is_active=True,
        ).first()
        if vendor_owner_role is None:
            raise VendorServiceError(
                "System vendor_owner role is not configured.",
                code="rbac_not_configured",
                status_code=500,
            )

        # Idempotent retry guard
        if application.status == ApplicationStatus.APPROVED and application.approved_vendor_id:
            VendorMembership.objects.get_or_create(
                user=application.applicant,
                vendor=application.approved_vendor,
                defaults={
                    "role": vendor_owner_role,
                    "status": MembershipStatus.ACTIVE,
                    "is_default": True,
                    "invited_by": admin_user,
                },
            )
            return get_admin_application(application.public_id)

        if application.status not in {ApplicationStatus.SUBMITTED, ApplicationStatus.UNDER_REVIEW}:
            raise VendorServiceError(
                f"Cannot approve application from '{application.status}' status.",
                code="invalid_state_transition",
                status_code=400,
            )

        from_status = application.status
        vendor = application.approved_vendor
        if vendor is None:
            vendor = Vendor.objects.create(
                name=application.store_name or application.legal_name,
                slug=_generate_unique_vendor_slug(application),
                status=VendorStatus.APPROVED,
            )
        elif vendor.status != VendorStatus.APPROVED:
            vendor.status = VendorStatus.APPROVED
            vendor.save(update_fields=["status", "updated_at"])

        has_other_membership = VendorMembership.objects.filter(user=application.applicant).exists()
        membership, created = VendorMembership.objects.get_or_create(
            user=application.applicant,
            vendor=vendor,
            defaults={
                "role": vendor_owner_role,
                "status": MembershipStatus.ACTIVE,
                "is_default": not has_other_membership,
                "invited_by": admin_user,
            },
        )
        if not created and (
            membership.role_id != vendor_owner_role.id
            or membership.status != MembershipStatus.ACTIVE
        ):
            membership.role = vendor_owner_role
            membership.status = MembershipStatus.ACTIVE
            membership.save(update_fields=["role", "status", "updated_at"])

        now = timezone.now()
        application.status = ApplicationStatus.APPROVED
        application.approved_vendor = vendor
        application.reviewed_by = admin_user
        application.reviewed_at = now
        application.decided_at = now
        if review_notes:
            application.review_notes = review_notes
        application.save(
            update_fields=[
                "status",
                "approved_vendor",
                "reviewed_by",
                "reviewed_at",
                "decided_at",
                "review_notes",
                "updated_at",
            ]
        )
        _record_history(
            application,
            actor=admin_user,
            from_status=from_status,
            to_status=ApplicationStatus.APPROVED,
            action="approved",
            note=review_notes,
            metadata={"vendor_public_id": str(vendor.public_id)},
        )
        notify_applicant = True

    if notify_applicant:
        _send_onboarding_email(
            application.applicant.email,
            "ClickBuy vendor application approved",
            (
                f"Hello {application.applicant.get_full_name()},\n\n"
                f"Congratulations! Your vendor application for '{application.store_name}' "
                f"(Reference: {application.public_id}) has been approved.\n"
            ),
        )
    return get_admin_application(application.public_id)


def reject_vendor_application(*, admin_user, application_uuid, rejection_reason, review_notes=""):
    """Reject a vendor application with a required reason and preserve history."""
    cleaned_reason = (rejection_reason or "").strip()
    if not cleaned_reason:
        raise VendorServiceError(
            "A rejection reason is required.",
            code="rejection_reason_required",
            status_code=400,
            field="rejection_reason",
        )

    with transaction.atomic():
        application = (
            VendorApplication.objects.select_for_update(of=("self",))
            .select_related("applicant")
            .filter(public_id=application_uuid)
            .first()
        )
        if application is None:
            raise VendorServiceError(
                "Vendor application not found.",
                code="application_not_found",
                status_code=404,
            )

        if application.status not in {
            ApplicationStatus.SUBMITTED,
            ApplicationStatus.UNDER_REVIEW,
            ApplicationStatus.INFO_REQUESTED,
        }:
            raise VendorServiceError(
                f"Cannot reject application from '{application.status}' status.",
                code="invalid_state_transition",
                status_code=400,
            )

        from_status = application.status
        now = timezone.now()
        application.status = ApplicationStatus.REJECTED
        application.rejection_reason = cleaned_reason
        application.reviewed_by = admin_user
        application.reviewed_at = now
        application.decided_at = now
        if review_notes:
            application.review_notes = review_notes
        application.save(
            update_fields=[
                "status",
                "rejection_reason",
                "reviewed_by",
                "reviewed_at",
                "decided_at",
                "review_notes",
                "updated_at",
            ]
        )
        _record_history(
            application,
            actor=admin_user,
            from_status=from_status,
            to_status=ApplicationStatus.REJECTED,
            action="rejected",
            note=cleaned_reason,
        )

    _send_onboarding_email(
        application.applicant.email,
        "ClickBuy vendor application update",
        (
            f"Hello {application.applicant.get_full_name()},\n\n"
            f"Your vendor application for '{application.store_name}' "
            f"(Reference: {application.public_id}) was not approved.\n"
            f"Reason: {cleaned_reason}\n"
        ),
    )
    return get_admin_application(application.public_id)
