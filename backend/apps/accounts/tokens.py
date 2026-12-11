"""Token generators and UID encoding helpers for email verification and password reset."""

import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.crypto import constant_time_compare
from django.utils.encoding import force_bytes, force_str
from django.utils.http import base36_to_int, urlsafe_base64_decode, urlsafe_base64_encode

User = get_user_model()


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    """Single-use, time-limited token generator bound to user email verification state."""

    key_salt = "clickbuy.accounts.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        verified_ts = (
            ""
            if user.email_verified_at is None
            else user.email_verified_at.replace(microsecond=0, tzinfo=None)
        )
        return f"{user.pk}{user.email}{user.is_email_verified}{verified_ts}{timestamp}"

    def check_token(self, user, token):
        """Validate HMAC signature and EMAIL_VERIFICATION_TIMEOUT expiry."""
        if not (user and token) or user.is_email_verified:
            return False

        try:
            ts_b36, _ = token.split("-")
            ts = base36_to_int(ts_b36)
        except ValueError:
            return False

        for secret in [self.secret, *self.secret_fallbacks]:
            if constant_time_compare(
                self._make_token_with_timestamp(user, ts, secret),
                token,
            ):
                break
        else:
            return False

        timeout = getattr(settings, "EMAIL_VERIFICATION_TIMEOUT", 86400)
        if (self._num_seconds(self._now()) - ts) > timeout:
            return False

        return True


email_verification_token_generator = EmailVerificationTokenGenerator()


def encode_user_uid(user):
    """Encode the user's public UUID (never internal PK) for URL-safe token payloads."""
    return urlsafe_base64_encode(force_bytes(str(user.public_id)))


def decode_user_from_uid(uidb64):
    """Resolve an active User from an encoded public UUID, returning None on invalid input."""
    if not uidb64:
        return None
    try:
        raw_uuid = force_str(urlsafe_base64_decode(uidb64))
        public_id = uuid.UUID(raw_uuid)
    except (TypeError, ValueError, OverflowError):
        return None

    return User.objects.filter(public_id=public_id, is_active=True).first()
