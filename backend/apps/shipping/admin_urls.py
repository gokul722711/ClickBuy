"""Platform-admin shipping monitoring routes mounted under /api/v1/admin/."""

from django.urls import path

from .views import AdminShipmentListView

urlpatterns = [
    path("shipments/", AdminShipmentListView.as_view(), name="admin-shipment-list"),
]
