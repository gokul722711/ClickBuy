"""Phase 4 tests for orders, sub-orders, concurrency, cancellations, returns & refunds."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Address, CustomerProfile, RBACScope, Role, UserRole
from apps.cart.models import Cart, CartItem, CartStatus
from apps.catalog.models import (
    Brand,
    Category,
    Inventory,
    ModerationStatus,
    OfferModerationStatus,
    OfferStatus,
    Product,
    ProductVariant,
    StockMovement,
    StockMovementType,
    VendorOffer,
)
from apps.orders.lifecycle import OrderServiceError
from apps.orders.models import (
    Order,
    OrderStatusHistory,
    ParentOrderStatus,
    PaymentAttempt,
    PaymentAttemptStatus,
    RefundRecord,
    RefundStatus,
    ReturnStatusHistory,
    VendorOrder,
    VendorOrderStatus,
)
from apps.orders.order_services import (
    cancel_vendor_order,
    convert_checkout_to_orders,
    create_simulated_refund,
)
from apps.orders.services import execute_checkout
from apps.vendors.models import MembershipStatus, Vendor, VendorMembership, VendorStatus
from common.models import Notification

User = get_user_model()


def _create_phase4_fixture(prefix=""):
    """Build baseline buyer, second customer, vendor A & B owners, admin, staff, and offers."""
    from apps.accounts.models import Permission

    def _ensure_role(code, scope, label, perm_codes):
        role, created = Role.objects.get_or_create(
            code=code,
            defaults={"scope": scope, "name": {"en": label}, "is_system": True},
        )
        if created or not role.permissions.exists():
            perms = []
            for p_code in perm_codes:
                p, _ = Permission.objects.get_or_create(
                    code=p_code,
                    defaults={"scope": scope, "description": p_code},
                )
                perms.append(p)
            role.permissions.add(*perms)
        return role

    customer_role = _ensure_role(
        "registered_customer",
        RBACScope.CUSTOMER,
        "Registered Customer",
        ["customer.profile.manage", "customer.cart.manage", "customer.orders.view"],
    )
    vendor_owner_role = _ensure_role(
        "vendor_owner",
        RBACScope.VENDOR,
        "Vendor Owner",
        ["vendor.profile.manage", "vendor.orders.manage", "vendor.returns.manage"],
    )
    platform_admin_role = _ensure_role(
        "super_administrator",
        RBACScope.PLATFORM,
        "Super Administrator",
        ["platform.orders.view", "platform.orders.manage", "platform.finance.view"],
    )

    buyer = User.objects.create_user(
        email=f"{prefix}buyer@example.com",
        password="StrongPassword!2026",
        full_name="Order Buyer",
        is_email_verified=True,
    )
    CustomerProfile.objects.create(user=buyer)
    UserRole.objects.create(user=buyer, role=customer_role)

    other_customer = User.objects.create_user(
        email=f"{prefix}othercust@example.com",
        password="StrongPassword!2026",
        full_name="Other Buyer",
        is_email_verified=True,
    )
    CustomerProfile.objects.create(user=other_customer)
    UserRole.objects.create(user=other_customer, role=customer_role)

    vendor_user_a = User.objects.create_user(
        email=f"{prefix}vendora@example.com",
        password="StrongPassword!2026",
        full_name="Vendor A Owner",
        is_email_verified=True,
    )
    vendor_user_b = User.objects.create_user(
        email=f"{prefix}vendorb@example.com",
        password="StrongPassword!2026",
        full_name="Vendor B Owner",
        is_email_verified=True,
    )

    admin_user = User.objects.create_user(
        email=f"{prefix}platadmin@example.com",
        password="StrongPassword!2026",
        full_name="Platform Admin",
        is_email_verified=True,
    )
    UserRole.objects.create(user=admin_user, role=platform_admin_role)

    staff_without_rbac = User.objects.create_user(
        email=f"{prefix}staffonly@example.com",
        password="StrongPassword!2026",
        full_name="Staff Only",
        is_email_verified=True,
        is_staff=True,
        is_superuser=True,
    )

    address = Address.objects.create(
        user=buyer,
        recipient_name="Order Buyer",
        phone_number="+919800012345",
        line1="42 Residency Road",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560001",
        country="IN",
        is_default_shipping=True,
    )

    vendor_a = Vendor.objects.create(
        name=f"Vendor Alpha {prefix}",
        slug=f"{prefix}vendor-alpha".strip("-"),
        status=VendorStatus.APPROVED,
    )
    vendor_b = Vendor.objects.create(
        name=f"Vendor Beta {prefix}",
        slug=f"{prefix}vendor-beta".strip("-"),
        status=VendorStatus.APPROVED,
    )
    VendorMembership.objects.create(
        vendor=vendor_a, user=vendor_user_a, role=vendor_owner_role, status=MembershipStatus.ACTIVE
    )
    VendorMembership.objects.create(
        vendor=vendor_b, user=vendor_user_b, role=vendor_owner_role, status=MembershipStatus.ACTIVE
    )

    category = Category.objects.create(
        slug=f"{prefix}elec".strip("-"),
        path=f"{prefix}elec".strip("-"),
        depth=0,
        name={"en": "Electronics"},
    )
    brand = Brand.objects.create(slug=f"{prefix}clickbrand".strip("-"), name={"en": "ClickBrand"})

    p1 = Product.objects.create(
        category=category,
        brand=brand,
        slug=f"{prefix}headphones".strip("-"),
        title={"en": "Studio Headphones"},
        moderation_status=ModerationStatus.APPROVED,
        is_active=True,
    )
    p2 = Product.objects.create(
        category=category,
        brand=brand,
        slug=f"{prefix}usb-hub".strip("-"),
        title={"en": "USB-C Hub"},
        moderation_status=ModerationStatus.APPROVED,
        is_active=True,
    )
    v1 = ProductVariant.objects.create(product=p1, variant_attributes={}, is_default=True)
    v2 = ProductVariant.objects.create(product=p2, variant_attributes={}, is_default=True)

    offer_a = VendorOffer.objects.create(
        vendor=vendor_a,
        product_variant=v1,
        vendor_sku=f"{prefix}SKU-A1",
        price=Decimal("1200.00"),
        status=OfferStatus.ACTIVE,
        moderation_status=OfferModerationStatus.APPROVED,
    )
    offer_b = VendorOffer.objects.create(
        vendor=vendor_b,
        product_variant=v2,
        vendor_sku=f"{prefix}SKU-B1",
        price=Decimal("450.00"),
        status=OfferStatus.ACTIVE,
        moderation_status=OfferModerationStatus.APPROVED,
    )
    inv_a = Inventory.objects.create(
        vendor_offer=offer_a, vendor=vendor_a, quantity_on_hand=10, quantity_reserved=0
    )
    inv_b = Inventory.objects.create(
        vendor_offer=offer_b, vendor=vendor_b, quantity_on_hand=8, quantity_reserved=0
    )

    return {
        "buyer": buyer,
        "other_customer": other_customer,
        "vendor_user_a": vendor_user_a,
        "vendor_user_b": vendor_user_b,
        "admin_user": admin_user,
        "staff_without_rbac": staff_without_rbac,
        "address": address,
        "vendor_a": vendor_a,
        "vendor_b": vendor_b,
        "product_a": p1,
        "offer_a": offer_a,
        "offer_b": offer_b,
        "inv_a": inv_a,
        "inv_b": inv_b,
    }


def _place_multi_vendor_order(fix, *, qty_a=2, qty_b=1, outcome="succeed", key="ord-1"):
    cart = Cart.objects.create(user=fix["buyer"], status=CartStatus.ACTIVE)
    CartItem.objects.create(
        cart=cart,
        vendor_offer=fix["offer_a"],
        quantity=qty_a,
        unit_price_snapshot=fix["offer_a"].price,
    )
    CartItem.objects.create(
        cart=cart,
        vendor_offer=fix["offer_b"],
        quantity=qty_b,
        unit_price_snapshot=fix["offer_b"].price,
    )
    submission, _ = execute_checkout(
        user=fix["buyer"],
        shipping_address_uuid=fix["address"].public_id,
        idempotency_key=key,
        simulate_outcome=outcome,
    )
    return submission.order


class OrderLifecycleTests(TestCase):
    """Verify snapshots, state transitions, cancellations, returns, refunds & isolation."""

    def setUp(self):
        self.fix = _create_phase4_fixture("lt-")

    def _client(self, user=None):
        client = APIClient()
        if user is not None:
            client.force_authenticate(user=user)
        return client

    def test_multi_vendor_conversion_snapshots_history_and_notifications(self):
        order = _place_multi_vendor_order(self.fix, qty_a=2, qty_b=1, key="snap-1")

        self.assertEqual(order.status, ParentOrderStatus.CONFIRMED)
        self.assertEqual(order.payment_status, "succeeded")
        self.assertEqual(order.total_amount, Decimal("2850.00"))
        self.assertEqual(order.vendor_orders.count(), 2)
        self.assertEqual(
            PaymentAttempt.objects.filter(
                order=order, status=PaymentAttemptStatus.SUCCEEDED
            ).count(),
            1,
        )
        self.assertEqual(OrderStatusHistory.objects.filter(parent_order=order).count(), 3)

        # Mutate live catalogue offer & product after purchase — historical snapshots stay intact.
        self.fix["offer_a"].price = Decimal("9999.00")
        self.fix["offer_a"].save()
        self.fix["product_a"].title = {"en": "Renamed Product"}
        self.fix["product_a"].save()

        client = self._client(self.fix["buyer"])
        resp = client.get(reverse("customer-order-detail", kwargs={"order_uuid": order.public_id}))
        self.assertEqual(resp.status_code, 200)
        vo_a_data = next(
            vo
            for vo in resp.data["vendor_orders"]
            if vo["vendor_public_id"] == str(self.fix["vendor_a"].public_id)
        )
        self.assertEqual(vo_a_data["items"][0]["unit_price"], "1200.00")
        self.assertEqual(vo_a_data["items"][0]["product_title_snapshot"], "Studio Headphones")

        # Customer and vendor notifications recorded.
        self.assertTrue(
            Notification.objects.filter(
                user=self.fix["buyer"], notification_type="order.created"
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                user=self.fix["vendor_user_a"], notification_type="vendor.order.created"
            ).exists()
        )

        # History immutability guard.
        hist = OrderStatusHistory.objects.filter(parent_order=order).first()
        hist.reason = "Tampered"
        with self.assertRaises(ValidationError):
            hist.save()

    def test_pending_payment_blocks_fulfillment_and_idempotent_retry_confirms_order(self):
        order = _place_multi_vendor_order(
            self.fix, qty_a=1, qty_b=1, outcome="pending", key="pend-1"
        )
        self.assertEqual(order.status, ParentOrderStatus.PENDING_CONFIRMATION)
        vo_a = order.vendor_orders.get(vendor=self.fix["vendor_a"])
        self.assertEqual(vo_a.status, VendorOrderStatus.PENDING_CONFIRMATION)

        v_client = self._client(self.fix["vendor_user_a"])
        blocked = v_client.post(
            reverse(
                "vendor-order-transition",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "vendor_order_uuid": vo_a.public_id,
                },
            ),
            data={"status": "processing"},
            format="json",
        )
        self.assertEqual(blocked.status_code, 409)

        c_client = self._client(self.fix["buyer"])
        retry_url = reverse("customer-order-payment-retry", kwargs={"order_uuid": order.public_id})
        fail_resp = c_client.post(
            retry_url,
            data={"simulate_outcome": "fail"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="retry-fail-1",
        )
        self.assertEqual(fail_resp.status_code, 402)
        self.assertEqual(fail_resp.data["order_status"], ParentOrderStatus.PENDING_CONFIRMATION)

        ok_resp = c_client.post(
            retry_url,
            data={"simulate_outcome": "succeed"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="retry-ok-1",
        )
        self.assertEqual(ok_resp.status_code, 201)
        self.assertEqual(ok_resp.data["payment_status"], "succeeded")
        self.assertEqual(ok_resp.data["order_status"], ParentOrderStatus.CONFIRMED)

        replay = c_client.post(
            retry_url,
            data={"simulate_outcome": "succeed"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="retry-ok-1",
        )
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.data["idempotent_replay"])

    def test_partial_fulfillment_transitions_and_backward_guard(self):
        order = _place_multi_vendor_order(self.fix, qty_a=1, qty_b=1, key="fulfill-1")
        vo_a = order.vendor_orders.get(vendor=self.fix["vendor_a"])
        vo_b = order.vendor_orders.get(vendor=self.fix["vendor_b"])
        va_client = self._client(self.fix["vendor_user_a"])
        vb_client = self._client(self.fix["vendor_user_b"])

        # Vendor A processing -> packed -> shipped -> delivered.
        t_url = reverse(
            "vendor-order-transition",
            kwargs={
                "vendor_uuid": self.fix["vendor_a"].public_id,
                "vendor_order_uuid": vo_a.public_id,
            },
        )
        self.assertEqual(
            va_client.post(t_url, {"status": "processing"}, format="json").status_code, 200
        )
        self.assertEqual(
            va_client.post(t_url, {"status": "packed"}, format="json").status_code, 200
        )

        ship_a = va_client.post(
            reverse(
                "vendor-order-shipment-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "vendor_order_uuid": vo_a.public_id,
                },
            ),
            {"carrier_name": "Delhivery", "tracking_number": "DLV-1001"},
            format="json",
        )
        self.assertEqual(ship_a.status_code, 201)
        order.refresh_from_db()
        self.assertEqual(order.status, ParentOrderStatus.PARTIALLY_SHIPPED)

        evt_a = va_client.post(
            reverse(
                "vendor-shipment-event-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "shipment_uuid": ship_a.data["public_id"],
                },
            ),
            {"status": "delivered", "location": "Bengaluru"},
            format="json",
        )
        self.assertEqual(evt_a.status_code, 201)
        order.refresh_from_db()
        self.assertEqual(order.status, ParentOrderStatus.PARTIALLY_DELIVERED)

        # Backward transition (delivered -> processing) must fail with 409.
        self.assertEqual(
            va_client.post(t_url, {"status": "processing"}, format="json").status_code, 409
        )

        # Vendor B ships and delivers -> Parent Order becomes DELIVERED.
        ship_b = vb_client.post(
            reverse(
                "vendor-order-shipment-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_b"].public_id,
                    "vendor_order_uuid": vo_b.public_id,
                },
            ),
            {"carrier_name": "BlueDart", "tracking_number": "BD-2002"},
            format="json",
        )
        self.assertEqual(ship_b.status_code, 201)
        vb_client.post(
            reverse(
                "vendor-shipment-event-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_b"].public_id,
                    "shipment_uuid": ship_b.data["public_id"],
                },
            ),
            {"status": "delivered"},
            format="json",
        )
        order.refresh_from_db()
        self.assertEqual(order.status, ParentOrderStatus.DELIVERED)

    def test_cancellations_release_reserved_inventory_and_block_post_dispatch(self):
        order = _place_multi_vendor_order(self.fix, qty_a=2, qty_b=1, key="can-1")
        vo_a = order.vendor_orders.get(vendor=self.fix["vendor_a"])
        vo_b = order.vendor_orders.get(vendor=self.fix["vendor_b"])

        self.fix["inv_a"].refresh_from_db()
        self.assertEqual(self.fix["inv_a"].quantity_reserved, 2)

        # Customer cancels sub-order A pre-dispatch -> reserved qty returns to 0.
        c_client = self._client(self.fix["buyer"])
        resp_a = c_client.post(
            reverse("customer-vendor-order-cancel", kwargs={"vendor_order_uuid": vo_a.public_id}),
            {"reason": "Ordered by mistake"},
            format="json",
        )
        self.assertEqual(resp_a.status_code, 200)
        self.fix["inv_a"].refresh_from_db()
        self.assertEqual(self.fix["inv_a"].quantity_reserved, 0)
        self.assertEqual(self.fix["inv_a"].quantity_on_hand, 10)
        self.assertTrue(
            StockMovement.objects.filter(
                inventory=self.fix["inv_a"], movement_type=StockMovementType.RELEASE
            ).exists()
        )

        # Vendor B ships sub-order B -> post-dispatch cancellation must be blocked (409).
        vb_client = self._client(self.fix["vendor_user_b"])
        vb_client.post(
            reverse(
                "vendor-order-shipment-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_b"].public_id,
                    "vendor_order_uuid": vo_b.public_id,
                },
            ),
            {"carrier_name": "DTDC", "tracking_number": "DTDC-99"},
            format="json",
        )
        blocked_cancel = c_client.post(
            reverse("customer-vendor-order-cancel", kwargs={"vendor_order_uuid": vo_b.public_id}),
            {"reason": "Too late"},
            format="json",
        )
        self.assertEqual(blocked_cancel.status_code, 409)
        self.assertEqual(
            c_client.post(
                reverse("customer-order-cancel", kwargs={"order_uuid": order.public_id}),
                {"reason": "Try full cancel"},
                format="json",
            ).status_code,
            409,
        )

    def test_partial_returns_restock_window_and_admin_idempotent_refunds(self):
        order = _place_multi_vendor_order(self.fix, qty_a=2, qty_b=1, key="ret-1")
        vo_a = order.vendor_orders.get(vendor=self.fix["vendor_a"])
        oi_a = vo_a.items.get()

        # Dispatch & deliver Vendor A sub-order (commits 2 units -> on_hand drops 10 -> 8).
        va_client = self._client(self.fix["vendor_user_a"])
        ship_a = va_client.post(
            reverse(
                "vendor-order-shipment-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "vendor_order_uuid": vo_a.public_id,
                },
            ),
            {"carrier_name": "Delhivery", "tracking_number": "DLV-RET-1"},
            format="json",
        )
        va_client.post(
            reverse(
                "vendor-shipment-event-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "shipment_uuid": ship_a.data["public_id"],
                },
            ),
            {"status": "delivered"},
            format="json",
        )
        self.fix["inv_a"].refresh_from_db()
        self.assertEqual(self.fix["inv_a"].quantity_on_hand, 8)
        self.assertEqual(self.fix["inv_a"].quantity_reserved, 0)

        # Partial return (1 of 2 units).
        c_client = self._client(self.fix["buyer"])
        ret_url = reverse(
            "customer-vendor-order-return-create", kwargs={"vendor_order_uuid": vo_a.public_id}
        )
        ret_1 = c_client.post(
            ret_url,
            {
                "reason": "One unit damaged",
                "items": [{"order_item_public_id": str(oi_a.public_id), "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(ret_1.status_code, 201)

        # Over-return (trying 2 when only 1 left returnable) fails 409.
        ret_over = c_client.post(
            ret_url,
            {
                "reason": "Over claim",
                "items": [{"order_item_public_id": str(oi_a.public_id), "quantity": 2}],
            },
            format="json",
        )
        self.assertEqual(ret_over.status_code, 409)

        # Vendor approves & marks returned -> restocks 1 unit (8 -> 9).
        rr_uuid = ret_1.data["public_id"]
        self.assertEqual(
            va_client.post(
                reverse(
                    "vendor-return-decision",
                    kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "return_uuid": rr_uuid},
                ),
                {"decision": "approve", "restock_on_receive": True},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(
            va_client.post(
                reverse(
                    "vendor-return-receive",
                    kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "return_uuid": rr_uuid},
                ),
                {"note": "Checked good"},
                format="json",
            ).status_code,
            200,
        )
        self.fix["inv_a"].refresh_from_db()
        self.assertEqual(self.fix["inv_a"].quantity_on_hand, 9)
        self.assertTrue(
            StockMovement.objects.filter(
                inventory=self.fix["inv_a"], movement_type=StockMovementType.RETURN_RESTOCK
            ).exists()
        )

        # Only platform admin with RBAC can refund (customer and plain is_staff fail 403).
        refund_url = reverse(
            "admin-vendor-order-refund-create", kwargs={"vendor_order_uuid": vo_a.public_id}
        )
        self.assertEqual(
            c_client.post(
                refund_url, {"amount": "1200.00"}, format="json", HTTP_IDEMPOTENCY_KEY="rf-deny"
            ).status_code,
            403,
        )
        staff_client = self._client(self.fix["staff_without_rbac"])
        self.assertEqual(
            staff_client.post(
                refund_url, {"amount": "1200.00"}, format="json", HTTP_IDEMPOTENCY_KEY="rf-staff"
            ).status_code,
            403,
        )

        adm_client = self._client(self.fix["admin_user"])
        rf_resp = adm_client.post(
            refund_url,
            {"return_public_id": rr_uuid},
            format="json",
            HTTP_IDEMPOTENCY_KEY="rf-partial-1",
        )
        self.assertEqual(rf_resp.status_code, 201)
        self.assertEqual(rf_resp.data["amount"], "1200.00")
        self.assertEqual(rf_resp.data["status"], RefundStatus.SUCCEEDED)

        # Idempotent replay returns 200 and does NOT double-credit.
        rf_replay = adm_client.post(
            refund_url,
            {"return_public_id": rr_uuid},
            format="json",
            HTTP_IDEMPOTENCY_KEY="rf-partial-1",
        )
        self.assertEqual(rf_replay.status_code, 200)
        self.assertTrue(rf_replay.data["idempotent_replay"])
        vo_a.refresh_from_db()
        self.assertEqual(vo_a.refunded_amount, Decimal("1200.00"))

        # ReturnStatusHistory immutability check.
        r_hist = ReturnStatusHistory.objects.filter(return_request__public_id=rr_uuid).first()
        r_hist.note = "Tamper"
        with self.assertRaises(ValidationError):
            r_hist.save()

    @override_settings(CLICKBUY_DEFAULT_RETURN_WINDOW_DAYS=7)
    def test_expired_return_window_rejected(self):
        order = _place_multi_vendor_order(self.fix, qty_a=1, qty_b=1, key="win-1")
        vo_a = order.vendor_orders.get(vendor=self.fix["vendor_a"])
        oi_a = vo_a.items.get()
        vo_a.status = VendorOrderStatus.DELIVERED
        vo_a.delivered_at = timezone.now() - timedelta(days=10)
        vo_a.save()

        c_client = self._client(self.fix["buyer"])
        resp = c_client.post(
            reverse(
                "customer-vendor-order-return-create", kwargs={"vendor_order_uuid": vo_a.public_id}
            ),
            {
                "reason": "Too late",
                "items": [{"order_item_public_id": str(oi_a.public_id), "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 409)

    def test_r08_cross_vendor_and_cross_customer_isolation(self):
        order = _place_multi_vendor_order(self.fix, qty_a=1, qty_b=1, key="iso-1")
        vo_a = order.vendor_orders.get(vendor=self.fix["vendor_a"])

        # Customer B cannot access or cancel Customer A's order.
        other_client = self._client(self.fix["other_customer"])
        self.assertEqual(
            other_client.get(
                reverse("customer-order-detail", kwargs={"order_uuid": order.public_id})
            ).status_code,
            404,
        )
        self.assertEqual(
            other_client.post(
                reverse("customer-order-cancel", kwargs={"order_uuid": order.public_id}),
                {"reason": "Hijack"},
                format="json",
            ).status_code,
            404,
        )

        # Vendor B cannot read or mutate Vendor A's sub-order on either route.
        vb_client = self._client(self.fix["vendor_user_b"])
        self.assertEqual(
            vb_client.get(
                reverse(
                    "vendor-order-detail",
                    kwargs={
                        "vendor_uuid": self.fix["vendor_b"].public_id,
                        "vendor_order_uuid": vo_a.public_id,
                    },
                )
            ).status_code,
            404,
        )
        self.assertEqual(
            vb_client.get(
                reverse(
                    "vendor-order-detail",
                    kwargs={
                        "vendor_uuid": self.fix["vendor_a"].public_id,
                        "vendor_order_uuid": vo_a.public_id,
                    },
                )
            ).status_code,
            403,
        )

    def test_restock_before_refund_sequential_partial_returns_and_mixed_parent_sync(self):
        order = _place_multi_vendor_order(self.fix, qty_a=2, qty_b=1, key="seq-ret-1")
        vo_a = order.vendor_orders.get(vendor=self.fix["vendor_a"])
        vo_b = order.vendor_orders.get(vendor=self.fix["vendor_b"])
        oi_a = vo_a.items.get()

        va_client = self._client(self.fix["vendor_user_a"])
        vb_client = self._client(self.fix["vendor_user_b"])
        c_client = self._client(self.fix["buyer"])
        adm_client = self._client(self.fix["admin_user"])

        # Vendor A ships & delivers; Vendor B cancels and is refunded (mixed DELIVERED/REFUNDED).
        ship_a = va_client.post(
            reverse(
                "vendor-order-shipment-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "vendor_order_uuid": vo_a.public_id,
                },
            ),
            {"carrier_name": "Delhivery", "tracking_number": "DLV-SEQ-1"},
            format="json",
        )
        va_client.post(
            reverse(
                "vendor-shipment-event-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "shipment_uuid": ship_a.data["public_id"],
                },
            ),
            {"status": "delivered"},
            format="json",
        )
        vb_client.post(
            reverse(
                "vendor-order-cancel",
                kwargs={
                    "vendor_uuid": self.fix["vendor_b"].public_id,
                    "vendor_order_uuid": vo_b.public_id,
                },
            ),
            {"reason": "Out of stock"},
            format="json",
        )
        order.refresh_from_db()
        self.assertEqual(order.status, ParentOrderStatus.DELIVERED)

        # Admin refunds cancelled VO B -> parent Order stays DELIVERED (does not regress).
        rf_b = adm_client.post(
            reverse(
                "admin-vendor-order-refund-create", kwargs={"vendor_order_uuid": vo_b.public_id}
            ),
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="rf-b-cancel",
        )
        self.assertEqual(rf_b.status_code, 201)
        order.refresh_from_db()
        self.assertEqual(order.status, ParentOrderStatus.DELIVERED)

        # Partial return RR1 (qty 1 of 2), approved with restock_on_receive=True:
        # Admin refund BEFORE physical receipt/restock must fail (409 return_not_received_yet).
        ret_url = reverse(
            "customer-vendor-order-return-create", kwargs={"vendor_order_uuid": vo_a.public_id}
        )
        rr1 = c_client.post(
            ret_url,
            {
                "reason": "First partial item return",
                "items": [{"order_item_public_id": str(oi_a.public_id), "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(rr1.status_code, 201)
        rr1_id = rr1.data["public_id"]

        va_client.post(
            reverse(
                "vendor-return-decision",
                kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "return_uuid": rr1_id},
            ),
            {"decision": "approve", "restock_on_receive": True},
            format="json",
        )
        rf_url_a = reverse(
            "admin-vendor-order-refund-create", kwargs={"vendor_order_uuid": vo_a.public_id}
        )
        early_rf = adm_client.post(
            rf_url_a,
            {"return_public_id": rr1_id},
            format="json",
            HTTP_IDEMPOTENCY_KEY="rf-early-fail",
        )
        self.assertEqual(early_rf.status_code, 409)

        # Negative/zero amount rejected cleanly at serializer boundary (400).
        self.assertEqual(
            adm_client.post(
                rf_url_a,
                {"amount": "0.00"},
                format="json",
                HTTP_IDEMPOTENCY_KEY="rf-zero",
            ).status_code,
            400,
        )

        # Mark RR1 received -> restocks 1 unit -> partial refund RR1 succeeds.
        va_client.post(
            reverse(
                "vendor-return-receive",
                kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "return_uuid": rr1_id},
            ),
            {"note": "Unit 1 restocked"},
            format="json",
        )
        rf_a1 = adm_client.post(
            rf_url_a,
            {"return_public_id": rr1_id},
            format="json",
            HTTP_IDEMPOTENCY_KEY="rf-a1",
        )
        self.assertEqual(rf_a1.status_code, 201)
        vo_a.refresh_from_db()
        self.assertEqual(vo_a.status, VendorOrderStatus.RETURNED)

        # Sequential partial return RR2 for remaining qty 1 must succeed and finalize VO_A + Order!
        rr2 = c_client.post(
            ret_url,
            {
                "reason": "Second partial item return",
                "items": [{"order_item_public_id": str(oi_a.public_id), "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(rr2.status_code, 201)
        rr2_id = rr2.data["public_id"]
        va_client.post(
            reverse(
                "vendor-return-decision",
                kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "return_uuid": rr2_id},
            ),
            {"decision": "approve", "restock_on_receive": True},
            format="json",
        )
        va_client.post(
            reverse(
                "vendor-return-receive",
                kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "return_uuid": rr2_id},
            ),
            {"note": "Unit 2 restocked"},
            format="json",
        )
        rf_a2 = adm_client.post(
            rf_url_a,
            {"return_public_id": rr2_id},
            format="json",
            HTTP_IDEMPOTENCY_KEY="rf-a2",
        )
        self.assertEqual(rf_a2.status_code, 201)
        vo_a.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(vo_a.status, VendorOrderStatus.REFUNDED)
        self.assertEqual(order.status, ParentOrderStatus.REFUNDED)
        self.assertEqual(vo_a.refunded_amount, Decimal("2400.00"))


class OrderConversionConcurrencyTests(TransactionTestCase):
    """Verify PostgreSQL select_for_update prevents duplicate orders on concurrent conversion."""

    def test_concurrent_convert_checkout_creates_single_parent_order(self):
        fix = _create_phase4_fixture("cc-")
        order = _place_multi_vendor_order(fix, qty_a=1, qty_b=1, key="cc-key-1")
        submission = order.checkout_submission

        # Delete persisted Order temporarily to race conversion across 2 threads.
        order.delete()

        def run_convert():
            connections.close_all()
            try:
                persisted, _created = convert_checkout_to_orders(submission, actor=fix["buyer"])
                return str(persisted.public_id)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            ids = list(pool.map(lambda _: run_convert(), range(2)))

        self.assertEqual(len(set(ids)), 1)
        self.assertEqual(Order.objects.filter(checkout_submission=submission).count(), 1)
        self.assertEqual(
            VendorOrder.objects.filter(parent_order__checkout_submission=submission).count(), 2
        )

    def test_concurrent_cancellations_and_concurrent_refunds_enforce_exact_once(self):
        fix = _create_phase4_fixture("cr-")
        order = _place_multi_vendor_order(fix, qty_a=2, qty_b=1, key="cr-key-1")
        vo_a = order.vendor_orders.get(vendor=fix["vendor_a"])
        vo_b = order.vendor_orders.get(vendor=fix["vendor_b"])

        # Race two concurrent cancellations on VO_A -> 1 succeeds, 1 fails 409, reserved == 0.
        def run_cancel(idx):
            connections.close_all()
            try:
                cancel_vendor_order(
                    actor=fix["buyer"],
                    actor_role="customer",
                    vendor_order_uuid=vo_a.public_id,
                    reason=f"Race cancel {idx}",
                )
                return "ok"
            except OrderServiceError as exc:
                return exc.code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            cancel_outcomes = list(pool.map(run_cancel, range(2)))

        self.assertEqual(sorted(cancel_outcomes), ["cancellation_not_allowed", "ok"])
        fix["inv_a"].refresh_from_db()
        self.assertEqual(fix["inv_a"].quantity_reserved, 0)
        self.assertEqual(fix["inv_a"].quantity_on_hand, 10)

        # Race two concurrent full refunds with distinct keys on VO_A -> 1 wins, 1 blocked.
        def run_refund(idx):
            connections.close_all()
            try:
                create_simulated_refund(
                    admin_user=fix["admin_user"],
                    vendor_order_uuid=vo_a.public_id,
                    idempotency_key=f"race-rf-{idx}",
                )
                return "ok"
            except OrderServiceError as exc:
                return exc.code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            refund_outcomes = list(pool.map(run_refund, range(2)))

        self.assertEqual(sorted(refund_outcomes), ["already_fully_refunded", "ok"])
        vo_a.refresh_from_db()
        vo_b.refresh_from_db()
        self.assertEqual(vo_a.refunded_amount, Decimal("2400.00"))
        self.assertEqual(vo_b.refunded_amount, Decimal("0.00"))
        self.assertEqual(
            RefundRecord.objects.filter(vendor_order=vo_a, status=RefundStatus.SUCCEEDED).count(),
            1,
        )
