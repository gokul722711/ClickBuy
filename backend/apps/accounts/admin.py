"""Django Admin registrations for accounts, customer profiles, and RBAC."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .forms import ClickBuyUserChangeForm, ClickBuyUserCreationForm
from .models import Address, CustomerProfile, Permission, Role, User, UserPreference, UserRole


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Custom admin configuration for email-authenticated Users."""

    add_form = ClickBuyUserCreationForm
    form = ClickBuyUserChangeForm
    model = User

    list_display = (
        "email",
        "full_name",
        "is_active",
        "is_email_verified",
        "is_staff",
        "is_superuser",
        "date_joined",
    )
    list_filter = ("is_active", "is_email_verified", "is_staff", "is_superuser")
    search_fields = ("email", "full_name", "public_id")
    ordering = ("email",)
    readonly_fields = ("public_id", "last_login", "date_joined", "created_at", "updated_at")

    fieldsets = (
        (None, {"fields": ("public_id", "email", "password")}),
        ("Personal info", {"fields": ("full_name",)}),
        (
            "Verification",
            {"fields": ("is_email_verified", "email_verified_at")},
        ),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                ),
            },
        ),
        ("Important dates", {"fields": ("last_login", "date_joined", "created_at", "updated_at")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "full_name",
                    "usable_password",
                    "password1",
                    "password2",
                    "is_active",
                    "is_staff",
                    "is_email_verified",
                ),
            },
        ),
    )


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    """Admin configuration for CustomerProfile."""

    list_display = ("user", "phone_number", "public_id", "created_at")
    search_fields = ("user__email", "user__full_name", "phone_number", "public_id")
    raw_id_fields = ("user",)
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    """Admin configuration for configurable RBAC permissions."""

    list_display = ("code", "scope", "public_id", "created_at")
    list_filter = ("scope",)
    search_fields = ("code", "description")
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    """Admin configuration for configurable RBAC roles."""

    list_display = ("code", "scope", "is_system", "is_active", "public_id")
    list_filter = ("scope", "is_system", "is_active")
    search_fields = ("code", "description")
    filter_horizontal = ("permissions",)
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
    """Admin configuration for platform/customer UserRole assignments."""

    list_display = ("user", "role", "is_active", "assigned_by", "created_at")
    list_filter = ("is_active", "role__scope", "role")
    search_fields = ("user__email", "role__code")
    raw_id_fields = ("user", "assigned_by")
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    """Admin configuration for independent user regional/language preferences."""

    list_display = ("user", "language", "currency", "country", "time_zone", "updated_at")
    search_fields = ("user__email",)
    raw_id_fields = ("user",)
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    """Admin configuration for customer delivery and billing addresses."""

    list_display = (
        "user",
        "label",
        "recipient_name",
        "city",
        "postal_code",
        "is_default_shipping",
        "is_default_billing",
    )
    list_filter = ("country", "is_default_shipping", "is_default_billing")
    search_fields = ("user__email", "recipient_name", "city", "postal_code")
    raw_id_fields = ("user",)
    readonly_fields = ("public_id", "created_at", "updated_at")
