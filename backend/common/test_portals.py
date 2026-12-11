"""Isolated tests for Task 3D centralized portal context, vendor switching, and RBAC."""

import uuid

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView

from apps.accounts.models import CustomerProfile, RBACScope, Role, UserRole
from apps.vendors.models import (
    ApplicationStatus,
    MembershipStatus,
    Vendor,
    VendorApplication,
    VendorMembership,
    VendorStatus,
)
from apps.vendors.services import approve_vendor_application
from common.permissions import (
    PORTAL_SESSION_KEY,
    HasPlatformPermission,
    IsCustomerUser,
    IsVendorMemberWithPermission,
    get_active_vendor_membership,
    has_customer_permission,
    has_platform_permission,
    has_vendor_permission,
)

User = get_user_model()


class _DummyVendorOrdersView(APIView):
    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"

    def get(self, request):
        return Response({"vendor_slug": request.vendor.slug})


class _DummyCustomerCheckoutView(APIView):
    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.cart.manage"

    def get(self, request):
        return Response({"ok": True})


class PortalAuthorizationTests(TestCase):
    """Verify portal discovery, server-side session context, RBAC, and CSRF controls."""

    def setUp(self):
        self.factory = RequestFactory()
        self.portals_url = reverse("portal-list")
        self.select_url = reverse("portal-select")
        self.current_url = reverse("portal-current")
        self.clear_url = reverse("portal-clear")
        self.vendors_url = reverse("portal-vendor-list")
        self.vendor_select_url = reverse("portal-vendor-select")

        self.customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)
        self.vendor_owner_role = Role.objects.get(code="vendor_owner", scope=RBACScope.VENDOR)
        self.order_manager_role = Role.objects.get(code="order_manager", scope=RBACScope.VENDOR)
        self.ops_admin_role = Role.objects.get(
            code="operations_administrator", scope=RBACScope.PLATFORM
        )

        self.user = User.objects.create_user(
            email="portaluser@example.com",
            password="StrongPassword!2026",
            full_name="Portal User",
            is_email_verified=True,
        )
        CustomerProfile.objects.create(user=self.user)
        UserRole.objects.create(user=self.user, role=self.customer_role)

        self.admin_user = User.objects.create_user(
            email="platformadmin@example.com",
            password="StrongPassword!2026",
            is_staff=False,
        )
        UserRole.objects.create(user=self.admin_user, role=self.ops_admin_role)

        self.other_user = User.objects.create_user(
            email="otherowner@example.com",
            password="StrongPassword!2026",
        )
        self.other_vendor = Vendor.objects.create(
            name="Other Vendor",
            slug="other-vendor",
            status=VendorStatus.APPROVED,
        )
        VendorMembership.objects.create(
            user=self.other_user,
            vendor=self.other_vendor,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
        )

    def test_portal_discovery_before_and_after_vendor_approval(self):
        client = APIClient()
        self.assertEqual(client.get(self.portals_url).status_code, 403)

        client.force_authenticate(user=self.user)
        # Pending vendor application must NOT grant vendor portal access
        app = VendorApplication.objects.create(
            applicant=self.user,
            legal_name="Sunrise Goods Pvt Ltd",
            store_name="Sunrise Goods",
            status=ApplicationStatus.SUBMITTED,
        )
        before_res = client.get(self.portals_url)
        self.assertEqual(before_res.status_code, 200)
        portal_names = [p["portal"] for p in before_res.json()["portals"]]
        self.assertEqual(portal_names, ["customer"])
        self.assertEqual(client.get(self.vendors_url).json()["results"], [])

        # Selecting vendor portal before approval fails
        self.assertEqual(
            client.post(self.select_url, {"portal": "vendor"}, format="json").status_code, 403
        )

        # Approve application -> vendor portal becomes available alongside customer portal
        approve_vendor_application(admin_user=self.admin_user, application_uuid=app.public_id)
        after_res = client.get(self.portals_url)
        self.assertEqual(after_res.status_code, 200)
        portals = {p["portal"]: p for p in after_res.json()["portals"]}
        self.assertEqual(set(portals.keys()), {"customer", "vendor"})
        self.assertEqual(len(portals["vendor"]["vendors"]), 1)
        self.assertEqual(portals["vendor"]["vendors"][0]["slug"], "sunrise-goods")
        self.assertEqual(portals["vendor"]["vendors"][0]["role"]["code"], "vendor_owner")

    def test_multi_vendor_switching_and_isolation(self):
        v1 = Vendor.objects.create(
            name="Alpha Store", slug="alpha-store", status=VendorStatus.APPROVED
        )
        v2 = Vendor.objects.create(
            name="Beta Store", slug="beta-store", status=VendorStatus.APPROVED
        )
        VendorMembership.objects.create(
            user=self.user,
            vendor=v1,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
            is_default=True,
        )
        VendorMembership.objects.create(
            user=self.user,
            vendor=v2,
            role=self.order_manager_role,
            status=MembershipStatus.ACTIVE,
        )

        client = APIClient()
        client.force_authenticate(user=self.user)

        vendors_res = client.get(self.vendors_url)
        self.assertEqual(vendors_res.status_code, 200)
        self.assertEqual(len(vendors_res.json()["results"]), 2)

        # Select v2 explicitly via vendor_public_id
        s2 = client.post(
            self.vendor_select_url,
            {"vendor_public_id": str(v2.public_id)},
            format="json",
        )
        self.assertEqual(s2.status_code, 200)
        self.assertEqual(s2.json()["portal"], "vendor")
        self.assertEqual(s2.json()["vendor"]["public_id"], str(v2.public_id))
        self.assertEqual(s2.json()["vendor"]["role"]["code"], "order_manager")

        # Switch back to v1 via /portals/select/
        s1 = client.post(
            self.select_url,
            {"portal": "vendor", "vendor_public_id": str(v1.public_id)},
            format="json",
        )
        self.assertEqual(s1.status_code, 200)
        self.assertEqual(s1.json()["vendor"]["public_id"], str(v1.public_id))
        self.assertEqual(s1.json()["vendor"]["role"]["code"], "vendor_owner")

        # Attempt to select another user's vendor or nonexistent UUID -> identical 403 without leak
        other_try = client.post(
            self.vendor_select_url,
            {"vendor_public_id": str(self.other_vendor.public_id)},
            format="json",
        )
        missing_try = client.post(
            self.vendor_select_url,
            {"vendor_public_id": str(uuid.uuid4())},
            format="json",
        )
        self.assertEqual(other_try.status_code, 403)
        self.assertEqual(missing_try.status_code, 403)
        self.assertEqual(other_try.json(), missing_try.json())

    def test_inactive_membership_and_suspended_vendor_rejected_and_stale_session_cleared(self):
        vendor = Vendor.objects.create(
            name="Gamma Store", slug="gamma-store", status=VendorStatus.APPROVED
        )
        membership = VendorMembership.objects.create(
            user=self.user,
            vendor=vendor,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
        )

        client = APIClient()
        client.force_authenticate(user=self.user)
        self.assertEqual(
            client.post(
                self.vendor_select_url,
                {"vendor_public_id": str(vendor.public_id)},
                format="json",
            ).status_code,
            200,
        )

        # Suspend vendor -> current context must fail 403 AND clear stale session context
        vendor.status = VendorStatus.SUSPENDED
        vendor.save(update_fields=["status"])
        stale_res = client.get(self.current_url)
        self.assertEqual(stale_res.status_code, 403)
        self.assertEqual(stale_res.json()["error"]["code"], "stale_portal_context")

        # Subsequent /current/ confirms stale context was cleared
        after_clear = client.get(self.current_url)
        self.assertEqual(after_clear.status_code, 200)
        self.assertIsNone(after_clear.json()["portal"])

        # Re-approve vendor, suspend membership -> selection rejected
        vendor.status = VendorStatus.APPROVED
        vendor.save(update_fields=["status"])
        membership.status = MembershipStatus.SUSPENDED
        membership.save(update_fields=["status"])
        self.assertEqual(
            client.post(
                self.vendor_select_url,
                {"vendor_public_id": str(vendor.public_id)},
                format="json",
            ).status_code,
            403,
        )

    def test_vendor_permissions_and_isolation_from_platform_permissions(self):
        vendor = Vendor.objects.create(
            name="Delta Store", slug="delta-store", status=VendorStatus.APPROVED
        )
        VendorMembership.objects.create(
            user=self.user,
            vendor=vendor,
            role=self.order_manager_role,
            status=MembershipStatus.ACTIVE,
        )

        # Helpers check
        self.assertIsNotNone(get_active_vendor_membership(self.user, vendor.public_id))
        self.assertTrue(has_vendor_permission(self.user, vendor.public_id, "vendor.orders.manage"))
        self.assertFalse(
            has_vendor_permission(self.user, vendor.public_id, "vendor.products.manage")
        )
        self.assertFalse(
            has_vendor_permission(self.user, vendor.public_id, "platform.vendors.review")
        )
        self.assertFalse(has_platform_permission(self.user, "platform.vendors.review"))
        self.assertTrue(has_customer_permission(self.user, "customer.cart.manage"))

        # Vendor role must not allow selecting admin portal
        client = APIClient()
        client.force_authenticate(user=self.user)
        self.assertEqual(
            client.post(self.select_url, {"portal": "admin"}, format="json").status_code, 403
        )

        # DRF IsVendorMemberWithPermission enforcement on dummy view
        client.post(
            self.vendor_select_url,
            {"vendor_public_id": str(vendor.public_id)},
            format="json",
        )
        view = _DummyVendorOrdersView.as_view()
        req = self.factory.get("/dummy/")
        req.user = self.user
        req.session = client.session
        self.assertEqual(view(req).status_code, 200)

        # Mismatched X-Vendor-ID header rejected
        bad_header_req = self.factory.get(
            "/dummy/",
            HTTP_X_VENDOR_ID=str(self.other_vendor.public_id),
        )
        bad_header_req.user = self.user
        bad_header_req.session = client.session
        self.assertEqual(view(bad_header_req).status_code, 403)

    def test_platform_admin_portal_rbac_vs_is_staff_and_revoked_roles(self):
        # is_staff=True and is_superuser=True WITHOUT ClickBuy UserRole must still be denied
        staff_user = User.objects.create_user(
            email="djangoadmin@example.com",
            password="StrongPassword!2026",
            is_staff=True,
            is_superuser=True,
        )
        staff_client = APIClient()
        staff_client.force_authenticate(user=staff_user)
        self.assertEqual(
            [p["portal"] for p in staff_client.get(self.portals_url).json()["portals"]],
            [],
        )
        self.assertEqual(
            staff_client.post(self.select_url, {"portal": "admin"}, format="json").status_code,
            403,
        )

        # Platform RBAC user without is_staff IS granted admin portal access
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin_user)
        admin_portals = [
            p["portal"] for p in admin_client.get(self.portals_url).json()["portals"]
        ]
        self.assertEqual(admin_portals, ["admin"])
        sel = admin_client.post(self.select_url, {"portal": "admin"}, format="json")
        self.assertEqual(sel.status_code, 200)
        self.assertEqual(sel.json()["portal"], "admin")
        self.assertIn("platform.vendors.review", sel.json()["permissions"])

        # Revoke platform role -> stale admin session rejected & cleared
        UserRole.objects.filter(user=self.admin_user).update(is_active=False)
        stale_admin = admin_client.get(self.current_url)
        self.assertEqual(stale_admin.status_code, 403)
        self.assertEqual(admin_client.get(self.current_url).json()["portal"], None)

        # HasPlatformPermission direct check
        perm_view = type(
            "_DummyAdminView",
            (APIView,),
            {
                "permission_classes": [IsAuthenticated, HasPlatformPermission],
                "required_platform_permission": "platform.vendors.review",
                "get": lambda self, request: Response({"ok": True}),
            },
        ).as_view()
        req = self.factory.get("/dummy-admin/")
        req.user = staff_user
        self.assertEqual(perm_view(req).status_code, 403)

    def test_customer_portal_access_and_logout_clears_context_with_csrf(self):
        csrf_client = APIClient(enforce_csrf_checks=True)
        csrf_token = csrf_client.get(reverse("auth-csrf")).cookies["csrftoken"].value

        csrf_client.post(
            reverse("auth-login"),
            {"email": "portaluser@example.com", "password": "StrongPassword!2026"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        # POST without X-CSRFToken rejected
        self.assertEqual(
            csrf_client.post(self.select_url, {"portal": "customer"}, format="json").status_code,
            403,
        )

        # POST with X-CSRFToken succeeds
        rotated = csrf_client.cookies["csrftoken"].value
        select_res = csrf_client.post(
            self.select_url,
            {"portal": "customer"},
            format="json",
            HTTP_X_CSRFTOKEN=rotated,
        )
        self.assertEqual(select_res.status_code, 200)
        self.assertEqual(select_res.json()["portal"], "customer")
        self.assertIn(PORTAL_SESSION_KEY, csrf_client.session)

        # IsCustomerUser view check
        cust_req = self.factory.get("/dummy-cust/")
        cust_req.user = self.user
        self.assertEqual(_DummyCustomerCheckoutView.as_view()(cust_req).status_code, 200)

        # Clear endpoint clears context
        clear_res = csrf_client.post(self.clear_url, HTTP_X_CSRFTOKEN=rotated)
        self.assertEqual(clear_res.status_code, 200)
        self.assertIsNone(clear_res.json()["portal"])

        # Re-select, then logout -> portal context cleared completely
        csrf_client.post(
            self.select_url,
            {"portal": "customer"},
            format="json",
            HTTP_X_CSRFTOKEN=rotated,
        )
        logout_res = csrf_client.post(reverse("auth-logout"), HTTP_X_CSRFTOKEN=rotated)
        self.assertEqual(logout_res.status_code, 200)

        # Re-login starts with empty portal context
        new_csrf = csrf_client.get(reverse("auth-csrf")).cookies["csrftoken"].value
        csrf_client.post(
            reverse("auth-login"),
            {"email": "portaluser@example.com", "password": "StrongPassword!2026"},
            format="json",
            HTTP_X_CSRFTOKEN=new_csrf,
        )
        cur_res = csrf_client.get(self.current_url)
        self.assertEqual(cur_res.status_code, 200)
        self.assertIsNone(cur_res.json()["portal"])
