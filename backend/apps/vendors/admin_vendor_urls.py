"""Platform administrator vendor governance routes under /api/v1/admin/vendors/."""

from django.urls import path

from .portal_views import (
    AdminVendorDetailView,
    AdminVendorListView,
    AdminVendorReactivateView,
    AdminVendorSuspendView,
)

urlpatterns = [
    path("", AdminVendorListView.as_view(), name="admin-vendor-list"),
    path("<uuid:vendor_uuid>/", AdminVendorDetailView.as_view(), name="admin-vendor-detail"),
    path(
        "<uuid:vendor_uuid>/suspend/",
        AdminVendorSuspendView.as_view(),
        name="admin-vendor-suspend",
    ),
    path(
        "<uuid:vendor_uuid>/reactivate/",
        AdminVendorReactivateView.as_view(),
        name="admin-vendor-reactivate",
    ),
]
