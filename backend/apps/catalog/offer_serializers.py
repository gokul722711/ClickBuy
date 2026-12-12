"""Serializers for VendorOffer, Inventory, StockMovement, and Offer Moderation."""

from rest_framework import serializers

from common.models import Notification

from .models import Inventory, OfferStatus, StockMovement, VendorOffer
from .offer_services import resolve_variant_by_uuid


class InventoryReadSerializer(serializers.ModelSerializer):
    """Vendor inventory snapshot serializer."""

    vendor_offer_public_id = serializers.UUIDField(
        source="vendor_offer.public_id", read_only=True
    )
    vendor_sku = serializers.CharField(source="vendor_offer.vendor_sku", read_only=True)
    product_slug = serializers.SlugField(
        source="vendor_offer.product_variant.product.slug", read_only=True
    )
    quantity_available = serializers.IntegerField(read_only=True)

    class Meta:
        model = Inventory
        fields = (
            "public_id",
            "vendor_offer_public_id",
            "vendor_sku",
            "product_slug",
            "quantity_on_hand",
            "quantity_reserved",
            "quantity_available",
            "low_stock_threshold",
            "updated_at",
        )
        read_only_fields = fields


class VendorOfferReadSerializer(serializers.ModelSerializer):
    """Vendor/Admin serializer for commercial VendorOffer records."""

    vendor_public_id = serializers.UUIDField(source="vendor.public_id", read_only=True)
    vendor_slug = serializers.SlugField(source="vendor.slug", read_only=True)
    product_public_id = serializers.UUIDField(
        source="product_variant.product.public_id", read_only=True
    )
    product_slug = serializers.SlugField(source="product_variant.product.slug", read_only=True)
    product_variant_public_id = serializers.UUIDField(
        source="product_variant.public_id", read_only=True
    )
    variant_attributes = serializers.JSONField(
        source="product_variant.variant_attributes", read_only=True
    )
    inventory = InventoryReadSerializer(read_only=True)

    class Meta:
        model = VendorOffer
        fields = (
            "public_id",
            "vendor_public_id",
            "vendor_slug",
            "product_public_id",
            "product_slug",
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
            "inventory",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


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


class InventoryAdjustSerializer(serializers.Serializer):
    """Input validation for atomic vendor stock adjustments."""

    operation = serializers.ChoiceField(choices=("restock", "adjustment", "set_on_hand"))
    quantity = serializers.IntegerField(required=False, default=0)
    low_stock_threshold = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class StockMovementSerializer(serializers.ModelSerializer):
    """Immutable StockMovement ledger entry serializer."""

    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = StockMovement
        fields = (
            "public_id",
            "movement_type",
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
