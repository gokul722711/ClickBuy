"""Customer return routes mounted under /api/v1/returns/."""

from django.urls import path

from .order_views import CustomerReturnDetailView, CustomerReturnListView

urlpatterns = [
    path("", CustomerReturnListView.as_view(), name="customer-return-list"),
    path("<uuid:return_uuid>/", CustomerReturnDetailView.as_view(), name="customer-return-detail"),
]
