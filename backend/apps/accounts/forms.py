"""Admin forms for ClickBuy's email-based User model (without username)."""

from django.contrib.auth.forms import (
    BaseUserCreationForm,
    SetUnusablePasswordMixin,
    UserChangeForm,
)

from .models import User


class ClickBuyUserCreationForm(SetUnusablePasswordMixin, BaseUserCreationForm):
    """Admin creation form using email instead of username."""

    usable_password = SetUnusablePasswordMixin.create_usable_password_field()

    class Meta(BaseUserCreationForm.Meta):
        model = User
        fields = ("email", "full_name")
        field_classes = {}


class ClickBuyUserChangeForm(UserChangeForm):
    """Admin edit form for ClickBuy's email-based User model."""

    class Meta(UserChangeForm.Meta):
        model = User
        fields = (
            "email",
            "full_name",
            "password",
            "is_active",
            "is_staff",
            "is_superuser",
            "is_email_verified",
            "email_verified_at",
            "date_joined",
            "groups",
            "user_permissions",
        )
        field_classes = {}
