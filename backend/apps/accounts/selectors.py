"""Read-only selectors for accounts, customer profiles, addresses, preferences, and RBAC."""

from django.contrib.auth import get_user_model
from django.db.models import Q

from .models import Address, CustomerProfile, Permission, Role

User = get_user_model()


def list_admin_customers(*, query=None, is_active=None, is_email_verified=None):
    """List registered customer accounts for platform administrator oversight."""
    qs = (
        CustomerProfile.objects.select_related("user")
        .prefetch_related("user__user_roles__role")
        .all()
        .order_by("-user__date_joined", "-id")
    )
    if query:
        cleaned = query.strip()
        if cleaned:
            qs = qs.filter(
                Q(user__email__icontains=cleaned)
                | Q(user__full_name__icontains=cleaned)
                | Q(phone_number__icontains=cleaned)
            )
    if is_active is True:
        qs = qs.filter(user__is_active=True)
    elif is_active is False:
        qs = qs.filter(user__is_active=False)
    if is_email_verified is True:
        qs = qs.filter(user__is_email_verified=True)
    elif is_email_verified is False:
        qs = qs.filter(user__is_email_verified=False)
    return qs


def get_admin_customer(user_uuid):
    """Retrieve one registered customer account + safe order summary by User public UUID."""
    return (
        CustomerProfile.objects.select_related("user")
        .prefetch_related("user__user_roles__role")
        .filter(user__public_id=user_uuid)
        .first()
    )


def get_customer_auth_context(user):
    """Fetch user with customer_profile and active role assignments in minimal queries."""
    return (
        User.objects.select_related("customer_profile")
        .prefetch_related("user_roles__role")
        .get(pk=user.pk)
    )


def get_user_by_email(email):
    """Look up a user by normalized lowercase email."""
    normalized = User.objects.normalize_email(email)
    return User.objects.filter(email=normalized).first()


def list_user_addresses(user):
    """Return addresses strictly owned by the given user."""
    return Address.objects.filter(user=user).order_by("-is_default_shipping", "-updated_at", "-id")


def get_user_address(user, address_uuid):
    """Retrieve one user-owned address by public_id."""
    return Address.objects.filter(user=user, public_id=address_uuid).first()


def list_rbac_roles():
    """Return configured RBAC roles with prefetched permissions."""
    return Role.objects.prefetch_related("permissions").all()


def list_rbac_permissions():
    """Return all configurable ClickBuy permissions."""
    return Permission.objects.all()
