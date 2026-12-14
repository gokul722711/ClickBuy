"""Vendor-scoped analytics and operational financial aggregation selectors (Task 5.5)."""

from decimal import Decimal

from django.conf import settings
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek

from apps.catalog.models import Inventory, OfferStatus, VendorOffer
from apps.orders.models import (
    OrderItem,
    RefundRecord,
    RefundStatus,
    VendorOrder,
    VendorOrderStatus,
)
from apps.orders.order_serializers import VendorOrderSerializer
from apps.orders.selectors import list_vendor_sub_orders
from apps.shipping.models import Shipment
from common.dates import parse_boundary_datetime

from .services import VendorServiceError

ZERO_DEC = Decimal("0.00")


def resolve_report_date_range(params):
    """Parse and validate optional start_date/end_date (or created_after/created_before)."""
    raw_start = params.get("start_date") or params.get("created_after")
    raw_end = params.get("end_date") or params.get("created_before")
    start_dt = parse_boundary_datetime(raw_start, end_of_day=False) if raw_start else None
    end_dt = parse_boundary_datetime(raw_end, end_of_day=True) if raw_end else None

    if raw_start and start_dt is None:
        raise VendorServiceError(
            "Invalid start_date format. Use YYYY-MM-DD or ISO-8601 datetime.",
            code="invalid_start_date",
            status_code=400,
            field="start_date",
        )
    if raw_end and end_dt is None:
        raise VendorServiceError(
            "Invalid end_date format. Use YYYY-MM-DD or ISO-8601 datetime.",
            code="invalid_end_date",
            status_code=400,
            field="end_date",
        )
    if start_dt and end_dt and start_dt > end_dt:
        raise VendorServiceError(
            "start_date cannot be after end_date.",
            code="invalid_date_range",
            status_code=400,
            field="start_date",
        )
    return start_dt, end_dt


def _apply_date_window(qs, start_dt, end_dt, *, prefix=""):
    if start_dt is not None:
        qs = qs.filter(**{f"{prefix}created_at__gte": start_dt})
    if end_dt is not None:
        qs = qs.filter(**{f"{prefix}created_at__lte": end_dt})
    return qs


def _dec(val):
    if val is None:
        return ZERO_DEC
    return Decimal(val).quantize(ZERO_DEC)


def get_vendor_dashboard_summary(vendor, *, start_dt=None, end_dt=None):
    """Aggregate vendor operational KPIs, order status counts, sales, refunds & offer stock."""
    vo_qs = _apply_date_window(VendorOrder.objects.filter(vendor=vendor), start_dt, end_dt)
    order_agg = vo_qs.aggregate(
        total_sub_orders=Count("id"),
        total_orders=Count("parent_order_id", distinct=True),
        pending_confirmation_orders=Count(
            "id", filter=Q(status=VendorOrderStatus.PENDING_CONFIRMATION)
        ),
        confirmed_orders=Count("id", filter=Q(status=VendorOrderStatus.CONFIRMED)),
        processing_orders=Count("id", filter=Q(status=VendorOrderStatus.PROCESSING)),
        packed_orders=Count("id", filter=Q(status=VendorOrderStatus.PACKED)),
        shipped_orders=Count("id", filter=Q(status=VendorOrderStatus.SHIPPED)),
        delivered_orders=Count("id", filter=Q(status=VendorOrderStatus.DELIVERED)),
        cancelled_orders=Count("id", filter=Q(status=VendorOrderStatus.CANCELLED)),
        return_requested_orders=Count("id", filter=Q(status=VendorOrderStatus.RETURN_REQUESTED)),
        returned_orders=Count("id", filter=Q(status=VendorOrderStatus.RETURNED)),
        refunded_orders=Count("id", filter=Q(status=VendorOrderStatus.REFUNDED)),
        paid_order_count=Count("id", filter=Q(parent_order__payment_status="succeeded")),
        gross_paid_sales=Sum("total_amount", filter=Q(parent_order__payment_status="succeeded")),
    )

    refund_qs = _apply_date_window(
        RefundRecord.objects.filter(vendor_order__vendor=vendor, status=RefundStatus.SUCCEEDED),
        start_dt,
        end_dt,
    )
    refund_agg = refund_qs.aggregate(
        refund_count=Count("id"),
        refund_total=Sum("amount"),
    )

    gross_sales = _dec(order_agg["gross_paid_sales"])
    refund_total = _dec(refund_agg["refund_total"])
    net_sales = (gross_sales - refund_total).quantize(ZERO_DEC)
    paid_count = int(order_agg["paid_order_count"] or 0)
    avg_order_value = (gross_sales / paid_count).quantize(ZERO_DEC) if paid_count > 0 else ZERO_DEC

    offer_agg = VendorOffer.objects.filter(vendor=vendor).aggregate(
        total_offers=Count("id"),
        active_offers=Count("id", filter=Q(status=OfferStatus.ACTIVE)),
    )
    inv_agg = Inventory.objects.filter(vendor=vendor).aggregate(
        out_of_stock_offers=Count("id", filter=Q(quantity_on_hand__lte=F("quantity_reserved"))),
        low_stock_offers=Count(
            "id",
            filter=Q(quantity_on_hand__lte=F("quantity_reserved") + F("low_stock_threshold")),
        ),
    )

    pending_total = int(order_agg["pending_confirmation_orders"] or 0) + int(
        order_agg["confirmed_orders"] or 0
    )
    processing_total = int(order_agg["processing_orders"] or 0) + int(
        order_agg["packed_orders"] or 0
    )

    return {
        "vendor_public_id": str(vendor.public_id),
        "currency": getattr(settings, "CLICKBUY_DEFAULT_CURRENCY", "INR"),
        "date_range": {
            "start_date": start_dt.isoformat() if start_dt else None,
            "end_date": end_dt.isoformat() if end_dt else None,
        },
        "total_orders": int(order_agg["total_orders"] or 0),
        "total_sub_orders": int(order_agg["total_sub_orders"] or 0),
        "pending_orders": pending_total,
        "processing_orders": processing_total,
        "shipped_orders": int(order_agg["shipped_orders"] or 0),
        "delivered_orders": int(order_agg["delivered_orders"] or 0),
        "cancelled_orders": int(order_agg["cancelled_orders"] or 0),
        "returned_orders": int(order_agg["returned_orders"] or 0),
        "return_requested_orders": int(order_agg["return_requested_orders"] or 0),
        "refunded_orders": int(order_agg["refunded_orders"] or 0),
        "paid_order_count": paid_count,
        "gross_sales": str(gross_sales),
        "refund_count": int(refund_agg["refund_count"] or 0),
        "refund_totals": str(refund_total),
        "net_sales": str(net_sales),
        "average_order_value": str(avg_order_value),
        "total_offers": int(offer_agg["total_offers"] or 0),
        "active_offers": int(offer_agg["active_offers"] or 0),
        "out_of_stock_offers": int(inv_agg["out_of_stock_offers"] or 0),
        "low_stock_offers": int(inv_agg["low_stock_offers"] or 0),
    }


TRUNC_MAP = {
    "daily": TruncDay,
    "weekly": TruncWeek,
    "monthly": TruncMonth,
}


def get_vendor_sales_analytics(
    vendor,
    *,
    granularity="daily",
    start_dt=None,
    end_dt=None,
    status_filter=None,
):
    """Aggregate time-series vendor sales, order counts, refunds & status breakdown."""
    if granularity not in TRUNC_MAP:
        raise VendorServiceError(
            "granularity must be one of 'daily', 'weekly', or 'monthly'.",
            code="invalid_granularity",
            status_code=400,
            field="granularity",
        )
    trunc_cls = TRUNC_MAP[granularity]

    vo_qs = _apply_date_window(VendorOrder.objects.filter(vendor=vendor), start_dt, end_dt)
    if status_filter:
        vo_qs = vo_qs.filter(status=status_filter)

    order_rows = (
        vo_qs.annotate(period=trunc_cls("created_at"))
        .values("period")
        .annotate(
            order_count=Count("id"),
            paid_order_count=Count("id", filter=Q(parent_order__payment_status="succeeded")),
            gross_sales=Sum("total_amount", filter=Q(parent_order__payment_status="succeeded")),
        )
        .order_by("period")
    )

    refund_qs = _apply_date_window(
        RefundRecord.objects.filter(vendor_order__vendor=vendor, status=RefundStatus.SUCCEEDED),
        start_dt,
        end_dt,
    )
    if status_filter:
        refund_qs = refund_qs.filter(vendor_order__status=status_filter)
    refund_rows = (
        refund_qs.annotate(period=trunc_cls("created_at"))
        .values("period")
        .annotate(refund_count=Count("id"), refunded_amount=Sum("amount"))
        .order_by("period")
    )

    buckets = {}
    for row in order_rows:
        key = row["period"].date().isoformat() if row["period"] else "unknown"
        buckets[key] = {
            "period": key,
            "order_count": int(row["order_count"] or 0),
            "paid_order_count": int(row["paid_order_count"] or 0),
            "gross_sales": _dec(row["gross_sales"]),
            "refund_count": 0,
            "refunded_amount": ZERO_DEC,
        }

    for row in refund_rows:
        key = row["period"].date().isoformat() if row["period"] else "unknown"
        entry = buckets.setdefault(
            key,
            {
                "period": key,
                "order_count": 0,
                "paid_order_count": 0,
                "gross_sales": ZERO_DEC,
                "refund_count": 0,
                "refunded_amount": ZERO_DEC,
            },
        )
        entry["refund_count"] = int(row["refund_count"] or 0)
        entry["refunded_amount"] = _dec(row["refunded_amount"])

    series = []
    total_orders = 0
    total_paid = 0
    total_gross = ZERO_DEC
    total_refund_cnt = 0
    total_refunded = ZERO_DEC

    for key in sorted(buckets.keys()):
        b = buckets[key]
        net = (b["gross_sales"] - b["refunded_amount"]).quantize(ZERO_DEC)
        total_orders += b["order_count"]
        total_paid += b["paid_order_count"]
        total_gross += b["gross_sales"]
        total_refund_cnt += b["refund_count"]
        total_refunded += b["refunded_amount"]
        series.append(
            {
                "period": b["period"],
                "order_count": b["order_count"],
                "paid_order_count": b["paid_order_count"],
                "gross_sales": str(b["gross_sales"]),
                "refund_count": b["refund_count"],
                "refunded_amount": str(b["refunded_amount"]),
                "net_sales": str(net),
            }
        )

    status_summary = [
        {
            "status": row["status"],
            "count": int(row["count"] or 0),
            "order_total": str(_dec(row["order_total"])),
        }
        for row in vo_qs.values("status")
        .annotate(count=Count("id"), order_total=Sum("total_amount"))
        .order_by("status")
    ]

    return {
        "vendor_public_id": str(vendor.public_id),
        "currency": getattr(settings, "CLICKBUY_DEFAULT_CURRENCY", "INR"),
        "granularity": granularity,
        "totals": {
            "order_count": total_orders,
            "paid_order_count": total_paid,
            "gross_sales": str(total_gross),
            "refund_count": total_refund_cnt,
            "refunded_amount": str(total_refunded),
            "net_sales": str((total_gross - total_refunded).quantize(ZERO_DEC)),
        },
        "status_summary": status_summary,
        "series": series,
    }


def get_vendor_order_analytics(vendor, *, start_dt=None, end_dt=None, recent_limit=10):
    """Aggregate vendor order status, fulfillment & shipment distributions + recent sub-orders."""
    vo_qs = _apply_date_window(VendorOrder.objects.filter(vendor=vendor), start_dt, end_dt)
    status_dist = {
        row["status"]: int(row["count"] or 0)
        for row in vo_qs.values("status").annotate(count=Count("id")).order_by("status")
    }
    payment_dist = {
        row["parent_order__payment_status"]: int(row["count"] or 0)
        for row in vo_qs.values("parent_order__payment_status")
        .annotate(count=Count("id"))
        .order_by("parent_order__payment_status")
    }
    ship_qs = _apply_date_window(Shipment.objects.filter(vendor=vendor), start_dt, end_dt)
    delivery_dist = {
        row["status"]: int(row["count"] or 0)
        for row in ship_qs.values("status").annotate(count=Count("id")).order_by("status")
    }

    recent_qs = _apply_date_window(list_vendor_sub_orders(vendor), start_dt, end_dt)[
        : max(1, min(int(recent_limit or 10), 50))
    ]
    return {
        "vendor_public_id": str(vendor.public_id),
        "order_status_distribution": status_dist,
        "payment_status_distribution": payment_dist,
        "delivery_status_distribution": delivery_dist,
        "recent_orders": VendorOrderSerializer(recent_qs, many=True).data,
    }


def get_vendor_product_analytics(vendor, *, start_dt=None, end_dt=None, limit=20):
    """Aggregate best-selling SKUs & product snapshots from immutable OrderItem records."""
    item_qs = _apply_date_window(
        OrderItem.objects.filter(
            vendor_order__vendor=vendor,
            vendor_order__parent_order__payment_status="succeeded",
        ).exclude(vendor_order__status=VendorOrderStatus.CANCELLED),
        start_dt,
        end_dt,
        prefix="vendor_order__",
    )
    rows = (
        item_qs.values("vendor_sku_snapshot", "product_slug_snapshot", "product_title_snapshot")
        .annotate(
            units_sold=Sum("quantity"),
            refunded_units=Sum("refunded_quantity"),
            gross_revenue=Sum("line_total"),
            order_count=Count("vendor_order_id", distinct=True),
        )
        .order_by("-units_sold", "-gross_revenue")[: max(1, min(int(limit or 20), 100))]
    )
    return {
        "vendor_public_id": str(vendor.public_id),
        "currency": getattr(settings, "CLICKBUY_DEFAULT_CURRENCY", "INR"),
        "best_selling_items": [
            {
                "vendor_sku": row["vendor_sku_snapshot"],
                "product_slug": row["product_slug_snapshot"],
                "product_title": row["product_title_snapshot"],
                "units_sold": int(row["units_sold"] or 0),
                "refunded_units": int(row["refunded_units"] or 0),
                "gross_revenue": str(_dec(row["gross_revenue"])),
                "order_count": int(row["order_count"] or 0),
            }
            for row in rows
        ],
    }


def get_vendor_finance_summary(vendor, *, start_dt=None, end_dt=None):
    """Operational payment & refund summary strictly from VendorOrder & RefundRecord rows."""
    vo_qs = _apply_date_window(VendorOrder.objects.filter(vendor=vendor), start_dt, end_dt)
    pay_rows = (
        vo_qs.values("parent_order__payment_status")
        .annotate(order_count=Count("id"), total_value=Sum("total_amount"))
        .order_by("parent_order__payment_status")
    )
    payment_breakdown = {}
    total_order_value = ZERO_DEC
    gross_paid_amount = ZERO_DEC
    for row in pay_rows:
        p_status = row["parent_order__payment_status"]
        val = _dec(row["total_value"])
        total_order_value += val
        if p_status == "succeeded":
            gross_paid_amount += val
        payment_breakdown[p_status] = {
            "sub_order_count": int(row["order_count"] or 0),
            "amount": str(val),
        }

    refund_qs = _apply_date_window(
        RefundRecord.objects.filter(vendor_order__vendor=vendor),
        start_dt,
        end_dt,
    )
    refund_rows = (
        refund_qs.values("status")
        .annotate(refund_count=Count("id"), amount=Sum("amount"))
        .order_by("status")
    )
    refund_breakdown = {}
    succeeded_refund_amount = ZERO_DEC
    for row in refund_rows:
        r_status = row["status"]
        amt = _dec(row["amount"])
        if r_status == RefundStatus.SUCCEEDED:
            succeeded_refund_amount += amt
        refund_breakdown[r_status] = {
            "count": int(row["refund_count"] or 0),
            "amount": str(amt),
        }

    net_sales = (gross_paid_amount - succeeded_refund_amount).quantize(ZERO_DEC)
    return {
        "vendor_public_id": str(vendor.public_id),
        "currency": getattr(settings, "CLICKBUY_DEFAULT_CURRENCY", "INR"),
        "date_range": {
            "start_date": start_dt.isoformat() if start_dt else None,
            "end_date": end_dt.isoformat() if end_dt else None,
        },
        "total_order_value": str(total_order_value),
        "gross_paid_amount": str(gross_paid_amount),
        "refunded_amount": str(succeeded_refund_amount),
        "net_sales": str(net_sales),
        "payment_status_breakdown": payment_breakdown,
        "refund_status_breakdown": refund_breakdown,
    }
