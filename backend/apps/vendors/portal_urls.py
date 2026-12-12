"""Vendor-scoped operational routes under /api/v1/vendor/."""

from django.urls import path

from .portal_views import (
    VendorMemberDetailView,
    VendorMemberListCreateView,
    VendorProfileView,
)

urlpatterns = [
    path("profile/", VendorProfileView.as_view(), name="vendor-profile"),
    path("members/", VendorMemberListCreateView.as_view(), name="vendor-member-list-create"),
    path(
        "members/<uuid:membership_uuid>/",
        VendorMemberDetailView.as_view(),
        name="vendor-member-detail",
    ),
]
