"""Vendor-scoped operational routes under /api/v1/vendor/."""

from django.urls import path

from .portal_views import (
    VendorMemberDetailView,
    VendorMemberHistoryView,
    VendorMemberListCreateView,
    VendorOperationalStatusView,
    VendorProfileView,
)
from .reporting_views import VendorDashboardSummaryReportView

urlpatterns = [
    path("profile/", VendorProfileView.as_view(), name="vendor-profile"),
    path("status/", VendorOperationalStatusView.as_view(), name="vendor-status"),
    path("members/", VendorMemberListCreateView.as_view(), name="vendor-member-list-create"),
    path("members/history/", VendorMemberHistoryView.as_view(), name="vendor-member-history"),
    path(
        "members/<uuid:membership_uuid>/",
        VendorMemberDetailView.as_view(),
        name="vendor-member-detail",
    ),
    path(
        "reports/summary/",
        VendorDashboardSummaryReportView.as_view(),
        name="vendor-report-summary",
    ),
]
