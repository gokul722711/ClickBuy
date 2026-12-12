"""Tests for post-approval vendor profile, staff members, and admin vendor governance."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import RBACScope, Role, UserRole
from apps.vendors.models import MembershipStatus, Vendor, VendorMembership, VendorStatus

User = get_user_model()


class VendorGovernanceAndTeamTests(TestCase):
    """Verify /api/v1/vendor/profile/, /vendor/members/, and /api/v1/admin/vendors/."""

    def setUp(self):
        self.owner_role = Role.objects.get(code="vendor_owner", scope=RBACScope.VENDOR)
        self.product_role = Role.objects.get(code="product_manager", scope=RBACScope.VENDOR)
        self.ops_admin_role = Role.objects.get(
            code="operations_administrator", scope=RBACScope.PLATFORM
        )

        self.owner = User.objects.create_user(
            email="vowner@example.com", password="StrongPassword!2026", full_name="Owner"
        )
        self.staff_candidate = User.objects.create_user(
            email="staff@example.com", password="StrongPassword!2026", full_name="Catalog Staff"
        )
        self.admin = User.objects.create_user(
            email="opsgov@example.com", password="StrongPassword!2026"
        )
        UserRole.objects.create(user=self.admin, role=self.ops_admin_role)

        self.vendor = Vendor.objects.create(
            name="Malabar Spice House",
            slug="malabar-spice-house",
            status=VendorStatus.APPROVED,
            city="Kochi",
        )
        self.owner_membership = VendorMembership.objects.create(
            user=self.owner,
            vendor=self.vendor,
            role=self.owner_role,
            status=MembershipStatus.ACTIVE,
        )

    def test_vendor_profile_and_member_management_rbac_and_owner_protection(self):
        owner_client = APIClient()
        owner_client.force_authenticate(user=self.owner)
        headers = {"HTTP_X_VENDOR_ID": str(self.vendor.public_id)}

        patch_res = owner_client.patch(
            reverse("vendor-profile"),
            {"business_phone": "+914842221111", "city": "Ernakulam"},
            format="json",
            **headers,
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["city"], "Ernakulam")

        # Add staff member
        add_res = owner_client.post(
            reverse("vendor-member-list-create"),
            {"email": "staff@example.com", "role_code": "product_manager"},
            format="json",
            **headers,
        )
        self.assertEqual(add_res.status_code, 201)
        staff_memb_id = add_res.json()["public_id"]

        # Product manager cannot edit vendor profile or manage members
        staff_client = APIClient()
        staff_client.force_authenticate(user=self.staff_candidate)
        self.assertEqual(
            staff_client.get(reverse("vendor-profile"), **headers).status_code,
            403,
        )
        self.assertEqual(
            staff_client.get(reverse("vendor-member-list-create"), **headers).status_code,
            403,
        )

        # Cannot remove or demote last active vendor_owner
        owner_detail = reverse(
            "vendor-member-detail", kwargs={"membership_uuid": self.owner_membership.public_id}
        )
        self.assertEqual(
            owner_client.patch(
                owner_detail, {"role_code": "product_manager"}, format="json", **headers
            ).status_code,
            400,
        )
        self.assertEqual(owner_client.delete(owner_detail, **headers).status_code, 400)

        # Remove staff member cleanly
        staff_detail = reverse(
            "vendor-member-detail", kwargs={"membership_uuid": staff_memb_id}
        )
        self.assertEqual(owner_client.delete(staff_detail, **headers).status_code, 204)

    def test_admin_vendor_suspend_and_reactivate(self):
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)

        suspend_url = reverse("admin-vendor-suspend", kwargs={"vendor_uuid": self.vendor.public_id})
        reactivate_url = reverse(
            "admin-vendor-reactivate", kwargs={"vendor_uuid": self.vendor.public_id}
        )

        self.assertEqual(
            admin_client.post(suspend_url, {"reason": ""}, format="json").status_code, 400
        )
        sus_res = admin_client.post(
            suspend_url, {"reason": "Policy compliance check"}, format="json"
        )
        self.assertEqual(sus_res.status_code, 200)
        self.assertEqual(sus_res.json()["status"], VendorStatus.SUSPENDED)

        # Suspended vendor immediately loses portal API access
        owner_client = APIClient()
        owner_client.force_authenticate(user=self.owner)
        self.assertEqual(
            owner_client.get(
                reverse("vendor-profile"),
                HTTP_X_VENDOR_ID=str(self.vendor.public_id),
            ).status_code,
            403,
        )

        # Reactivate restores access
        react_res = admin_client.post(
            reactivate_url, {"note": "Compliance verified"}, format="json"
        )
        self.assertEqual(react_res.status_code, 200)
        self.assertEqual(react_res.json()["status"], VendorStatus.APPROVED)
        self.assertEqual(
            owner_client.get(
                reverse("vendor-profile"),
                HTTP_X_VENDOR_ID=str(self.vendor.public_id),
            ).status_code,
            200,
        )
