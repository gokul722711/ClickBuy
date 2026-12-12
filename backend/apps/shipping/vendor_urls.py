"""R-08 vendor-scoped shipping routes mounted under /api/v1/vendors/<uuid:vendor_uuid>/."""

from django.urls import path

from .views import (
    VendorOrderShipmentCreateView,
    VendorShipmentDetailView,
    VendorShipmentEventCreateView,
    VendorShipmentListView,
    VendorShippingProfileView,
)

urlpatterns = [
    path("shipping-profile/", VendorShippingProfileView.as_view(), name="vendor-shipping-profile"),
    path("shipments/", VendorShipmentListView.as_view(), name="vendor-shipment-list"),
    path(
        "orders/<uuid:vendor_order_uuid>/shipments/",
        VendorOrderShipmentCreateView.as_view(),
        name="vendor-order-shipment-create",
    ),
    path(
        "shipments/<uuid:shipment_uuid>/",
        VendorShipmentDetailView.as_view(),
        name="vendor-shipment-detail",
    ),
    path(
        "shipments/<uuid:shipment_uuid>/events/",
        VendorShipmentEventCreateView.as_view(),
        name="vendor-shipment-event-create",
    ),
]
