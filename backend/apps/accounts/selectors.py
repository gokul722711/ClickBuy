"""Read-only selectors for accounts, customer profiles, addresses, preferences, and RBAC."""

from django.contrib.auth import get_user_model

from .models import Address, Permission, Role

User = get_user_model()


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
