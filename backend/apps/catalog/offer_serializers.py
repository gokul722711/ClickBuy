"""Serializers for VendorOffer, Inventory, StockMovement, and Offer Moderation."""

from rest_framework import serializers

from common.models import Notification

from .models import Inventory, OfferStatus, StockMovement, VendorOffer
from .offer_services import resolve_variant_by_uuid


class InventoryReadSerializer(serializers.ModelSerializer):
    """Vendor inventory snapshot serializer."""

    vendor_offer_public_id = serializers.UUIDField(source="vendor_offer.public_id", read_only=True)
    vendor_sku = serializers.CharField(source="vendor_offer.vendor_sku", read_only=True)
    product_public_id = serializers.UUIDField(
        source="vendor_offer.product_variant.product.public_id", read_only=True
    )
    product_slug = serializers.SlugField(
        source="vendor_offer.product_variant.product.slug", read_only=True
    )
    product_title = serializers.SerializerMethodField()
    product_variant_public_id = serializers.UUIDField(
        source="vendor_offer.product_variant.public_id", read_only=True
    )
    variant_attributes = serializers.JSONField(
        source="vendor_offer.product_variant.variant_attributes", read_only=True
    )
    quantity_available = serializers.IntegerField(read_only=True)
    is_low_stock = serializers.SerializerMethodField()
    is_out_of_stock = serializers.SerializerMethodField()

    class Meta:
        model = Inventory
        fields = (
            "public_id",
            "vendor_offer_public_id",
            "vendor_sku",
            "product_public_id",
            "product_slug",
            "product_title",
            "product_variant_public_id",
            "variant_attributes",
            "quantity_on_hand",
            "quantity_reserved",
            "quantity_available",
            "low_stock_threshold",
            "is_low_stock",
            "is_out_of_stock",
            "updated_at",
        )
        read_only_fields = fields

    def get_product_title(self, obj):
        return obj.vendor_offer.product_variant.product.get_localized_title(
            self.context.get("language")
        )

    def get_is_low_stock(self, obj):
        return obj.quantity_available <= obj.low_stock_threshold

    def get_is_out_of_stock(self, obj):
        return obj.quantity_available <= 0


class VendorOfferReadSerializer(serializers.ModelSerializer):
    """Vendor/Admin serializer for commercial VendorOffer records."""

    vendor_public_id = serializers.UUIDField(source="vendor.public_id", read_only=True)
    vendor_slug = serializers.SlugField(source="vendor.slug", read_only=True)
    product_public_id = serializers.UUIDField(
        source="product_variant.product.public_id", read_only=True
    )
    product_slug = serializers.SlugField(source="product_variant.product.slug", read_only=True)
    product_title = serializers.SerializerMethodField()
    category_slug = serializers.SlugField(
        source="product_variant.product.category.slug", read_only=True
    )
    brand_slug = serializers.SlugField(
        source="product_variant.product.brand.slug", read_only=True, allow_null=True
    )
    product_variant_public_id = serializers.UUIDField(
        source="product_variant.public_id", read_only=True
    )
    variant_attributes = serializers.JSONField(
        source="product_variant.variant_attributes", read_only=True
    )
    available_quantity = serializers.IntegerField(
        source="inventory.quantity_available", read_only=True, default=0
    )
    is_in_stock = serializers.SerializerMethodField()
    inventory = InventoryReadSerializer(read_only=True)

    class Meta:
        model = VendorOffer
        fields = (
            "public_id",
            "vendor_public_id",
            "vendor_slug",
            "product_public_id",
            "product_slug",
            "product_title",
            "category_slug",
            "brand_slug",
            "product_variant_public_id",
            "variant_attributes",
            "vendor_sku",
            "price",
            "compare_at_price",
            "currency",
            "handling_time_days",
            "min_order_qty",
            "max_order_qty",
            "status",
            "moderation_status",
            "moderation_note",
            "available_quantity",
            "is_in_stock",
            "inventory",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_product_title(self, obj):
        return obj.product_variant.product.get_localized_title(self.context.get("language"))

    def get_is_in_stock(self, obj):
        inv = getattr(obj, "inventory", None)
        return bool(inv and inv.quantity_available > 0)


class VendorOfferCreateSerializer(serializers.Serializer):
    """Input validation for creating a vendor commercial offer + initial stock."""

    product_variant_public_id = serializers.UUIDField()
    vendor_sku = serializers.CharField(max_length=120)
    price = serializers.DecimalField(max_digits=12, decimal_places=2)
    compare_at_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True
    )
    currency = serializers.CharField(max_length=8, required=False)
    handling_time_days = serializers.IntegerField(min_value=0, required=False, default=1)
    min_order_qty = serializers.IntegerField(min_value=1, required=False, default=1)
    max_order_qty = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    status = serializers.ChoiceField(
        choices=(OfferStatus.DRAFT, OfferStatus.ACTIVE, OfferStatus.PAUSED),
        required=False,
        default=OfferStatus.DRAFT,
    )
    initial_quantity = serializers.IntegerField(min_value=0, required=False, default=0)
    low_stock_threshold = serializers.IntegerField(min_value=0, required=False, default=5)

    def validate_product_variant_public_id(self, value):
        variant = resolve_variant_by_uuid(value)
        if variant is None:
            raise serializers.ValidationError("Product variant not found.")
        return variant


class VendorOfferUpdateSerializer(serializers.Serializer):
    """Input validation for updating vendor-controlled offer pricing/SKU/status."""

    vendor_sku = serializers.CharField(max_length=120, required=False)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    compare_at_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True
    )
    currency = serializers.CharField(max_length=8, required=False)
    handling_time_days = serializers.IntegerField(min_value=0, required=False)
    min_order_qty = serializers.IntegerField(min_value=1, required=False)
    max_order_qty = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    status = serializers.ChoiceField(
        choices=(OfferStatus.DRAFT, OfferStatus.ACTIVE, OfferStatus.PAUSED, OfferStatus.ARCHIVED),
        required=False,
    )


class InventoryThresholdUpdateSerializer(serializers.Serializer):
    """Input validation for updating an inventory item's low-stock threshold."""

    low_stock_threshold = serializers.IntegerField(min_value=0)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class InventoryAdjustSerializer(serializers.Serializer):
    """Input validation for atomic vendor stock adjustments."""

    operation = serializers.ChoiceField(choices=("restock", "adjustment", "set_on_hand"))
    quantity = serializers.IntegerField(required=False, default=0)
    low_stock_threshold = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class StockMovementSerializer(serializers.ModelSerializer):
    """Immutable StockMovement ledger entry serializer."""

    vendor_offer_public_id = serializers.UUIDField(
        source="inventory.vendor_offer.public_id", read_only=True
    )
    vendor_sku = serializers.CharField(source="inventory.vendor_offer.vendor_sku", read_only=True)
    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)
    quantity_before_on_hand = serializers.SerializerMethodField()

    class Meta:
        model = StockMovement
        fields = (
            "public_id",
            "vendor_offer_public_id",
            "vendor_sku",
            "movement_type",
            "quantity_before_on_hand",
            "quantity_delta",
            "quantity_after_on_hand",
            "quantity_after_reserved",
            "reference_type",
            "reference_id",
            "actor_email",
            "note",
            "created_at",
        )
        read_only_fields = fields

    def get_quantity_before_on_hand(self, obj):
        if obj.movement_type in {"reserve", "release"}:
            return obj.quantity_after_on_hand
        return obj.quantity_after_on_hand - obj.quantity_delta


class AdminOfferModerateSerializer(serializers.Serializer):
    """Input validation for platform-admin vendor offer moderation."""

    action = serializers.ChoiceField(choices=("approve", "suspend", "reactivate"))
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class VendorNotificationSerializer(serializers.ModelSerializer):
    """Read serializer for vendor low-stock & moderation notifications."""

    class Meta:
        model = Notification
        fields = (
            "public_id",
            "notification_type",
            "title",
            "message",
            "payload",
            "is_read",
            "created_at",
        )
        read_only_fields = fields
