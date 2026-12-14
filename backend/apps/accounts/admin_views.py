"""Super Admin customer administration and user RBAC assignment views (Task 5.6)."""

from decimal import Decimal

from django.db.models import Count, Q, Sum
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from apps.orders.models import Order
from common.permissions import HasPlatformPermission

from .me_views import _error_response
from .models import CustomerProfile, UserRole
from .selectors import get_admin_customer, list_admin_customers
from .services import (
    AccountServiceError,
    assign_user_role,
    reactivate_customer_account,
    revoke_user_role,
    suspend_customer_account,
)


class AdminCustomerSerializer(serializers.ModelSerializer):
    """Safe customer account representation for Super Admin views (zero credentials/tokens)."""

    user_public_id = serializers.UUIDField(source="user.public_id", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    is_active = serializers.BooleanField(source="user.is_active", read_only=True)
    is_email_verified = serializers.BooleanField(source="user.is_email_verified", read_only=True)
    date_joined = serializers.DateTimeField(source="user.date_joined", read_only=True)
    roles = serializers.SerializerMethodField()

    class Meta:
        model = CustomerProfile
        fields = (
            "public_id",
            "user_public_id",
            "email",
            "full_name",
            "phone_number",
            "is_active",
            "is_email_verified",
            "date_joined",
            "roles",
            "created_at",
        )
        read_only_fields = fields

    def get_roles(self, obj):
        return [
            {
                "public_id": str(ur.role.public_id),
                "code": ur.role.code,
                "scope": ur.role.scope,
            }
            for ur in obj.user.user_roles.all()
            if ur.is_active and ur.role.is_active
        ]


class AdminCustomerDetailSerializer(AdminCustomerSerializer):
    """Detailed customer view including order aggregate summary."""

    order_summary = serializers.SerializerMethodField()

    class Meta(AdminCustomerSerializer.Meta):
        fields = AdminCustomerSerializer.Meta.fields + ("order_summary",)
        read_only_fields = fields

    def get_order_summary(self, obj):
        agg = Order.objects.filter(user=obj.user).aggregate(
            total_orders=Count("id"),
            paid_orders=Count("id", filter=Q(payment_status="succeeded")),
            total_spent=Sum("total_amount", filter=Q(payment_status="succeeded")),
        )
        spent = agg["total_spent"]
        return {
            "total_orders": int(agg["total_orders"] or 0),
            "paid_orders": int(agg["paid_orders"] or 0),
            "total_spent": str(
                Decimal(spent).quantize(Decimal("0.01")) if spent is not None else Decimal("0.00")
            ),
        }


class AdminCustomerSuspendSerializer(serializers.Serializer):
    """Input validation for suspending a customer account."""

    reason = serializers.CharField(max_length=500)


class AdminCustomerReactivateSerializer(serializers.Serializer):
    """Optional note when reactivating a suspended customer account."""

    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class AdminUserRoleAssignSerializer(serializers.Serializer):
    """Input validation for assigning a platform or customer RBAC role to a user."""

    role_code = serializers.SlugField(max_length=64)


class AdminCustomerListView(APIView):
    """Search and filter customer accounts (platform.customers.view)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.customers.view"

    def get(self, request):
        active_raw = request.query_params.get("is_active")
        verified_raw = request.query_params.get("is_email_verified")
        is_active = (
            active_raw.lower() == "true"
            if active_raw and active_raw.lower() in {"true", "false"}
            else None
        )
        is_verified = (
            verified_raw.lower() == "true"
            if verified_raw and verified_raw.lower() in {"true", "false"}
            else None
        )
        qs = list_admin_customers(
            query=request.query_params.get("q"),
            is_active=is_active,
            is_email_verified=is_verified,
        )
        paginator = api_settings.DEFAULT_PAGINATION_CLASS()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = AdminCustomerSerializer(page if page is not None else qs, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return Response({"results": serializer.data}, status=status.HTTP_200_OK)


class AdminCustomerDetailView(APIView):
    """Retrieve safe customer profile details & order summary (platform.customers.view)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.customers.view"

    def get(self, request, user_uuid):
        profile = get_admin_customer(user_uuid)
        if profile is None:
            return Response(
                {
                    "error": {
                        "code": "customer_not_found",
                        "message": "Customer account not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(AdminCustomerDetailSerializer(profile).data, status=status.HTTP_200_OK)


class AdminCustomerSuspendView(APIView):
    """Suspend/deactivate a customer account (platform.customers.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.customers.manage"

    def post(self, request, user_uuid):
        serializer = AdminCustomerSuspendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = suspend_customer_account(
                admin_user=request.user,
                user_uuid=user_uuid,
                reason=serializer.validated_data["reason"],
                request=request,
            )
        except AccountServiceError as exc:
            return _error_response(exc)
        profile = get_admin_customer(user.public_id)
        return Response(AdminCustomerDetailSerializer(profile).data, status=status.HTTP_200_OK)


class AdminCustomerReactivateView(APIView):
    """Reactivate a suspended customer account (platform.customers.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.customers.manage"

    def post(self, request, user_uuid):
        serializer = AdminCustomerReactivateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = reactivate_customer_account(
                admin_user=request.user,
                user_uuid=user_uuid,
                note=serializer.validated_data["note"],
                request=request,
            )
        except AccountServiceError as exc:
            return _error_response(exc)
        profile = get_admin_customer(user.public_id)
        return Response(AdminCustomerDetailSerializer(profile).data, status=status.HTTP_200_OK)


class AdminUserRoleListAssignView(APIView):
    """List or assign platform/customer RBAC roles for a user (platform.rbac.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.rbac.manage"

    def get(self, request, user_uuid):
        assignments = UserRole.objects.select_related("role", "user").filter(
            user__public_id=user_uuid, is_active=True
        )
        return Response(
            {
                "results": [
                    {
                        "assignment_public_id": str(a.public_id),
                        "role_public_id": str(a.role.public_id),
                        "role_code": a.role.code,
                        "scope": a.role.scope,
                        "created_at": a.created_at,
                    }
                    for a in assignments
                ]
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request, user_uuid):
        serializer = AdminUserRoleAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            assignment = assign_user_role(
                actor=request.user,
                user_uuid=user_uuid,
                role_code=serializer.validated_data["role_code"],
                request=request,
            )
        except AccountServiceError as exc:
            return _error_response(exc)
        return Response(
            {
                "assignment_public_id": str(assignment.public_id),
                "role_public_id": str(assignment.role.public_id),
                "role_code": assignment.role.code,
                "scope": assignment.role.scope,
            },
            status=status.HTTP_201_CREATED,
        )


class AdminUserRoleRevokeView(APIView):
    """Revoke a platform/customer RBAC role from a user (platform.rbac.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.rbac.manage"

    def delete(self, request, user_uuid, role_uuid):
        try:
            revoke_user_role(
                actor=request.user,
                user_uuid=user_uuid,
                role_uuid=role_uuid,
                request=request,
            )
        except AccountServiceError as exc:
            return _error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)
