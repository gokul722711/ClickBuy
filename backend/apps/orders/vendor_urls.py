"""R-08 vendor-scoped order and return routes mounted under /api/v1/vendors/<uuid:vendor_uuid>/."""

from django.urls import path

from .order_views import (
    VendorOrderCancelView,
    VendorOrderDetailView,
    VendorOrderListView,
    VendorOrderTransitionView,
    VendorReturnDecisionView,
    VendorReturnDetailView,
    VendorReturnListView,
    VendorReturnReceiveView,
)

urlpatterns = [
    path("orders/", VendorOrderListView.as_view(), name="vendor-order-list"),
    path(
        "orders/<uuid:vendor_order_uuid>/",
        VendorOrderDetailView.as_view(),
        name="vendor-order-detail",
    ),
    path(
        "orders/<uuid:vendor_order_uuid>/transition/",
        VendorOrderTransitionView.as_view(),
        name="vendor-order-transition",
    ),
    path(
        "orders/<uuid:vendor_order_uuid>/cancel/",
        VendorOrderCancelView.as_view(),
        name="vendor-order-cancel",
    ),
    path("returns/", VendorReturnListView.as_view(), name="vendor-return-list"),
    path(
        "returns/<uuid:return_uuid>/", VendorReturnDetailView.as_view(), name="vendor-return-detail"
    ),
    path(
        "returns/<uuid:return_uuid>/decision/",
        VendorReturnDecisionView.as_view(),
        name="vendor-return-decision",
    ),
    path(
        "returns/<uuid:return_uuid>/receive/",
        VendorReturnReceiveView.as_view(),
        name="vendor-return-receive",
    ),
]
