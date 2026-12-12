"""URL routes for guest session and authenticated multi-vendor carts under /api/v1/cart/."""

from django.urls import path

from .views import (
    CartDetailView,
    CartItemAddView,
    CartItemDetailView,
    CartMergeView,
    CartValidateView,
)

urlpatterns = [
    path("", CartDetailView.as_view(), name="cart-detail"),
    path("items/", CartItemAddView.as_view(), name="cart-item-add"),
    path("items/<uuid:item_uuid>/", CartItemDetailView.as_view(), name="cart-item-detail"),
    path("validate/", CartValidateView.as_view(), name="cart-validate"),
    path("merge/", CartMergeView.as_view(), name="cart-merge"),
]
