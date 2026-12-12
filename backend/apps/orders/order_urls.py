"""Customer order routes mounted under /api/v1/orders/."""

from django.urls import path

from .order_views import (
    CustomerOrderCancelView,
    CustomerOrderDetailView,
    CustomerOrderListView,
    CustomerOrderShipmentsView,
    CustomerPaymentRetryView,
    CustomerReturnCreateView,
    CustomerVendorOrderCancelView,
)

urlpatterns = [
    path("", CustomerOrderListView.as_view(), name="customer-order-list"),
    path("<uuid:order_uuid>/", CustomerOrderDetailView.as_view(), name="customer-order-detail"),
    path(
        "<uuid:order_uuid>/shipments/",
        CustomerOrderShipmentsView.as_view(),
        name="customer-order-shipments",
    ),
    path(
        "<uuid:order_uuid>/payments/retry/",
        CustomerPaymentRetryView.as_view(),
        name="customer-order-payment-retry",
    ),
    path(
        "<uuid:order_uuid>/cancel/",
        CustomerOrderCancelView.as_view(),
        name="customer-order-cancel",
    ),
    path(
        "sub-orders/<uuid:vendor_order_uuid>/cancel/",
        CustomerVendorOrderCancelView.as_view(),
        name="customer-vendor-order-cancel",
    ),
    path(
        "sub-orders/<uuid:vendor_order_uuid>/returns/",
        CustomerReturnCreateView.as_view(),
        name="customer-vendor-order-return-create",
    ),
]
