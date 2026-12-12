"""Accounts, identity, customer profile, and configurable RBAC models."""

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.auth.models import PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from common.i18n import resolve_locale_value
from common.models import PublicUUIDModel, TimeStampedModel

from .managers import UserManager


class RBACScope(models.TextChoices):
    """Authorization scope separating platform admin, vendor, and customer roles."""

    PLATFORM = "platform", "Platform"
    VENDOR = "vendor", "Vendor"
    CUSTOMER = "customer", "Customer"


class User(AbstractBaseUser, PermissionsMixin, PublicUUIDModel, TimeStampedModel):
    """Centralized ClickBuy user identity authenticated by email address."""

    email = models.EmailField(max_length=254, unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        db_table = "accounts_user"
        ordering = ["-date_joined"]
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="uq_accounts_user_email_ci",
            ),
        ]
        indexes = [
            models.Index(fields=["is_active"], name="ix_accounts_user_active"),
        ]

    def clean(self):
        """Normalize email address before validation."""
        super().clean()
        if self.email:
            self.email = self.__class__.objects.normalize_email(self.email)

    def save(self, *args, **kwargs):
        """Ensure normalized lowercase email persistence even outside UserManager."""
        if self.email:
            self.email = self.__class__.objects.normalize_email(self.email)
        super().save(*args, **kwargs)

    def get_full_name(self):
        """Return the user's display name or email."""
        return self.full_name or self.email

    def get_short_name(self):
        """Return a short identifier for display."""
        return self.full_name or self.email

    def __str__(self):
        return self.email


class CustomerProfile(PublicUUIDModel, TimeStampedModel):
    """Customer-specific account profile linked to the centralized User identity."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_profile",
    )
    phone_number = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "accounts_customer_profile"

    def __str__(self):
        return f"CustomerProfile({self.user.email})"


class Permission(PublicUUIDModel, TimeStampedModel):
    """Configurable ClickBuy domain permission."""

    code = models.CharField(max_length=100, unique=True)
    scope = models.CharField(max_length=20, choices=RBACScope.choices, db_index=True)
    name = models.JSONField(default=dict)
    description = models.TextField(blank=True)

    class Meta:
        db_table = "accounts_permission"
        ordering = ["scope", "code"]

    def get_localized_name(self, language=None):
        """Resolve localized permission name with fallback."""
        return resolve_locale_value(self.name, language=language, fallback=self.code)

    def __str__(self):
        return f"{self.scope}:{self.code}"


class Role(PublicUUIDModel, TimeStampedModel):
    """Configurable ClickBuy role grouping domain permissions."""

    code = models.SlugField(max_length=64, unique=True)
    scope = models.CharField(max_length=20, choices=RBACScope.choices, db_index=True)
    name = models.JSONField(default=dict)
    description = models.TextField(blank=True)
    permissions = models.ManyToManyField(Permission, related_name="roles", blank=True)
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "accounts_role"
        ordering = ["scope", "code"]

    def get_localized_name(self, language=None):
        """Resolve localized role name with fallback."""
        return resolve_locale_value(self.name, language=language, fallback=self.code)

    def __str__(self):
        return f"{self.scope}:{self.code}"


class UserRole(PublicUUIDModel, TimeStampedModel):
    """Assignment of platform or customer roles to a User."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="user_roles",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.CASCADE,
        related_name="user_assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_user_roles",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "accounts_user_role"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role"],
                name="uq_accounts_user_role",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "is_active"], name="ix_accounts_userrole_active"),
        ]

    def clean(self):
        """Prevent vendor-scoped roles from being assigned globally outside VendorMembership."""
        super().clean()
        if self.role_id and self.role.scope == RBACScope.VENDOR:
            raise ValidationError(
                {"role": "Vendor-scoped roles must be assigned via VendorMembership."}
            )

    def save(self, *args, **kwargs):
        """Enforce role scope validation even on direct save() or objects.create() calls."""
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.email} -> {self.role.code}"


class UserPreference(PublicUUIDModel, TimeStampedModel):
    """Independent regional & language preferences per user (PRD Section 12, D-11)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="preference",
    )
    language = models.CharField(max_length=16, default=settings.LANGUAGE_CODE)
    currency = models.CharField(max_length=8, default=settings.CLICKBUY_DEFAULT_CURRENCY)
    country = models.CharField(max_length=8, default=settings.CLICKBUY_DEFAULT_COUNTRY)
    time_zone = models.CharField(max_length=64, default=settings.TIME_ZONE)
    tax_jurisdiction = models.CharField(max_length=32, default=settings.CLICKBUY_DEFAULT_COUNTRY)

    class Meta:
        db_table = "accounts_user_preference"

    def __str__(self):
        return f"Preferences({self.user.email}: {self.language}/{self.currency}/{self.country})"


class Address(PublicUUIDModel, TimeStampedModel):
    """Customer-owned delivery or billing address scoped strictly to its owner."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="addresses",
    )
    label = models.CharField(max_length=60, blank=True, default="Home")
    recipient_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=32)
    line1 = models.CharField(max_length=255)
    line2 = models.CharField(max_length=255, blank=True)
    landmark = models.CharField(max_length=150, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=32)
    country = models.CharField(max_length=8, default=settings.CLICKBUY_DEFAULT_COUNTRY)
    is_default_shipping = models.BooleanField(default=False)
    is_default_billing = models.BooleanField(default=False)

    class Meta:
        db_table = "accounts_address"
        ordering = ["-is_default_shipping", "-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(is_default_shipping=True),
                name="uq_accounts_addr_default_ship",
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(is_default_billing=True),
                name="uq_accounts_addr_default_bill",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "is_default_shipping"], name="ix_accounts_addr_user_ship"),
        ]

    def __str__(self):
        return f"{self.recipient_name} — {self.city} ({self.postal_code})"
