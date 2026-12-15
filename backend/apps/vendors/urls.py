"""Applicant-facing vendor onboarding URL routes under /api/v1/vendors/."""

from django.urls import path

from .portal_views import (
    UserVendorInvitationAcceptView,
    UserVendorInvitationDeclineView,
    UserVendorInvitationListView,
)
from .views import (
    ApplicantApplicationDetailView,
    ApplicantApplicationDocumentDetailView,
    ApplicantApplicationDocumentDownloadView,
    ApplicantApplicationDocumentListUploadView,
    ApplicantApplicationListCreateView,
    ApplicantApplicationSubmitView,
    VendorRegisterView,
)

urlpatterns = [
    path("register/", VendorRegisterView.as_view(), name="vendor-register"),
    path("invitations/", UserVendorInvitationListView.as_view(), name="vendor-invitation-list"),
    path(
        "invitations/<uuid:membership_uuid>/accept/",
        UserVendorInvitationAcceptView.as_view(),
        name="vendor-invitation-accept",
    ),
    path(
        "invitations/<uuid:membership_uuid>/decline/",
        UserVendorInvitationDeclineView.as_view(),
        name="vendor-invitation-decline",
    ),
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
