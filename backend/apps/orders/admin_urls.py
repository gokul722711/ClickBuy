"""Platform-admin order, return, and refund routes mounted under /api/v1/admin/."""

from django.urls import path

from .order_views import (
    AdminOrderDetailView,
    AdminOrderListView,
    AdminRefundCreateView,
    AdminRefundListView,
    AdminReturnDecisionView,
    AdminReturnDetailView,
    AdminReturnListView,
    AdminVendorOrderCancelView,
)

urlpatterns = [
    path("orders/", AdminOrderListView.as_view(), name="admin-order-list"),
    path("orders/<uuid:order_uuid>/", AdminOrderDetailView.as_view(), name="admin-order-detail"),
    path(
        "orders/sub-orders/<uuid:vendor_order_uuid>/cancel/",
        AdminVendorOrderCancelView.as_view(),
        name="admin-vendor-order-cancel",
    ),
    path(
        "orders/sub-orders/<uuid:vendor_order_uuid>/refunds/",
        AdminRefundCreateView.as_view(),
        name="admin-vendor-order-refund-create",
    ),
    path("returns/", AdminReturnListView.as_view(), name="admin-return-list"),
    path(
        "returns/<uuid:return_uuid>/", AdminReturnDetailView.as_view(), name="admin-return-detail"
    ),
    path(
        "returns/<uuid:return_uuid>/decision/",
        AdminReturnDecisionView.as_view(),
        name="admin-return-decision",
    ),
    path("refunds/", AdminRefundListView.as_view(), name="admin-refund-list"),
]
