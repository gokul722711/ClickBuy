"""Read-only ORM selectors for vendor onboarding applications and documents."""

from django.db.models import Prefetch

from .models import VendorApplication, VendorApplicationDocument


def _base_application_queryset():
    """Return an optimized VendorApplication queryset for serialization."""
    return VendorApplication.objects.select_related(
        "applicant",
        "approved_vendor",
        "previous_application",
        "reviewed_by",
    ).prefetch_related(
        Prefetch(
            "documents",
            queryset=VendorApplicationDocument.objects.order_by(
                "document_type", "-version", "-created_at"
            ),
        ),
        "history__actor",
    )


def list_applicant_applications(user):
    """Return only applications owned by the authenticated applicant."""
    return _base_application_queryset().filter(applicant=user)


def get_applicant_application(user, application_uuid):
    """Fetch a single application owned by the applicant, or None."""
    return _base_application_queryset().filter(
        applicant=user,
        public_id=application_uuid,
    ).first()


def list_admin_applications(status_filter=None):
    """Return applications for authorized platform administrator review."""
    qs = _base_application_queryset()
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs


def get_admin_application(application_uuid):
    """Fetch any application by public UUID for authorized administrator review."""
    return _base_application_queryset().filter(public_id=application_uuid).first()


def get_application_document(application, document_uuid, *, active_only=False):
    """Fetch a document belonging strictly to the given application."""
    qs = VendorApplicationDocument.objects.filter(
        application=application,
        public_id=document_uuid,
    )
    if active_only:
        qs = qs.filter(is_active=True)
    return qs.first()
