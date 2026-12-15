"""Thin DRF views for applicant and platform admin vendor onboarding workflows."""

from django.http import FileResponse
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers import AuthUserSerializer
from apps.accounts.services import AccountServiceError
from common.permissions import HasPlatformPermission
from common.throttles import (
    AuthRegisterThrottle,
    VendorApplicationSubmitThrottle,
    VendorDocumentUploadThrottle,
)

from .selectors import (
    get_admin_application,
    get_applicant_application,
    get_application_document,
    list_admin_applications,
    list_applicant_applications,
)
from .serializers import (
    AdminRejectApplicationSerializer,
    AdminRequestInfoSerializer,
    AdminReviewActionSerializer,
    AdminVendorApplicationSerializer,
    ApplicantVendorApplicationSerializer,
    VendorApplicationDocumentSerializer,
    VendorApplicationDocumentUploadSerializer,
    VendorApplicationWriteSerializer,
    VendorRegisterSerializer,
)
from .services import (
    VendorServiceError,
    approve_vendor_application,
    create_vendor_application,
    register_vendor_applicant,
    reject_vendor_application,
    remove_application_document,
    request_application_information,
    start_application_review,
    submit_vendor_application,
    update_vendor_application,
    upload_application_document,
)


def _service_error_response(exc):
    """Format VendorServiceError using the standard API error envelope."""
    return Response(
        {
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            }
        },
        status=exc.status_code,
    )


def _private_document_download_response(document):
    """Stream a private onboarding document safely without exposing a public URL."""
    handle = document.file.open("rb")
    response = FileResponse(
        handle,
        content_type=document.content_type or "application/octet-stream",
        as_attachment=True,
        filename=document.original_filename,
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response


class VendorRegisterView(APIView):
    """Register a shared user identity together with an initial DRAFT vendor application."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthRegisterThrottle]

    def post(self, request):
        serializer = VendorRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = dict(serializer.validated_data)
        email = validated.pop("email")
        password = validated.pop("password")
        full_name = validated.pop("full_name")
        phone_number = validated.pop("phone_number", "")
        try:
            user, application = register_vendor_applicant(
                email=email,
                password=password,
                full_name=full_name,
                phone_number=phone_number,
                request=request,
                **validated,
            )
        except AccountServiceError as exc:
            details = {exc.field: [exc.message]} if exc.field else {}
            return Response(
                {
                    "error": {
                        "code": exc.code,
                        "message": exc.message,
                        "details": details,
                    }
                },
                status=exc.status_code,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        return Response(
            {
                "user": AuthUserSerializer(user, context={"language": request.LANGUAGE_CODE}).data,
                "application": ApplicantVendorApplicationSerializer(application).data,
            },
            status=status.HTTP_201_CREATED,
        )


class ApplicantApplicationListCreateView(APIView):
    """List own vendor applications or create a new draft application."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        applications = list_applicant_applications(request.user)
        serializer = ApplicantVendorApplicationSerializer(applications, many=True)
        return Response({"results": serializer.data}, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = VendorApplicationWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            application = create_vendor_application(
                applicant=request.user,
                **serializer.validated_data,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        output = ApplicantVendorApplicationSerializer(application)
        return Response(output.data, status=status.HTTP_201_CREATED)


class ApplicantApplicationDetailView(APIView):
    """Retrieve or update an applicant's own vendor application."""

    permission_classes = [IsAuthenticated]

    def get(self, request, application_uuid):
        application = get_applicant_application(request.user, application_uuid)
        if application is None:
            return Response(
                {
                    "error": {
                        "code": "application_not_found",
                        "message": "Vendor application not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ApplicantVendorApplicationSerializer(application).data)

    def patch(self, request, application_uuid):
        serializer = VendorApplicationWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            application = update_vendor_application(
                applicant=request.user,
                application_uuid=application_uuid,
                **serializer.validated_data,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        return Response(ApplicantVendorApplicationSerializer(application).data)


class ApplicantApplicationSubmitView(APIView):
    """Submit a completed vendor application for administrator review."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [VendorApplicationSubmitThrottle]

    def post(self, request, application_uuid):
        try:
            application = submit_vendor_application(
                applicant=request.user,
                application_uuid=application_uuid,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        return Response(ApplicantVendorApplicationSerializer(application).data)


class ApplicantApplicationDocumentListUploadView(APIView):
    """List document metadata or upload a supporting document for own application."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get_throttles(self):
        if self.request.method == "POST":
            return [VendorDocumentUploadThrottle()]
        return []

    def get(self, request, application_uuid):
        application = get_applicant_application(request.user, application_uuid)
        if application is None:
            return Response(
                {
                    "error": {
                        "code": "application_not_found",
                        "message": "Vendor application not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = VendorApplicationDocumentSerializer(application.documents.all(), many=True)
        return Response({"results": serializer.data}, status=status.HTTP_200_OK)

    def post(self, request, application_uuid):
        serializer = VendorApplicationDocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            document = upload_application_document(
                applicant=request.user,
                application_uuid=application_uuid,
                document_type=serializer.validated_data["document_type"],
                uploaded_file=serializer.validated_data["file"],
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        return Response(
            VendorApplicationDocumentSerializer(document).data,
            status=status.HTTP_201_CREATED,
        )


class ApplicantApplicationDocumentDetailView(APIView):
    """Delete an unreviewed draft supporting document owned by the applicant."""

    permission_classes = [IsAuthenticated]

    def delete(self, request, application_uuid, document_uuid):
        try:
            remove_application_document(
                applicant=request.user,
                application_uuid=application_uuid,
                document_uuid=document_uuid,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        return Response(status=status.HTTP_204_NO_CONTENT)


class ApplicantApplicationDocumentDownloadView(APIView):
    """Download an applicant's own private document."""

    permission_classes = [IsAuthenticated]

    def get(self, request, application_uuid, document_uuid):
        application = get_applicant_application(request.user, application_uuid)
        if application is None:
            return Response(
                {
                    "error": {
                        "code": "application_not_found",
                        "message": "Vendor application not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        document = get_application_document(application, document_uuid)
        if document is None:
            return Response(
                {
                    "error": {
                        "code": "document_not_found",
                        "message": "Document not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return _private_document_download_response(document)


class AdminVendorApplicationListView(APIView):
    """List vendor onboarding applications for authorized platform administrators."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def get(self, request):
        status_filter = request.query_params.get("status")
        applications = list_admin_applications(status_filter=status_filter)
        serializer = AdminVendorApplicationSerializer(applications, many=True)
        return Response({"results": serializer.data}, status=status.HTTP_200_OK)


class AdminVendorApplicationDetailView(APIView):
    """Retrieve full vendor application, documents, and audit history for review."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def get(self, request, application_uuid):
        application = get_admin_application(application_uuid)
        if application is None:
            return Response(
                {
                    "error": {
                        "code": "application_not_found",
                        "message": "Vendor application not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(AdminVendorApplicationSerializer(application).data)


class AdminVendorApplicationDocumentDownloadView(APIView):
    """Authorized administrator download of a private onboarding document."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def get(self, request, application_uuid, document_uuid):
        application = get_admin_application(application_uuid)
        if application is None:
            return Response(
                {
                    "error": {
                        "code": "application_not_found",
                        "message": "Vendor application not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        document = get_application_document(application, document_uuid)
        if document is None:
            return Response(
                {
                    "error": {
                        "code": "document_not_found",
                        "message": "Document not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return _private_document_download_response(document)


class AdminVendorApplicationStartReviewView(APIView):
    """Move a submitted vendor application into UNDER_REVIEW."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def post(self, request, application_uuid):
        serializer = AdminReviewActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            application = start_application_review(
                admin_user=request.user,
                application_uuid=application_uuid,
                **serializer.validated_data,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        return Response(AdminVendorApplicationSerializer(application).data)


class AdminVendorApplicationRequestInfoView(APIView):
    """Request additional information from the applicant."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def post(self, request, application_uuid):
        serializer = AdminRequestInfoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            application = request_application_information(
                admin_user=request.user,
                application_uuid=application_uuid,
                **serializer.validated_data,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        return Response(AdminVendorApplicationSerializer(application).data)


class AdminVendorApplicationApproveView(APIView):
    """Atomically and idempotently approve a vendor application."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def post(self, request, application_uuid):
        serializer = AdminReviewActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            application = approve_vendor_application(
                admin_user=request.user,
                application_uuid=application_uuid,
                **serializer.validated_data,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        return Response(AdminVendorApplicationSerializer(application).data)


class AdminVendorApplicationRejectView(APIView):
    """Reject a vendor application with a required reason."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def post(self, request, application_uuid):
        serializer = AdminRejectApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            application = reject_vendor_application(
                admin_user=request.user,
                application_uuid=application_uuid,
                **serializer.validated_data,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)

        return Response(AdminVendorApplicationSerializer(application).data)
