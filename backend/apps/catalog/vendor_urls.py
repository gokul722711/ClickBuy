"""Request-scoped vendor canonical product proposal routes under /api/v1/vendors/<vendor_uuid>/."""

from django.urls import path

from .offer_views import (
    VendorInventoryAdjustView,
    VendorInventoryListView,
    VendorNotificationListView,
    VendorOfferDetailView,
    VendorOfferListCreateView,
    VendorStockMovementListView,
)
from .product_views import (
    VendorCanonicalProductSearchView,
    VendorProductProposalDetailView,
    VendorProductProposalListCreateView,
    VendorProductProposalSubmitView,
    VendorProposalMediaUploadView,
    VendorProposalVariantCreateView,
)

urlpatterns = [
    path(
        "products/search/",
        VendorCanonicalProductSearchView.as_view(),
        name="vendor-canonical-product-search",
    ),
    path(
        "products/",
        VendorProductProposalListCreateView.as_view(),
        name="vendor-product-proposal-list-create",
    ),
    path(
        "products/<uuid:product_uuid>/",
        VendorProductProposalDetailView.as_view(),
        name="vendor-product-proposal-detail",
    ),
    path(
        "products/<uuid:product_uuid>/submit/",
        VendorProductProposalSubmitView.as_view(),
        name="vendor-product-proposal-submit",
    ),
    path(
        "products/<uuid:product_uuid>/variants/",
        VendorProposalVariantCreateView.as_view(),
        name="vendor-product-proposal-variant-create",
    ),
    path(
        "products/<uuid:product_uuid>/media/",
        VendorProposalMediaUploadView.as_view(),
        name="vendor-product-proposal-media-upload",
    ),
    path("offers/", VendorOfferListCreateView.as_view(), name="vendor-offer-list-create"),
    path(
        "offers/<uuid:offer_uuid>/",
        VendorOfferDetailView.as_view(),
        name="vendor-offer-detail",
    ),
    path("inventory/", VendorInventoryListView.as_view(), name="vendor-inventory-list"),
    path(
        "inventory/<uuid:offer_uuid>/adjust/",
        VendorInventoryAdjustView.as_view(),
        name="vendor-inventory-adjust",
    ),
    path(
        "inventory/<uuid:offer_uuid>/movements/",
        VendorStockMovementListView.as_view(),
        name="vendor-inventory-movements",
    ),
    path(
        "notifications/",
        VendorNotificationListView.as_view(),
        name="vendor-notification-list",
    ),
]
