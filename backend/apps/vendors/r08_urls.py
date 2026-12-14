"""R-08 request-scoped vendor routes mounted under /api/v1/vendors/<uuid:vendor_uuid>/."""

from django.urls import path

from .portal_views import (
    VendorMemberDetailView,
    VendorMemberHistoryView,
    VendorMemberListCreateView,
    VendorOperationalStatusView,
    VendorProfileView,
)
from .reporting_views import (
    VendorDashboardSummaryReportView,
    VendorFinanceReportView,
    VendorOrderReportView,
    VendorProductReportView,
    VendorSalesReportView,
)

urlpatterns = [
    path("profile/", VendorProfileView.as_view(), name="vendor-r08-profile"),
    path("status/", VendorOperationalStatusView.as_view(), name="vendor-r08-status"),
    path("members/", VendorMemberListCreateView.as_view(), name="vendor-r08-member-list-create"),
    path(
        "members/history/",
        VendorMemberHistoryView.as_view(),
        name="vendor-r08-member-history",
    ),
    path(
        "members/<uuid:membership_uuid>/",
        VendorMemberDetailView.as_view(),
        name="vendor-r08-member-detail",
    ),
    path(
        "reports/summary/",
        VendorDashboardSummaryReportView.as_view(),
        name="vendor-r08-report-summary",
    ),
    path(
        "reports/sales/",
        VendorSalesReportView.as_view(),
        name="vendor-r08-report-sales",
    ),
    path(
        "reports/orders/",
        VendorOrderReportView.as_view(),
        name="vendor-r08-report-orders",
    ),
    path(
        "reports/products/",
        VendorProductReportView.as_view(),
        name="vendor-r08-report-products",
    ),
    path(
        "reports/finance/",
        VendorFinanceReportView.as_view(),
        name="vendor-r08-report-finance",
    ),
]
