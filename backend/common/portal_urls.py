"""Portal context URL routes under /api/v1/portals/."""

from django.urls import path

from .portal_views import (
    PortalClearView,
    PortalCurrentView,
    PortalListView,
    PortalSelectView,
    PortalVendorListView,
    PortalVendorSelectView,
)

urlpatterns = [
    path("", PortalListView.as_view(), name="portal-list"),
    path("select/", PortalSelectView.as_view(), name="portal-select"),
    path("current/", PortalCurrentView.as_view(), name="portal-current"),
    path("clear/", PortalClearView.as_view(), name="portal-clear"),
    path("vendors/", PortalVendorListView.as_view(), name="portal-vendor-list"),
    path("vendors/select/", PortalVendorSelectView.as_view(), name="portal-vendor-select"),
]
