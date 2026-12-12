"""Vendor organization, membership, and onboarding workflow models."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.accounts.models import RBACScope, Role
from common.models import PublicUUIDModel, TimeStampedModel

from .validators import get_private_storage, vendor_document_upload_path


class VendorStatus(models.TextChoices):
    """Approval and operational lifecycle of a vendor organization."""

    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    SUSPENDED = "suspended", "Suspended"
    REJECTED = "rejected", "Rejected"


class MembershipStatus(models.TextChoices):
    """Status of a user's membership within a vendor organization."""

    INVITED = "invited", "Invited"
    ACTIVE = "active", "Active"
    SUSPENDED = "suspended", "Suspended"


class ApplicationStatus(models.TextChoices):
    """Lifecycle states of a vendor onboarding application."""

    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    UNDER_REVIEW = "under_review", "Under Review"
    INFO_REQUESTED = "info_requested", "Information Requested"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class BusinessType(models.TextChoices):
    """Supported business entity types for vendor onboarding."""

    INDIVIDUAL = "individual", "Individual / Sole Trader"
    SOLE_PROPRIETORSHIP = "sole_proprietorship", "Sole Proprietorship"
    PARTNERSHIP = "partnership", "Partnership"
    LLP = "llp", "Limited Liability Partnership (LLP)"
    PRIVATE_LIMITED = "private_limited", "Private Limited Company"
    PUBLIC_LIMITED = "public_limited", "Public Limited Company"
    OTHER = "other", "Other"


class DocumentType(models.TextChoices):
    """Configurable supporting document types for vendor applications."""

    BUSINESS_REGISTRATION = "business_registration", "Business Registration Certificate"
    TAX_CERTIFICATE = "tax_certificate", "Tax / GST Certificate"
    IDENTITY_PROOF = "identity_proof", "Applicant Identity Proof"
    ADDRESS_PROOF = "address_proof", "Business Address Proof"
    BANK_PROOF = "bank_proof", "Bank Account Proof"
    OTHER = "other", "Other Supporting Document"


class DocumentReviewStatus(models.TextChoices):
    """Review state of an uploaded onboarding document."""

    PENDING = "pending", "Pending Review"
    ACCEPTED = "accepted", "Accepted"
    REJECTED = "rejected", "Rejected"
    SUPERSEDED = "superseded", "Superseded"


class Vendor(PublicUUIDModel, TimeStampedModel):
    """Vendor organization identity anchored by public UUID and unique slug."""

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    status = models.CharField(
        max_length=20,
        choices=VendorStatus.choices,
        default=VendorStatus.PENDING,
        db_index=True,
    )
    legal_name = models.CharField(max_length=200, blank=True, default="")
    business_email = models.EmailField(max_length=254, blank=True, default="")
    business_phone = models.CharField(max_length=32, blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="India")
    state = models.CharField(max_length=100, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    address_line = models.TextField(blank=True, default="")
    postal_code = models.CharField(max_length=32, blank=True, default="")
    description = models.TextField(blank=True, default="")

    class Meta:
        db_table = "vendors_vendor"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.slug})"


class VendorMembership(PublicUUIDModel, TimeStampedModel):
    """Links a centralized User to a Vendor organization with a vendor-scoped RBAC Role."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="vendor_memberships",
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name="vendor_memberships",
    )
    status = models.CharField(
        max_length=20,
        choices=MembershipStatus.choices,
        default=MembershipStatus.ACTIVE,
        db_index=True,
    )
    is_default = models.BooleanField(default=False)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_vendor_memberships",
    )

    class Meta:
        db_table = "vendors_vendor_membership"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "vendor"],
                name="uq_vendors_membership_user_vendor",
            ),
        ]
        indexes = [
            models.Index(fields=["vendor", "status"], name="ix_vendors_memb_vendor_status"),
            models.Index(fields=["user", "status"], name="ix_vendors_memb_user_status"),
        ]

    def clean(self):
        """Ensure only vendor-scoped RBAC roles are linked to VendorMembership."""
        super().clean()
        if self.role_id and self.role.scope != RBACScope.VENDOR:
            raise ValidationError(
                {"role": "VendorMembership requires a role with scope='vendor'."}
            )

    def save(self, *args, **kwargs):
        """Enforce vendor role scope validation even on direct save() or objects.create() calls."""
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.email} @ {self.vendor.slug} ({self.role.code})"


class VendorApplication(PublicUUIDModel, TimeStampedModel):
    """Vendor onboarding application storing business info, lifecycle state, and review outcome."""

    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="vendor_applications",
    )
    approved_vendor = models.ForeignKey(
        Vendor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="applications",
    )
    previous_application = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reapplications",
    )
    status = models.CharField(
        max_length=24,
        choices=ApplicationStatus.choices,
        default=ApplicationStatus.DRAFT,
        db_index=True,
    )

    # Business information
    legal_name = models.CharField(max_length=200, blank=True)
    store_name = models.CharField(max_length=200, blank=True)
    desired_slug = models.SlugField(max_length=200, blank=True)
    business_type = models.CharField(
        max_length=40,
        choices=BusinessType.choices,
        default=BusinessType.INDIVIDUAL,
    )
    registration_number = models.CharField(max_length=100, blank=True)
    business_email = models.EmailField(max_length=254, blank=True)
    business_phone = models.CharField(max_length=32, blank=True)
    country = models.CharField(max_length=100, default="India")
    state = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    address_line = models.TextField(blank=True)
    postal_code = models.CharField(max_length=32, blank=True)
    business_description = models.TextField(blank=True)
    applicant_designation = models.CharField(max_length=120, blank=True)

    # Review & decision tracking
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_vendor_applications",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    info_requested_message = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "vendors_vendor_application"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["applicant"],
                condition=Q(
                    status__in=[
                        ApplicationStatus.DRAFT,
                        ApplicationStatus.SUBMITTED,
                        ApplicationStatus.UNDER_REVIEW,
                        ApplicationStatus.INFO_REQUESTED,
                    ]
                ),
                name="uq_vendors_app_active_per_user",
            ),
        ]
        indexes = [
            models.Index(fields=["applicant", "status"], name="ix_vendors_app_applicant_st"),
            models.Index(fields=["status", "submitted_at"], name="ix_vendors_app_status_sub"),
        ]

    def __str__(self):
        label = self.store_name or self.legal_name or str(self.public_id)
        return f"VendorApplication({label} [{self.status}])"


class VendorApplicationDocument(PublicUUIDModel, TimeStampedModel):
    """Private supporting document uploaded for a vendor onboarding application."""

    application = models.ForeignKey(
        VendorApplication,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="uploaded_vendor_documents",
    )
    document_type = models.CharField(
        max_length=40,
        choices=DocumentType.choices,
        db_index=True,
    )
    file = models.FileField(
        storage=get_private_storage,
        upload_to=vendor_document_upload_path,
    )
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    file_size = models.PositiveIntegerField()
    review_status = models.CharField(
        max_length=20,
        choices=DocumentReviewStatus.choices,
        default=DocumentReviewStatus.PENDING,
        db_index=True,
    )
    review_notes = models.TextField(blank=True)
    version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True, db_index=True)
    replaced_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replaces",
    )

    class Meta:
        db_table = "vendors_vendor_application_document"
        ordering = ["document_type", "-version", "-created_at"]
        indexes = [
            models.Index(
                fields=["application", "document_type", "is_active"],
                name="ix_vendors_doc_app_type_act",
            ),
        ]

    def __str__(self):
        return f"{self.document_type} v{self.version} ({self.application.public_id})"


class VendorApplicationHistory(PublicUUIDModel, TimeStampedModel):
    """Append-only audit log of vendor application lifecycle events."""

    application = models.ForeignKey(
        VendorApplication,
        on_delete=models.CASCADE,
        related_name="history",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vendor_application_actions",
    )
    from_status = models.CharField(max_length=24, blank=True)
    to_status = models.CharField(max_length=24)
    action = models.CharField(max_length=40)
    note = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "vendors_vendor_application_history"
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["application", "created_at"], name="ix_vendors_hist_app_ts"),
        ]

    def save(self, *args, **kwargs):
        """Enforce append-only immutability once persisted."""
        if self.pk is not None:
            raise ValidationError("VendorApplicationHistory entries are immutable.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.application.public_id}: {self.action} "
            f"({self.from_status} -> {self.to_status})"
        )
