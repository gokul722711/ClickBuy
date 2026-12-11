"""Portal discovery, server-side session context selection, and live revalidation."""

from apps.accounts.models import CustomerProfile, RBACScope
from apps.vendors.models import MembershipStatus, VendorMembership, VendorStatus

from .permissions import (
    PORTAL_SESSION_KEY,
    PortalType,
    clear_portal_session,
    get_active_vendor_membership,
    resolve_vendor_context,
)


class PortalContextError(Exception):
    """Domain error raised when portal/vendor selection or revalidation fails."""

    def __init__(self, message, code="portal_context_error", status_code=403):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def _serialize_role(role, language=None):
    return {
        "code": role.code,
        "scope": role.scope,
        "name": role.get_localized_name(language),
    }


def _get_customer_roles(user):
    return list(
        user.user_roles.select_related("role")
        .prefetch_related("role__permissions")
        .filter(
            is_active=True,
            role__is_active=True,
            role__scope=RBACScope.CUSTOMER,
        )
    )


def _get_platform_roles(user):
    assignments = list(
        user.user_roles.select_related("role")
        .prefetch_related("role__permissions")
        .filter(
            is_active=True,
            role__is_active=True,
            role__scope=RBACScope.PLATFORM,
        )
    )
    return [
        a
        for a in assignments
        if any(p.scope == RBACScope.PLATFORM for p in a.role.permissions.all())
    ]


def get_available_vendors(user, language=None):
    """Return authorized, approved vendors and vendor role metadata for the user."""
    if not user or not user.is_authenticated or not user.is_active:
        return []

    memberships = (
        VendorMembership.objects.select_related("vendor", "role")
        .filter(
            user=user,
            status=MembershipStatus.ACTIVE,
            vendor__status=VendorStatus.APPROVED,
            role__is_active=True,
            role__scope=RBACScope.VENDOR,
        )
        .order_by("-is_default", "vendor__name")
    )
    return [
        {
            "public_id": str(m.vendor.public_id),
            "name": m.vendor.name,
            "slug": m.vendor.slug,
            "is_default": m.is_default,
            "role": _serialize_role(m.role, language=language),
        }
        for m in memberships
    ]


def get_available_portals(user, language=None):
    """Return only portal contexts the authenticated user is currently entitled to access."""
    if not user or not user.is_authenticated or not user.is_active:
        return []

    portals = []

    if CustomerProfile.objects.filter(user=user).exists():
        customer_assignments = _get_customer_roles(user)
        portals.append(
            {
                "portal": PortalType.CUSTOMER,
                "label": "Customer Portal",
                "roles": [_serialize_role(a.role, language) for a in customer_assignments],
            }
        )

    vendors = get_available_vendors(user, language=language)
    if vendors:
        portals.append(
            {
                "portal": PortalType.VENDOR,
                "label": "Vendor Portal",
                "vendors": vendors,
            }
        )

    platform_assignments = _get_platform_roles(user)
    if platform_assignments:
        perm_codes = sorted(
            {
                p.code
                for a in platform_assignments
                for p in a.role.permissions.all()
                if p.scope == RBACScope.PLATFORM
            }
        )
        portals.append(
            {
                "portal": PortalType.ADMIN,
                "label": "Platform Administrator Portal",
                "roles": [_serialize_role(a.role, language) for a in platform_assignments],
                "permissions": perm_codes,
            }
        )

    return portals


def select_portal_context(request, *, portal, vendor_public_id=None, language=None):
    """Validate authorization against PostgreSQL and store portal context in session."""
    user = request.user
    if portal not in PortalType.ALL:
        raise PortalContextError(
            "Invalid portal type.",
            code="invalid_portal",
            status_code=400,
        )

    if portal == PortalType.CUSTOMER:
        if not CustomerProfile.objects.filter(user=user).exists():
            raise PortalContextError(
                "Customer portal access requires an active customer profile.",
                code="portal_access_denied",
                status_code=403,
            )
        request.session[PORTAL_SESSION_KEY] = {
            "portal": PortalType.CUSTOMER,
            "vendor_public_id": None,
        }
        request.session.modified = True
        return resolve_portal_context(request, language=language)

    if portal == PortalType.ADMIN:
        if not _get_platform_roles(user):
            raise PortalContextError(
                "Platform administrator RBAC permissions are required.",
                code="portal_access_denied",
                status_code=403,
            )
        request.session[PORTAL_SESSION_KEY] = {
            "portal": PortalType.ADMIN,
            "vendor_public_id": None,
        }
        request.session.modified = True
        return resolve_portal_context(request, language=language)

    # PortalType.VENDOR
    if vendor_public_id is not None:
        membership = get_active_vendor_membership(user, vendor_public_id)
    else:
        membership = (
            VendorMembership.objects.select_related("vendor", "role")
            .filter(
                user=user,
                status=MembershipStatus.ACTIVE,
                vendor__status=VendorStatus.APPROVED,
                role__is_active=True,
                role__scope=RBACScope.VENDOR,
            )
            .order_by("-is_default", "created_at")
            .first()
        )

    if membership is None:
        raise PortalContextError(
            "Vendor context is invalid or unauthorized.",
            code="vendor_access_denied",
            status_code=403,
        )

    request.session[PORTAL_SESSION_KEY] = {
        "portal": PortalType.VENDOR,
        "vendor_public_id": str(membership.vendor.public_id),
    }
    request.session.modified = True
    return resolve_portal_context(request, language=language)


def select_vendor_context(request, *, vendor_public_id, language=None):
    """Switch or select an authorized vendor context in the server-side session."""
    return select_portal_context(
        request,
        portal=PortalType.VENDOR,
        vendor_public_id=vendor_public_id,
        language=language,
    )


def resolve_portal_context(request, language=None):
    """Revalidate the stored server-side portal context against current database records."""
    raw = request.session.get(PORTAL_SESSION_KEY)
    if not raw:
        return {
            "portal": None,
            "vendor": None,
            "roles": [],
            "permissions": [],
        }

    if not isinstance(raw, dict):
        clear_portal_session(request)
        raise PortalContextError(
            "Stored portal context is invalid and has been cleared.",
            code="stale_portal_context",
            status_code=403,
        )

    portal = raw.get("portal")
    user = request.user

    if portal == PortalType.CUSTOMER:
        if not user.is_active or not CustomerProfile.objects.filter(user=user).exists():
            clear_portal_session(request)
            raise PortalContextError(
                "Customer portal context is no longer valid and has been cleared.",
                code="stale_portal_context",
                status_code=403,
            )
        customer_assignments = _get_customer_roles(user)
        perm_codes = sorted(
            {
                p.code
                for a in customer_assignments
                for p in a.role.permissions.all()
                if p.scope == RBACScope.CUSTOMER
            }
        )
        return {
            "portal": PortalType.CUSTOMER,
            "vendor": None,
            "roles": [_serialize_role(a.role, language) for a in customer_assignments],
            "permissions": perm_codes,
        }

    if portal == PortalType.ADMIN:
        platform_assignments = _get_platform_roles(user)
        if not user.is_active or not platform_assignments:
            clear_portal_session(request)
            raise PortalContextError(
                "Platform administrator context is no longer valid and has been cleared.",
                code="stale_portal_context",
                status_code=403,
            )
        perm_codes = sorted(
            {
                p.code
                for a in platform_assignments
                for p in a.role.permissions.all()
                if p.scope == RBACScope.PLATFORM
            }
        )
        return {
            "portal": PortalType.ADMIN,
            "vendor": None,
            "roles": [_serialize_role(a.role, language) for a in platform_assignments],
            "permissions": perm_codes,
        }

    if portal == PortalType.VENDOR:
        membership = resolve_vendor_context(request)
        if membership is None:
            clear_portal_session(request)
            raise PortalContextError(
                "Vendor portal context is no longer valid and has been cleared.",
                code="stale_portal_context",
                status_code=403,
            )
        perm_codes = sorted(
            membership.role.permissions.filter(scope=RBACScope.VENDOR).values_list(
                "code", flat=True
            )
        )
        role_info = _serialize_role(membership.role, language)
        return {
            "portal": PortalType.VENDOR,
            "vendor": {
                "public_id": str(membership.vendor.public_id),
                "name": membership.vendor.name,
                "slug": membership.vendor.slug,
                "role": role_info,
            },
            "roles": [role_info],
            "permissions": perm_codes,
        }

    clear_portal_session(request)
    raise PortalContextError(
        "Stored portal context is invalid and has been cleared.",
        code="stale_portal_context",
        status_code=403,
    )


def clear_portal_context(request):
    """Explicitly clear any stored portal context from the session."""
    clear_portal_session(request)
    return {
        "portal": None,
        "vendor": None,
        "roles": [],
        "permissions": [],
    }
