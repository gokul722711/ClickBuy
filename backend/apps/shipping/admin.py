"""Django Admin registrations for shipping profiles, shipments, and tracking events."""

from django.contrib import admin

from .models import Shipment, ShipmentEvent, VendorShippingProfile


class ShipmentEventInline(admin.TabularInline):
    model = ShipmentEvent
    extra = 0
    readonly_fields = (
        "public_id",
        "status",
        "location",
        "description",
        "occurred_at",
        "recorded_by",
    )
    can_delete = False


@admin.register(VendorShippingProfile)
class VendorShippingProfileAdmin(admin.ModelAdmin):
    list_display = (
        "vendor",
        "default_carrier_name",
        "handling_time_days",
        "estimated_delivery_min_days",
        "estimated_delivery_max_days",
        "is_active",
    )
    search_fields = ("vendor__name", "vendor__slug", "default_carrier_name")
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = (
        "shipment_number",
        "vendor_order",
        "vendor",
        "carrier_name",
        "tracking_number",
        "status",
        "shipped_at",
        "delivered_at",
    )
    list_filter = ("status", "carrier_name")
    search_fields = ("shipment_number", "tracking_number", "vendor_order__sub_order_number")
    readonly_fields = ("public_id", "created_at", "updated_at")
    inlines = (ShipmentEventInline,)


@admin.register(ShipmentEvent)
class ShipmentEventAdmin(admin.ModelAdmin):
    list_display = ("shipment", "status", "location", "occurred_at", "recorded_by")
    list_filter = ("status",)
    readonly_fields = (
        "public_id",
        "shipment",
        "status",
        "location",
        "description",
        "occurred_at",
        "recorded_by",
        "created_at",
        "updated_at",
    )
