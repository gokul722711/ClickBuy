"""Provenance registry models tracking logical demo batches and owned entities."""

import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from common.models import PublicUUIDModel, TimeStampedModel

BATCH_ID_REGEX = re.compile(r"^[a-z0-9-]+$")
SHA256_HEX_REGEX = re.compile(r"^[0-9a-f]{64}$")


class BatchStatus(models.TextChoices):
    """Lifecycle states of a demo-data import batch."""

    IN_PROGRESS = "in_progress", "In Progress"
    PARTIAL = "partial", "Partial"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"
    ROLLED_BACK = "rolled_back", "Rolled Back"


class DemoEntityType(models.TextChoices):
    """Supported tracked domain entity types across Stage 2A, 2B/2C, and Stage 3."""

    # Stage 2A — Taxonomy & Brands
    CATEGORY = "category", "Category"
    CATEGORY_ATTRIBUTE = "category_attribute", "Category Attribute"
    ATTRIBUTE_OPTION = "attribute_option", "Attribute Option"
    BRAND = "brand", "Brand"

    # Stage 2C — Vendors, Products, Variants, Media, Offers & Inventory
    USER = "user", "User"
    CUSTOMER_PROFILE = "customer_profile", "Customer Profile"
    USER_PREFERENCE = "user_preference", "User Preference"
    USER_ROLE = "user_role", "User Role"
    VENDOR_APPLICATION = "vendor_application", "Vendor Application"
    VENDOR_APPLICATION_DOCUMENT = "vendor_application_document", "Vendor Application Document"
    VENDOR_APPLICATION_HISTORY = "vendor_application_history", "Vendor Application History"
    VENDOR = "vendor", "Vendor"
    VENDOR_MEMBERSHIP = "vendor_membership", "Vendor Membership"
    VENDOR_SHIPPING_PROFILE = "vendor_shipping_profile", "Vendor Shipping Profile"
    PRODUCT = "product", "Product"
    PRODUCT_VARIANT = "product_variant", "Product Variant"
    PRODUCT_MEDIA = "product_media", "Product Media"
    CATALOG_MODERATION_LOG = "catalog_moderation_log", "Catalog Moderation Log"
    VENDOR_OFFER = "vendor_offer", "Vendor Offer"
    INVENTORY = "inventory", "Inventory"
    STOCK_MOVEMENT = "stock_movement", "Stock Movement"

    # Stage 3 — Simulated Buyers & Commerce
    ADDRESS = "address", "Address"
    CART = "cart", "Cart"
    CART_ITEM = "cart_item", "Cart Item"
    CHECKOUT_SUBMISSION = "checkout_submission", "Checkout Submission"
    ORDER = "order", "Order"
    VENDOR_ORDER = "vendor_order", "Vendor Order"
    ORDER_ITEM = "order_item", "Order Item"
    ORDER_STATUS_HISTORY = "order_status_history", "Order Status History"
    PAYMENT_ATTEMPT = "payment_attempt", "Payment Attempt"
    SHIPMENT = "shipment", "Shipment"
    SHIPMENT_EVENT = "shipment_event", "Shipment Event"
    RETURN_REQUEST = "return_request", "Return Request"
    RETURN_ITEM = "return_item", "Return Item"
    RETURN_STATUS_HISTORY = "return_status_history", "Return Status History"
    REFUND_RECORD = "refund_record", "Refund Record"
    NOTIFICATION = "notification", "Notification"
    AUDIT_LOG = "audit_log", "Audit Log"


class SourceClassification(models.TextChoices):
    """Data-source classification attached to provenance records."""

    REAL_PUBLIC_SOURCE = "real_public_source", "Real Public Source"
    PUBLIC_DATASET_DERIVED = "public_dataset_derived", "Public Dataset Derived"
    SYNTHETIC = "synthetic", "Synthetic"


class DemoImportBatch(PublicUUIDModel, TimeStampedModel):
    """Tracks each logical demo-data manifest batch without polluting domain tables."""

    batch_id = models.CharField(
        max_length=64,
        unique=True,
        validators=[
            RegexValidator(
                regex=BATCH_ID_REGEX,
                message="batch_id must match ^[a-z0-9-]+$.",
            )
        ],
    )
    manifest_version = models.CharField(max_length=32)
    manifest_sha256 = models.CharField(
        max_length=64,
        validators=[
            RegexValidator(
                regex=SHA256_HEX_REGEX,
                message="manifest_sha256 must be a lowercase 64-char hex digest.",
            )
        ],
    )
    status = models.CharField(
        max_length=24,
        choices=BatchStatus.choices,
        default=BatchStatus.IN_PROGRESS,
        db_index=True,
    )
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    summary_json = models.JSONField(default=dict, blank=True)
    metadata_json = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "demo_data_import_batch"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(batch_id__gt="") & Q(manifest_sha256__gt=""),
                name="ck_demo_batch_nonempty_ids",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="ix_demo_batch_st_ts"),
        ]

    def clean(self):
        """Validate batch identifier, version, and SHA-256 format."""
        super().clean()
        if not BATCH_ID_REGEX.match(self.batch_id or ""):
            raise ValidationError(
                {"batch_id": "batch_id must contain lowercase alphanumerics and hyphens only."}
            )
        if not (self.manifest_version or "").strip():
            raise ValidationError({"manifest_version": "manifest_version is required."})
        if not SHA256_HEX_REGEX.match(self.manifest_sha256 or ""):
            raise ValidationError(
                {"manifest_sha256": "manifest_sha256 must be a valid 64-char hex digest."}
            )

    def save(self, *args, **kwargs):
        """Enforce model validation before saving."""
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"DemoImportBatch({self.batch_id} v{self.manifest_version} [{self.status}])"


class DemoImportRecord(PublicUUIDModel, TimeStampedModel):
    """Maps a batch entity external_id to its live database object and licensing metadata."""

    batch = models.ForeignKey(
        DemoImportBatch,
        on_delete=models.CASCADE,
        related_name="records",
    )
    entity_type = models.CharField(
        max_length=40,
        choices=DemoEntityType.choices,
        db_index=True,
    )
    external_id = models.CharField(max_length=160)
    target_app_label = models.CharField(max_length=64)
    target_model = models.CharField(max_length=64)
    target_public_id = models.UUIDField(null=True, blank=True, db_index=True)
    target_pk = models.CharField(max_length=64)
    is_owned_by_batch = models.BooleanField(default=True, db_index=True)
    classification = models.CharField(
        max_length=32,
        choices=SourceClassification.choices,
        default=SourceClassification.SYNTHETIC,
    )
    source_name = models.CharField(max_length=160, blank=True, default="")
    source_url = models.URLField(max_length=500, blank=True, default="")
    metadata_license = models.CharField(max_length=200, blank=True, default="")
    image_license = models.CharField(max_length=200, blank=True, default="")
    attribution_text = models.TextField(blank=True, default="")
    media_relative_path = models.CharField(max_length=500, blank=True, default="")
    payload_sha256 = models.CharField(
        max_length=64,
        validators=[
            RegexValidator(
                regex=SHA256_HEX_REGEX,
                message="payload_sha256 must be a lowercase 64-char hex digest.",
            )
        ],
    )

    class Meta:
        db_table = "demo_data_import_record"
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "entity_type", "external_id"],
                name="uq_demo_rec_batch_type_ext",
            ),
            models.CheckConstraint(
                condition=Q(external_id__gt="") & Q(target_pk__gt="") & Q(payload_sha256__gt=""),
                name="ck_demo_rec_nonempty_keys",
            ),
        ]
        indexes = [
            models.Index(
                fields=["target_app_label", "target_model", "target_pk"],
                name="ix_demo_rec_target_ref",
            ),
            models.Index(
                fields=["entity_type", "target_public_id"],
                name="ix_demo_rec_type_uuid",
            ),
            models.Index(
                fields=["media_relative_path"],
                condition=Q(media_relative_path__gt=""),
                name="ix_demo_rec_media_path",
            ),
        ]

    def clean(self):
        """Enforce required target reference and digest format."""
        super().clean()
        if not (self.external_id or "").strip():
            raise ValidationError({"external_id": "external_id is required."})
        if not (self.target_app_label or "").strip() or not (self.target_model or "").strip():
            raise ValidationError("target_app_label and target_model are required.")
        if not (self.target_pk or "").strip():
            raise ValidationError({"target_pk": "target_pk is required."})
        if not SHA256_HEX_REGEX.match(self.payload_sha256 or ""):
            raise ValidationError(
                {"payload_sha256": "payload_sha256 must be a valid 64-char hex digest."}
            )

    def save(self, *args, **kwargs):
        """Enforce model validation before persistence."""
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"DemoImportRecord({self.batch.batch_id}:{self.entity_type}:{self.external_id})"
