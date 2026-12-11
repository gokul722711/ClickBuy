"""Tests for Task 3B customer authentication, verification, password reset, and security."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import caches
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import CustomerProfile, RBACScope, Role, UserRole
from apps.accounts.tokens import email_verification_token_generator, encode_user_uid

User = get_user_model()


class CustomerAuthAPITests(TestCase):
    """Verify registration, login, logout, /me/, verification, recovery, and privilege safety."""

    def setUp(self):
        self.client = APIClient()
        self.register_url = reverse("auth-register")
        self.login_url = reverse("auth-login")
        self.logout_url = reverse("auth-logout")
        self.me_url = reverse("auth-me")
        self.csrf_url = reverse("auth-csrf")
        self.verify_send_url = reverse("auth-email-verification-send")
        self.verify_confirm_url = reverse("auth-email-verification-confirm")
        self.forgot_url = reverse("auth-password-forgot")
        self.reset_url = reverse("auth-password-reset")

    def test_customer_registration_creates_profile_hashes_password_and_assigns_role(self):
        response = self.client.post(
            self.register_url,
            {
                "email": "  New.Customer@Example.COM ",
                "password": "StrongPassword!2026",
                "full_name": "  Priya Sharma  ",
                "phone_number": "+919876543210",
                # Privilege escalation attempt fields must be ignored/never applied
                "is_staff": True,
                "is_superuser": True,
                "is_email_verified": True,
                "roles": ["super_administrator", "vendor_owner"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        data = response.json()

        user = User.objects.get(email="new.customer@example.com")
        self.assertNotEqual(user.password, "StrongPassword!2026")
        self.assertTrue(user.check_password("StrongPassword!2026"))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_email_verified)
        self.assertTrue(hasattr(user, "customer_profile"))
        self.assertEqual(user.customer_profile.phone_number, "+919876543210")

        role_codes = list(user.user_roles.values_list("role__code", flat=True))
        self.assertEqual(role_codes, ["registered_customer"])

        # Safe response checks (no password or internal flags/PKs)
        self.assertEqual(data["public_id"], str(user.public_id))
        self.assertEqual(data["email"], "new.customer@example.com")
        self.assertEqual(data["full_name"], "Priya Sharma")
        self.assertFalse(data["is_email_verified"])
        self.assertNotIn("password", data)
        self.assertNotIn("is_staff", data)
        self.assertNotIn("is_superuser", data)
        self.assertNotIn("id", data)

        # Verification email queued via configured backend
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["new.customer@example.com"])

    def test_duplicate_email_registration_case_insensitive_is_rejected(self):
        User.objects.create_user(email="repeat@example.com", password="StrongPassword!2026")
        response = self.client.post(
            self.register_url,
            {
                "email": "REPEAT@example.com",
                "password": "StrongPassword!2026",
                "full_name": "Repeat User",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "email_already_exists")

    def test_login_logout_and_me_session_lifecycle(self):
        user = User.objects.create_user(
            email="shopper@example.com",
            password="StrongPassword!2026",
            full_name="Shopper One",
        )
        CustomerProfile.objects.create(user=user, phone_number="9999999999")
        customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)
        UserRole.objects.create(user=user, role=customer_role)

        # Also assign a platform role to verify /me/ does not leak internal admin roles
        admin_role = Role.objects.get(code="operations_administrator", scope=RBACScope.PLATFORM)
        UserRole.objects.create(user=user, role=admin_role)

        # Unauthenticated /me/ denied
        unauth_me = self.client.get(self.me_url)
        self.assertEqual(unauth_me.status_code, 403)

        # Invalid password rejected
        bad_login = self.client.post(
            self.login_url,
            {"email": "SHOPPER@example.com", "password": "WrongPassword!1"},
            format="json",
        )
        self.assertEqual(bad_login.status_code, 401)
        self.assertEqual(bad_login.json()["error"]["code"], "invalid_credentials")

        # Valid login succeeds even when email is not yet verified
        login_res = self.client.post(
            self.login_url,
            {"email": "SHOPPER@example.com", "password": "StrongPassword!2026"},
            format="json",
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertEqual(login_res.json()["email"], "shopper@example.com")
        self.assertFalse(login_res.json()["is_email_verified"])

        # Authenticated /me/ returns expected customer fields only
        me_res = self.client.get(self.me_url)
        self.assertEqual(me_res.status_code, 200)
        me_data = me_res.json()
        self.assertEqual(me_data["public_id"], str(user.public_id))
        self.assertEqual(me_data["customer_profile"]["phone_number"], "9999999999")
        self.assertEqual([r["code"] for r in me_data["roles"]], ["registered_customer"])
        self.assertNotIn("password", me_data)
        self.assertNotIn("is_superuser", me_data)

        # Logout ends session
        logout_res = self.client.post(self.logout_url)
        self.assertEqual(logout_res.status_code, 200)
        after_logout = self.client.get(self.me_url)
        self.assertEqual(after_logout.status_code, 403)

    def test_inactive_account_cannot_login(self):
        User.objects.create_user(
            email="inactive@example.com",
            password="StrongPassword!2026",
            is_active=False,
        )
        response = self.client.post(
            self.login_url,
            {"email": "inactive@example.com", "password": "StrongPassword!2026"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "account_inactive")

    def test_csrf_enforced_on_authenticated_logout(self):
        User.objects.create_user(
            email="csrf@example.com",
            password="StrongPassword!2026",
        )
        csrf_client = APIClient(enforce_csrf_checks=True)
        csrf_res = csrf_client.get(self.csrf_url)
        self.assertEqual(csrf_res.status_code, 200)
        csrf_token = csrf_res.cookies["csrftoken"].value

        login_res = csrf_client.post(
            self.login_url,
            {"email": "csrf@example.com", "password": "StrongPassword!2026"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(login_res.status_code, 200)

        # Logout without X-CSRFToken must be rejected with 403
        blocked_logout = csrf_client.post(self.logout_url)
        self.assertEqual(blocked_logout.status_code, 403)

        # Logout with rotated CSRF token succeeds
        rotated_token = csrf_client.cookies["csrftoken"].value
        ok_logout = csrf_client.post(self.logout_url, HTTP_X_CSRFTOKEN=rotated_token)
        self.assertEqual(ok_logout.status_code, 200)

    def test_email_verification_success_and_reuse_rejected(self):
        user = User.objects.create_user(
            email="verify@example.com",
            password="StrongPassword!2026",
            full_name="Verify User",
        )
        uid = encode_user_uid(user)
        token = email_verification_token_generator.make_token(user)

        confirm_res = self.client.post(
            self.verify_confirm_url,
            {"uid": uid, "token": token},
            format="json",
        )
        self.assertEqual(confirm_res.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.is_email_verified)
        self.assertIsNotNone(user.email_verified_at)

        # Reusing the same token must fail
        reuse_res = self.client.post(
            self.verify_confirm_url,
            {"uid": uid, "token": token},
            format="json",
        )
        self.assertEqual(reuse_res.status_code, 400)
        self.assertEqual(reuse_res.json()["error"]["code"], "invalid_verification_token")

    @override_settings(EMAIL_VERIFICATION_TIMEOUT=60)
    def test_email_verification_rejects_expired_and_invalid_tokens(self):
        user = User.objects.create_user(
            email="expired@example.com",
            password="StrongPassword!2026",
        )
        uid = encode_user_uid(user)
        past = timezone.now() - timedelta(minutes=5)
        ts = email_verification_token_generator._num_seconds(past.replace(tzinfo=None))
        expired_token = email_verification_token_generator._make_token_with_timestamp(
            user, ts, email_verification_token_generator.secret
        )

        res_expired = self.client.post(
            self.verify_confirm_url,
            {"uid": uid, "token": expired_token},
            format="json",
        )
        self.assertEqual(res_expired.status_code, 400)

        res_bad = self.client.post(
            self.verify_confirm_url,
            {"uid": "not-valid-b64", "token": "bad-token"},
            format="json",
        )
        self.assertEqual(res_bad.status_code, 400)

    def test_email_verification_send_does_not_enumerate_anonymous_emails(self):
        User.objects.create_user(email="real@example.com", password="StrongPassword!2026")
        res_real = self.client.post(
            self.verify_send_url, {"email": "real@example.com"}, format="json"
        )
        res_unknown = self.client.post(
            self.verify_send_url, {"email": "missing@example.com"}, format="json"
        )
        self.assertEqual(res_real.status_code, 200)
        self.assertEqual(res_unknown.status_code, 200)
        self.assertEqual(res_real.json(), res_unknown.json())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["real@example.com"])

    def test_password_forgot_avoids_enumeration_and_reset_updates_password(self):
        user = User.objects.create_user(
            email="recover@example.com",
            password="OldPassword!2026",
            full_name="Recover User",
        )
        res_known = self.client.post(
            self.forgot_url, {"email": "RECOVER@example.com"}, format="json"
        )
        res_unknown = self.client.post(
            self.forgot_url, {"email": "nobody@example.com"}, format="json"
        )
        self.assertEqual(res_known.status_code, 200)
        self.assertEqual(res_unknown.status_code, 200)
        self.assertEqual(res_known.json(), res_unknown.json())
        self.assertEqual(len(mail.outbox), 1)

        uid = encode_user_uid(user)
        token = default_token_generator.make_token(user)

        reset_res = self.client.post(
            self.reset_url,
            {"uid": uid, "token": token, "new_password": "BrandNewPassword!2026"},
            format="json",
        )
        self.assertEqual(reset_res.status_code, 200)
        self.assertNotIn("password", reset_res.json())

        user.refresh_from_db()
        self.assertTrue(user.check_password("BrandNewPassword!2026"))
        self.assertFalse(user.check_password("OldPassword!2026"))

        # Reusing the password reset token must fail
        reuse_res = self.client.post(
            self.reset_url,
            {"uid": uid, "token": token, "new_password": "AnotherPassword!2026"},
            format="json",
        )
        self.assertEqual(reuse_res.status_code, 400)

    @override_settings(PASSWORD_RESET_TIMEOUT=60)
    def test_password_reset_rejects_expired_and_invalid_tokens(self):
        user = User.objects.create_user(
            email="resetexp@example.com",
            password="OldPassword!2026",
        )
        uid = encode_user_uid(user)
        past = timezone.now() - timedelta(minutes=5)
        ts = default_token_generator._num_seconds(past.replace(tzinfo=None))
        expired_token = default_token_generator._make_token_with_timestamp(
            user, ts, default_token_generator.secret
        )

        res = self.client.post(
            self.reset_url,
            {"uid": uid, "token": expired_token, "new_password": "ValidNewPassword!2026"},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "invalid_reset_token")

    @override_settings(
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    )
    def test_login_throttling_enforced_when_cache_available(self):
        caches["default"].clear()
        with override_settings(
            REST_FRAMEWORK={
                "DEFAULT_AUTHENTICATION_CLASSES": [
                    "rest_framework.authentication.SessionAuthentication",
                ],
                "DEFAULT_PERMISSION_CLASSES": [
                    "rest_framework.permissions.IsAuthenticated",
                ],
                "EXCEPTION_HANDLER": "common.exceptions.custom_exception_handler",
                "DEFAULT_THROTTLE_RATES": {
                    "auth_login": "2/minute",
                    "auth_register": "10/hour",
                    "auth_email_verify": "10/hour",
                    "auth_password_reset": "10/hour",
                },
            }
        ):
            for _ in range(2):
                res = self.client.post(
                    self.login_url,
                    {"email": "throttle@example.com", "password": "BadPassword!1"},
                    format="json",
                )
                self.assertEqual(res.status_code, 401)

            throttled = self.client.post(
                self.login_url,
                {"email": "throttle@example.com", "password": "BadPassword!1"},
                format="json",
            )
            self.assertEqual(throttled.status_code, 429)
