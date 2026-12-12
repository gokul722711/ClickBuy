"""Tests for customer profile, preferences, addresses, password change, and RBAC admin APIs."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Address, CustomerProfile, RBACScope, Role, UserRole

User = get_user_model()


class CustomerAccountAndRBACTests(TestCase):
    """Verify /api/v1/me/*, /auth/password/change/, and /admin/roles/ APIs."""

    def setUp(self):
        self.customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)
        self.super_admin_role = Role.objects.get(
            code="super_administrator", scope=RBACScope.PLATFORM
        )

        self.customer = User.objects.create_user(
            email="buyer@example.com",
            password="StrongPassword!2026",
            full_name="Ananya Rao",
            is_email_verified=True,
        )
        CustomerProfile.objects.create(user=self.customer, phone_number="+919800011122")
        UserRole.objects.create(user=self.customer, role=self.customer_role)

        self.other_customer = User.objects.create_user(
            email="otherbuyer@example.com",
            password="StrongPassword!2026",
            full_name="Other Buyer",
        )
        CustomerProfile.objects.create(user=self.other_customer)
        UserRole.objects.create(user=self.other_customer, role=self.customer_role)

        self.admin = User.objects.create_user(
            email="rbacadmin@example.com",
            password="StrongPassword!2026",
        )
        UserRole.objects.create(user=self.admin, role=self.super_admin_role)

    def test_profile_and_independent_preferences(self):
        client = APIClient()
        client.force_authenticate(user=self.customer)

        profile_res = client.patch(
            reverse("me-profile"),
            {"full_name": "Ananya R.", "phone_number": "+919900000001"},
            format="json",
        )
        self.assertEqual(profile_res.status_code, 200)
        self.assertEqual(profile_res.json()["full_name"], "Ananya R.")
        self.assertEqual(profile_res.json()["customer_profile"]["phone_number"], "+919900000001")

        pref_res = client.patch(
            reverse("me-preferences"),
            {"time_zone": "UTC", "tax_jurisdiction": "KA"},
            format="json",
        )
        self.assertEqual(pref_res.status_code, 200)
        self.assertEqual(pref_res.json()["time_zone"], "UTC")
        self.assertEqual(pref_res.json()["tax_jurisdiction"], "KA")
        self.assertEqual(pref_res.json()["currency"], "INR")

        bad_pref = client.patch(
            reverse("me-preferences"),
            {"currency": "XYZ"},
            format="json",
        )
        self.assertEqual(bad_pref.status_code, 400)

    def test_address_crud_defaults_and_owner_isolation(self):
        client = APIClient()
        client.force_authenticate(user=self.customer)
        list_url = reverse("me-address-list-create")

        addr1 = client.post(
            list_url,
            {
                "label": "Home",
                "recipient_name": "Ananya Rao",
                "phone_number": "+919800011122",
                "line1": "12 Residency Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560025",
                "is_default_shipping": True,
                "is_default_billing": True,
            },
            format="json",
        )
        self.assertEqual(addr1.status_code, 201)
        addr1_id = addr1.json()["public_id"]

        addr2 = client.post(
            list_url,
            {
                "label": "Office",
                "recipient_name": "Ananya Rao",
                "phone_number": "+919800011122",
                "line1": "99 Outer Ring Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560103",
                "is_default_shipping": True,
            },
            format="json",
        )
        self.assertEqual(addr2.status_code, 201)
        self.assertFalse(Address.objects.get(public_id=addr1_id).is_default_shipping)
        self.assertTrue(Address.objects.get(public_id=addr1_id).is_default_billing)

        # Other customer cannot read/update/delete addr1
        other_client = APIClient()
        other_client.force_authenticate(user=self.other_customer)
        detail_url = reverse("me-address-detail", kwargs={"address_uuid": addr1_id})
        self.assertEqual(other_client.get(detail_url).status_code, 404)
        self.assertEqual(
            other_client.patch(detail_url, {"city": "Hack"}, format="json").status_code, 404
        )
        self.assertEqual(other_client.delete(detail_url).status_code, 404)

        self.assertEqual(client.delete(detail_url).status_code, 204)

    def test_authenticated_password_change_keeps_session_valid(self):
        client = APIClient()
        client.login(email="buyer@example.com", password="StrongPassword!2026")
        url = reverse("auth-password-change")

        wrong = client.post(
            url,
            {"current_password": "WrongPassword!1", "new_password": "NewStrongPassword!2026"},
            format="json",
        )
        self.assertEqual(wrong.status_code, 400)

        ok = client.post(
            url,
            {"current_password": "StrongPassword!2026", "new_password": "NewStrongPassword!2026"},
            format="json",
        )
        self.assertEqual(ok.status_code, 200)
        # Session still works after password change
        self.assertEqual(client.get(reverse("auth-me")).status_code, 200)

    def test_admin_rbac_role_management(self):
        roles_url = reverse("admin-role-list-create")
        client = APIClient()
        client.force_authenticate(user=self.customer)
        self.assertEqual(client.get(roles_url).status_code, 403)

        client.force_authenticate(user=self.admin)
        # Reject mismatched permission scope
        bad = client.post(
            roles_url,
            {
                "code": "custom_support",
                "scope": RBACScope.PLATFORM,
                "name": {"en": "Custom Support"},
                "permission_codes": ["vendor.orders.manage"],
            },
            format="json",
        )
        self.assertEqual(bad.status_code, 400)

        created = client.post(
            roles_url,
            {
                "code": "catalog_auditor",
                "scope": RBACScope.PLATFORM,
                "name": {"en": "Catalog Auditor"},
                "permission_codes": ["platform.catalog.moderate", "platform.audit.view"],
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(
            created.json()["permissions"],
            ["platform.audit.view", "platform.catalog.moderate"],
        )
