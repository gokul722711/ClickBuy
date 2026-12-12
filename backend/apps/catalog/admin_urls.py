"""Platform administrator catalogue taxonomy routes under /api/v1/admin/."""

from django.urls import path

from .offer_views import AdminOfferListView, AdminOfferModerateView
from .product_views import (
    AdminModerationQueueView,
    AdminProductDetailView,
    AdminProductListCreateView,
    AdminProductMediaCreateView,
    AdminProductMediaDetailView,
    AdminProductModerateView,
    AdminProductVariantCreateView,
    AdminProductVariantDetailView,
)
from .views import (
    AdminAttributeOptionCreateView,
    AdminAttributeOptionDetailView,
    AdminBrandDetailView,
    AdminBrandListCreateView,
    AdminCategoryAttributeDetailView,
    AdminCategoryAttributeListCreateView,
    AdminCategoryDetailView,
    AdminCategoryEffectiveAttributesView,
    AdminCategoryListCreateView,
)

urlpatterns = [
    path("categories/", AdminCategoryListCreateView.as_view(), name="admin-category-list-create"),
    path(
        "categories/<uuid:category_uuid>/",
        AdminCategoryDetailView.as_view(),
        name="admin-category-detail",
    ),
    path(
        "categories/<uuid:category_uuid>/effective-attributes/",
        AdminCategoryEffectiveAttributesView.as_view(),
        name="admin-category-effective-attributes",
    ),
    path("brands/", AdminBrandListCreateView.as_view(), name="admin-brand-list-create"),
    path("brands/<uuid:brand_uuid>/", AdminBrandDetailView.as_view(), name="admin-brand-detail"),
    path(
        "attributes/",
        AdminCategoryAttributeListCreateView.as_view(),
        name="admin-attribute-list-create",
    ),
    path(
        "attributes/<uuid:attribute_uuid>/",
        AdminCategoryAttributeDetailView.as_view(),
        name="admin-attribute-detail",
    ),
    path(
        "attributes/<uuid:attribute_uuid>/options/",
        AdminAttributeOptionCreateView.as_view(),
        name="admin-attribute-option-create",
    ),
    path(
        "attributes/<uuid:attribute_uuid>/options/<uuid:option_uuid>/",
        AdminAttributeOptionDetailView.as_view(),
        name="admin-attribute-option-detail",
    ),
    path("products/", AdminProductListCreateView.as_view(), name="admin-product-list-create"),
    path(
        "products/moderation/",
        AdminModerationQueueView.as_view(),
        name="admin-product-moderation-queue",
    ),
    path(
        "products/<uuid:product_uuid>/",
        AdminProductDetailView.as_view(),
        name="admin-product-detail",
    ),
    path(
        "products/<uuid:product_uuid>/moderate/",
        AdminProductModerateView.as_view(),
        name="admin-product-moderate",
    ),
    path(
        "products/<uuid:product_uuid>/variants/",
        AdminProductVariantCreateView.as_view(),
        name="admin-product-variant-create",
    ),
    path(
        "products/<uuid:product_uuid>/variants/<uuid:variant_uuid>/",
        AdminProductVariantDetailView.as_view(),
        name="admin-product-variant-detail",
    ),
    path(
        "products/<uuid:product_uuid>/media/",
        AdminProductMediaCreateView.as_view(),
        name="admin-product-media-create",
    ),
    path(
        "products/<uuid:product_uuid>/media/<uuid:media_uuid>/",
        AdminProductMediaDetailView.as_view(),
        name="admin-product-media-detail",
    ),
    path("offers/", AdminOfferListView.as_view(), name="admin-offer-list"),
    path(
        "offers/<uuid:offer_uuid>/moderate/",
        AdminOfferModerateView.as_view(),
        name="admin-offer-moderate",
    ),
]
