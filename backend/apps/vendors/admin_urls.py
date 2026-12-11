"""Administrator vendor application review routes under /api/v1/admin/vendor-applications/."""

from django.urls import path

from .views import (
    AdminVendorApplicationApproveView,
    AdminVendorApplicationDetailView,
    AdminVendorApplicationDocumentDownloadView,
    AdminVendorApplicationListView,
    AdminVendorApplicationRejectView,
    AdminVendorApplicationRequestInfoView,
    AdminVendorApplicationStartReviewView,
)

urlpatterns = [
    path(
        "",
        AdminVendorApplicationListView.as_view(),
        name="admin-vendor-application-list",
    ),
    path(
        "<uuid:application_uuid>/",
        AdminVendorApplicationDetailView.as_view(),
        name="admin-vendor-application-detail",
    ),
    path(
        "<uuid:application_uuid>/review/",
        AdminVendorApplicationStartReviewView.as_view(),
        name="admin-vendor-application-review",
    ),
    path(
        "<uuid:application_uuid>/request-information/",
        AdminVendorApplicationRequestInfoView.as_view(),
        name="admin-vendor-application-request-info",
    ),
    path(
        "<uuid:application_uuid>/approve/",
        AdminVendorApplicationApproveView.as_view(),
        name="admin-vendor-application-approve",
    ),
    path(
        "<uuid:application_uuid>/reject/",
        AdminVendorApplicationRejectView.as_view(),
        name="admin-vendor-application-reject",
    ),
    path(
        "<uuid:application_uuid>/documents/<uuid:document_uuid>/download/",
        AdminVendorApplicationDocumentDownloadView.as_view(),
        name="admin-vendor-application-document-download",
    ),
]
