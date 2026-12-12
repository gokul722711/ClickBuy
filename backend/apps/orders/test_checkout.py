"""Tests for Phase 3 authenticated checkout, idempotency, payment simulation & concurrency."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connections
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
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
    VendorOffer,
)
from apps.orders.boundaries import build_parent_order_contract
from apps.orders.models import CheckoutStatus, CheckoutSubmission
from apps.orders.services import CheckoutServiceError, execute_checkout
from apps.vendors.models import Vendor, VendorStatus

User = get_user_model()


class CheckoutWorkflowTests(TestCase):
    """Verify auth-only checkout, address ownership, simulated payments, idempotency & handoff."""

    def setUp(self):
        self.customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)

        self.buyer = User.objects.create_user(
            email="checkoutbuyer@example.com",
            password="StrongPassword!2026",
            full_name="Checkout Buyer",
            is_email_verified=True,
        )
        CustomerProfile.objects.create(user=self.buyer)
        UserRole.objects.create(user=self.buyer, role=self.customer_role)

        self.other_user = User.objects.create_user(
            email="otheraddr@example.com",
            password="StrongPassword!2026",
            full_name="Other User",
        )
        CustomerProfile.objects.create(user=self.other_user)
        UserRole.objects.create(user=self.other_user, role=self.customer_role)

        self.buyer_address = Address.objects.create(
            user=self.buyer,
            recipient_name="Checkout Buyer",
            phone_number="+919800012345",
            line1="10 MG Road",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            country="IN",
            is_default_shipping=True,
        )
        self.other_address = Address.objects.create(
            user=self.other_user,
            recipient_name="Other User",
            phone_number="+919800054321",
            line1="22 Park St",
            city="Kolkata",
            state="West Bengal",
            postal_code="700016",
            country="IN",
        )

        self.vendor_a = Vendor.objects.create(
            name="Vendor Alpha", slug="vendor-alpha", status=VendorStatus.APPROVED
        )
        self.vendor_b = Vendor.objects.create(
            name="Vendor Beta", slug="vendor-beta", status=VendorStatus.APPROVED
        )
        self.category = Category.objects.create(
            slug="appliances", path="appliances", depth=0, name={"en": "Appliances"}
        )
        self.brand = Brand.objects.create(slug="bajaj", name={"en": "Bajaj"})

        p1 = Product.objects.create(
            category=self.category,
            brand=self.brand,
            slug="kettle",
            title={"en": "Electric Kettle"},
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
        )
        v1 = ProductVariant.objects.create(product=p1, variant_attributes={}, is_default=True)
        p2 = Product.objects.create(
            category=self.category,
            brand=self.brand,
            slug="toaster",
            title={"en": "Toaster"},
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
        )
        v2 = ProductVariant.objects.create(product=p2, variant_attributes={}, is_default=True)

        self.offer_a = VendorOffer.objects.create(
            vendor=self.vendor_a,
            product_variant=v1,
            vendor_sku="VA-KETTLE",
            price=Decimal("1200.00"),
            status=OfferStatus.ACTIVE,
            moderation_status=OfferModerationStatus.APPROVED,
        )
        self.inv_a = Inventory.objects.create(
            vendor_offer=self.offer_a, vendor=self.vendor_a, quantity_on_hand=5
        )
        self.offer_b = VendorOffer.objects.create(
            vendor=self.vendor_b,
            product_variant=v2,
            vendor_sku="VB-TOAST",
            price=Decimal("800.00"),
            status=OfferStatus.ACTIVE,
            moderation_status=OfferModerationStatus.APPROVED,
        )
        self.inv_b = Inventory.objects.create(
            vendor_offer=self.offer_b, vendor=self.vendor_b, quantity_on_hand=4
        )

        self.validate_url = reverse("checkout-validate")
        self.checkout_url = reverse("checkout-execute")

    def test_guest_checkout_blocked_and_address_isolation(self):
        guest = APIClient()
        guest.post(
            reverse("cart-item-add"),
            {"vendor_offer_public_id": str(self.offer_a.public_id), "quantity": 1},
            format="json",
        )
        self.assertEqual(
            guest.post(
                self.validate_url,
                {"shipping_address_public_id": str(self.buyer_address.public_id)},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            guest.post(
                self.checkout_url,
                {
                    "shipping_address_public_id": str(self.buyer_address.public_id),
                    "idempotency_key": "guest-blocked",
                },
                format="json",
            ).status_code,
            403,
        )

        client = APIClient()
        client.force_authenticate(user=self.buyer)
        client.post(
            reverse("cart-item-add"),
            {"vendor_offer_public_id": str(self.offer_a.public_id), "quantity": 1},
            format="json",
        )
        # Other user's address rejected
        self.assertEqual(
            client.post(
                self.validate_url,
                {"shipping_address_public_id": str(self.other_address.public_id)},
                format="json",
            ).status_code,
            404,
        )

    def test_simulated_payment_failure_releases_reservation_and_retry_succeeds_idempotently(self):
        client = APIClient()
        client.force_authenticate(user=self.buyer)
        client.post(
            reverse("cart-item-add"),
            {"vendor_offer_public_id": str(self.offer_a.public_id), "quantity": 2},
            format="json",
        )
        client.post(
            reverse("cart-item-add"),
            {"vendor_offer_public_id": str(self.offer_b.public_id), "quantity": 1},
            format="json",
        )

        # Validation summary computes authoritative totals (2*1200 + 1*800 = 3200.00)
        preview = client.post(
            self.validate_url,
            {"shipping_address_public_id": str(self.buyer_address.public_id)},
            format="json",
        )
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview.json()["total_amount"], "3200.00")
        self.assertEqual(len(preview.json()["vendor_groups"]), 2)

        # Simulated payment failure leaves stock unreserved & Cart active
        failed = client.post(
            self.checkout_url,
            {
                "shipping_address_public_id": str(self.buyer_address.public_id),
                "simulate_outcome": "fail",
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="chk-fail-1",
        )
        self.assertEqual(failed.status_code, 402)
        self.assertEqual(failed.json()["status"], CheckoutStatus.FAILED)
        self.inv_a.refresh_from_db()
        self.inv_b.refresh_from_db()
        self.assertEqual(self.inv_a.quantity_reserved, 0)
        self.assertEqual(self.inv_b.quantity_reserved, 0)
        self.assertTrue(Cart.objects.filter(user=self.buyer, status=CartStatus.ACTIVE).exists())

        # Successful multi-vendor checkout with client-tampered total ignored
        ok = client.post(
            self.checkout_url,
            {
                "shipping_address_public_id": str(self.buyer_address.public_id),
                "payment_method": "simulated_upi",
                "simulate_outcome": "succeed",
                "total_amount": "1.00",
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="chk-ok-1",
        )
        self.assertEqual(ok.status_code, 201, ok.data)
        body = ok.json()
        self.assertEqual(body["status"], CheckoutStatus.COMPLETED)
        self.assertEqual(body["total_amount"], "3200.00")
        self.assertEqual(body["payment_status"], "succeeded")
        self.assertFalse(body["idempotent_replay"])
        self.assertEqual(len(body["vendor_order_plan"]["vendor_orders"]), 2)

        # Verify Phase 4 handoff contract parses cleanly
        sub_obj = CheckoutSubmission.objects.get(public_id=body["public_id"])
        contract = build_parent_order_contract(sub_obj)
        self.assertEqual(contract.order_reference, body["order_reference"])
        self.assertEqual(len(contract.vendor_orders), 2)

        self.inv_a.refresh_from_db()
        self.inv_b.refresh_from_db()
        self.assertEqual(self.inv_a.quantity_reserved, 2)
        self.assertEqual(self.inv_b.quantity_reserved, 1)

        # Replaying same Idempotency-Key returns 200 without duplicating reservations
        replay = client.post(
            self.checkout_url,
            {
                "shipping_address_public_id": str(self.buyer_address.public_id),
                "payment_method": "simulated_upi",
                "simulate_outcome": "succeed",
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="chk-ok-1",
        )
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.json()["idempotent_replay"])
        self.assertEqual(replay.json()["order_reference"], body["order_reference"])
        self.inv_a.refresh_from_db()
        self.assertEqual(self.inv_a.quantity_reserved, 2)


class CheckoutConcurrencyTests(TransactionTestCase):
    """Verify concurrent checkouts racing on limited stock never oversell."""

    def setUp(self):
        self.customer_role, _ = Role.objects.get_or_create(
            code="registered_customer",
            defaults={"scope": RBACScope.CUSTOMER, "name": {"en": "Registered Customer"}},
        )
        self.vendor = Vendor.objects.create(
            name="Concurrent Checkout Vendor", slug="chk-conc-vendor", status=VendorStatus.APPROVED
        )
        cat = Category.objects.create(slug="conc-cat", path="conc-cat", depth=0, name={"en": "Cat"})
        brand = Brand.objects.create(slug="conc-brand", name={"en": "Brand"})
        prod = Product.objects.create(
            category=cat,
            brand=brand,
            slug="limited-item",
            title={"en": "Limited Item"},
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
        )
        var = ProductVariant.objects.create(product=prod, variant_attributes={}, is_default=True)
        self.offer = VendorOffer.objects.create(
            vendor=self.vendor,
            product_variant=var,
            vendor_sku="LIM-01",
            price=Decimal("999.00"),
            status=OfferStatus.ACTIVE,
            moderation_status=OfferModerationStatus.APPROVED,
        )
        self.inventory = Inventory.objects.create(
            vendor_offer=self.offer, vendor=self.vendor, quantity_on_hand=1
        )

        self.users_and_addrs = []
        for idx in range(2):
            u = User.objects.create_user(
                email=f"race{idx}@example.com", password="StrongPassword!2026"
            )
            CustomerProfile.objects.create(user=u)
            UserRole.objects.create(user=u, role=self.customer_role)
            addr = Address.objects.create(
                user=u,
                recipient_name=f"Race {idx}",
                phone_number="+919900000000",
                line1="1 Race St",
                city="Bengaluru",
                state="KA",
                postal_code="560001",
                country="IN",
            )
            cart = Cart.objects.create(user=u, status=CartStatus.ACTIVE)
            CartItem.objects.create(
                cart=cart,
                vendor_offer=self.offer,
                quantity=1,
                unit_price_snapshot=Decimal("999.00"),
            )
            self.users_and_addrs.append((u, addr))

    def test_concurrent_checkouts_for_last_unit_allow_only_one_winner(self):
        def run_checkout(idx):
            connections.close_all()
            u, addr = self.users_and_addrs[idx]
            try:
                execute_checkout(
                    user=u,
                    shipping_address_uuid=addr.public_id,
                    idempotency_key=f"race-key-{idx}",
                )
                return "ok"
            except CheckoutServiceError as exc:
                return exc.code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(run_checkout, range(2)))

        self.inventory.refresh_from_db()
        self.assertEqual(outcomes.count("ok"), 1, outcomes)
        self.assertEqual(outcomes.count("insufficient_stock"), 1, outcomes)
        self.assertEqual(self.inventory.quantity_reserved, 1)
        self.assertEqual(self.inventory.quantity_available, 0)
