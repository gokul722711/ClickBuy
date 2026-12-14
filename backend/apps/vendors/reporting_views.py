"""Thin DRF views for R-08 vendor-scoped operational analytics and financial summaries."""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import IsVendorMemberWithPermission

from .portal_views import _service_error_response
from .reporting import (
    get_vendor_dashboard_summary,
    get_vendor_finance_summary,
    get_vendor_order_analytics,
    get_vendor_product_analytics,
    get_vendor_sales_analytics,
    resolve_report_date_range,
)
from .services import VendorServiceError


class _BaseVendorReportView(APIView):
    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.finance.view"


class VendorDashboardSummaryReportView(_BaseVendorReportView):
    """Return high-level vendor operational, inventory, and sales KPIs."""

    def get(self, request, vendor_uuid=None):
        try:
            start_dt, end_dt = resolve_report_date_range(request.query_params)
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(
            get_vendor_dashboard_summary(request.vendor, start_dt=start_dt, end_dt=end_dt),
            status=status.HTTP_200_OK,
        )


class VendorSalesReportView(_BaseVendorReportView):
    """Return daily/weekly/monthly grouped vendor sales, refunds & status breakdown."""

    def get(self, request, vendor_uuid=None):
        try:
            start_dt, end_dt = resolve_report_date_range(request.query_params)
            data = get_vendor_sales_analytics(
                request.vendor,
                granularity=request.query_params.get("granularity", "daily"),
                start_dt=start_dt,
                end_dt=end_dt,
                status_filter=request.query_params.get("status"),
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(data, status=status.HTTP_200_OK)


class VendorOrderReportView(_BaseVendorReportView):
    """Return vendor sub-order status, fulfillment, delivery distribution & recent orders."""

    required_vendor_permission = "vendor.orders.manage"

    def get(self, request, vendor_uuid=None):
        try:
            start_dt, end_dt = resolve_report_date_range(request.query_params)
        except VendorServiceError as exc:
            return _service_error_response(exc)
        limit_raw = request.query_params.get("limit", "10")
        limit = int(limit_raw) if limit_raw.isdigit() else 10
        return Response(
            get_vendor_order_analytics(
                request.vendor, start_dt=start_dt, end_dt=end_dt, recent_limit=limit
            ),
            status=status.HTTP_200_OK,
        )


class VendorProductReportView(_BaseVendorReportView):
    """Return vendor best-selling SKUs & products computed from OrderItem snapshots."""

    required_vendor_permission = "vendor.products.manage"

    def get(self, request, vendor_uuid=None):
        try:
            start_dt, end_dt = resolve_report_date_range(request.query_params)
        except VendorServiceError as exc:
            return _service_error_response(exc)
        limit_raw = request.query_params.get("limit", "20")
        limit = int(limit_raw) if limit_raw.isdigit() else 20
        return Response(
            get_vendor_product_analytics(
                request.vendor, start_dt=start_dt, end_dt=end_dt, limit=limit
            ),
            status=status.HTTP_200_OK,
        )


class VendorFinanceReportView(_BaseVendorReportView):
    """Return vendor payment and refund operational summary without double counting."""

    def get(self, request, vendor_uuid=None):
        try:
            start_dt, end_dt = resolve_report_date_range(request.query_params)
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(
            get_vendor_finance_summary(request.vendor, start_dt=start_dt, end_dt=end_dt),
            status=status.HTTP_200_OK,
        )
