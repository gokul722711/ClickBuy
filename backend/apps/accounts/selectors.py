"""Read-only selectors for accounts and customer authentication context."""

from django.contrib.auth import get_user_model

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
