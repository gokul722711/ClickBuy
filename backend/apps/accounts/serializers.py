"""Serializers for customer registration, session login, profile, verification, and reset."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Address, CustomerProfile, Permission, RBACScope, Role, UserPreference
from .tokens import decode_user_from_uid

User = get_user_model()


def _validate_django_password(password, user=None):
    """Run Django password validators and surface DRF ValidationError messages."""
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages)) from exc
    return password


class CustomerProfileSerializer(serializers.ModelSerializer):
    """Safe customer profile fields."""

    class Meta:
        model = CustomerProfile
        fields = ("public_id", "phone_number")
        read_only_fields = ("public_id",)


class AuthUserSerializer(serializers.ModelSerializer):
    """Safe authenticated user representation excluding password and internal flags."""

    customer_profile = CustomerProfileSerializer(read_only=True)
    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "public_id",
            "email",
            "full_name",
            "is_email_verified",
            "email_verified_at",
            "customer_profile",
            "roles",
        )
        read_only_fields = fields

    def get_roles(self, obj):
        """Return active customer-scoped RBAC roles without exposing admin or internal flags."""
        language = self.context.get("language")
        active_assignments = [
            assignment
            for assignment in obj.user_roles.all()
            if assignment.is_active
            and assignment.role.is_active
            and assignment.role.scope == RBACScope.CUSTOMER
        ]
        return [
            {
                "code": assignment.role.code,
                "scope": assignment.role.scope,
                "name": assignment.role.get_localized_name(language),
            }
            for assignment in active_assignments
        ]


class CustomerRegisterSerializer(serializers.Serializer):
    """Input validation for public customer registration."""

    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    full_name = serializers.CharField(max_length=150)
    phone_number = serializers.CharField(
        max_length=32, required=False, allow_blank=True, default=""
    )

    def validate_email(self, value):
        normalized = User.objects.normalize_email(value)
        if not normalized:
            raise serializers.ValidationError("A valid email address is required.")
        return normalized

    def validate_full_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Full name is required.")
        return cleaned

    def validate_password(self, value):
        return _validate_django_password(value)


class CustomerLoginSerializer(serializers.Serializer):
    """Input validation for email + password session login."""

    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        return User.objects.normalize_email(value)


class EmailVerificationSendSerializer(serializers.Serializer):
    """Optional email input when an unauthenticated user requests verification resend."""

    email = serializers.EmailField(max_length=254, required=False, allow_blank=True, default="")

    def validate_email(self, value):
        return User.objects.normalize_email(value) if value else ""


class EmailVerificationConfirmSerializer(serializers.Serializer):
    """Input validation for confirming an email verification token."""

    uid = serializers.CharField()
    token = serializers.CharField()


class ForgotPasswordSerializer(serializers.Serializer):
    """Input validation for initiating password recovery."""

    email = serializers.EmailField(max_length=254)

    def validate_email(self, value):
        return User.objects.normalize_email(value)


class ResetPasswordSerializer(serializers.Serializer):
    """Input validation for resetting password with uid + token."""

    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_new_password(self, value):
        uid = self.initial_data.get("uid") if isinstance(self.initial_data, dict) else None
        user = decode_user_from_uid(uid)
        return _validate_django_password(value, user=user)


class PasswordChangeSerializer(serializers.Serializer):
    """Input validation for authenticated password change."""

    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_new_password(self, value):
        user = self.context.get("user")
        return _validate_django_password(value, user=user)


class CustomerAccountProfileUpdateSerializer(serializers.Serializer):
    """Input validation for updating customer profile fields."""

    full_name = serializers.CharField(max_length=150, required=False)
    phone_number = serializers.CharField(max_length=32, required=False, allow_blank=True)

    def validate_full_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Full name cannot be blank.")
        return cleaned


class UserPreferenceSerializer(serializers.ModelSerializer):
    """View and validate independent language, currency, country, and timezone preferences."""

    class Meta:
        model = UserPreference
        fields = (
            "public_id",
            "language",
            "currency",
            "country",
            "time_zone",
            "tax_jurisdiction",
            "updated_at",
        )
        read_only_fields = ("public_id", "updated_at")

    def validate_language(self, value):
        supported = {code for code, _ in getattr(settings, "LANGUAGES", [("en", "English")])}
        if value not in supported:
            raise serializers.ValidationError(f"Unsupported language '{value}'.")
        return value

    def validate_currency(self, value):
        supported = {
            code
            for code, _ in getattr(settings, "CLICKBUY_SUPPORTED_CURRENCIES", [("INR", "INR")])
        }
        if value not in supported:
            raise serializers.ValidationError(f"Unsupported currency '{value}'.")
        return value

    def validate_country(self, value):
        supported = {
            code
            for code, _ in getattr(settings, "CLICKBUY_SUPPORTED_COUNTRIES", [("IN", "India")])
        }
        if value not in supported:
            raise serializers.ValidationError(f"Unsupported country '{value}'.")
        return value

    def validate_time_zone(self, value):
        supported = set(getattr(settings, "CLICKBUY_SUPPORTED_TIME_ZONES", [settings.TIME_ZONE]))
        if value not in supported:
            raise serializers.ValidationError(f"Unsupported time zone '{value}'.")
        return value


class AddressSerializer(serializers.ModelSerializer):
    """Serializer for customer-owned delivery and billing addresses."""

    class Meta:
        model = Address
        fields = (
            "public_id",
            "label",
            "recipient_name",
            "phone_number",
            "line1",
            "line2",
            "landmark",
            "city",
            "state",
            "postal_code",
            "country",
            "is_default_shipping",
            "is_default_billing",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("public_id", "created_at", "updated_at")

    def validate(self, attrs):
        for required_field in (
            "recipient_name",
            "phone_number",
            "line1",
            "city",
            "state",
            "postal_code",
        ):
            if required_field in attrs:
                cleaned = str(attrs[required_field]).strip()
                if not cleaned:
                    raise serializers.ValidationError(
                        {required_field: f"{required_field} cannot be blank."}
                    )
                attrs[required_field] = cleaned
        return attrs


class PermissionSerializer(serializers.ModelSerializer):
    """Read serializer for ClickBuy configurable permissions."""

    class Meta:
        model = Permission
        fields = ("public_id", "code", "scope", "name", "description")
        read_only_fields = fields


class RoleReadSerializer(serializers.ModelSerializer):
    """Read serializer for configurable RBAC roles with permission codes."""

    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = (
            "public_id",
            "code",
            "scope",
            "name",
            "description",
            "is_system",
            "is_active",
            "permissions",
        )
        read_only_fields = fields

    def get_permissions(self, obj):
        return sorted(p.code for p in obj.permissions.all())


class RoleWriteSerializer(serializers.Serializer):
    """Input validation for creating or updating configurable ClickBuy RBAC roles."""

    code = serializers.SlugField(max_length=64, required=False)
    scope = serializers.ChoiceField(choices=RBACScope.choices, required=False)
    name = serializers.JSONField(required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)
    permission_codes = serializers.ListField(
        child=serializers.CharField(max_length=100),
        required=False,
    )
