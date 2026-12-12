"""Tests for Phase 3 shopping carts, guest sessions, drift validation, and login/register merge."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import CustomerProfile, RBACScope, Role, UserRole
from apps.cart.models import Cart, CartStatus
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
from apps.vendors.models import MembershipStatus, Vendor, VendorMembership, VendorStatus

User = get_user_model()


class ShoppingCartAndMergeTests(TestCase):
    """Verify multi-vendor guest/auth carts, server pricing, revalidation, and idempotent merge."""

    def setUp(self):
        self.customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)
        self.vendor_owner_role = Role.objects.get(code="vendor_owner", scope=RBACScope.VENDOR)

        self.customer = User.objects.create_user(
            email="cartbuyer@example.com",
            password="StrongPassword!2026",
            full_name="Cart Buyer",
            is_email_verified=True,
        )
        CustomerProfile.objects.create(user=self.customer)
        UserRole.objects.create(user=self.customer, role=self.customer_role)

        self.vendor_a = Vendor.objects.create(
            name="Kaveri Craft", slug="kaveri-craft", status=VendorStatus.APPROVED
        )
        self.vendor_b = Vendor.objects.create(
            name="Nilgiri Tea Co", slug="nilgiri-tea", status=VendorStatus.APPROVED
        )
        # Dual-role capability: customer is also vendor_owner of vendor_b
        VendorMembership.objects.create(
            user=self.customer,
            vendor=self.vendor_b,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
        )

        self.category = Category.objects.create(
            slug="home", path="home", depth=0, name={"en": "Home"}, is_active=True
        )
        self.brand = Brand.objects.create(slug="artisan", name={"en": "Artisan"})

        self.prod_1 = Product.objects.create(
            category=self.category,
            brand=self.brand,
            slug="brass-lamp",
            title={"en": "Brass Lamp"},
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
        )
        self.var_1 = ProductVariant.objects.create(
            product=self.prod_1, variant_attributes={}, is_default=True
        )

        self.prod_2 = Product.objects.create(
            category=self.category,
            brand=self.brand,
            slug="oolong-tea",
            title={"en": "Oolong Tea"},
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
        )
        self.var_2 = ProductVariant.objects.create(
            product=self.prod_2, variant_attributes={}, is_default=True
        )

        self.prod_3 = Product.objects.create(
            category=self.category,
            brand=self.brand,
            slug="linen-mat",
            title={"en": "Linen Mat"},
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
        )
        self.var_3 = ProductVariant.objects.create(
            product=self.prod_3, variant_attributes={}, is_default=True
        )

        self.offer_a = VendorOffer.objects.create(
            vendor=self.vendor_a,
            product_variant=self.var_1,
            vendor_sku="KC-LAMP-1",
            price=Decimal("500.00"),
            min_order_qty=1,
            max_order_qty=4,
            status=OfferStatus.ACTIVE,
            moderation_status=OfferModerationStatus.APPROVED,
        )
        self.inv_a = Inventory.objects.create(
            vendor_offer=self.offer_a, vendor=self.vendor_a, quantity_on_hand=5
        )

        self.offer_b = VendorOffer.objects.create(
            vendor=self.vendor_b,
            product_variant=self.var_2,
            vendor_sku="NT-TEA-1",
            price=Decimal("300.00"),
            min_order_qty=1,
            max_order_qty=10,
            status=OfferStatus.ACTIVE,
            moderation_status=OfferModerationStatus.APPROVED,
        )
        self.inv_b = Inventory.objects.create(
            vendor_offer=self.offer_b, vendor=self.vendor_b, quantity_on_hand=10
        )

        self.offer_c = VendorOffer.objects.create(
            vendor=self.vendor_a,
            product_variant=self.var_3,
            vendor_sku="KC-MAT-1",
            price=Decimal("200.00"),
            status=OfferStatus.ACTIVE,
            moderation_status=OfferModerationStatus.APPROVED,
        )
        self.inv_c = Inventory.objects.create(
            vendor_offer=self.offer_c, vendor=self.vendor_a, quantity_on_hand=10
        )

        self.cart_url = reverse("cart-detail")
        self.add_url = reverse("cart-item-add")
        self.validate_url = reverse("cart-validate")
        self.merge_url = reverse("cart-merge")

    def test_guest_session_multi_vendor_cart_server_totals_and_isolation(self):
        guest1 = APIClient()
        empty = guest1.get(self.cart_url)
        self.assertEqual(empty.status_code, 200)
        self.assertTrue(empty.json()["is_guest"])
        self.assertEqual(Cart.objects.count(), 0)

        # Client-submitted price/subtotal must be completely ignored
        res1 = guest1.post(
            self.add_url,
            {
                "vendor_offer_public_id": str(self.offer_a.public_id),
                "quantity": 2,
                "price": "1.00",
                "subtotal": "2.00",
            },
            format="json",
        )
        self.assertEqual(res1.status_code, 201, res1.data)
        self.assertEqual(res1.json()["subtotal"], "1000.00")

        res2 = guest1.post(
            self.add_url,
            {"vendor_offer_public_id": str(self.offer_b.public_id), "quantity": 1},
            format="json",
        )
        self.assertEqual(res2.status_code, 201)
        data = res2.json()
        self.assertEqual(len(data["vendor_groups"]), 2)
        self.assertEqual(data["subtotal"], "1300.00")
        self.assertEqual(data["total_quantity"], 3)
        self.assertTrue(data["is_checkout_ready"])

        # Another anonymous browser session cannot inspect or mutate guest1's item
        guest2 = APIClient()
        self.assertEqual(guest2.get(self.cart_url).json()["vendor_groups"], [])
        item_a_uuid = data["vendor_groups"][0]["items"][0]["public_id"]
        item_url = reverse("cart-item-detail", kwargs={"item_uuid": item_a_uuid})
        self.assertEqual(guest2.patch(item_url, {"quantity": 1}, format="json").status_code, 404)
        self.assertEqual(guest2.delete(item_url).status_code, 404)

        # Respects max_order_qty and stock bounds
        self.assertEqual(guest1.patch(item_url, {"quantity": 5}, format="json").status_code, 400)

    def test_cart_revalidates_price_changes_and_unavailable_offers(self):
        guest = APIClient()
        guest.post(
            self.add_url,
            {"vendor_offer_public_id": str(self.offer_a.public_id), "quantity": 2},
            format="json",
        )

        # Backend price rises + offer_c paused later
        self.offer_a.price = Decimal("550.00")
        self.offer_a.save(update_fields=["price", "updated_at"])

        refreshed = guest.get(self.cart_url).json()
        self.assertEqual(refreshed["subtotal"], "1100.00")
        self.assertEqual(refreshed["warnings"][0]["code"], "price_changed")
        self.assertEqual(refreshed["warnings"][0]["old_price"], "500.00")
        self.assertEqual(refreshed["warnings"][0]["new_price"], "550.00")

        # Offer suspended/paused blocks checkout readiness
        self.offer_a.status = OfferStatus.PAUSED
        self.offer_a.save(update_fields=["status", "updated_at"])
        invalid = guest.post(self.validate_url, {}, format="json").json()
        self.assertFalse(invalid["is_checkout_ready"])
        self.assertTrue(invalid["has_issues"])

    def test_guest_cart_idempotent_merge_on_login_and_dual_role_compatibility(self):
        # Customer already has 2 units of offer_a in their authenticated cart
        auth_client = APIClient()
        auth_client.login(email="cartbuyer@example.com", password="StrongPassword!2026")
        # Dual-role user also selects vendor portal in another tab
        auth_client.post(reverse("portal-select"), {"portal": "vendor"}, format="json")
        auth_client.post(
            self.add_url,
            {"vendor_offer_public_id": str(self.offer_a.public_id), "quantity": 2},
            format="json",
        )

        # Anonymous guest session adds 3 of offer_a (exceeds max_order_qty=4 when combined),
        # 2 of offer_b, and 1 of offer_c (later paused before login)
        guest = APIClient()
        guest.post(
            self.add_url,
            {"vendor_offer_public_id": str(self.offer_a.public_id), "quantity": 3},
            format="json",
        )
        guest.post(
            self.add_url,
            {"vendor_offer_public_id": str(self.offer_b.public_id), "quantity": 2},
            format="json",
        )
        guest.post(
            self.add_url,
            {"vendor_offer_public_id": str(self.offer_c.public_id), "quantity": 1},
            format="json",
        )

        # Pause offer_c and change price of offer_a before login
        self.offer_c.status = OfferStatus.PAUSED
        self.offer_c.save(update_fields=["status", "updated_at"])
        self.offer_a.price = Decimal("520.00")
        self.offer_a.save(update_fields=["price", "updated_at"])

        # Login inside same browser client merges guest cart cleanly
        login_res = guest.post(
            reverse("auth-login"),
            {"email": "cartbuyer@example.com", "password": "StrongPassword!2026"},
            format="json",
        )
        self.assertEqual(login_res.status_code, 200)

        merged_cart = guest.get(self.cart_url).json()
        self.assertFalse(merged_cart["is_guest"])
        items_by_sku = {
            item["vendor_sku"]: item
            for g in merged_cart["vendor_groups"]
            for item in g["items"]
        }
        # offer_a capped at max_order_qty=4 (2+3 -> 4), offer_b added (2), offer_c skipped (paused)
        self.assertEqual(items_by_sku["KC-LAMP-1"]["quantity"], 4)
        self.assertEqual(items_by_sku["KC-LAMP-1"]["unit_price"], "520.00")
        self.assertEqual(items_by_sku["NT-TEA-1"]["quantity"], 2)
        self.assertNotIn("KC-MAT-1", items_by_sku)

        # Calling /cart/merge/ again is idempotent (no duplicate additions)
        replay = guest.post(self.merge_url, {}, format="json")
        self.assertEqual(replay.status_code, 200)
        self.assertFalse(replay.json()["merged"])
        rechecked = guest.get(self.cart_url).json()
        self.assertEqual(rechecked["total_quantity"], 6)

    def test_guest_cart_merges_automatically_on_registration(self):
        guest = APIClient()
        guest.post(
            self.add_url,
            {"vendor_offer_public_id": str(self.offer_b.public_id), "quantity": 3},
            format="json",
        )

        reg_res = guest.post(
            reverse("auth-register"),
            {
                "email": "freshbuyer@example.com",
                "password": "StrongPassword!2026",
                "full_name": "Fresh Buyer",
            },
            format="json",
        )
        self.assertEqual(reg_res.status_code, 201)

        # Guest session cart marked MERGED and items live in new customer's Cart
        new_user = User.objects.get(email="freshbuyer@example.com")
        customer_cart = Cart.objects.filter(user=new_user, status=CartStatus.ACTIVE).first()
        self.assertIsNotNone(customer_cart)
        self.assertEqual(customer_cart.items.get(vendor_offer=self.offer_b).quantity, 3)

        # Subsequent login sees merged cart with zero duplicate increments
        guest.post(
            reverse("auth-login"),
            {"email": "freshbuyer@example.com", "password": "StrongPassword!2026"},
            format="json",
        )
        self.assertEqual(guest.get(self.cart_url).json()["total_quantity"], 3)
