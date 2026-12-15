"""Business services for vendor onboarding lifecycle, documents, and approval."""

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Max, Q
from django.utils import timezone
from django.utils.text import slugify

from apps.accounts.models import RBACScope, Role, User
from apps.accounts.selectors import get_customer_auth_context
from apps.accounts.services import create_customer_records, send_verification_email
from common.audit import record_audit_log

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


def register_vendor_applicant(
    *,
    email,
    password,
    full_name,
    phone_number="",
    request=None,
    **application_data,
):
    """
    Atomically create a User, CustomerProfile, customer role, and initial DRAFT VendorApplication.

    Never auto-creates an approved Vendor or VendorMembership during registration.
    """
    missing = {}
    for field, label in REQUIRED_SUBMISSION_FIELDS:
        value = application_data.get(field, "")
        if not str(value).strip():
            missing[field] = [f"{label} is required."]
    if missing:
        raise VendorServiceError(
            "Complete all required vendor application details before registering.",
            code="incomplete_application",
            status_code=400,
            details=missing,
        )

    with transaction.atomic():
        user = create_customer_records(
            email=email,
            password=password,
            full_name=full_name,
            phone_number=phone_number,
        )
        application = create_vendor_application(applicant=user, **application_data)

    if request is not None and hasattr(request, "session"):
        from apps.cart.services import merge_guest_cart_into_user_cart

        merge_guest_cart_into_user_cart(request=request, user=user)

    send_verification_email(user)
    return get_customer_auth_context(user), application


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

        # Idempotent retry guard when already approved and provisioned;
        # if status is APPROVED with missing approved_vendor, allow atomic recovery below.
        if application.status == ApplicationStatus.APPROVED and application.approved_vendor_id:
            membership, created = VendorMembership.objects.get_or_create(
                user=application.applicant,
                vendor=application.approved_vendor,
                defaults={
                    "role": vendor_owner_role,
                    "status": MembershipStatus.ACTIVE,
                    "is_default": not VendorMembership.objects.filter(
                        user=application.applicant
                    ).exists(),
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
            return get_admin_application(application.public_id)

        if application.status not in {
            ApplicationStatus.SUBMITTED,
            ApplicationStatus.UNDER_REVIEW,
            ApplicationStatus.APPROVED,
        }:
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
                legal_name=application.legal_name,
                business_email=application.business_email,
                business_phone=application.business_phone,
                country=application.country,
                state=application.state,
                city=application.city,
                address_line=application.address_line,
                postal_code=application.postal_code,
                description=application.business_description,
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


VENDOR_PROFILE_MUTABLE_FIELDS = (
    "name",
    "legal_name",
    "business_email",
    "business_phone",
    "country",
    "state",
    "city",
    "address_line",
    "postal_code",
    "description",
)


def update_vendor_profile(*, vendor, actor, data, request=None):
    """Update an approved vendor organization's business profile with audit logging."""
    updated = []
    for field in VENDOR_PROFILE_MUTABLE_FIELDS:
        if field in data:
            setattr(vendor, field, data[field])
            updated.append(field)

    if updated:
        with transaction.atomic():
            vendor.save(update_fields=[*updated, "updated_at"])
            record_audit_log(
                actor=actor,
                action="vendor.profile_updated",
                target_type="vendor",
                target_id=vendor.public_id,
                changes={"updated_fields": updated},
                request=request,
            )
    return vendor


def list_vendor_members(vendor, *, status_filter=None, role_code=None):
    """List memberships strictly belonging to the given vendor."""
    qs = VendorMembership.objects.select_related("user", "role", "invited_by").filter(vendor=vendor)
    if status_filter:
        qs = qs.filter(status=status_filter)
    if role_code:
        qs = qs.filter(role__code=role_code)
    return qs.order_by("created_at", "id")


def get_vendor_member(vendor, membership_uuid):
    """Fetch one VendorMembership strictly scoped to vendor."""
    return (
        VendorMembership.objects.select_related("user", "role", "invited_by")
        .filter(vendor=vendor, public_id=membership_uuid)
        .first()
    )


def get_vendor_operational_status(vendor):
    """Return operational status, onboarding approval summary, and status history."""
    from common.models import AuditLog

    approved_app = (
        VendorApplication.objects.filter(approved_vendor=vendor, status=ApplicationStatus.APPROVED)
        .order_by("-decided_at", "-id")
        .first()
    )
    shipping_profile = getattr(vendor, "shipping_profile", None)
    history_rows = list(
        AuditLog.objects.select_related("actor")
        .filter(
            target_type="vendor",
            target_id=str(vendor.public_id),
            action__in=[
                "vendor.approved",
                "vendor.suspended",
                "vendor.reactivated",
                "vendor.profile_updated",
            ],
        )
        .order_by("-created_at", "-id")[:50]
    )
    return {
        "vendor_public_id": str(vendor.public_id),
        "name": vendor.name,
        "slug": vendor.slug,
        "status": vendor.status,
        "is_operational": vendor.status == VendorStatus.APPROVED,
        "created_at": vendor.created_at,
        "approval_info": (
            {
                "application_public_id": str(approved_app.public_id),
                "approved_at": approved_app.decided_at,
            }
            if approved_app is not None
            else None
        ),
        "shipping_profile_configured": shipping_profile is not None,
        "status_history": [
            {
                "public_id": str(entry.public_id),
                "action": entry.action,
                "actor_email": entry.actor.email if entry.actor else None,
                "changes": entry.changes,
                "created_at": entry.created_at,
            }
            for entry in history_rows
        ],
    }


def list_vendor_membership_history(vendor):
    """Return immutable audit records of membership changes strictly scoped to vendor."""
    from common.models import AuditLog

    return (
        AuditLog.objects.select_related("actor")
        .filter(
            target_type="vendor",
            target_id=str(vendor.public_id),
            action__in=[
                "vendor.member_added",
                "vendor.member_updated",
                "vendor.member_removed",
                "vendor.member_invitation_accepted",
                "vendor.member_invitation_declined",
            ],
        )
        .order_by("-created_at", "-id")
    )


def _ensure_another_active_owner_exists(vendor, excluding_membership):
    has_other_owner = (
        VendorMembership.objects.filter(
            vendor=vendor,
            status=MembershipStatus.ACTIVE,
            role__code="vendor_owner",
            role__scope=RBACScope.VENDOR,
        )
        .exclude(pk=excluding_membership.pk)
        .exists()
    )
    if not has_other_owner:
        raise VendorServiceError(
            "Vendor organization must retain at least one active vendor_owner.",
            code="last_owner_protected",
            status_code=400,
        )


def add_vendor_member(
    *, vendor, actor, email, role_code, status=MembershipStatus.ACTIVE, request=None
):
    """Add or invite an existing active user to the vendor with a vendor-scoped RBAC role."""
    normalized_email = User.objects.normalize_email(email)
    target_user = User.objects.filter(email=normalized_email, is_active=True).first()
    if target_user is None:
        raise VendorServiceError(
            "No active ClickBuy user exists with that email address.",
            code="user_not_found",
            status_code=404,
        )

    role = Role.objects.filter(code=role_code, scope=RBACScope.VENDOR, is_active=True).first()
    if role is None:
        raise VendorServiceError(
            f"Invalid vendor role '{role_code}'.",
            code="invalid_vendor_role",
            status_code=400,
        )

    if status not in {MembershipStatus.ACTIVE, MembershipStatus.INVITED}:
        raise VendorServiceError(
            "Initial membership status must be 'active' or 'invited'.",
            code="invalid_membership_status",
            status_code=400,
            field="status",
        )

    if VendorMembership.objects.filter(user=target_user, vendor=vendor).exists():
        raise VendorServiceError(
            "User is already a member of this vendor organization.",
            code="membership_exists",
            status_code=409,
        )

    has_other = VendorMembership.objects.filter(user=target_user).exists()
    with transaction.atomic():
        Vendor.objects.select_for_update().get(pk=vendor.pk)
        try:
            membership = VendorMembership.objects.create(
                user=target_user,
                vendor=vendor,
                role=role,
                status=status,
                is_default=not has_other,
                invited_by=actor,
            )
        except IntegrityError as exc:
            raise VendorServiceError(
                "User is already a member of this vendor organization.",
                code="membership_exists",
                status_code=409,
            ) from exc
        record_audit_log(
            actor=actor,
            action="vendor.member_added",
            target_type="vendor",
            target_id=vendor.public_id,
            changes={
                "member_email": target_user.email,
                "role_code": role.code,
                "status": membership.status,
            },
            request=request,
        )
    return VendorMembership.objects.select_related("user", "role", "invited_by").get(
        pk=membership.pk
    )


def list_user_vendor_invitations(user):
    """List pending INVITED memberships for the authenticated user on approved vendors."""
    return (
        VendorMembership.objects.select_related("vendor", "role", "invited_by")
        .filter(
            user=user,
            status=MembershipStatus.INVITED,
            vendor__status=VendorStatus.APPROVED,
        )
        .order_by("-created_at", "-id")
    )


def accept_vendor_invitation(*, user, membership_uuid, request=None):
    """Accept a pending vendor invitation belonging strictly to the authenticated user."""
    with transaction.atomic():
        membership = (
            VendorMembership.objects.select_for_update(of=("self",))
            .select_related("vendor", "role", "invited_by")
            .filter(user=user, public_id=membership_uuid)
            .first()
        )
        if membership is None:
            raise VendorServiceError(
                "Vendor invitation not found.",
                code="invitation_not_found",
                status_code=404,
            )
        if membership.vendor.status != VendorStatus.APPROVED:
            raise VendorServiceError(
                "Cannot accept invitation while the vendor organization is not active.",
                code="vendor_not_approved",
                status_code=409,
            )
        if membership.status != MembershipStatus.INVITED:
            raise VendorServiceError(
                f"Invitation cannot be accepted from '{membership.status}' status.",
                code="invalid_invitation_status",
                status_code=409,
            )
        membership.status = MembershipStatus.ACTIVE
        membership.save(update_fields=["status", "updated_at"])
        record_audit_log(
            actor=user,
            action="vendor.member_invitation_accepted",
            target_type="vendor",
            target_id=membership.vendor.public_id,
            changes={
                "member_email": user.email,
                "role_code": membership.role.code,
                "membership_public_id": str(membership.public_id),
            },
            request=request,
        )
    return VendorMembership.objects.select_related("vendor", "role", "invited_by").get(
        pk=membership.pk
    )


def decline_vendor_invitation(*, user, membership_uuid, request=None):
    """Decline and remove a pending vendor invitation belonging strictly to the user."""
    with transaction.atomic():
        membership = (
            VendorMembership.objects.select_for_update(of=("self",))
            .select_related("vendor", "role")
            .filter(user=user, public_id=membership_uuid)
            .first()
        )
        if membership is None:
            raise VendorServiceError(
                "Vendor invitation not found.",
                code="invitation_not_found",
                status_code=404,
            )
        if membership.status != MembershipStatus.INVITED:
            raise VendorServiceError(
                f"Invitation cannot be declined from '{membership.status}' status.",
                code="invalid_invitation_status",
                status_code=409,
            )
        vendor_id = membership.vendor.public_id
        role_code = membership.role.code
        membership.delete()
        record_audit_log(
            actor=user,
            action="vendor.member_invitation_declined",
            target_type="vendor",
            target_id=vendor_id,
            changes={"member_email": user.email, "role_code": role_code},
            request=request,
        )


def update_vendor_member(
    *, vendor, actor, membership_uuid, role_code=None, member_status=None, request=None
):
    """Update a vendor team member's role or status while protecting last vendor_owner."""
    with transaction.atomic():
        Vendor.objects.select_for_update().get(pk=vendor.pk)
        membership = (
            VendorMembership.objects.select_for_update(of=("self",))
            .select_related("user", "role", "invited_by")
            .filter(vendor=vendor, public_id=membership_uuid)
            .first()
        )
        if membership is None:
            raise VendorServiceError(
                "Vendor membership not found.",
                code="membership_not_found",
                status_code=404,
            )

        was_active_owner = (
            membership.status == MembershipStatus.ACTIVE and membership.role.code == "vendor_owner"
        )
        updated = []
        if role_code is not None:
            role = Role.objects.filter(
                code=role_code, scope=RBACScope.VENDOR, is_active=True
            ).first()
            if role is None:
                raise VendorServiceError(
                    f"Invalid vendor role '{role_code}'.",
                    code="invalid_vendor_role",
                    status_code=400,
                )
            if was_active_owner and role.code != "vendor_owner":
                _ensure_another_active_owner_exists(vendor, membership)
            membership.role = role
            updated.append("role")

        if member_status is not None:
            if was_active_owner and member_status != MembershipStatus.ACTIVE:
                _ensure_another_active_owner_exists(vendor, membership)
            membership.status = member_status
            updated.append("status")

        if updated:
            membership.save(update_fields=[*updated, "updated_at"])
            record_audit_log(
                actor=actor,
                action="vendor.member_updated",
                target_type="vendor",
                target_id=vendor.public_id,
                changes={
                    "membership_public_id": str(membership.public_id),
                    "role_code": membership.role.code,
                    "status": membership.status,
                },
                request=request,
            )
    return VendorMembership.objects.select_related("user", "role", "invited_by").get(
        pk=membership.pk
    )


def remove_vendor_member(*, vendor, actor, membership_uuid, request=None):
    """Remove a vendor team member while preventing removal of the sole active owner."""
    with transaction.atomic():
        Vendor.objects.select_for_update().get(pk=vendor.pk)
        membership = (
            VendorMembership.objects.select_for_update(of=("self",))
            .select_related("user", "role")
            .filter(vendor=vendor, public_id=membership_uuid)
            .first()
        )
        if membership is None:
            raise VendorServiceError(
                "Vendor membership not found.",
                code="membership_not_found",
                status_code=404,
            )
        if membership.status == MembershipStatus.ACTIVE and membership.role.code == "vendor_owner":
            _ensure_another_active_owner_exists(vendor, membership)

        removed_email = membership.user.email
        removed_role = membership.role.code
        membership.delete()
        record_audit_log(
            actor=actor,
            action="vendor.member_removed",
            target_type="vendor",
            target_id=vendor.public_id,
            changes={"member_email": removed_email, "role_code": removed_role},
            request=request,
        )


def list_admin_vendors(status_filter=None, query=None):
    """List vendors for platform administrator governance with search and status filters."""
    qs = Vendor.objects.all().order_by("name")
    if status_filter:
        qs = qs.filter(status=status_filter)
    if query:
        cleaned = query.strip()
        if cleaned:
            qs = qs.filter(
                Q(name__icontains=cleaned)
                | Q(slug__icontains=cleaned.lower())
                | Q(legal_name__icontains=cleaned)
                | Q(business_email__icontains=cleaned)
            )
    return qs


def get_admin_vendor(vendor_uuid):
    """Retrieve one vendor by public UUID."""
    return Vendor.objects.filter(public_id=vendor_uuid).first()


def suspend_vendor(*, admin_user, vendor_uuid, reason, request=None):
    """Suspend an approved vendor organization with required audit reason."""
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise VendorServiceError(
            "A suspension reason is required.",
            code="suspension_reason_required",
            status_code=400,
            field="reason",
        )
    with transaction.atomic():
        vendor = Vendor.objects.select_for_update().filter(public_id=vendor_uuid).first()
        if vendor is None:
            raise VendorServiceError("Vendor not found.", code="vendor_not_found", status_code=404)
        if vendor.status != VendorStatus.APPROVED:
            raise VendorServiceError(
                f"Only approved vendors can be suspended (current: '{vendor.status}').",
                code="invalid_vendor_status",
                status_code=400,
            )
        vendor.status = VendorStatus.SUSPENDED
        vendor.save(update_fields=["status", "updated_at"])
        record_audit_log(
            actor=admin_user,
            action="vendor.suspended",
            target_type="vendor",
            target_id=vendor.public_id,
            changes={"reason": cleaned_reason},
            request=request,
        )
    return vendor


def reactivate_vendor(*, admin_user, vendor_uuid, note="", request=None):
    """Reactivate a suspended vendor organization back to APPROVED."""
    with transaction.atomic():
        vendor = Vendor.objects.select_for_update().filter(public_id=vendor_uuid).first()
        if vendor is None:
            raise VendorServiceError("Vendor not found.", code="vendor_not_found", status_code=404)
        if vendor.status != VendorStatus.SUSPENDED:
            raise VendorServiceError(
                f"Only suspended vendors can be reactivated (current: '{vendor.status}').",
                code="invalid_vendor_status",
                status_code=400,
            )
        vendor.status = VendorStatus.APPROVED
        vendor.save(update_fields=["status", "updated_at"])
        record_audit_log(
            actor=admin_user,
            action="vendor.reactivated",
            target_type="vendor",
            target_id=vendor.public_id,
            changes={"note": (note or "").strip()},
            request=request,
        )
    return vendor
