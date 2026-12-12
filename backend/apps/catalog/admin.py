"""Django Admin registrations for catalogue taxonomy models."""

from django.contrib import admin

from .models import (
    AttributeOption,
    Brand,
    CatalogModerationLog,
    Category,
    CategoryAttribute,
    Inventory,
    Product,
    ProductMedia,
    ProductVariant,
    StockMovement,
    VendorOffer,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    """Admin configuration for hierarchical categories."""

    list_display = ("slug", "path", "depth", "allows_products", "is_active", "display_order")
    list_filter = ("is_active", "allows_products", "depth")
    search_fields = ("slug", "path")
    raw_id_fields = ("parent",)
    readonly_fields = ("public_id", "path", "depth", "created_at", "updated_at")


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    """Admin configuration for canonical brands."""

    list_display = ("slug", "is_active", "public_id", "created_at")
    list_filter = ("is_active",)
    search_fields = ("slug",)
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(CategoryAttribute)
class CategoryAttributeAdmin(admin.ModelAdmin):
    """Admin configuration for dynamic category attributes."""

    list_display = (
        "category",
        "code",
        "data_type",
        "is_required",
        "is_filterable",
        "is_variant_axis",
        "inherit_to_children",
        "is_active",
    )
    list_filter = ("data_type", "is_required", "is_filterable", "is_variant_axis", "is_active")
    search_fields = ("code", "category__slug")
    raw_id_fields = ("category",)
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(AttributeOption)
class AttributeOptionAdmin(admin.ModelAdmin):
    """Admin configuration for attribute select options."""

    list_display = ("attribute", "value", "display_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("attribute__code", "value")
    raw_id_fields = ("attribute",)
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    """Admin configuration for canonical products and vendor proposals."""

    list_display = (
        "slug",
        "category",
        "brand",
        "moderation_status",
        "is_active",
        "proposed_by_vendor",
        "published_at",
    )
    list_filter = ("moderation_status", "is_active", "category")
    search_fields = ("slug", "normalized_title", "gtin", "mpn")
    raw_id_fields = (
        "category",
        "brand",
        "proposed_by_vendor",
        "proposed_by_user",
        "merged_into",
        "reviewed_by",
    )
    readonly_fields = (
        "public_id",
        "normalized_title",
        "reviewed_at",
        "published_at",
        "created_at",
        "updated_at",
    )


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    """Admin configuration for canonical product variants."""

    list_display = ("product", "sku_code", "is_default", "is_active", "gtin", "created_at")
    list_filter = ("is_default", "is_active")
    search_fields = ("product__slug", "sku_code", "gtin", "attribute_signature")
    raw_id_fields = ("product",)
    readonly_fields = ("public_id", "attribute_signature", "created_at", "updated_at")


@admin.register(ProductMedia)
class ProductMediaAdmin(admin.ModelAdmin):
    """Admin configuration for product and variant media."""

    list_display = ("product", "variant", "is_primary", "display_order", "is_active", "created_at")
    list_filter = ("is_primary", "is_active")
    search_fields = ("product__slug",)
    raw_id_fields = ("product", "variant", "uploaded_by")
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(CatalogModerationLog)
class CatalogModerationLogAdmin(admin.ModelAdmin):
    """Read-only admin configuration for append-only moderation history."""

    list_display = (
        "target_type",
        "product",
        "vendor_offer",
        "action",
        "from_status",
        "to_status",
        "actor",
        "created_at",
    )
    list_filter = ("target_type", "action", "to_status")
    search_fields = ("product__slug", "vendor_offer__vendor_sku", "reason")
    raw_id_fields = ("product", "vendor_offer", "actor")
    readonly_fields = (
        "public_id",
        "target_type",
        "product",
        "vendor_offer",
        "actor",
        "from_status",
        "to_status",
        "action",
        "reason",
        "metadata",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(VendorOffer)
class VendorOfferAdmin(admin.ModelAdmin):
    """Admin configuration for vendor commercial offers."""

    list_display = (
        "vendor",
        "vendor_sku",
        "product_variant",
        "price",
        "currency",
        "status",
        "moderation_status",
        "created_at",
    )
    list_filter = ("status", "moderation_status", "currency")
    search_fields = ("vendor_sku", "vendor__slug", "product_variant__product__slug")
    raw_id_fields = ("vendor", "product_variant", "moderated_by")
    readonly_fields = ("public_id", "moderated_at", "created_at", "updated_at")


@admin.register(Inventory)
class InventoryAdmin(admin.ModelAdmin):
    """Admin configuration for vendor offer stock levels."""

    list_display = (
        "vendor_offer",
        "vendor",
        "quantity_on_hand",
        "quantity_reserved",
        "low_stock_threshold",
        "updated_at",
    )
    search_fields = ("vendor_offer__vendor_sku", "vendor__slug")
    raw_id_fields = ("vendor_offer", "vendor")
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    """Read-only admin configuration for append-only stock movement ledger."""

    list_display = (
        "inventory",
        "vendor",
        "movement_type",
        "quantity_delta",
        "quantity_after_on_hand",
        "quantity_after_reserved",
        "actor",
        "created_at",
    )
    list_filter = ("movement_type",)
    search_fields = ("inventory__vendor_offer__vendor_sku", "reference_id")
    raw_id_fields = ("inventory", "vendor", "actor")
    readonly_fields = (
        "public_id",
        "inventory",
        "vendor",
        "movement_type",
        "quantity_delta",
        "quantity_after_on_hand",
        "quantity_after_reserved",
        "reference_type",
        "reference_id",
        "actor",
        "note",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
