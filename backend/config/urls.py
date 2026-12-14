"""Root URL configuration for ClickBuy."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("common.urls")),
    path("api/v1/", include("apps.catalog.urls")),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/me/", include("apps.accounts.me_urls")),
    path("api/v1/cart/", include("apps.cart.urls")),
    path("api/v1/checkout/", include("apps.orders.urls")),
    path("api/v1/orders/", include("apps.orders.order_urls")),
    path("api/v1/returns/", include("apps.orders.return_urls")),
    path("api/v1/portals/", include("common.portal_urls")),
    path("api/v1/vendors/", include("apps.vendors.urls")),
    path("api/v1/vendors/<uuid:vendor_uuid>/", include("apps.vendors.r08_urls")),
    path("api/v1/vendors/<uuid:vendor_uuid>/", include("apps.catalog.vendor_urls")),
    path("api/v1/vendors/<uuid:vendor_uuid>/", include("apps.orders.vendor_urls")),
    path("api/v1/vendors/<uuid:vendor_uuid>/", include("apps.shipping.vendor_urls")),
    path("api/v1/vendor/", include("apps.vendors.portal_urls")),
    path("api/v1/admin/", include("apps.accounts.admin_urls")),
    path("api/v1/admin/", include("apps.catalog.admin_urls")),
    path("api/v1/admin/", include("apps.orders.admin_urls")),
    path("api/v1/admin/", include("apps.shipping.admin_urls")),
    path("api/v1/admin/vendors/", include("apps.vendors.admin_vendor_urls")),
    path("api/v1/admin/vendor-applications/", include("apps.vendors.admin_urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
