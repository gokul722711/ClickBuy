"""Customer account (/api/v1/me/) and platform RBAC management (/api/v1/admin/roles/) views."""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import HasPlatformPermission, IsCustomerUser

from .selectors import (
    get_customer_auth_context,
    get_user_address,
    list_rbac_permissions,
    list_rbac_roles,
    list_user_addresses,
)
from .serializers import (
    AddressSerializer,
    AuthUserSerializer,
    CustomerAccountProfileUpdateSerializer,
    PermissionSerializer,
    RoleReadSerializer,
    RoleWriteSerializer,
    UserPreferenceSerializer,
)
from .services import (
    AccountServiceError,
    create_rbac_role,
    create_user_address,
    delete_user_address,
    get_or_create_user_preference,
    update_customer_profile,
    update_rbac_role,
    update_user_address,
    update_user_preference,
)


def _error_response(exc):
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


class CustomerProfileView(APIView):
    """View or update authenticated customer's profile details."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.profile.manage"

    def get(self, request):
        user = get_customer_auth_context(request.user)
        return Response(
            AuthUserSerializer(user, context={"language": request.LANGUAGE_CODE}).data,
            status=status.HTTP_200_OK,
        )

    def patch(self, request):
        serializer = CustomerAccountProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = update_customer_profile(user=request.user, **serializer.validated_data)
        return Response(
            AuthUserSerializer(user, context={"language": request.LANGUAGE_CODE}).data,
            status=status.HTTP_200_OK,
        )


class UserPreferenceView(APIView):
    """View or update authenticated user's independent language/regional preferences."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        pref = get_or_create_user_preference(request.user)
        return Response(UserPreferenceSerializer(pref).data, status=status.HTTP_200_OK)

    def patch(self, request):
        pref = get_or_create_user_preference(request.user)
        serializer = UserPreferenceSerializer(pref, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_user_preference(user=request.user, **serializer.validated_data)
        return Response(UserPreferenceSerializer(updated).data, status=status.HTTP_200_OK)


class AddressListCreateView(APIView):
    """List or create customer delivery/billing addresses."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.profile.manage"

    def get(self, request):
        addresses = list_user_addresses(request.user)
        return Response(
            {"results": AddressSerializer(addresses, many=True).data},
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = AddressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        address = create_user_address(user=request.user, **serializer.validated_data)
        return Response(AddressSerializer(address).data, status=status.HTTP_201_CREATED)


class AddressDetailView(APIView):
    """Retrieve, update, or delete an owner-scoped customer address."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.profile.manage"

    def get(self, request, address_uuid):
        address = get_user_address(request.user, address_uuid)
        if address is None:
            return Response(
                {
                    "error": {
                        "code": "address_not_found",
                        "message": "Address not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(AddressSerializer(address).data, status=status.HTTP_200_OK)

    def patch(self, request, address_uuid):
        address = get_user_address(request.user, address_uuid)
        if address is None:
            return Response(
                {
                    "error": {
                        "code": "address_not_found",
                        "message": "Address not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = AddressSerializer(address, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            updated = update_user_address(
                user=request.user,
                address_uuid=address_uuid,
                **serializer.validated_data,
            )
        except AccountServiceError as exc:
            return _error_response(exc)
        return Response(AddressSerializer(updated).data, status=status.HTTP_200_OK)

    def delete(self, request, address_uuid):
        try:
            delete_user_address(user=request.user, address_uuid=address_uuid)
        except AccountServiceError as exc:
            return _error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminPermissionListView(APIView):
    """List configurable ClickBuy permissions (platform.rbac.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.rbac.manage"

    def get(self, request):
        permissions = list_rbac_permissions()
        return Response(
            {"results": PermissionSerializer(permissions, many=True).data},
            status=status.HTTP_200_OK,
        )


class AdminRoleListCreateView(APIView):
    """List or create configurable RBAC roles (platform.rbac.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.rbac.manage"

    def get(self, request):
        roles = list_rbac_roles()
        return Response(
            {"results": RoleReadSerializer(roles, many=True).data},
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = RoleWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        missing = [f for f in ("code", "scope", "name") if f not in data]
        if missing:
            return Response(
                {
                    "error": {
                        "code": "validation_error",
                        "message": "Missing required role fields.",
                        "details": {field: ["This field is required."] for field in missing},
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            role = create_rbac_role(
                actor=request.user,
                code=data["code"],
                scope=data["scope"],
                name=data["name"],
                description=data.get("description", ""),
                permission_codes=data.get("permission_codes", []),
                request=request,
            )
        except AccountServiceError as exc:
            return _error_response(exc)
        return Response(RoleReadSerializer(role).data, status=status.HTTP_201_CREATED)


class AdminRoleDetailView(APIView):
    """Retrieve or update an RBAC role (platform.rbac.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.rbac.manage"

    def patch(self, request, role_uuid):
        serializer = RoleWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            role = update_rbac_role(
                actor=request.user,
                role_uuid=role_uuid,
                data=serializer.validated_data,
                request=request,
            )
        except AccountServiceError as exc:
            return _error_response(exc)
        return Response(RoleReadSerializer(role).data, status=status.HTTP_200_OK)
