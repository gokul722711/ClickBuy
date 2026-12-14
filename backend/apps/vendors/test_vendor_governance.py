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
        staff_detail = reverse("vendor-member-detail", kwargs={"membership_uuid": staff_memb_id})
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

    def test_r08_vendor_status_history_invitations_isolation_and_readonly_protection(self):
        owner_client = APIClient()
        owner_client.force_authenticate(user=self.owner)

        # Updating business info works, while slug/status stay read-only.
        prof_url = reverse("vendor-r08-profile", kwargs={"vendor_uuid": self.vendor.public_id})
        patch_res = owner_client.patch(
            prof_url,
            {"description": "Fresh spices", "slug": "hacked-slug", "status": "suspended"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["description"], "Fresh spices")
        self.assertEqual(patch_res.json()["slug"], "malabar-spice-house")
        self.assertEqual(patch_res.json()["status"], VendorStatus.APPROVED)

        # Invite staff user as INVITED, retrieve detail, activate, suspend, and inspect history.
        memb_list_url = reverse(
            "vendor-r08-member-list-create", kwargs={"vendor_uuid": self.vendor.public_id}
        )
        inv_res = owner_client.post(
            memb_list_url,
            {"email": "staff@example.com", "role_code": "order_manager", "status": "invited"},
            format="json",
        )
        self.assertEqual(inv_res.status_code, 201)
        memb_id = inv_res.json()["public_id"]
        self.assertEqual(inv_res.json()["status"], MembershipStatus.INVITED)

        # Platform role assignment rejected by vendor RBAC validator.
        self.assertEqual(
            owner_client.post(
                memb_list_url,
                {"email": "opsgov@example.com", "role_code": "super_administrator"},
                format="json",
            ).status_code,
            400,
        )

        # Detail endpoint + activate + suspend immediately revokes vendor access.
        detail_url = reverse(
            "vendor-r08-member-detail",
            kwargs={"vendor_uuid": self.vendor.public_id, "membership_uuid": memb_id},
        )
        self.assertEqual(owner_client.get(detail_url).json()["role_code"], "order_manager")
        self.assertEqual(
            owner_client.patch(detail_url, {"status": "active"}, format="json").status_code,
            200,
        )
        self.assertEqual(
            owner_client.patch(detail_url, {"status": "suspended"}, format="json").status_code,
            200,
        )

        staff_client = APIClient()
        staff_client.force_authenticate(user=self.staff_candidate)
        self.assertEqual(
            staff_client.get(
                reverse("vendor-order-list", kwargs={"vendor_uuid": self.vendor.public_id})
            ).status_code,
            403,
        )

        # Membership & status audit history routes scoped to vendor.
        hist_res = owner_client.get(
            reverse("vendor-r08-member-history", kwargs={"vendor_uuid": self.vendor.public_id})
        )
        self.assertEqual(hist_res.status_code, 200)
        self.assertGreaterEqual(len(hist_res.json()["results"]), 3)

        status_res = owner_client.get(
            reverse("vendor-r08-status", kwargs={"vendor_uuid": self.vendor.public_id})
        )
        self.assertEqual(status_res.status_code, 200)
        self.assertTrue(status_res.json()["is_operational"])

        # Cross-vendor membership isolation: Vendor B cannot view/delete Vendor A's membership.
        other_owner = User.objects.create_user(
            email="vendorbowner@example.com", password="StrongPassword!2026"
        )
        other_vendor = Vendor.objects.create(
            name="Deccan Tea", slug="deccan-tea", status=VendorStatus.APPROVED
        )
        VendorMembership.objects.create(
            user=other_owner,
            vendor=other_vendor,
            role=self.owner_role,
            status=MembershipStatus.ACTIVE,
        )
        other_client = APIClient()
        other_client.force_authenticate(user=other_owner)
        self.assertEqual(
            other_client.get(
                reverse(
                    "vendor-r08-member-detail",
                    kwargs={"vendor_uuid": other_vendor.public_id, "membership_uuid": memb_id},
                )
            ).status_code,
            404,
        )
        self.assertEqual(other_client.get(detail_url).status_code, 403)

        # Admin status history route requires platform RBAC and exposes vendor lifecycle events.
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        self.assertEqual(
            admin_client.get(
                reverse(
                    "admin-vendor-status-history", kwargs={"vendor_uuid": self.vendor.public_id}
                )
            ).status_code,
            200,
        )

    def test_vendor_invitation_accept_decline_and_recipient_isolation(self):
        owner_client = APIClient()
        owner_client.force_authenticate(user=self.owner)
        memb_list_url = reverse(
            "vendor-r08-member-list-create", kwargs={"vendor_uuid": self.vendor.public_id}
        )

        # Invite staff_candidate as INVITED; duplicate invite rejected with 409.
        inv_res = owner_client.post(
            memb_list_url,
            {"email": "staff@example.com", "role_code": "order_manager", "status": "invited"},
            format="json",
        )
        self.assertEqual(inv_res.status_code, 201)
        inv_id = inv_res.json()["public_id"]
        self.assertEqual(
            owner_client.post(
                memb_list_url,
                {"email": "staff@example.com", "role_code": "order_manager", "status": "invited"},
                format="json",
            ).status_code,
            409,
        )

        # Other user cannot list, accept, or decline another user's invitation.
        stranger = User.objects.create_user(
            email="stranger@example.com", password="StrongPassword!2026"
        )
        stranger_client = APIClient()
        stranger_client.force_authenticate(user=stranger)
        accept_url = reverse("vendor-invitation-accept", kwargs={"membership_uuid": inv_id})
        decline_url = reverse("vendor-invitation-decline", kwargs={"membership_uuid": inv_id})
        self.assertEqual(stranger_client.post(accept_url).status_code, 404)
        self.assertEqual(stranger_client.post(decline_url).status_code, 404)

        # Intended recipient sees invite, cannot access orders yet, accepts -> gets access.
        staff_client = APIClient()
        staff_client.force_authenticate(user=self.staff_candidate)
        inv_list = staff_client.get(reverse("vendor-invitation-list"))
        self.assertEqual(inv_list.status_code, 200)
        self.assertEqual(len(inv_list.json()["results"]), 1)

        orders_url = reverse("vendor-order-list", kwargs={"vendor_uuid": self.vendor.public_id})
        self.assertEqual(staff_client.get(orders_url).status_code, 403)
        self.assertEqual(staff_client.post(accept_url).status_code, 200)
        self.assertEqual(staff_client.get(orders_url).status_code, 200)

        # Repeat accept rejected (409).
        self.assertEqual(staff_client.post(accept_url).status_code, 409)

        # Separate user invited, then declines -> removed cleanly.
        inv2 = owner_client.post(
            memb_list_url,
            {"email": "stranger@example.com", "role_code": "product_manager", "status": "invited"},
            format="json",
        )
        self.assertEqual(inv2.status_code, 201)
        self.assertEqual(
            stranger_client.post(
                reverse(
                    "vendor-invitation-decline",
                    kwargs={"membership_uuid": inv2.json()["public_id"]},
                )
            ).status_code,
            204,
        )
        self.assertFalse(
            VendorMembership.objects.filter(public_id=inv2.json()["public_id"]).exists()
        )
