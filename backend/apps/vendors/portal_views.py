"""Thin DRF views for post-approval vendor operations and admin vendor governance."""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import HasPlatformPermission, IsVendorMemberWithPermission

from .portal_serializers import (
    AdminVendorReactivateSerializer,
    AdminVendorSuspendSerializer,
    VendorInvitationReadSerializer,
    VendorMemberAddSerializer,
    VendorMemberReadSerializer,
    VendorMemberUpdateSerializer,
    VendorProfileSerializer,
)
from .services import (
    VendorServiceError,
    accept_vendor_invitation,
    add_vendor_member,
    decline_vendor_invitation,
    get_admin_vendor,
    get_vendor_member,
    get_vendor_operational_status,
    list_admin_vendors,
    list_user_vendor_invitations,
    list_vendor_members,
    list_vendor_membership_history,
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

    def get(self, request, vendor_uuid=None):
        return Response(VendorProfileSerializer(request.vendor).data, status=status.HTTP_200_OK)

    def patch(self, request, vendor_uuid=None):
        serializer = VendorProfileSerializer(request.vendor, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        vendor = update_vendor_profile(
            vendor=request.vendor,
            actor=request.user,
            data=serializer.validated_data,
            request=request,
        )
        return Response(VendorProfileSerializer(vendor).data, status=status.HTTP_200_OK)


class VendorOperationalStatusView(APIView):
    """Retrieve operational status, approval metadata, and vendor lifecycle history."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.profile.manage"

    def get(self, request, vendor_uuid=None):
        return Response(get_vendor_operational_status(request.vendor), status=status.HTTP_200_OK)


class VendorMemberListCreateView(APIView):
    """List or add/invite team members for the active vendor organization."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.members.manage"

    def get(self, request, vendor_uuid=None):
        members = list_vendor_members(
            request.vendor,
            status_filter=request.query_params.get("status"),
            role_code=request.query_params.get("role_code"),
        )
        serializer = VendorMemberReadSerializer(
            members, many=True, context={"language": request.LANGUAGE_CODE}
        )
        return Response({"results": serializer.data}, status=status.HTTP_200_OK)

    def post(self, request, vendor_uuid=None):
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
    """Retrieve, update role/status, or remove a team member within the vendor organization."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.members.manage"

    def get(self, request, membership_uuid, vendor_uuid=None):
        membership = get_vendor_member(request.vendor, membership_uuid)
        if membership is None:
            return Response(
                {
                    "error": {
                        "code": "membership_not_found",
                        "message": "Vendor membership not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            VendorMemberReadSerializer(
                membership, context={"language": request.LANGUAGE_CODE}
            ).data,
            status=status.HTTP_200_OK,
        )

    def patch(self, request, membership_uuid, vendor_uuid=None):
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

    def delete(self, request, membership_uuid, vendor_uuid=None):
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


class VendorMemberHistoryView(APIView):
    """List immutable membership audit events scoped strictly to the vendor."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.members.manage"

    def get(self, request, vendor_uuid=None):
        entries = list_vendor_membership_history(request.vendor)[:100]
        return Response(
            {
                "results": [
                    {
                        "public_id": str(e.public_id),
                        "action": e.action,
                        "actor_email": e.actor.email if e.actor else None,
                        "changes": e.changes,
                        "created_at": e.created_at,
                    }
                    for e in entries
                ]
            },
            status=status.HTTP_200_OK,
        )


class UserVendorInvitationListView(APIView):
    """List pending vendor staff invitations belonging exclusively to the user."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        invitations = list_user_vendor_invitations(request.user)
        return Response(
            {
                "results": VendorInvitationReadSerializer(
                    invitations, many=True, context={"language": request.LANGUAGE_CODE}
                ).data
            },
            status=status.HTTP_200_OK,
        )


class UserVendorInvitationAcceptView(APIView):
    """Accept a pending vendor invitation (intended recipient user only)."""

    permission_classes = [IsAuthenticated]

    def post(self, request, membership_uuid):
        try:
            membership = accept_vendor_invitation(
                user=request.user, membership_uuid=membership_uuid, request=request
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(
            VendorInvitationReadSerializer(
                membership, context={"language": request.LANGUAGE_CODE}
            ).data,
            status=status.HTTP_200_OK,
        )


class UserVendorInvitationDeclineView(APIView):
    """Decline a pending vendor invitation (intended recipient user only)."""

    permission_classes = [IsAuthenticated]

    def post(self, request, membership_uuid):
        try:
            decline_vendor_invitation(
                user=request.user, membership_uuid=membership_uuid, request=request
            )
        except VendorServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminVendorListView(APIView):
    """List vendor organizations for platform administrators."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.vendors.review"

    def get(self, request):
        vendors = list_admin_vendors(
            status_filter=request.query_params.get("status"),
            query=request.query_params.get("q"),
        )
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


class AdminVendorStatusHistoryView(APIView):
    """Retrieve vendor operational status, approval info, and lifecycle audit history."""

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
        return Response(get_vendor_operational_status(vendor), status=status.HTTP_200_OK)


class AdminVendorMemberListView(APIView):
    """List vendor team members for platform administrators (platform.vendors.review)."""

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
        members = list_vendor_members(
            vendor,
            status_filter=request.query_params.get("status"),
            role_code=request.query_params.get("role_code"),
        )
        return Response(
            {
                "results": VendorMemberReadSerializer(
                    members, many=True, context={"language": request.LANGUAGE_CODE}
                ).data
            },
            status=status.HTTP_200_OK,
        )
