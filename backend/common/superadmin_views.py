"""Super Admin platform dashboard overview and safe settings visibility views (Task 5.6)."""

from decimal import Decimal

from django.conf import settings
from django.db.models import Count, Q, Sum
from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import CustomerProfile
from apps.catalog.models import ModerationStatus, OfferStatus, Product, VendorOffer
from apps.orders.models import Order, RefundRecord, RefundStatus
from apps.orders.policies import get_return_window_days
from apps.vendors.models import ApplicationStatus, Vendor, VendorApplication, VendorStatus

from .dates import parse_boundary_datetime
from .permissions import HasPlatformPermission, has_platform_permission

ZERO_DEC = Decimal("0.00")


def _dec(val):
    return ZERO_DEC if val is None else Decimal(val).quantize(ZERO_DEC)


DASHBOARD_DOMAIN_PERMISSIONS = (
    "platform.customers.view",
    "platform.vendors.review",
    "platform.vendors.manage",
    "platform.catalog.manage",
    "platform.catalog.moderate",
    "platform.orders.view",
    "platform.finance.view",
)


def _has_any_platform_permission(user, codes):
    return any(has_platform_permission(user, code) for code in codes)


class _HasDashboardDomainPermission(BasePermission):
    """Require at least one existing domain-level platform dashboard permission."""

    message = "You do not have permission to view platform dashboard metrics."

    def has_permission(self, request, view):
        return _has_any_platform_permission(request.user, DASHBOARD_DOMAIN_PERMISSIONS)


class AdminDashboardView(APIView):
    """Domain-scoped platform admin KPI overview using existing platform RBAC permissions."""

    permission_classes = [IsAuthenticated, _HasDashboardDomainPermission]

    def get(self, request):
        raw_start = request.query_params.get("start_date") or request.query_params.get(
            "created_after"
        )
        raw_end = request.query_params.get("end_date") or request.query_params.get("created_before")
        start_dt = parse_boundary_datetime(raw_start, end_of_day=False) if raw_start else None
        end_dt = parse_boundary_datetime(raw_end, end_of_day=True) if raw_end else None

        if (raw_start and start_dt is None) or (raw_end and end_dt is None):
            return Response(
                {
                    "error": {
                        "code": "invalid_date_filter",
                        "message": "Invalid start_date or end_date format.",
                        "details": {},
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if start_dt and end_dt and start_dt > end_dt:
            return Response(
                {
                    "error": {
                        "code": "invalid_date_range",
                        "message": "start_date cannot be after end_date.",
                        "details": {},
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = {
            "currency": getattr(settings, "CLICKBUY_DEFAULT_CURRENCY", "INR"),
            "date_range": {
                "start_date": start_dt.isoformat() if start_dt else None,
                "end_date": end_dt.isoformat() if end_dt else None,
            },
        }

        if has_platform_permission(request.user, "platform.customers.view"):
            cust_agg = CustomerProfile.objects.aggregate(
                total=Count("id"),
                active=Count("id", filter=Q(user__is_active=True)),
                verified=Count("id", filter=Q(user__is_email_verified=True)),
            )
            payload["customers"] = {
                "total_registered_customers": int(cust_agg["total"] or 0),
                "active_customers": int(cust_agg["active"] or 0),
                "verified_customers": int(cust_agg["verified"] or 0),
            }

        if _has_any_platform_permission(
            request.user, ("platform.vendors.review", "platform.vendors.manage")
        ):
            vendor_agg = Vendor.objects.aggregate(
                total=Count("id"),
                approved=Count("id", filter=Q(status=VendorStatus.APPROVED)),
                suspended=Count("id", filter=Q(status=VendorStatus.SUSPENDED)),
            )
            pending_apps = VendorApplication.objects.filter(
                status__in=[
                    ApplicationStatus.SUBMITTED,
                    ApplicationStatus.UNDER_REVIEW,
                    ApplicationStatus.INFO_REQUESTED,
                ]
            ).count()
            payload["vendors"] = {
                "total_vendors": int(vendor_agg["total"] or 0),
                "approved_vendors": int(vendor_agg["approved"] or 0),
                "suspended_vendors": int(vendor_agg["suspended"] or 0),
                "pending_vendor_applications": int(pending_apps or 0),
            }

        if _has_any_platform_permission(
            request.user, ("platform.catalog.manage", "platform.catalog.moderate")
        ):
            prod_agg = Product.objects.aggregate(
                total=Count("id"),
                approved=Count("id", filter=Q(moderation_status=ModerationStatus.APPROVED)),
                pending_proposals=Count(
                    "id", filter=Q(moderation_status=ModerationStatus.PENDING_REVIEW)
                ),
            )
            active_offers = VendorOffer.objects.filter(status=OfferStatus.ACTIVE).count()
            payload["catalogue"] = {
                "total_products": int(prod_agg["total"] or 0),
                "approved_products": int(prod_agg["approved"] or 0),
                "pending_product_proposals": int(prod_agg["pending_proposals"] or 0),
                "active_vendor_offers": int(active_offers or 0),
            }

        if has_platform_permission(request.user, "platform.orders.view"):
            order_qs = Order.objects.all()
            if start_dt is not None:
                order_qs = order_qs.filter(created_at__gte=start_dt)
            if end_dt is not None:
                order_qs = order_qs.filter(created_at__lte=end_dt)
            order_agg = order_qs.aggregate(
                total_orders=Count("id"),
                paid_orders_count=Count("id", filter=Q(payment_status="succeeded")),
            )
            order_status_summary = {
                row["status"]: int(row["count"] or 0)
                for row in order_qs.values("status").annotate(count=Count("id")).order_by("status")
            }
            payload["orders"] = {
                "total_orders": int(order_agg["total_orders"] or 0),
                "paid_orders_count": int(order_agg["paid_orders_count"] or 0),
                "status_summary": order_status_summary,
            }

        if has_platform_permission(request.user, "platform.finance.view"):
            paid_order_qs = Order.objects.filter(payment_status="succeeded")
            refund_qs = RefundRecord.objects.filter(status=RefundStatus.SUCCEEDED)
            if start_dt is not None:
                paid_order_qs = paid_order_qs.filter(created_at__gte=start_dt)
                refund_qs = refund_qs.filter(created_at__gte=start_dt)
            if end_dt is not None:
                paid_order_qs = paid_order_qs.filter(created_at__lte=end_dt)
                refund_qs = refund_qs.filter(created_at__lte=end_dt)
            sales_agg = paid_order_qs.aggregate(gross_paid_sales=Sum("total_amount"))
            refund_agg = refund_qs.aggregate(
                refund_count=Count("id"),
                refunded_amount=Sum("amount"),
            )
            gross_paid_sales = _dec(sales_agg["gross_paid_sales"])
            refunded_amount = _dec(refund_agg["refunded_amount"])
            net_sales = (gross_paid_sales - refunded_amount).quantize(ZERO_DEC)
            payload["sales"] = {
                "gross_paid_sales": str(gross_paid_sales),
                "refund_count": int(refund_agg["refund_count"] or 0),
                "refunded_amount": str(refunded_amount),
                "net_operational_sales": str(net_sales),
            }

        return Response(payload, status=status.HTTP_200_OK)


class AdminPlatformSettingsView(APIView):
    """Read-only non-sensitive platform configuration baseline (platform.settings.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.settings.manage"

    def get(self, request):
        return Response(
            {
                "default_language": settings.LANGUAGE_CODE,
                "default_currency": getattr(settings, "CLICKBUY_DEFAULT_CURRENCY", "INR"),
                "default_country": getattr(settings, "CLICKBUY_DEFAULT_COUNTRY", "IN"),
                "time_zone": settings.TIME_ZONE,
                "supported_languages": [
                    {"code": code, "name": str(name)}
                    for code, name in getattr(settings, "LANGUAGES", [("en", "English")])
                ],
                "supported_currencies": [
                    {"code": code, "name": str(name)}
                    for code, name in getattr(
                        settings, "CLICKBUY_SUPPORTED_CURRENCIES", [("INR", "Indian Rupee")]
                    )
                ],
                "supported_countries": [
                    {"code": code, "name": str(name)}
                    for code, name in getattr(
                        settings, "CLICKBUY_SUPPORTED_COUNTRIES", [("IN", "India")]
                    )
                ],
                "default_return_window_days": get_return_window_days(),
                "guest_checkout_enabled": False,
                "payment_adapter": "simulated",
                "open_policy_decisions": ["P-01", "P-02", "P-05", "P-06", "P-07", "P-08", "P-09"],
            },
            status=status.HTTP_200_OK,
        )
