"""Tests for R-08 multi-tab portal safety, i18n config, and AuditLog immutability."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import CustomerProfile, RBACScope, Role, UserRole
from apps.vendors.models import MembershipStatus, Vendor, VendorMembership, VendorStatus
from common.models import AuditLog

User = get_user_model()


class RequestScopedPortalAndAuditTests(TestCase):
    """Verify R-08 multi-tab vendor isolation, i18n config, and AuditLog API."""

    def setUp(self):
        self.customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)
        self.vendor_owner_role = Role.objects.get(code="vendor_owner", scope=RBACScope.VENDOR)
        self.super_admin_role = Role.objects.get(
            code="super_administrator", scope=RBACScope.PLATFORM
        )

        self.dual_user = User.objects.create_user(
            email="dual@example.com",
            password="StrongPassword!2026",
            full_name="Dual Portal User",
            is_email_verified=True,
        )
        CustomerProfile.objects.create(user=self.dual_user)
        UserRole.objects.create(user=self.dual_user, role=self.customer_role)

        self.vendor = Vendor.objects.create(
            name="Deccan Crafts",
            slug="deccan-crafts",
            status=VendorStatus.APPROVED,
        )
        VendorMembership.objects.create(
            user=self.dual_user,
            vendor=self.vendor,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
        )

        self.other_vendor = Vendor.objects.create(
            name="Other Store",
            slug="other-store",
            status=VendorStatus.APPROVED,
        )

        self.admin_user = User.objects.create_user(
            email="superadmin@example.com",
            password="StrongPassword!2026",
        )
        UserRole.objects.create(user=self.admin_user, role=self.super_admin_role)

        self.staff_only = User.objects.create_user(
            email="staffonly@example.com",
            password="StrongPassword!2026",
            is_staff=True,
        )

    def test_multi_tab_request_scoped_vendor_access_survives_customer_session_switch(self):
        client = APIClient()
        client.login(email="dual@example.com", password="StrongPassword!2026")

        # Tab B switches global session portal context to "customer"
        select_res = client.post(
            reverse("portal-select"),
            {"portal": "customer"},
            format="json",
        )
        self.assertEqual(select_res.status_code, 200)
        self.assertEqual(select_res.json()["portal"], "customer")

        # Tab A calls vendor endpoint with explicit X-Vendor-ID (R-08): succeeds cleanly!
        vendor_res = client.get(
            reverse("vendor-profile"),
            HTTP_X_VENDOR_ID=str(self.vendor.public_id),
        )
        self.assertEqual(vendor_res.status_code, 200)
        self.assertEqual(vendor_res.json()["slug"], "deccan-crafts")

        # Tab A passing another user's vendor ID is rejected
        denied = client.get(
            reverse("vendor-profile"),
            HTTP_X_VENDOR_ID=str(self.other_vendor.public_id),
        )
        self.assertEqual(denied.status_code, 403)

    def test_i18n_config_endpoint_returns_baseline_and_detected_language(self):
        client = APIClient()
        res = client.get(reverse("api-i18n-config"), HTTP_ACCEPT_LANGUAGE="fr,en;q=0.8")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["default_language"], "en")
        self.assertEqual(data["detected_language"], "en")
        self.assertEqual(data["default_currency"], "INR")
        self.assertEqual(data["default_country"], "IN")

    def test_audit_log_is_immutable_and_rbac_protected(self):
        log = AuditLog.objects.create(
            actor=self.admin_user,
            action="test.action",
            target_type="vendor",
            target_id=str(self.vendor.public_id),
        )
        log.action = "tampered"
        with self.assertRaises(ValidationError):
            log.save()

        audit_url = reverse("admin-audit-log-list")
        client = APIClient()
        client.force_authenticate(user=self.staff_only)
        self.assertEqual(client.get(audit_url).status_code, 403)

        client.force_authenticate(user=self.admin_user)
        ok_res = client.get(audit_url)
        self.assertEqual(ok_res.status_code, 200)
        self.assertEqual(len(ok_res.json()["results"]), 1)
