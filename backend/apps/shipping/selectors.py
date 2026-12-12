"""Optimized shipping selectors scoped by vendor or authenticated customer."""

from django.db.models import Prefetch

from .models import Shipment, ShipmentEvent, VendorShippingProfile


def get_vendor_shipping_profile(vendor):
    """Fetch existing VendorShippingProfile or None."""
    return VendorShippingProfile.objects.filter(vendor=vendor).first()


def list_vendor_shipments(vendor, *, vendor_order_uuid=None, status_filter=None):
    """Return Shipments scoped strictly to vendor."""
    qs = (
        Shipment.objects.filter(vendor=vendor)
        .select_related("vendor_order", "vendor")
        .prefetch_related(
            Prefetch("events", queryset=ShipmentEvent.objects.order_by("occurred_at", "id"))
        )
        .order_by("-created_at", "-id")
    )
    if vendor_order_uuid:
        qs = qs.filter(vendor_order__public_id=vendor_order_uuid)
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs


def get_vendor_shipment(vendor, shipment_uuid):
    """Fetch one Shipment strictly scoped to vendor."""
    return list_vendor_shipments(vendor).filter(public_id=shipment_uuid).first()


def list_customer_order_shipments(user, order_uuid):
    """Return all shipments across vendor sub-orders of a customer's Order."""
    return (
        Shipment.objects.filter(
            vendor_order__parent_order__user=user, vendor_order__parent_order__public_id=order_uuid
        )
        .select_related("vendor_order", "vendor")
        .prefetch_related(
            Prefetch("events", queryset=ShipmentEvent.objects.order_by("occurred_at", "id"))
        )
        .order_by("-created_at", "-id")
    )
