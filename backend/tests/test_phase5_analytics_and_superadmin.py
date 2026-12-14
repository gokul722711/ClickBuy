"""Phase 5 Batch 2 tests: vendor analytics (5.5), Super Admin (5.6) & integration (5.7)."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import RBACScope, Role, UserRole
from apps.cart.models import Cart, CartItem, CartStatus
from apps.orders.services import execute_checkout
from apps.orders.test_orders import _create_phase4_fixture, _place_multi_vendor_order
from apps.shipping.models import ShipmentStatus
from apps.vendors.models import MembershipStatus, VendorMembership, VendorStatus
from common.models import AuditLog

User = get_user_model()


class Phase5Batch2AnalyticsAndSuperAdminTests(TestCase):
    """Verify Tasks 5.5, 5.6, and 5.7 aggregation accuracy, authorization & audit immutability."""

    def setUp(self):
        self.fix = _create_phase4_fixture("p5b2-")
        self.finance_role = Role.objects.get(code="finance_staff", scope=RBACScope.VENDOR)
        self.order_role = Role.objects.get(code="order_manager", scope=RBACScope.VENDOR)
        self.product_role = Role.objects.get(code="product_manager", scope=RBACScope.VENDOR)
        self.support_admin_role = Role.objects.get(
            code="support_administrator", scope=RBACScope.PLATFORM
        )
        self.finance_admin_role = Role.objects.get(
            code="finance_administrator", scope=RBACScope.PLATFORM
        )
        self.ops_admin_role = Role.objects.get(
            code="operations_administrator", scope=RBACScope.PLATFORM
        )

        # Grant vendor_a specialized Finance, Order, and Product staff for RBAC boundary tests.
        self.va_finance_user = User.objects.create_user(
            email="vafinance@example.com",
            password="StrongPassword!2026",
            full_name="Vendor A Finance",
        )
        VendorMembership.objects.create(
            vendor=self.fix["vendor_a"],
            user=self.va_finance_user,
            role=self.finance_role,
            status=MembershipStatus.ACTIVE,
        )
        self.va_order_user = User.objects.create_user(
            email="vaorder@example.com",
            password="StrongPassword!2026",
            full_name="Vendor A Order Mgr",
        )
        VendorMembership.objects.create(
            vendor=self.fix["vendor_a"],
            user=self.va_order_user,
            role=self.order_role,
            status=MembershipStatus.ACTIVE,
        )
        self.va_product_user = User.objects.create_user(
            email="vaproduct@example.com",
            password="StrongPassword!2026",
            full_name="Vendor A Product Mgr",
        )
        VendorMembership.objects.create(
            vendor=self.fix["vendor_a"],
            user=self.va_product_user,
            role=self.product_role,
            status=MembershipStatus.ACTIVE,
        )

        self.support_admin = User.objects.create_user(
            email="supportadm@example.com",
            password="StrongPassword!2026",
            full_name="Support Admin",
        )
        UserRole.objects.create(user=self.support_admin, role=self.support_admin_role)

        self.finance_admin = User.objects.create_user(
            email="finadm@example.com",
            password="StrongPassword!2026",
            full_name="Finance Admin",
        )
        UserRole.objects.create(user=self.finance_admin, role=self.finance_admin_role)

        self.ops_admin = User.objects.create_user(
            email="opsadm@example.com",
            password="StrongPassword!2026",
            full_name="Operations Admin",
        )
        UserRole.objects.create(user=self.ops_admin, role=self.ops_admin_role)

    def _client(self, user=None):
        client = APIClient()
        if user is not None:
            client.force_authenticate(user=user)
        return client

    def _seed_multi_vendor_sales_activity(self):
        """Create 2 paid multi-vendor orders + 1 pending unpaid order, shipment & refunds."""
        # Order 1 (paid): Vendor A qty 2 (2400) + Vendor B qty 1 (450) = 2850
        o1 = _place_multi_vendor_order(self.fix, qty_a=2, qty_b=1, key="p5-o1")
        # Order 2 (paid): Vendor A qty 1 (1200) + Vendor B qty 1 (450) = 1650
        o2 = _place_multi_vendor_order(self.fix, qty_a=1, qty_b=1, key="p5-o2")

        # Order 3 (unpaid pending): Vendor A qty 1 (1200) — must NOT count as paid gross sales.
        cart3 = Cart.objects.create(user=self.fix["buyer"], status=CartStatus.ACTIVE)
        CartItem.objects.create(
            cart=cart3,
            vendor_offer=self.fix["offer_a"],
            quantity=1,
            unit_price_snapshot=self.fix["offer_a"].price,
        )
        sub3, _ = execute_checkout(
            user=self.fix["buyer"],
            shipping_address_uuid=self.fix["address"].public_id,
            idempotency_key="p5-o3-pending",
            simulate_outcome="pending",
        )
        o3 = sub3.order

        va_client = self._client(self.fix["vendor_user_a"])
        vb_client = self._client(self.fix["vendor_user_b"])
        c_client = self._client(self.fix["buyer"])
        adm_client = self._client(self.fix["admin_user"])

        vo1_a = o1.vendor_orders.get(vendor=self.fix["vendor_a"])
        vo1_b = o1.vendor_orders.get(vendor=self.fix["vendor_b"])
        vo2_b = o2.vendor_orders.get(vendor=self.fix["vendor_b"])

        # Deliver Vendor A sub-order on Order 1, partial return 1 unit (1200) + refund 1200.
        ship_a1 = va_client.post(
            reverse(
                "vendor-order-shipment-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "vendor_order_uuid": vo1_a.public_id,
                },
            ),
            {"carrier_name": "Delhivery", "tracking_number": "DLV-P5-1"},
            format="json",
        )
        va_client.post(
            reverse(
                "vendor-shipment-event-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "shipment_uuid": ship_a1.data["public_id"],
                },
            ),
            {"status": ShipmentStatus.DELIVERED},
            format="json",
        )
        oi1_a = vo1_a.items.get()
        rr = c_client.post(
            reverse(
                "customer-vendor-order-return-create",
                kwargs={"vendor_order_uuid": vo1_a.public_id},
            ),
            {
                "reason": "One unit defective",
                "items": [{"order_item_public_id": str(oi1_a.public_id), "quantity": 1}],
            },
            format="json",
        )
        rr_id = rr.data["public_id"]
        va_client.post(
            reverse(
                "vendor-return-decision",
                kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "return_uuid": rr_id},
            ),
            {"decision": "approve", "restock_on_receive": True},
            format="json",
        )
        va_client.post(
            reverse(
                "vendor-return-receive",
                kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "return_uuid": rr_id},
            ),
            {"note": "Received"},
            format="json",
        )
        adm_client.post(
            reverse(
                "admin-vendor-order-refund-create",
                kwargs={"vendor_order_uuid": vo1_a.public_id},
            ),
            {"return_public_id": rr_id},
            format="json",
            HTTP_IDEMPOTENCY_KEY="p5-rf-a1",
        )

        # Ship Vendor B sub-order 1 (in transit), cancel + refund Vendor B sub-order 2 (450).
        ship_b1 = vb_client.post(
            reverse(
                "vendor-order-shipment-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_b"].public_id,
                    "vendor_order_uuid": vo1_b.public_id,
                },
            ),
            {"carrier_name": "BlueDart", "tracking_number": "BD-P5-1"},
            format="json",
        )
        vb_client.post(
            reverse(
                "vendor-shipment-event-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_b"].public_id,
                    "shipment_uuid": ship_b1.data["public_id"],
                },
            ),
            {"status": ShipmentStatus.IN_TRANSIT},
            format="json",
        )
        vb_client.post(
            reverse(
                "vendor-order-cancel",
                kwargs={
                    "vendor_uuid": self.fix["vendor_b"].public_id,
                    "vendor_order_uuid": vo2_b.public_id,
                },
            ),
            {"reason": "Damaged in warehouse"},
            format="json",
        )
        adm_client.post(
            reverse(
                "admin-vendor-order-refund-create",
                kwargs={"vendor_order_uuid": vo2_b.public_id},
            ),
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="p5-rf-b2",
        )
        return o1, o2, o3

    def test_vendor_reports_no_double_counting_and_date_granularity(self):
        self._seed_multi_vendor_sales_activity()
        fin_client = self._client(self.va_finance_user)

        # Vendor A: 2 paid sub-orders (2400 + 1200 = 3600), 1 unpaid (1200), 1 refund (1200).
        sum_url = reverse(
            "vendor-r08-report-summary", kwargs={"vendor_uuid": self.fix["vendor_a"].public_id}
        )
        sum_res = fin_client.get(sum_url)
        self.assertEqual(sum_res.status_code, 200)
        d = sum_res.json()
        self.assertEqual(d["total_orders"], 3)
        self.assertEqual(d["total_sub_orders"], 3)
        self.assertEqual(d["paid_order_count"], 2)
        self.assertEqual(d["gross_sales"], "3600.00")
        self.assertEqual(d["refund_count"], 1)
        self.assertEqual(d["refund_totals"], "1200.00")
        self.assertEqual(d["net_sales"], "2400.00")
        self.assertEqual(d["average_order_value"], "1800.00")
        self.assertEqual(d["total_offers"], 1)

        # Sales analytics: daily / weekly / monthly + invalid granularity guard.
        sales_url = reverse(
            "vendor-r08-report-sales", kwargs={"vendor_uuid": self.fix["vendor_a"].public_id}
        )
        for gran in ("daily", "weekly", "monthly"):
            res = fin_client.get(sales_url, {"granularity": gran})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["totals"]["gross_sales"], "3600.00")
            self.assertEqual(res.json()["totals"]["net_sales"], "2400.00")
        self.assertEqual(fin_client.get(sales_url, {"granularity": "hourly"}).status_code, 400)
        self.assertEqual(
            fin_client.get(
                sales_url, {"start_date": "2027-01-01", "end_date": "2026-01-01"}
            ).status_code,
            400,
        )

        # Order analytics (vendor.orders.manage) + product best-sellers (vendor.products.manage).
        ord_client = self._client(self.va_order_user)
        ord_res = ord_client.get(
            reverse(
                "vendor-r08-report-orders",
                kwargs={"vendor_uuid": self.fix["vendor_a"].public_id},
            )
        )
        self.assertEqual(ord_res.status_code, 200)
        self.assertEqual(ord_res.json()["delivery_status_distribution"].get("delivered"), 1)
        self.assertEqual(len(ord_res.json()["recent_orders"]), 3)

        prod_client = self._client(self.va_product_user)
        prod_res = prod_client.get(
            reverse(
                "vendor-r08-report-products",
                kwargs={"vendor_uuid": self.fix["vendor_a"].public_id},
            )
        )
        self.assertEqual(prod_res.status_code, 200)
        top = prod_res.json()["best_selling_items"][0]
        self.assertEqual(top["units_sold"], 3)
        self.assertEqual(top["refunded_units"], 1)
        self.assertEqual(top["gross_revenue"], "3600.00")

        fin_res = fin_client.get(
            reverse(
                "vendor-r08-report-finance", kwargs={"vendor_uuid": self.fix["vendor_a"].public_id}
            )
        )
        self.assertEqual(fin_res.status_code, 200)
        self.assertEqual(fin_res.json()["gross_paid_amount"], "3600.00")
        self.assertEqual(fin_res.json()["refunded_amount"], "1200.00")
        self.assertEqual(fin_res.json()["net_sales"], "2400.00")
        self.assertEqual(fin_res.json()["payment_status_breakdown"]["pending"]["amount"], "1200.00")

        # Vendor B isolation: strictly reflects Vendor B metrics (450+450 = 900 gross, 450 refund).
        vb_client = self._client(self.fix["vendor_user_b"])
        vb_sum = vb_client.get(
            reverse(
                "vendor-r08-report-summary", kwargs={"vendor_uuid": self.fix["vendor_b"].public_id}
            )
        ).json()
        self.assertEqual(vb_sum["gross_sales"], "900.00")
        self.assertEqual(vb_sum["refund_totals"], "450.00")
        self.assertEqual(vb_sum["net_sales"], "450.00")

    def test_vendor_report_permissions_and_cross_vendor_isolation(self):
        va_summary = reverse(
            "vendor-r08-report-summary", kwargs={"vendor_uuid": self.fix["vendor_a"].public_id}
        )
        # Unauthenticated, customer, non-finance vendor roles, and Vendor B owner denied summary.
        self.assertEqual(self._client().get(va_summary).status_code, 403)
        self.assertEqual(self._client(self.fix["buyer"]).get(va_summary).status_code, 403)
        self.assertEqual(self._client(self.va_order_user).get(va_summary).status_code, 403)
        self.assertEqual(self._client(self.va_product_user).get(va_summary).status_code, 403)
        self.assertEqual(self._client(self.fix["vendor_user_b"]).get(va_summary).status_code, 403)

        # Finance Staff cannot read operational order/product endpoints or domain reports.
        va_orders_rpt = reverse(
            "vendor-r08-report-orders", kwargs={"vendor_uuid": self.fix["vendor_a"].public_id}
        )
        va_products_rpt = reverse(
            "vendor-r08-report-products", kwargs={"vendor_uuid": self.fix["vendor_a"].public_id}
        )
        self.assertEqual(
            self._client(self.va_finance_user)
            .get(
                reverse(
                    "vendor-order-list",
                    kwargs={"vendor_uuid": self.fix["vendor_a"].public_id},
                )
            )
            .status_code,
            403,
        )
        self.assertEqual(self._client(self.va_finance_user).get(va_orders_rpt).status_code, 403)
        self.assertEqual(self._client(self.va_finance_user).get(va_products_rpt).status_code, 403)
        self.assertEqual(self._client(self.va_order_user).get(va_products_rpt).status_code, 403)
        self.assertEqual(self._client(self.va_product_user).get(va_orders_rpt).status_code, 403)

        # Suspending Vendor A immediately blocks report access.
        self.fix["vendor_a"].status = VendorStatus.SUSPENDED
        self.fix["vendor_a"].save(update_fields=["status", "updated_at"])
        self.assertEqual(self._client(self.va_finance_user).get(va_summary).status_code, 403)

    def test_superadmin_dashboard_customers_rbac_shipments_and_audit(self):
        o1, _o2, _o3 = self._seed_multi_vendor_sales_activity()
        adm_client = self._client(self.fix["admin_user"])
        fin_adm_client = self._client(self.finance_admin)
        sup_adm_client = self._client(self.support_admin)
        staff_client = self._client(self.fix["staff_without_rbac"])
        buyer_client = self._client(self.fix["buyer"])

        # Unauthorized callers denied; specialized admin roles receive only permitted sections.
        dash_url = reverse("admin-dashboard")
        self.assertEqual(buyer_client.get(dash_url).status_code, 403)
        self.assertEqual(staff_client.get(dash_url).status_code, 403)

        fin_dash = fin_adm_client.get(dash_url)
        self.assertEqual(fin_dash.status_code, 200)
        self.assertEqual(
            set(fin_dash.json().keys()),
            {"currency", "date_range", "orders", "sales"},
        )

        sup_dash = sup_adm_client.get(dash_url)
        self.assertEqual(sup_dash.status_code, 200)
        self.assertEqual(
            set(sup_dash.json().keys()),
            {"currency", "date_range", "customers", "vendors", "orders"},
        )

        ops_dash = self._client(self.ops_admin).get(dash_url)
        self.assertEqual(ops_dash.status_code, 200)
        self.assertEqual(
            set(ops_dash.json().keys()),
            {"currency", "date_range", "vendors", "catalogue", "orders"},
        )

        dash = adm_client.get(dash_url).json()
        # Platform totals: paid Order 1 (2850) + Order 2 (1650) = 4500 gross; refunds = 1650.
        self.assertEqual(dash["customers"]["total_registered_customers"], 2)
        self.assertEqual(dash["vendors"]["approved_vendors"], 2)
        self.assertEqual(dash["orders"]["total_orders"], 3)
        self.assertEqual(dash["orders"]["paid_orders_count"], 2)
        self.assertEqual(dash["sales"]["gross_paid_sales"], "4500.00")
        self.assertEqual(dash["sales"]["refunded_amount"], "1650.00")
        self.assertEqual(dash["sales"]["net_operational_sales"], "2850.00")

        # Customer administration: search, safe detail + suspend/reactivate with audit trail.
        cust_list_url = reverse("admin-customer-list")
        self.assertEqual(buyer_client.get(cust_list_url).status_code, 403)
        c_list = sup_adm_client.get(cust_list_url, {"q": self.fix["buyer"].email})
        self.assertEqual(c_list.status_code, 200)
        self.assertEqual(c_list.json()["count"], 1)
        self.assertNotIn("password", c_list.json()["results"][0])

        cust_detail_url = reverse(
            "admin-customer-detail", kwargs={"user_uuid": self.fix["buyer"].public_id}
        )
        c_detail = sup_adm_client.get(cust_detail_url).json()
        self.assertEqual(c_detail["order_summary"]["total_orders"], 3)
        self.assertEqual(c_detail["order_summary"]["paid_orders"], 2)
        self.assertEqual(c_detail["order_summary"]["total_spent"], "4500.00")

        # Finance Admin cannot suspend customers (403); Support Admin can cleanly.
        suspend_url = reverse(
            "admin-customer-suspend", kwargs={"user_uuid": self.fix["buyer"].public_id}
        )
        self.assertEqual(
            fin_adm_client.post(suspend_url, {"reason": "No perm"}, format="json").status_code, 403
        )
        self.assertEqual(
            sup_adm_client.post(suspend_url, {"reason": ""}, format="json").status_code, 400
        )
        sus = sup_adm_client.post(suspend_url, {"reason": "Abuse report"}, format="json")
        self.assertEqual(sus.status_code, 200)
        self.assertFalse(sus.json()["is_active"])

        react = sup_adm_client.post(
            reverse("admin-customer-reactivate", kwargs={"user_uuid": self.fix["buyer"].public_id}),
            {"note": "Verified identity"},
            format="json",
        )
        self.assertEqual(react.status_code, 200)
        self.assertTrue(react.json()["is_active"])

        # RBAC user role assignment/revocation + self-demotion guard + AuditLog filtering.
        role_assign_url = reverse(
            "admin-user-role-assign", kwargs={"user_uuid": self.fix["other_customer"].public_id}
        )
        self.assertEqual(sup_adm_client.get(role_assign_url).status_code, 403)
        # Reject assigning vendor-scoped role via UserRole.
        self.assertEqual(
            adm_client.post(
                role_assign_url, {"role_code": "vendor_owner"}, format="json"
            ).status_code,
            400,
        )
        assigned = adm_client.post(
            role_assign_url, {"role_code": "operations_administrator"}, format="json"
        )
        self.assertEqual(assigned.status_code, 201)
        ops_role_uuid = assigned.json()["role_public_id"]

        # Self-demotion of super_administrator blocked.
        super_role = Role.objects.get(code="super_administrator")
        self.assertEqual(
            adm_client.delete(
                reverse(
                    "admin-user-role-revoke",
                    kwargs={
                        "user_uuid": self.fix["admin_user"].public_id,
                        "role_uuid": super_role.public_id,
                    },
                )
            ).status_code,
            400,
        )
        self.assertEqual(
            adm_client.delete(
                reverse(
                    "admin-user-role-revoke",
                    kwargs={
                        "user_uuid": self.fix["other_customer"].public_id,
                        "role_uuid": ops_role_uuid,
                    },
                )
            ).status_code,
            204,
        )

        # Vendor members, catalogue search, order search, shipments & settings admin endpoints.
        self.assertEqual(
            adm_client.get(reverse("admin-vendor-list"), {"q": "Alpha"}).json()["results"][0][
                "slug"
            ],
            self.fix["vendor_a"].slug,
        )
        self.assertGreaterEqual(
            len(
                adm_client.get(
                    reverse(
                        "admin-vendor-member-list",
                        kwargs={"vendor_uuid": self.fix["vendor_a"].public_id},
                    )
                ).json()["results"]
            ),
            2,
        )
        self.assertEqual(
            adm_client.get(
                reverse("admin-product-list-create"), {"q": "Headphones"}
            ).json()["count"],
            1,
        )
        self.assertEqual(
            adm_client.get(reverse("admin-order-list"), {"q": o1.order_number}).json()["count"], 1
        )
        self.assertEqual(
            adm_client.get(
                reverse("admin-shipment-list"), {"carrier_name": "BlueDart"}
            ).json()["count"],
            1,
        )
        settings_res = adm_client.get(reverse("admin-platform-settings"))
        self.assertEqual(settings_res.status_code, 200)
        self.assertEqual(settings_res.json()["payment_adapter"], "simulated")

        # Audit log search & immutability.
        audit_res = adm_client.get(
            reverse("admin-audit-log-list"),
            {"action": "customer.suspended", "actor_email": self.support_admin.email},
        )
        self.assertEqual(audit_res.status_code, 200)
        self.assertEqual(audit_res.json()["count"], 1)

        log_entry = AuditLog.objects.first()
        log_entry.action = "tampered"
        with self.assertRaises(ValidationError):
            log_entry.save()
