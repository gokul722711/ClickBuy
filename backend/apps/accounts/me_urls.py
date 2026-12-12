"""Customer account self-service routes under /api/v1/me/."""

from django.urls import path

from .me_views import (
    AddressDetailView,
    AddressListCreateView,
    CustomerProfileView,
    UserPreferenceView,
)

urlpatterns = [
    path("profile/", CustomerProfileView.as_view(), name="me-profile"),
    path("preferences/", UserPreferenceView.as_view(), name="me-preferences"),
    path("addresses/", AddressListCreateView.as_view(), name="me-address-list-create"),
    path(
        "addresses/<uuid:address_uuid>/",
        AddressDetailView.as_view(),
        name="me-address-detail",
    ),
]
