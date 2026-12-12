"""Thin DRF views for post-approval vendor operations and admin vendor governance."""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import HasPlatformPermission, IsVendorMemberWithPermission

from .portal_serializers import (
    AdminVendorReactivateSerializer,
    AdminVendorSuspendSerializer,
    VendorMemberAddSerializer,
    VendorMemberReadSerializer,
    VendorMemberUpdateSerializer,
    VendorProfileSerializer,
)
from .services import (
    VendorServiceError,
    add_vendor_member,
    get_admin_vendor,
    list_admin_vendors,
    list_vendor_members,
    reactivate_vendor,
    remove_vendor_member,
    suspend_vendor,
    update_vendor_member,
    update_vendor_profile,
)


def _service_error_response(exc):
    details = {exc.field: [exc.message]} if exc.field else exc.details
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


class VendorProfileView(APIView):
    """Retrieve or update the active vendor organization's business profile."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.profile.manage"

    def get(self, request):
        return Response(VendorProfileSerializer(request.vendor).data, status=status.HTTP_200_OK)

    def patch(self, request):
        serializer = VendorProfileSerializer(request.vendor, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        vendor = update_vendor_profile(
            vendor=request.vendor,
            actor=request.user,
            data=serializer.validated_data,
            request=request,
        )
        return Response(VendorProfileSerializer(vendor).data, status=status.HTTP_200_OK)


class VendorMemberListCreateView(APIView):
    """List or add team members for the active vendor organization."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.members.manage"

    def get(self, request):
        members = list_vendor_members(request.vendor)
        serializer = VendorMemberReadSerializer(
            members, many=True, context={"language": request.LANGUAGE_CODE}
        )
        return Response({"results": serializer.data}, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = VendorMemberAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            membership = add_vendor_member(
                vendor=request.vendor,
                actor=request.user,
                request=request,
                **serializer.validated_data,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(
            VendorMemberReadSerializer(
                membership, context={"language": request.LANGUAGE_CODE}
            ).data,
            status=status.HTTP_201_CREATED,
        )


class VendorMemberDetailView(APIView):
    """Update role/status or remove a team member within the active vendor organization."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.members.manage"

    def patch(self, request, membership_uuid):
        serializer = VendorMemberUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            membership = update_vendor_member(
                vendor=request.vendor,
                actor=request.user,
                membership_uuid=membership_uuid,
                role_code=serializer.validated_data.get("role_code"),
                member_status=serializer.validated_data.get("status"),
                request=request,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(
            VendorMemberReadSerializer(
                membership, context={"language": request.LANGUAGE_CODE}
            ).data,
            status=status.HTTP_200_OK,
        )

    def delete(self, request, membership_uuid):
        try:
            remove_vendor_member(
                vendor=request.vendor,
                actor=request.user,
                membership_uuid=membership_uuid,
                request=request,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminVendorListView(APIView):
    """List vendor organizations for platform administrators."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def get(self, request):
        vendors = list_admin_vendors(status_filter=request.query_params.get("status"))
        return Response(
            {"results": VendorProfileSerializer(vendors, many=True).data},
            status=status.HTTP_200_OK,
        )


class AdminVendorDetailView(APIView):
    """Retrieve one vendor organization profile."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def get(self, request, vendor_uuid):
        vendor = get_admin_vendor(vendor_uuid)
        if vendor is None:
            return Response(
                {
                    "error": {
                        "code": "vendor_not_found",
                        "message": "Vendor not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(VendorProfileSerializer(vendor).data, status=status.HTTP_200_OK)


class AdminVendorSuspendView(APIView):
    """Suspend an approved vendor organization (platform.vendors.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.manage"

    def post(self, request, vendor_uuid):
        serializer = AdminVendorSuspendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            vendor = suspend_vendor(
                admin_user=request.user,
                vendor_uuid=vendor_uuid,
                reason=serializer.validated_data["reason"],
                request=request,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(VendorProfileSerializer(vendor).data, status=status.HTTP_200_OK)


class AdminVendorReactivateView(APIView):
    """Reactivate a suspended vendor organization (platform.vendors.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.manage"

    def post(self, request, vendor_uuid):
        serializer = AdminVendorReactivateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            vendor = reactivate_vendor(
                admin_user=request.user,
                vendor_uuid=vendor_uuid,
                note=serializer.validated_data["note"],
                request=request,
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(VendorProfileSerializer(vendor).data, status=status.HTTP_200_OK)
