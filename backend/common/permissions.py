"""Centralized RBAC helpers, vendor context resolution, and DRF permission classes."""

import uuid

from rest_framework.permissions import BasePermission

from apps.accounts.models import CustomerProfile, RBACScope
from apps.vendors.models import MembershipStatus, Vendor, VendorMembership, VendorStatus

PORTAL_SESSION_KEY = "clickbuy_portal_context"


class PortalType:
    """Valid ClickBuy portal contexts."""

    CUSTOMER = "customer"
    VENDOR = "vendor"
    ADMIN = "admin"
    ALL = (CUSTOMER, VENDOR, ADMIN)


def _is_active_user(user):
    return bool(user and user.is_authenticated and user.is_active)


def has_customer_permission(user, permission_code):
    """Return True if an active user has CustomerProfile and the customer-scoped permission."""
    if not _is_active_user(user):
        return False
    if not CustomerProfile.objects.filter(user=user).exists():
        return False
    return user.user_roles.filter(
        is_active=True,
        role__is_active=True,
        role__scope=RBACScope.CUSTOMER,
        role__permissions__code=permission_code,
    ).exists()


def has_platform_permission(user, permission_code):
    """Return True if an active user holds a platform-scoped ClickBuy RBAC permission."""
    if not _is_active_user(user):
        return False
    return user.user_roles.filter(
        is_active=True,
        role__is_active=True,
        role__scope=RBACScope.PLATFORM,
        role__permissions__code=permission_code,
    ).exists()


# Backward-compatible alias used across earlier modules
user_has_platform_permission = has_platform_permission


def get_active_vendor_membership(user, vendor_or_uuid):
    """
    Resolve an active VendorMembership for an approved Vendor.

    Returns None for invalid UUIDs, unapproved/suspended vendors, inactive memberships,
    or users who do not belong to the requested vendor.
    """
    if not _is_active_user(user) or vendor_or_uuid is None:
        return None

    if isinstance(vendor_or_uuid, Vendor):
        vendor_uuid = vendor_or_uuid.public_id
    else:
        try:
            vendor_uuid = (
                vendor_or_uuid
                if isinstance(vendor_or_uuid, uuid.UUID)
                else uuid.UUID(str(vendor_or_uuid))
            )
        except (TypeError, ValueError):
            return None

    return (
        VendorMembership.objects.select_related("vendor", "role")
        .filter(
            user=user,
            vendor__public_id=vendor_uuid,
            status=MembershipStatus.ACTIVE,
            vendor__status=VendorStatus.APPROVED,
            role__is_active=True,
            role__scope=RBACScope.VENDOR,
        )
        .first()
    )


def has_vendor_permission(user, vendor_or_uuid, permission_code):
    """Return True if user has an active approved VendorMembership granting permission_code."""
    membership = get_active_vendor_membership(user, vendor_or_uuid)
    if membership is None:
        return False
    return membership.role.permissions.filter(
        code=permission_code,
        scope=RBACScope.VENDOR,
    ).exists()


def resolve_vendor_context(request):
    """
    Resolve and revalidate the active vendor context for a protected vendor request (R-08).

    Multi-tab safety (R-08): when the caller supplies an explicit request-scoped vendor
    identifier (X-Vendor-ID header or route 'vendor_uuid' kwarg), validate it directly
    against active VendorMembership and approved Vendor records without requiring the
    browser-shared session PORTAL_SESSION_KEY to stay fixed on 'vendor'. When absent,
    fall back to the stored session portal context for backward compatibility.
    """
    if not _is_active_user(getattr(request, "user", None)):
        return None

    resolver_kwargs = getattr(getattr(request, "resolver_match", None), "kwargs", {}) or {}
    route_vendor_id = resolver_kwargs.get("vendor_uuid")
    header_vendor_id = request.headers.get("X-Vendor-ID")

    explicit_vendor_id = route_vendor_id or (header_vendor_id.strip() if header_vendor_id else None)
    if explicit_vendor_id:
        if (
            route_vendor_id
            and header_vendor_id
            and str(route_vendor_id) != str(header_vendor_id).strip()
        ):
            return None
        return get_active_vendor_membership(request.user, explicit_vendor_id)

    raw_context = request.session.get(PORTAL_SESSION_KEY)
    if not isinstance(raw_context, dict) or raw_context.get("portal") != PortalType.VENDOR:
        return None

    vendor_public_id = raw_context.get("vendor_public_id")
    if not vendor_public_id:
        clear_portal_session(request)
        return None

    membership = get_active_vendor_membership(request.user, vendor_public_id)
    if membership is None:
        clear_portal_session(request)
        return None

    return membership


def clear_portal_session(request):
    """Remove any stored portal context from the server-side session."""
    if hasattr(request, "session") and PORTAL_SESSION_KEY in request.session:
        del request.session[PORTAL_SESSION_KEY]
        request.session.modified = True


class HasPlatformPermission(BasePermission):
    """Enforce ClickBuy platform RBAC permissions (never relying on is_staff/is_superuser)."""

    message = "You do not have the required platform permission for this action."

    def has_permission(self, request, view):
        required_code = getattr(view, "required_platform_permission", None)
        if not required_code:
            return False
        return has_platform_permission(request.user, required_code)


class IsCustomerUser(BasePermission):
    """Verify an active authenticated customer (and optional customer RBAC permission)."""

    message = "An active customer profile is required for this action."

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if not _is_active_user(user):
            return False
        required_code = getattr(view, "required_customer_permission", None)
        if required_code:
            return has_customer_permission(user, required_code)
        return CustomerProfile.objects.filter(user=user).exists()


class IsVendorMemberWithPermission(BasePermission):
    """
    Enforce active vendor portal session context, approved Vendor, active VendorMembership,
    and optional vendor-scoped RBAC permission.
    """

    message = "A valid active vendor context and permission are required."

    def has_permission(self, request, view):
        membership = resolve_vendor_context(request)
        if membership is None:
            return False

        required_code = getattr(view, "required_vendor_permission", None)
        if required_code and not membership.role.permissions.filter(
            code=required_code,
            scope=RBACScope.VENDOR,
        ).exists():
            return False

        request.vendor_membership = membership
        request.vendor = membership.vendor
        return True
