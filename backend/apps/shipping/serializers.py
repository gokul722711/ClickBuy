"""DRF serializers for vendor shipping profiles, shipments, and tracking events."""

from rest_framework import serializers

from .models import Shipment, ShipmentEvent, ShipmentStatus, VendorShippingProfile


class VendorShippingProfileSerializer(serializers.ModelSerializer):
    """Read/write representation of VendorShippingProfile."""

    vendor_public_id = serializers.UUIDField(source="vendor.public_id", read_only=True)

    class Meta:
        model = VendorShippingProfile
        fields = (
            "public_id",
            "vendor_public_id",
            "default_carrier_name",
            "handling_time_days",
            "estimated_delivery_min_days",
            "estimated_delivery_max_days",
            "shipping_origin_city",
            "shipping_origin_state",
            "shipping_origin_postal_code",
            "shipping_origin_country",
            "support_email",
            "support_phone",
            "shipping_instructions",
            "is_active",
            "updated_at",
        )
        read_only_fields = ("public_id", "vendor_public_id", "updated_at")

    def validate(self, attrs):
        min_days = attrs.get(
            "estimated_delivery_min_days",
            getattr(self.instance, "estimated_delivery_min_days", 3),
        )
        max_days = attrs.get(
            "estimated_delivery_max_days",
            getattr(self.instance, "estimated_delivery_max_days", 7),
        )
        if min_days > max_days:
            raise serializers.ValidationError(
                {"estimated_delivery_min_days": ["Minimum days cannot exceed maximum days."]}
            )
        return attrs


class ShipmentEventSerializer(serializers.ModelSerializer):
    """Immutable manual tracking milestone representation."""

    class Meta:
        model = ShipmentEvent
        fields = (
            "public_id",
            "status",
            "location",
            "description",
            "occurred_at",
            "created_at",
        )
        read_only_fields = fields


class ShipmentSerializer(serializers.ModelSerializer):
    """Shipment summary/detail including chronological tracking milestones."""

    vendor_order_public_id = serializers.UUIDField(source="vendor_order.public_id", read_only=True)
    sub_order_number = serializers.CharField(source="vendor_order.sub_order_number", read_only=True)
    events = ShipmentEventSerializer(many=True, read_only=True)

    class Meta:
        model = Shipment
        fields = (
            "public_id",
            "vendor_order_public_id",
            "sub_order_number",
            "shipment_number",
            "carrier_name",
            "service_level",
            "tracking_number",
            "tracking_url",
            "status",
            "shipped_at",
            "estimated_delivery_start",
            "estimated_delivery_end",
            "delivered_at",
            "notes",
            "events",
            "created_at",
        )
        read_only_fields = fields


class ShipmentCreateSerializer(serializers.Serializer):
    """Input payload for vendor shipment dispatch."""

    carrier_name = serializers.CharField(max_length=120)
    tracking_number = serializers.CharField(max_length=120)
    service_level = serializers.CharField(max_length=80, required=False, default="standard")
    tracking_url = serializers.URLField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    estimated_delivery_start = serializers.DateField(required=False, allow_null=True, default=None)
    estimated_delivery_end = serializers.DateField(required=False, allow_null=True, default=None)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class ShipmentUpdateSerializer(serializers.Serializer):
    """Permitted non-status metadata updates for an active vendor Shipment."""

    carrier_name = serializers.CharField(max_length=120, required=False)
    service_level = serializers.CharField(max_length=80, required=False)
    tracking_number = serializers.CharField(max_length=120, required=False)
    tracking_url = serializers.URLField(max_length=500, required=False, allow_blank=True)
    estimated_delivery_start = serializers.DateField(required=False, allow_null=True)
    estimated_delivery_end = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class ShipmentEventCreateSerializer(serializers.Serializer):
    """Input payload for recording a manual tracking milestone."""

    status = serializers.ChoiceField(choices=ShipmentStatus.choices)
    location = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    description = serializers.CharField(required=False, allow_blank=True, default="")
    occurred_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
