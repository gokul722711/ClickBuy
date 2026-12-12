"""Catalogue taxonomy, brand registry, and dynamic category attributes (Phase 2 Step 2A)."""

import hashlib
import json
import re

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from common.i18n import resolve_locale_value
from common.models import PublicUUIDModel, TimeStampedModel

from .validators import product_media_upload_path


class AttributeDataType(models.TextChoices):
    """Supported data types for dynamic category attributes (R-03)."""

    TEXT = "text", "Text"
    INTEGER = "integer", "Integer"
    DECIMAL = "decimal", "Decimal"
    BOOLEAN = "boolean", "Boolean"
    DATE = "date", "Date"
    SELECT = "select", "Single Select"
    MULTI_SELECT = "multi_select", "Multi Select"


OPTION_BASED_DATA_TYPES = {AttributeDataType.SELECT, AttributeDataType.MULTI_SELECT}


class Category(PublicUUIDModel, TimeStampedModel):
    """Hierarchical product category using materialized path + localized JSONB labels."""

    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )
    slug = models.SlugField(max_length=160, unique=True)
    path = models.CharField(max_length=512, unique=True, db_index=True)
    depth = models.PositiveSmallIntegerField(default=0)
    name = models.JSONField(default=dict)
    description = models.JSONField(default=dict, blank=True)
    allows_products = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True, db_index=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "catalog_category"
        ordering = ["depth", "display_order", "slug"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(parent_id=F("id")),
                name="ck_catalog_category_not_self_parent",
            ),
        ]
        indexes = [
            models.Index(
                fields=["parent", "is_active", "display_order"],
                name="ix_catalog_cat_parent_act_ord",
            ),
            models.Index(fields=["path"], name="ix_catalog_cat_path"),
        ]

    def get_localized_name(self, language=None):
        """Resolve localized category name with default-language fallback."""
        return resolve_locale_value(self.name, language=language, fallback=self.slug)

    def get_localized_description(self, language=None):
        """Resolve localized category description with fallback."""
        return resolve_locale_value(self.description, language=language, fallback="")

    def __str__(self):
        return f"{self.get_localized_name()} ({self.path})"


class Brand(PublicUUIDModel, TimeStampedModel):
    """Platform-managed canonical product brand."""

    slug = models.SlugField(max_length=160, unique=True)
    name = models.JSONField(default=dict)
    description = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "catalog_brand"
        ordering = ["slug"]

    def get_localized_name(self, language=None):
        """Resolve localized brand name with default-language fallback."""
        return resolve_locale_value(self.name, language=language, fallback=self.slug)

    def get_localized_description(self, language=None):
        """Resolve localized brand description."""
        return resolve_locale_value(self.description, language=language, fallback="")

    def __str__(self):
        return self.get_localized_name()


class CategoryAttribute(PublicUUIDModel, TimeStampedModel):
    """Configurable, inheritable attribute schema belonging to a Category (R-03)."""

    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="attributes",
    )
    code = models.SlugField(max_length=80)
    labels = models.JSONField(default=dict)
    data_type = models.CharField(
        max_length=20,
        choices=AttributeDataType.choices,
        default=AttributeDataType.TEXT,
    )
    unit = models.CharField(max_length=32, blank=True, default="")
    validation_rules = models.JSONField(default=dict, blank=True)
    is_required = models.BooleanField(default=False)
    is_searchable = models.BooleanField(default=False)
    is_filterable = models.BooleanField(default=False)
    is_displayable = models.BooleanField(default=True)
    is_variant_axis = models.BooleanField(default=False)
    inherit_to_children = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "catalog_category_attribute"
        ordering = ["display_order", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["category", "code"],
                name="uq_catalog_attr_cat_code",
            ),
        ]
        indexes = [
            models.Index(
                fields=["category", "is_active", "display_order"],
                name="ix_catalog_attr_cat_act_ord",
            ),
        ]

    def get_localized_label(self, language=None):
        """Resolve localized attribute label with fallback to code."""
        return resolve_locale_value(self.labels, language=language, fallback=self.code)

    def __str__(self):
        return f"{self.category.slug}.{self.code} ({self.data_type})"


class AttributeOption(PublicUUIDModel, TimeStampedModel):
    """Controlled option value for select/multi_select category attributes."""

    attribute = models.ForeignKey(
        CategoryAttribute,
        on_delete=models.CASCADE,
        related_name="options",
    )
    value = models.CharField(max_length=120)
    labels = models.JSONField(default=dict)
    metadata = models.JSONField(default=dict, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "catalog_attribute_option"
        ordering = ["display_order", "value"]
        constraints = [
            models.UniqueConstraint(
                fields=["attribute", "value"],
                name="uq_catalog_opt_attr_val",
            ),
        ]

    def clean(self):
        """Ensure options are attached only to select/multi_select attributes."""
        super().clean()
        if self.attribute_id and self.attribute.data_type not in OPTION_BASED_DATA_TYPES:
            raise ValidationError(
                {
                    "attribute": (
                        f"Attribute options require data_type in "
                        f"{sorted(OPTION_BASED_DATA_TYPES)}."
                    )
                }
            )

    def save(self, *args, **kwargs):
        """Enforce option data_type validation on persistence."""
        self.clean()
        return super().save(*args, **kwargs)

    def get_localized_label(self, language=None):
        """Resolve localized option label with fallback to raw value."""
        return resolve_locale_value(self.labels, language=language, fallback=self.value)

    def __str__(self):
        return f"{self.attribute.code}={self.value}"


def normalize_product_title(title_text):
    """Normalize a canonical product title for duplicate matching."""
    return re.sub(r"\s+", " ", (title_text or "").strip().lower())


def compute_attribute_signature(variant_attributes):
    """Return deterministic SHA-256 hex digest for canonical variant attribute dicts."""
    normalized = {}
    for key, val in sorted((variant_attributes or {}).items()):
        normalized[str(key)] = sorted(val) if isinstance(val, list) else val
    canonical_json = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


class ModerationStatus(models.TextChoices):
    """Publication and moderation lifecycle states for canonical products (R-07, P-04)."""

    DRAFT = "draft", "Draft"
    PENDING_REVIEW = "pending_review", "Pending Review"
    CHANGES_REQUESTED = "changes_requested", "Changes Requested"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    SUSPENDED = "suspended", "Suspended"


class Product(PublicUUIDModel, TimeStampedModel):
    """Shared canonical marketplace product independent of individual vendor offers."""

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    brand = models.ForeignKey(
        Brand,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="products",
    )
    proposed_by_vendor = models.ForeignKey(
        "vendors.Vendor",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="proposed_products",
    )
    proposed_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="proposed_products",
    )
    merged_into = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="merged_duplicates",
    )
    slug = models.SlugField(max_length=200, unique=True)
    title = models.JSONField(default=dict)
    normalized_title = models.CharField(max_length=255, db_index=True)
    short_description = models.JSONField(default=dict, blank=True)
    description = models.JSONField(default=dict, blank=True)
    specifications = models.JSONField(default=dict, blank=True)
    gtin = models.CharField(max_length=32, blank=True, default="")
    mpn = models.CharField(max_length=64, blank=True, default="")
    moderation_status = models.CharField(
        max_length=24,
        choices=ModerationStatus.choices,
        default=ModerationStatus.DRAFT,
        db_index=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_products",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default="")
    moderation_notes = models.TextField(blank=True, default="")
    search_vector = SearchVectorField(null=True, blank=True)

    class Meta:
        db_table = "catalog_product"
        ordering = ["-created_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(merged_into_id=F("id")),
                name="ck_catalog_product_not_self_merge",
            ),
            models.UniqueConstraint(
                fields=["gtin"],
                condition=Q(gtin__gt="") & Q(moderation_status=ModerationStatus.APPROVED),
                name="uq_catalog_prod_approved_gtin",
            ),
        ]
        indexes = [
            models.Index(
                fields=["category", "moderation_status", "is_active"],
                name="ix_catalog_prod_cat_mod_act",
            ),
            models.Index(
                fields=["brand", "moderation_status"],
                name="ix_catalog_prod_brand_mod",
            ),
            models.Index(
                fields=["proposed_by_vendor", "moderation_status"],
                name="ix_catalog_prod_vendor_mod",
            ),
            GinIndex(
                fields=["specifications"],
                opclasses=["jsonb_path_ops"],
                name="ix_catalog_prod_specs_gin",
            ),
            GinIndex(
                fields=["search_vector"],
                name="ix_catalog_prod_search_gin",
            ),
        ]

    def get_localized_title(self, language=None):
        """Resolve localized product title with default-language fallback."""
        return resolve_locale_value(self.title, language=language, fallback=self.slug)

    def get_localized_short_description(self, language=None):
        """Resolve localized short description."""
        return resolve_locale_value(self.short_description, language=language, fallback="")

    def get_localized_description(self, language=None):
        """Resolve localized full description."""
        return resolve_locale_value(self.description, language=language, fallback="")

    def save(self, *args, **kwargs):
        """Ensure normalized_title stays synchronized from localized title."""
        self.normalized_title = normalize_product_title(self.get_localized_title())
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_localized_title()} [{self.moderation_status}]"


class ProductVariant(PublicUUIDModel, TimeStampedModel):
    """Canonical purchasable variation of a Product (distinct from descriptive specs)."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="variants",
    )
    sku_code = models.SlugField(max_length=120, blank=True, default="")
    title_suffix = models.JSONField(default=dict, blank=True)
    variant_attributes = models.JSONField(default=dict, blank=True)
    attribute_signature = models.CharField(max_length=64)
    gtin = models.CharField(max_length=32, blank=True, default="")
    mpn = models.CharField(max_length=64, blank=True, default="")
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "catalog_product_variant"
        ordering = ["-is_default", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "attribute_signature"],
                name="uq_catalog_var_prod_attr_sig",
            ),
            models.UniqueConstraint(
                fields=["product"],
                condition=Q(is_default=True),
                name="uq_catalog_var_single_default",
            ),
            models.UniqueConstraint(
                fields=["gtin"],
                condition=Q(gtin__gt=""),
                name="uq_catalog_var_gtin_nonempty",
            ),
        ]
        indexes = [
            models.Index(fields=["product", "is_active"], name="ix_catalog_var_prod_act"),
            GinIndex(
                fields=["variant_attributes"],
                opclasses=["jsonb_path_ops"],
                name="ix_catalog_var_attrs_gin",
            ),
        ]

    def get_localized_title_suffix(self, language=None):
        """Resolve localized variant title suffix."""
        return resolve_locale_value(self.title_suffix, language=language, fallback="")

    def save(self, *args, **kwargs):
        """Keep deterministic attribute_signature computed on persistence."""
        self.attribute_signature = compute_attribute_signature(self.variant_attributes)
        return super().save(*args, **kwargs)

    def __str__(self):
        suffix = self.get_localized_title_suffix() or "Default"
        return f"{self.product.slug} — {suffix}"


class ProductMedia(PublicUUIDModel, TimeStampedModel):
    """Public product or variant image media (kept isolated from private KYC storage)."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="media",
    )
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="media",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_product_media",
    )
    image = models.ImageField(upload_to=product_media_upload_path)
    alt_text = models.JSONField(default=dict, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_primary = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "catalog_product_media"
        ordering = ["-is_primary", "display_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["product"],
                condition=Q(variant__isnull=True, is_primary=True, is_active=True),
                name="uq_catalog_media_prod_primary",
            ),
            models.UniqueConstraint(
                fields=["product", "variant"],
                condition=Q(variant__isnull=False, is_primary=True, is_active=True),
                name="uq_catalog_media_var_primary",
            ),
        ]
        indexes = [
            models.Index(
                fields=["product", "is_active", "display_order"],
                name="ix_catalog_media_prod_act_ord",
            ),
        ]

    def clean(self):
        """Prevent linking a ProductVariant from a different Product."""
        super().clean()
        if self.variant_id and self.variant.product_id != self.product_id:
            raise ValidationError({"variant": "Selected variant does not belong to this product."})

    def save(self, *args, **kwargs):
        """Validate cross-product variant relation before saving."""
        self.clean()
        return super().save(*args, **kwargs)

    def get_localized_alt_text(self, language=None):
        """Resolve localized alt text."""
        return resolve_locale_value(self.alt_text, language=language, fallback="")

    def __str__(self):
        return f"Media({self.product.slug}, primary={self.is_primary})"


class OfferStatus(models.TextChoices):
    """Vendor-controlled operational availability states for a VendorOffer."""

    DRAFT = "draft", "Draft"
    ACTIVE = "active", "Active"
    PAUSED = "paused", "Paused"
    SUSPENDED = "suspended", "Suspended"
    ARCHIVED = "archived", "Archived"


class OfferModerationStatus(models.TextChoices):
    """Platform moderation states for a VendorOffer (P-04)."""

    APPROVED = "approved", "Approved"
    PENDING_REVIEW = "pending_review", "Pending Review"
    REJECTED = "rejected", "Rejected"
    SUSPENDED = "suspended", "Suspended"


class StockMovementType(models.TextChoices):
    """Audit event types for immutable StockMovement ledger."""

    RESTOCK = "restock", "Restock"
    ADJUSTMENT = "adjustment", "Manual Adjustment"
    RESERVE = "reserve", "Reserve Stock"
    RELEASE = "release", "Release Reserved Stock"
    COMMIT = "commit", "Commit Reserved Stock"
    RETURN_RESTOCK = "return_restock", "Return Restock"


class VendorOffer(PublicUUIDModel, TimeStampedModel):
    """Vendor-specific listing (SKU, price, conditions) for a canonical ProductVariant."""

    vendor = models.ForeignKey(
        "vendors.Vendor",
        on_delete=models.PROTECT,
        related_name="offers",
    )
    product_variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.PROTECT,
        related_name="offers",
    )
    vendor_sku = models.CharField(max_length=120)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    compare_at_price = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    currency = models.CharField(max_length=8, default="INR")
    handling_time_days = models.PositiveSmallIntegerField(default=1)
    min_order_qty = models.PositiveIntegerField(default=1)
    max_order_qty = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=OfferStatus.choices,
        default=OfferStatus.DRAFT,
        db_index=True,
    )
    moderation_status = models.CharField(
        max_length=24,
        choices=OfferModerationStatus.choices,
        default=OfferModerationStatus.APPROVED,
        db_index=True,
    )
    moderation_note = models.TextField(blank=True, default="")
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="moderated_offers",
    )
    moderated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "catalog_vendor_offer"
        ordering = ["price", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["vendor", "vendor_sku"],
                name="uq_cat_offer_vendor_sku",
            ),
            models.UniqueConstraint(
                fields=["vendor", "product_variant"],
                name="uq_cat_offer_vendor_var",
            ),
            models.CheckConstraint(
                condition=Q(price__gt=0),
                name="ck_cat_offer_price_gt_0",
            ),
            models.CheckConstraint(
                condition=Q(compare_at_price__isnull=True) | Q(compare_at_price__gte=F("price")),
                name="ck_cat_offer_mrp_gte_price",
            ),
            models.CheckConstraint(
                condition=Q(min_order_qty__gte=1),
                name="ck_cat_offer_min_qty_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(max_order_qty__isnull=True) | Q(max_order_qty__gte=F("min_order_qty")),
                name="ck_cat_offer_max_gte_min",
            ),
        ]
        indexes = [
            models.Index(
                fields=["vendor", "status", "moderation_status"],
                name="ix_cat_offer_vend_st_mod",
            ),
            models.Index(
                fields=["product_variant", "status", "moderation_status", "price"],
                name="ix_cat_offer_var_pub_px",
            ),
        ]

    def __str__(self):
        return f"{self.vendor.slug}:{self.vendor_sku} ({self.price} {self.currency})"


class Inventory(PublicUUIDModel, TimeStampedModel):
    """Transaction-safe 1:1 vendor inventory state for a VendorOffer."""

    vendor_offer = models.OneToOneField(
        VendorOffer,
        on_delete=models.CASCADE,
        related_name="inventory",
    )
    vendor = models.ForeignKey(
        "vendors.Vendor",
        on_delete=models.PROTECT,
        related_name="inventories",
    )
    quantity_on_hand = models.PositiveIntegerField(default=0)
    quantity_reserved = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=5)

    class Meta:
        db_table = "catalog_inventory"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity_on_hand__gte=0),
                name="ck_cat_inv_on_hand_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(quantity_reserved__gte=0),
                name="ck_cat_inv_res_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(quantity_reserved__lte=F("quantity_on_hand")),
                name="ck_cat_inv_res_lte_hand",
            ),
        ]
        indexes = [
            models.Index(fields=["vendor", "quantity_on_hand"], name="ix_cat_inv_vend_hand"),
        ]

    @property
    def quantity_available(self):
        """Return unreserved stock available for reservation or purchase."""
        return max(0, self.quantity_on_hand - self.quantity_reserved)

    def clean(self):
        """Enforce vendor alignment with VendorOffer and non-negative availability."""
        super().clean()
        if self.vendor_offer_id and self.vendor_id != self.vendor_offer.vendor_id:
            raise ValidationError({"vendor": "Inventory vendor must match VendorOffer.vendor."})
        if self.quantity_reserved > self.quantity_on_hand:
            raise ValidationError(
                {"quantity_reserved": "Reserved quantity cannot exceed quantity on hand."}
            )

    def save(self, *args, **kwargs):
        """Validate invariants prior to database write."""
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"Inventory({self.vendor_offer.vendor_sku}: "
            f"avail={self.quantity_available}/{self.quantity_on_hand})"
        )


class StockMovement(PublicUUIDModel, TimeStampedModel):
    """Immutable append-only stock movement ledger for inventory auditing."""

    inventory = models.ForeignKey(
        Inventory,
        on_delete=models.CASCADE,
        related_name="movements",
    )
    vendor = models.ForeignKey(
        "vendors.Vendor",
        on_delete=models.PROTECT,
        related_name="stock_movements",
    )
    movement_type = models.CharField(
        max_length=24,
        choices=StockMovementType.choices,
        db_index=True,
    )
    quantity_delta = models.IntegerField()
    quantity_after_on_hand = models.PositiveIntegerField()
    quantity_after_reserved = models.PositiveIntegerField()
    reference_type = models.CharField(max_length=60, blank=True, default="")
    reference_id = models.CharField(max_length=120, blank=True, default="")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    note = models.TextField(blank=True, default="")

    class Meta:
        db_table = "catalog_stock_movement"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["inventory", "created_at"], name="ix_cat_mv_inv_ts"),
            models.Index(fields=["vendor", "created_at"], name="ix_cat_mv_vend_ts"),
        ]

    def save(self, *args, **kwargs):
        """Enforce append-only immutability once persisted."""
        if self.pk is not None:
            raise ValidationError("StockMovement entries are immutable.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.movement_type} ({self.quantity_delta:+d}) "
            f"-> hand={self.quantity_after_on_hand}, res={self.quantity_after_reserved}"
        )


class CatalogModerationLog(PublicUUIDModel, TimeStampedModel):
    """Append-only moderation history for canonical products, proposals, and vendor offers."""

    target_type = models.CharField(max_length=20, default="product", db_index=True)
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="moderation_logs",
    )
    vendor_offer = models.ForeignKey(
        VendorOffer,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="moderation_logs",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="catalog_moderation_actions",
    )
    from_status = models.CharField(max_length=24, blank=True)
    to_status = models.CharField(max_length=24)
    action = models.CharField(max_length=40)
    reason = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "catalog_moderation_log"
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["product", "created_at"], name="ix_catalog_mod_prod_ts"),
            models.Index(fields=["vendor_offer", "created_at"], name="ix_catalog_mod_offer_ts"),
        ]

    def save(self, *args, **kwargs):
        """Enforce append-only immutability once persisted."""
        if self.pk is not None:
            raise ValidationError("CatalogModerationLog entries are immutable.")
        return super().save(*args, **kwargs)

    def __str__(self):
        label = (
            self.product.slug
            if self.product_id
            else (self.vendor_offer.vendor_sku if self.vendor_offer_id else "unknown")
        )
        return f"{label}: {self.action} ({self.from_status} -> {self.to_status})"
