"""DRF throttle classes with optional Valkey/Redis resilience for local dev (D-22)."""

import logging

import redis
from django.conf import settings
from django.core.cache import caches
from django.core.exceptions import ImproperlyConfigured
from rest_framework.settings import api_settings
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle

logger = logging.getLogger(__name__)


class ResilientThrottleMixin:
    """Resolve active cache/rates dynamically and fail open only when configured for local dev."""

    @property
    def cache(self):
        return caches["default"]

    def get_rate(self):
        if not getattr(self, "scope", None):
            raise ImproperlyConfigured(
                f"No default throttle rate set for '{self.__class__.__name__}'."
            )
        try:
            return api_settings.DEFAULT_THROTTLE_RATES[self.scope]
        except KeyError as exc:
            raise ImproperlyConfigured(
                f"No default throttle rate set for '{self.scope}' scope."
            ) from exc

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except redis.RedisError as exc:
            if getattr(settings, "THROTTLE_FAIL_OPEN", settings.DEBUG):
                logger.warning("Throttle skipped because cache backend is unavailable: %s", exc)
                return True
            raise


class AuthIPRateThrottle(ResilientThrottleMixin, AnonRateThrottle):
    """Base IP-scoped throttle for authentication endpoints."""


class AuthRegisterThrottle(AuthIPRateThrottle):
    """Rate limit customer registration attempts."""

    scope = "auth_register"


class AuthLoginThrottle(AuthIPRateThrottle):
    """Rate limit login attempts."""

    scope = "auth_login"


class AuthEmailVerifyThrottle(ResilientThrottleMixin, SimpleRateThrottle):
    """Rate limit email verification sends and confirmations by user or IP."""

    scope = "auth_email_verify"

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = str(request.user.pk)
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class AuthPasswordResetThrottle(AuthIPRateThrottle):
    """Rate limit forgot-password and password-reset attempts."""

    scope = "auth_password_reset"


class UserScopedResilientThrottle(ResilientThrottleMixin, SimpleRateThrottle):
    """User-scoped throttle for authenticated vendor onboarding mutations."""

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = str(request.user.pk)
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class VendorApplicationSubmitThrottle(UserScopedResilientThrottle):
    """Rate limit vendor application submissions."""

    scope = "vendor_application_submit"


class VendorDocumentUploadThrottle(UserScopedResilientThrottle):
    """Rate limit vendor onboarding document uploads."""

    scope = "vendor_document_upload"
