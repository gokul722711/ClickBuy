"""Checkout routes mounted under /api/v1/checkout/."""

from django.urls import path

from .views import CheckoutExecuteView, CheckoutValidateView

urlpatterns = [
    path("", CheckoutExecuteView.as_view(), name="checkout-execute"),
    path("validate/", CheckoutValidateView.as_view(), name="checkout-validate"),
]
