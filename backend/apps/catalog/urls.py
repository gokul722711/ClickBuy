"""Public catalogue discovery routes under /api/v1/."""

from django.urls import path

from .product_views import PublicProductDetailView, PublicProductListView
from .views import (
    PublicBrandListView,
    PublicCategoryAttributeListView,
    PublicCategoryTreeView,
)

urlpatterns = [
    path("categories/", PublicCategoryTreeView.as_view(), name="catalog-category-tree"),
    path(
        "categories/<slug:slug>/attributes/",
        PublicCategoryAttributeListView.as_view(),
        name="catalog-category-attributes",
    ),
    path("brands/", PublicBrandListView.as_view(), name="catalog-brand-list"),
    path("products/", PublicProductListView.as_view(), name="catalog-product-list"),
    path("products/<slug:slug>/", PublicProductDetailView.as_view(), name="catalog-product-detail"),
]
