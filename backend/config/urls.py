"""Root URL configuration for ClickBuy."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("common.urls")),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/portals/", include("common.portal_urls")),
    path("api/v1/vendors/", include("apps.vendors.urls")),
    path("api/v1/admin/vendor-applications/", include("apps.vendors.admin_urls")),
]
