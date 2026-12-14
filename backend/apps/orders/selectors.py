"""Optimized N+1-free selectors for Customer, Vendor, and Platform-Admin order queries."""

from django.db.models import Prefetch, Q

from apps.shipping.models import Shipment, ShipmentEvent
from common.dates import parse_boundary_datetime

from .models import (
    Order,
    OrderItem,
    OrderStatusHistory,
    PaymentAttempt,
    RefundRecord,
    ReturnItem,
    ReturnRequest,
    ReturnStatusHistory,
    VendorOrder,
)


def _vendor_order_prefetch():
    return Prefetch(
        "vendor_orders",
        queryset=VendorOrder.objects.select_related("vendor")
        .prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.order_by("id")),
            Prefetch(
                "shipments",
                queryset=Shipment.objects.prefetch_related(
                    Prefetch("events", queryset=ShipmentEvent.objects.order_by("occurred_at", "id"))
                ).order_by("-created_at", "-id"),
            ),
            Prefetch(
                "return_requests", queryset=ReturnRequest.objects.order_by("-created_at", "-id")
            ),
        )
        .order_by("sub_order_number", "id"),
    )


def list_customer_orders(user, *, status_filter=None):
    """Return customer parent orders scoped strictly to user."""
    qs = (
        Order.objects.filter(user=user)
        .select_related("checkout_submission")
        .prefetch_related(
            _vendor_order_prefetch(),
            Prefetch(
                "payment_attempts", queryset=PaymentAttempt.objects.order_by("-created_at", "-id")
            ),
            Prefetch("refunds", queryset=RefundRecord.objects.order_by("-created_at", "-id")),
        )
        .order_by("-created_at", "-id")
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs


def get_customer_order(user, order_uuid):
    """Fetch a customer Order with sub-orders, history, payments, shipments & returns."""
    return (
        Order.objects.filter(user=user, public_id=order_uuid)
        .select_related("checkout_submission")
        .prefetch_related(
            _vendor_order_prefetch(),
            Prefetch(
                "payment_attempts", queryset=PaymentAttempt.objects.order_by("-created_at", "-id")
            ),
            Prefetch(
                "status_history", queryset=OrderStatusHistory.objects.order_by("created_at", "id")
            ),
            Prefetch("refunds", queryset=RefundRecord.objects.order_by("-created_at", "-id")),
        )
        .first()
    )


def list_vendor_sub_orders(
    vendor,
    *,
    status_filter=None,
    payment_status=None,
    delivery_status=None,
    query=None,
    created_after=None,
    created_before=None,
    sort=None,
):
    """Return VendorOrders scoped strictly to vendor organization with search, filters, and sort."""
    qs = (
        VendorOrder.objects.filter(vendor=vendor)
        .select_related("parent_order__user", "vendor")
        .prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.order_by("id")),
            Prefetch(
                "shipments",
                queryset=Shipment.objects.prefetch_related(
                    Prefetch("events", queryset=ShipmentEvent.objects.order_by("occurred_at", "id"))
                ).order_by("-created_at", "-id"),
            ),
        )
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    if payment_status:
        qs = qs.filter(parent_order__payment_status=payment_status)
    if delivery_status:
        if delivery_status == "delivered":
            qs = qs.filter(status="delivered")
        elif delivery_status == "undelivered":
            qs = qs.exclude(status="delivered")
        else:
            qs = qs.filter(shipments__status=delivery_status)
    if query:
        cleaned = query.strip()
        if cleaned:
            qs = qs.filter(
                Q(sub_order_number__icontains=cleaned)
                | Q(parent_order__order_number__icontains=cleaned)
                | Q(items__vendor_sku_snapshot__icontains=cleaned)
                | Q(items__product_title_snapshot__icontains=cleaned)
            )
    if ca := parse_boundary_datetime(created_after, end_of_day=False):
        qs = qs.filter(created_at__gte=ca)
    if cb := parse_boundary_datetime(created_before, end_of_day=True):
        qs = qs.filter(created_at__lte=cb)

    sort_map = {
        "created_at_asc": ("created_at", "id"),
        "created_at_desc": ("-created_at", "-id"),
        "total_asc": ("total_amount", "id"),
        "total_desc": ("-total_amount", "id"),
    }
    return qs.distinct().order_by(*sort_map.get(sort, ("-created_at", "-id")))


def get_vendor_sub_order(vendor, vendor_order_uuid):
    """Fetch a single VendorOrder strictly scoped to vendor."""
    return (
        VendorOrder.objects.filter(vendor=vendor, public_id=vendor_order_uuid)
        .select_related("parent_order__user", "vendor")
        .prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.order_by("id")),
            Prefetch(
                "status_history", queryset=OrderStatusHistory.objects.order_by("created_at", "id")
            ),
            Prefetch(
                "shipments",
                queryset=Shipment.objects.prefetch_related(
                    Prefetch("events", queryset=ShipmentEvent.objects.order_by("occurred_at", "id"))
                ).order_by("-created_at", "-id"),
            ),
            Prefetch(
                "return_requests",
                queryset=ReturnRequest.objects.prefetch_related(
                    Prefetch("items", queryset=ReturnItem.objects.select_related("order_item"))
                ).order_by("-created_at", "-id"),
            ),
            Prefetch("refunds", queryset=RefundRecord.objects.order_by("-created_at", "-id")),
        )
        .first()
    )


def list_customer_returns(user, *, status_filter=None):
    """Return customer's ReturnRequests."""
    qs = (
        ReturnRequest.objects.filter(user=user)
        .select_related("vendor_order__vendor", "vendor_order__parent_order")
        .prefetch_related(
            Prefetch("items", queryset=ReturnItem.objects.select_related("order_item")),
            Prefetch(
                "status_history", queryset=ReturnStatusHistory.objects.order_by("created_at", "id")
            ),
            Prefetch("refunds", queryset=RefundRecord.objects.order_by("-created_at", "-id")),
        )
        .order_by("-created_at", "-id")
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs


def get_customer_return(user, return_uuid):
    """Fetch a single customer ReturnRequest."""
    return list_customer_returns(user).filter(public_id=return_uuid).first()


def list_vendor_returns(vendor, *, status_filter=None):
    """Return ReturnRequests scoped strictly to vendor."""
    qs = (
        ReturnRequest.objects.filter(vendor_order__vendor=vendor)
        .select_related("user", "vendor_order__vendor", "vendor_order__parent_order")
        .prefetch_related(
            Prefetch("items", queryset=ReturnItem.objects.select_related("order_item")),
            Prefetch(
                "status_history", queryset=ReturnStatusHistory.objects.order_by("created_at", "id")
            ),
            Prefetch("refunds", queryset=RefundRecord.objects.order_by("-created_at", "-id")),
        )
        .order_by("-created_at", "-id")
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs


def get_vendor_return(vendor, return_uuid):
    """Fetch a single ReturnRequest strictly scoped to vendor."""
    return list_vendor_returns(vendor).filter(public_id=return_uuid).first()


def list_admin_orders(
    *, status_filter=None, payment_status=None, query=None, created_after=None, created_before=None
):
    """Return all platform orders for platform admin oversight with search & date filters."""
    qs = (
        Order.objects.all()
        .select_related("user", "checkout_submission")
        .prefetch_related(
            _vendor_order_prefetch(),
            Prefetch(
                "payment_attempts", queryset=PaymentAttempt.objects.order_by("-created_at", "-id")
            ),
            Prefetch("refunds", queryset=RefundRecord.objects.order_by("-created_at", "-id")),
        )
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    if payment_status:
        qs = qs.filter(payment_status=payment_status)
    if query:
        cleaned = query.strip()
        if cleaned:
            qs = qs.filter(
                Q(order_number__icontains=cleaned)
                | Q(user__email__icontains=cleaned)
                | Q(vendor_orders__sub_order_number__icontains=cleaned)
            )
    if ca := parse_boundary_datetime(created_after, end_of_day=False):
        qs = qs.filter(created_at__gte=ca)
    if cb := parse_boundary_datetime(created_before, end_of_day=True):
        qs = qs.filter(created_at__lte=cb)
    return qs.distinct().order_by("-created_at", "-id")


def get_admin_order(order_uuid):
    """Fetch a single parent Order with full sub-orders, history, payments, shipments & refunds."""
    return (
        Order.objects.filter(public_id=order_uuid)
        .select_related("user", "checkout_submission")
        .prefetch_related(
            _vendor_order_prefetch(),
            Prefetch(
                "payment_attempts", queryset=PaymentAttempt.objects.order_by("-created_at", "-id")
            ),
            Prefetch(
                "status_history", queryset=OrderStatusHistory.objects.order_by("created_at", "id")
            ),
            Prefetch("refunds", queryset=RefundRecord.objects.order_by("-created_at", "-id")),
        )
        .first()
    )


def list_admin_returns(*, status_filter=None):
    """Return all ReturnRequests across vendors for platform admin oversight."""
    qs = (
        ReturnRequest.objects.all()
        .select_related("user", "vendor_order__vendor", "vendor_order__parent_order")
        .prefetch_related(
            Prefetch("items", queryset=ReturnItem.objects.select_related("order_item")),
            Prefetch(
                "status_history", queryset=ReturnStatusHistory.objects.order_by("created_at", "id")
            ),
            Prefetch("refunds", queryset=RefundRecord.objects.order_by("-created_at", "-id")),
        )
        .order_by("-created_at", "-id")
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs


def get_admin_return(return_uuid):
    """Fetch a single ReturnRequest for platform admin inspection."""
    return list_admin_returns().filter(public_id=return_uuid).first()


def list_admin_refunds(*, status_filter=None):
    """Return all RefundRecords for platform finance/admin oversight."""
    qs = (
        RefundRecord.objects.all()
        .select_related("order__user", "vendor_order__vendor", "return_request", "initiated_by")
        .order_by("-created_at", "-id")
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs
