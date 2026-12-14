"""Optimized shipping selectors scoped by vendor or authenticated customer."""

from django.db.models import Prefetch, Q

from common.dates import parse_boundary_datetime

from .models import Shipment, ShipmentEvent, VendorShippingProfile


def get_vendor_shipping_profile(vendor):
    """Fetch existing VendorShippingProfile or None."""
    return VendorShippingProfile.objects.filter(vendor=vendor).first()


def list_vendor_shipments(
    vendor,
    *,
    vendor_order_uuid=None,
    status_filter=None,
    carrier_name=None,
    tracking_number=None,
    query=None,
    created_after=None,
    created_before=None,
):
    """Return Shipments scoped strictly to vendor with optional filters."""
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
    if carrier_name:
        qs = qs.filter(carrier_name__icontains=carrier_name.strip())
    if tracking_number:
        qs = qs.filter(tracking_number__icontains=tracking_number.strip())
    if query:
        cleaned = query.strip()
        if cleaned:
            qs = qs.filter(
                Q(shipment_number__icontains=cleaned)
                | Q(tracking_number__icontains=cleaned)
                | Q(carrier_name__icontains=cleaned)
                | Q(vendor_order__sub_order_number__icontains=cleaned)
            )
    if ca := parse_boundary_datetime(created_after, end_of_day=False):
        qs = qs.filter(created_at__gte=ca)
    if cb := parse_boundary_datetime(created_before, end_of_day=True):
        qs = qs.filter(created_at__lte=cb)
    return qs


def get_vendor_shipment(vendor, shipment_uuid):
    """Fetch one Shipment strictly scoped to vendor."""
    return list_vendor_shipments(vendor).filter(public_id=shipment_uuid).first()


def list_vendor_shipment_events(vendor, shipment_uuid):
    """Return chronological ShipmentEvents for a vendor-owned Shipment."""
    shipment = Shipment.objects.filter(vendor=vendor, public_id=shipment_uuid).first()
    if shipment is None:
        return None
    return shipment.events.order_by("occurred_at", "id")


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


def list_admin_shipments(
    *,
    status_filter=None,
    carrier_name=None,
    tracking_number=None,
    query=None,
    created_after=None,
    created_before=None,
):
    """Return all platform Shipments across vendors for Super Admin oversight."""
    qs = (
        Shipment.objects.all()
        .select_related("vendor_order__parent_order", "vendor")
        .prefetch_related(
            Prefetch("events", queryset=ShipmentEvent.objects.order_by("occurred_at", "id"))
        )
        .order_by("-created_at", "-id")
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    if carrier_name:
        qs = qs.filter(carrier_name__icontains=carrier_name.strip())
    if tracking_number:
        qs = qs.filter(tracking_number__icontains=tracking_number.strip())
    if query:
        cleaned = query.strip()
        if cleaned:
            qs = qs.filter(
                Q(shipment_number__icontains=cleaned)
                | Q(tracking_number__icontains=cleaned)
                | Q(carrier_name__icontains=cleaned)
                | Q(vendor_order__sub_order_number__icontains=cleaned)
                | Q(vendor_order__parent_order__order_number__icontains=cleaned)
            )
    if ca := parse_boundary_datetime(created_after, end_of_day=False):
        qs = qs.filter(created_at__gte=ca)
    if cb := parse_boundary_datetime(created_before, end_of_day=True):
        qs = qs.filter(created_at__lte=cb)
    return qs
