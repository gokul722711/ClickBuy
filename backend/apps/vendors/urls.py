"""Applicant-facing vendor onboarding URL routes under /api/v1/vendors/."""

from django.urls import path

from .views import (
    ApplicantApplicationDetailView,
    ApplicantApplicationDocumentDetailView,
    ApplicantApplicationDocumentDownloadView,
    ApplicantApplicationDocumentListUploadView,
    ApplicantApplicationListCreateView,
    ApplicantApplicationSubmitView,
)

urlpatterns = [
    path(
        "applications/",
        ApplicantApplicationListCreateView.as_view(),
        name="vendor-application-list-create",
    ),
    path(
        "applications/<uuid:application_uuid>/",
        ApplicantApplicationDetailView.as_view(),
        name="vendor-application-detail",
    ),
    path(
        "applications/<uuid:application_uuid>/submit/",
        ApplicantApplicationSubmitView.as_view(),
        name="vendor-application-submit",
    ),
    path(
        "applications/<uuid:application_uuid>/documents/",
        ApplicantApplicationDocumentListUploadView.as_view(),
        name="vendor-application-document-list-upload",
    ),
    path(
        "applications/<uuid:application_uuid>/documents/<uuid:document_uuid>/",
        ApplicantApplicationDocumentDetailView.as_view(),
        name="vendor-application-document-detail",
    ),
    path(
        "applications/<uuid:application_uuid>/documents/<uuid:document_uuid>/download/",
        ApplicantApplicationDocumentDownloadView.as_view(),
        name="vendor-application-document-download",
    ),
]
