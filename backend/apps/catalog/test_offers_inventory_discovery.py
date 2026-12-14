"""Tests for Phase 2C: vendor offers, inventory ledger, low-stock alerts, moderation & discovery."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import RBACScope, Role, UserRole
from apps.catalog.models import (
    AttributeDataType,
    AttributeOption,
    Brand,
    Category,
    CategoryAttribute,
    Inventory,
    ModerationStatus,
    OfferModerationStatus,
    OfferStatus,
    Product,
    ProductVariant,
    StockMovement,
)
from apps.catalog.offer_services import (
    commit_reserved_inventory,
    release_reserved_inventory,
    reserve_inventory_batch,
)
from apps.vendors.models import MembershipStatus, Vendor, VendorMembership, VendorStatus
from common.models import Notification

User = get_user_model()


class VendorOffersInventoryAndDiscoveryTests(TestCase):
    """Verify multi-vendor offers, inventory, moderation, low-stock alerts & public filters."""

    def setUp(self):
        self.ops_role = Role.objects.get(code="operations_administrator", scope=RBACScope.PLATFORM)
        self.vendor_owner_role = Role.objects.get(code="vendor_owner", scope=RBACScope.VENDOR)
        self.product_mgr_role = Role.objects.get(code="product_manager", scope=RBACScope.VENDOR)
        self.inv_mgr_role = Role.objects.get(code="inventory_manager", scope=RBACScope.VENDOR)

        self.admin = User.objects.create_user(
            email="p2cadmin@example.com", password="StrongPassword!2026"
        )
        UserRole.objects.create(user=self.admin, role=self.ops_role)

        self.vendor_a_owner = User.objects.create_user(
            email="va_owner@example.com", password="StrongPassword!2026"
        )
        self.vendor_a_prod = User.objects.create_user(
            email="va_prod@example.com", password="StrongPassword!2026"
        )
        self.vendor_a_inv = User.objects.create_user(
            email="va_inv@example.com", password="StrongPassword!2026"
        )
        self.vendor_b_owner = User.objects.create_user(
            email="vb_owner@example.com", password="StrongPassword!2026"
        )

        self.vendor_a = Vendor.objects.create(
            name="Deccan Electronics", slug="deccan-electronics", status=VendorStatus.APPROVED
        )
        self.vendor_b = Vendor.objects.create(
            name="Malabar Tech", slug="malabar-tech", status=VendorStatus.APPROVED
        )
        VendorMembership.objects.create(
            user=self.vendor_a_owner,
            vendor=self.vendor_a,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
        )
        VendorMembership.objects.create(
            user=self.vendor_a_prod,
            vendor=self.vendor_a,
            role=self.product_mgr_role,
            status=MembershipStatus.ACTIVE,
        )
        VendorMembership.objects.create(
            user=self.vendor_a_inv,
            vendor=self.vendor_a,
            role=self.inv_mgr_role,
            status=MembershipStatus.ACTIVE,
        )
        VendorMembership.objects.create(
            user=self.vendor_b_owner,
            vendor=self.vendor_b,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
        )

        # Taxonomy + dynamic attributes
        self.electronics = Category.objects.create(
            slug="electronics", path="electronics", depth=0, name={"en": "Electronics"}
        )
        self.mobiles = Category.objects.create(
            parent=self.electronics,
            slug="mobiles",
            path="electronics/mobiles",
            depth=1,
            name={"en": "Mobiles"},
        )
        self.brand_alpha = Brand.objects.create(slug="astra", name={"en": "Astra"})
        self.ram_attr = CategoryAttribute.objects.create(
            category=self.mobiles,
            code="ram_gb",
            labels={"en": "RAM"},
            data_type=AttributeDataType.INTEGER,
            is_filterable=True,
            is_required=True,
        )
        self.fiveg_attr = CategoryAttribute.objects.create(
            category=self.mobiles,
            code="is_5g",
            labels={"en": "5G Ready"},
            data_type=AttributeDataType.BOOLEAN,
            is_filterable=True,
        )
        self.color_attr = CategoryAttribute.objects.create(
            category=self.mobiles,
            code="color",
            labels={"en": "Colour"},
            data_type=AttributeDataType.SELECT,
            is_variant_axis=True,
            is_filterable=True,
        )
        AttributeOption.objects.create(
            attribute=self.color_attr, value="midnight", labels={"en": "Midnight"}
        )
        AttributeOption.objects.create(
            attribute=self.color_attr, value="silver", labels={"en": "Silver"}
        )

        # Approved canonical products + variants + draft unapproved product
        self.phone_pro = Product.objects.create(
            category=self.mobiles,
            brand=self.brand_alpha,
            slug="astra-phone-pro",
            title={"en": "Astra Phone Pro"},
            short_description={"en": "Flagship 5G phone"},
            specifications={"ram_gb": 16, "is_5g": True},
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
        )
        self.phone_pro_midnight = ProductVariant.objects.create(
            product=self.phone_pro,
            sku_code="astra-pro-mid",
            variant_attributes={"color": "midnight"},
            is_default=True,
        )
        self.phone_lite = Product.objects.create(
            category=self.mobiles,
            brand=self.brand_alpha,
            slug="astra-phone-lite",
            title={"en": "Astra Phone Lite"},
            short_description={"en": "Budget 4G phone"},
            specifications={"ram_gb": 8, "is_5g": False},
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
        )
        self.phone_lite_silver = ProductVariant.objects.create(
            product=self.phone_lite,
            sku_code="astra-lite-sil",
            variant_attributes={"color": "silver"},
            is_default=True,
        )
        self.draft_product = Product.objects.create(
            category=self.mobiles,
            brand=self.brand_alpha,
            slug="unapproved-draft-phone",
            title={"en": "Draft Phone"},
            specifications={"ram_gb": 8},
            moderation_status=ModerationStatus.DRAFT,
            is_active=True,
        )
        self.draft_variant = ProductVariant.objects.create(
            product=self.draft_product,
            variant_attributes={"color": "silver"},
            is_default=True,
        )

    def test_multi_vendor_offers_validation_isolation_and_moderation(self):
        va_prod = APIClient()
        va_prod.force_authenticate(user=self.vendor_a_prod)
        va_offers_url = reverse(
            "vendor-offer-list-create", kwargs={"vendor_uuid": self.vendor_a.public_id}
        )

        # Reject offer against unapproved draft canonical product
        bad_prod = va_prod.post(
            va_offers_url,
            {
                "product_variant_public_id": str(self.draft_variant.public_id),
                "vendor_sku": "DE-DRAFT-1",
                "price": "19999.00",
                "status": OfferStatus.ACTIVE,
            },
            format="json",
        )
        self.assertEqual(bad_prod.status_code, 400)

        # Reject invalid commercial prices (price <= 0 or compare_at_price < price)
        bad_price = va_prod.post(
            va_offers_url,
            {
                "product_variant_public_id": str(self.phone_pro_midnight.public_id),
                "vendor_sku": "DE-PRO-1",
                "price": "40000.00",
                "compare_at_price": "35000.00",
            },
            format="json",
        )
        self.assertEqual(bad_price.status_code, 400)

        # Vendor A attaches active offer with initial stock
        offer_a_res = va_prod.post(
            va_offers_url,
            {
                "product_variant_public_id": str(self.phone_pro_midnight.public_id),
                "vendor_sku": "SKU-SHARED-001",
                "price": "45000.00",
                "compare_at_price": "49999.00",
                "status": OfferStatus.ACTIVE,
                "initial_quantity": 12,
                "low_stock_threshold": 5,
            },
            format="json",
        )
        self.assertEqual(offer_a_res.status_code, 201, offer_a_res.data)
        offer_a_uuid = offer_a_res.json()["public_id"]

        # Duplicate vendor SKU or duplicate variant offer rejected for Vendor A
        self.assertEqual(
            va_prod.post(
                va_offers_url,
                {
                    "product_variant_public_id": str(self.phone_lite_silver.public_id),
                    "vendor_sku": "SKU-SHARED-001",
                    "price": "15000.00",
                },
                format="json",
            ).status_code,
            409,
        )
        self.assertEqual(
            va_prod.post(
                va_offers_url,
                {
                    "product_variant_public_id": str(self.phone_pro_midnight.public_id),
                    "vendor_sku": "SKU-DIFFERENT-002",
                    "price": "44000.00",
                },
                format="json",
            ).status_code,
            409,
        )

        # Vendor B CAN offer the exact same variant at a lower price (even with same SKU code!)
        vb_client = APIClient()
        vb_client.force_authenticate(user=self.vendor_b_owner)
        offer_b_res = vb_client.post(
            reverse("vendor-offer-list-create", kwargs={"vendor_uuid": self.vendor_b.public_id}),
            {
                "product_variant_public_id": str(self.phone_pro_midnight.public_id),
                "vendor_sku": "SKU-SHARED-001",
                "price": "42999.00",
                "status": OfferStatus.ACTIVE,
                "initial_quantity": 8,
            },
            format="json",
        )
        self.assertEqual(offer_b_res.status_code, 201)

        # Vendor B also lists Phone Lite at budget price for filtering tests
        vb_client.post(
            reverse("vendor-offer-list-create", kwargs={"vendor_uuid": self.vendor_b.public_id}),
            {
                "product_variant_public_id": str(self.phone_lite_silver.public_id),
                "vendor_sku": "MAL-LITE-001",
                "price": "14999.00",
                "status": OfferStatus.ACTIVE,
                "initial_quantity": 0,  # Out of stock
            },
            format="json",
        )

        # Vendor B cannot view/patch/archive Vendor A's offer
        offer_a_detail = reverse(
            "vendor-offer-detail",
            kwargs={"vendor_uuid": self.vendor_a.public_id, "offer_uuid": offer_a_uuid},
        )
        self.assertEqual(vb_client.get(offer_a_detail).status_code, 403)
        self.assertEqual(
            vb_client.get(
                reverse(
                    "vendor-offer-detail",
                    kwargs={"vendor_uuid": self.vendor_b.public_id, "offer_uuid": offer_a_uuid},
                )
            ).status_code,
            404,
        )

        # Public PDP lists BOTH active offers ordered cheapest first
        pub = APIClient()
        pdp = pub.get(reverse("catalog-product-detail", kwargs={"slug": "astra-phone-pro"}))
        self.assertEqual(pdp.status_code, 200)
        offers = pdp.json()["offers"]
        self.assertEqual(len(offers), 2)
        self.assertEqual(offers[0]["vendor"]["slug"], "malabar-tech")
        self.assertEqual(offers[0]["price"], "42999.00")
        self.assertEqual(offers[1]["vendor"]["slug"], "deccan-electronics")

        # Public filtering: category subtree, dynamic attr, price range, and in_stock
        list_url = reverse("catalog-product-list")
        self.assertEqual(
            pub.get(f"{list_url}?category=electronics&attr.ram_gb=16").json()["count"], 1
        )
        self.assertEqual(
            pub.get(f"{list_url}?category=mobiles&attr.is_5g=false").json()["count"], 1
        )
        self.assertEqual(
            pub.get(f"{list_url}?attr.color=midnight").json()["results"][0]["slug"],
            "astra-phone-pro",
        )
        self.assertEqual(pub.get(f"{list_url}?min_price=10000&max_price=20000").json()["count"], 1)
        self.assertEqual(
            pub.get(f"{list_url}?min_price=10000&max_price=20000&in_stock=true").json()["count"],
            0,
        )
        sorted_desc = pub.get(f"{list_url}?sort=price_desc").json()["results"]
        self.assertEqual(sorted_desc[0]["slug"], "astra-phone-pro")

        # Admin suspends Vendor A's offer -> hidden from PDP + vendor cannot reactivate
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        mod_url = reverse("admin-offer-moderate", kwargs={"offer_uuid": offer_a_uuid})
        self.assertEqual(
            admin_client.post(mod_url, {"action": "suspend"}, format="json").status_code, 400
        )
        sus = admin_client.post(
            mod_url, {"action": "suspend", "reason": "Pricing mismatch"}, format="json"
        )
        self.assertEqual(sus.status_code, 200)
        self.assertEqual(sus.json()["moderation_status"], OfferModerationStatus.SUSPENDED)

        # Vendor cannot flip suspended offer back to active
        self.assertEqual(
            va_prod.patch(
                offer_a_detail, {"status": OfferStatus.ACTIVE}, format="json"
            ).status_code,
            403,
        )
        # Public PDP now shows only Vendor B's offer
        pdp_after = pub.get(reverse("catalog-product-detail", kwargs={"slug": "astra-phone-pro"}))
        self.assertEqual(len(pdp_after.json()["offers"]), 1)

        # Reactivating restores Vendor A's offer on PDP
        react = admin_client.post(
            mod_url, {"action": "reactivate", "reason": "Verified"}, format="json"
        )
        self.assertEqual(react.status_code, 200)
        self.assertEqual(
            len(
                pub.get(
                    reverse("catalog-product-detail", kwargs={"slug": "astra-phone-pro"})
                ).json()["offers"]
            ),
            2,
        )

    def test_inventory_operations_ledger_low_stock_alert_and_reservations(self):
        va_prod = APIClient()
        va_prod.force_authenticate(user=self.vendor_a_prod)
        offer_res = va_prod.post(
            reverse("vendor-offer-list-create", kwargs={"vendor_uuid": self.vendor_a.public_id}),
            {
                "product_variant_public_id": str(self.phone_pro_midnight.public_id),
                "vendor_sku": "DE-INV-01",
                "price": "45000.00",
                "status": OfferStatus.ACTIVE,
                "initial_quantity": 10,
                "low_stock_threshold": 4,
            },
            format="json",
        )
        offer_uuid = offer_res.json()["public_id"]

        # Product manager lacks vendor.inventory.manage; inventory manager succeeds
        adjust_url = reverse(
            "vendor-inventory-adjust",
            kwargs={"vendor_uuid": self.vendor_a.public_id, "offer_uuid": offer_uuid},
        )
        self.assertEqual(
            va_prod.post(
                adjust_url, {"operation": "restock", "quantity": 5}, format="json"
            ).status_code,
            403,
        )

        va_inv = APIClient()
        va_inv.force_authenticate(user=self.vendor_a_inv)

        # Negative adjustment crossing below threshold emits Notification
        adj = va_inv.post(
            adjust_url,
            {"operation": "adjustment", "quantity": -7, "note": "Damaged units"},
            format="json",
        )
        self.assertEqual(adj.status_code, 200)
        self.assertEqual(adj.json()["quantity_on_hand"], 3)
        self.assertEqual(adj.json()["quantity_available"], 3)

        notifs = Notification.objects.filter(vendor=self.vendor_a, notification_type="low_stock")
        self.assertTrue(notifs.exists())
        notif_res = va_inv.get(
            reverse("vendor-notification-list", kwargs={"vendor_uuid": self.vendor_a.public_id})
        )
        self.assertEqual(notif_res.status_code, 200)
        self.assertGreaterEqual(notif_res.json()["count"], 1)

        # Reserve, reject reducing on_hand below reserved, release & commit lifecycle
        inv_obj = Inventory.objects.get(vendor_offer__public_id=offer_uuid)
        reserve_inventory_batch(
            [{"vendor_offer_id": inv_obj.vendor_offer_id, "quantity": 2}],
            actor=self.vendor_a_owner,
            reference_type="test_reserve",
            reference_id="ORD-1",
        )
        bad_shrink = va_inv.post(
            adjust_url,
            {"operation": "set_on_hand", "quantity": 1},
            format="json",
        )
        self.assertEqual(bad_shrink.status_code, 400)

        commit_reserved_inventory(
            [{"vendor_offer_id": inv_obj.vendor_offer_id, "quantity": 1}],
            reference_type="test_commit",
            reference_id="ORD-1",
        )
        release_reserved_inventory(
            [{"vendor_offer_id": inv_obj.vendor_offer_id, "quantity": 1}],
            reference_type="test_release",
            reference_id="ORD-1",
        )
        inv_obj.refresh_from_db()
        self.assertEqual(inv_obj.quantity_on_hand, 2)
        self.assertEqual(inv_obj.quantity_reserved, 0)

        # Ledger entries are immutable
        first_mv = StockMovement.objects.first()
        first_mv.note = "edited"
        with self.assertRaises(ValidationError):
            first_mv.save()

    def test_offer_filters_inventory_overview_ledger_and_no_duplicate_low_stock_alerts(self):
        va_prod = APIClient()
        va_prod.force_authenticate(user=self.vendor_a_prod)
        offers_url = reverse(
            "vendor-offer-list-create", kwargs={"vendor_uuid": self.vendor_a.public_id}
        )

        o1 = va_prod.post(
            offers_url,
            {
                "product_variant_public_id": str(self.phone_pro_midnight.public_id),
                "vendor_sku": "FILTER-A1",
                "price": "50000.00",
                "status": OfferStatus.ACTIVE,
                "initial_quantity": 10,
                "low_stock_threshold": 5,
            },
            format="json",
        ).json()
        va_prod.post(
            offers_url,
            {
                "product_variant_public_id": str(self.phone_lite_silver.public_id),
                "vendor_sku": "FILTER-A2",
                "price": "42000.00",
                "status": OfferStatus.PAUSED,
                "initial_quantity": 0,
                "low_stock_threshold": 3,
            },
            format="json",
        ).json()

        # Vendor offer search, brand/category, in_stock, and sorting.
        filt_res = va_prod.get(
            offers_url,
            {
                "q": "FILTER-A",
                "category": "electronics",
                "brand": "astra",
                "in_stock": "true",
                "sort": "price_desc",
            },
        )
        self.assertEqual(filt_res.status_code, 200)
        self.assertEqual(filt_res.json()["count"], 1)
        self.assertEqual(filt_res.json()["results"][0]["vendor_sku"], "FILTER-A1")

        # Inventory overview & filtered endpoints.
        va_inv = APIClient()
        va_inv.force_authenticate(user=self.vendor_a_inv)
        ov_res = va_inv.get(
            reverse("vendor-inventory-overview", kwargs={"vendor_uuid": self.vendor_a.public_id})
        )
        self.assertEqual(ov_res.status_code, 200)
        self.assertEqual(ov_res.json()["total_inventory_records"], 2)
        self.assertEqual(ov_res.json()["total_available"], 10)
        self.assertEqual(ov_res.json()["out_of_stock_count"], 1)

        out_res = va_inv.get(
            reverse(
                "vendor-inventory-out-of-stock", kwargs={"vendor_uuid": self.vendor_a.public_id}
            )
        )
        self.assertEqual(out_res.json()["count"], 1)
        self.assertEqual(out_res.json()["results"][0]["vendor_sku"], "FILTER-A2")

        # Update threshold via detail PATCH, then drop below threshold -> 1 alert.
        detail_url = reverse(
            "vendor-inventory-detail",
            kwargs={"vendor_uuid": self.vendor_a.public_id, "offer_uuid": o1["public_id"]},
        )
        self.assertEqual(
            va_inv.patch(detail_url, {"low_stock_threshold": 6}, format="json").status_code, 200
        )

        adj_url = reverse(
            "vendor-inventory-adjust",
            kwargs={"vendor_uuid": self.vendor_a.public_id, "offer_uuid": o1["public_id"]},
        )
        # Drop 10 -> 4 (crosses below 6 -> 1 alert emitted per inventory manager).
        va_inv.post(adj_url, {"operation": "adjustment", "quantity": -6}, format="json")
        self.assertEqual(
            Notification.objects.filter(
                user=self.vendor_a_inv,
                vendor=self.vendor_a,
                notification_type="low_stock",
                payload__vendor_offer_public_id=o1["public_id"],
            ).count(),
            1,
        )
        # Drop 4 -> 3 while already low stock -> NO duplicate alert created.
        va_inv.post(adj_url, {"operation": "adjustment", "quantity": -1}, format="json")
        self.assertEqual(
            Notification.objects.filter(
                user=self.vendor_a_inv,
                vendor=self.vendor_a,
                notification_type="low_stock",
                payload__vendor_offer_public_id=o1["public_id"],
            ).count(),
            1,
        )

        # Wide stock movement ledger + single movement detail + previous quantity field.
        mv_list_url = reverse(
            "vendor-stock-movement-list", kwargs={"vendor_uuid": self.vendor_a.public_id}
        )
        mv_res = va_inv.get(mv_list_url, {"movement_type": "adjustment", "offer": o1["public_id"]})
        self.assertEqual(mv_res.status_code, 200)
        self.assertEqual(mv_res.json()["count"], 2)
        first_mv_data = mv_res.json()["results"][0]
        self.assertEqual(first_mv_data["quantity_before_on_hand"], 4)
        self.assertEqual(first_mv_data["quantity_delta"], -1)
        self.assertEqual(first_mv_data["quantity_after_on_hand"], 3)

        mv_detail = va_inv.get(
            reverse(
                "vendor-stock-movement-detail",
                kwargs={
                    "vendor_uuid": self.vendor_a.public_id,
                    "movement_uuid": first_mv_data["public_id"],
                },
            )
        )
        self.assertEqual(mv_detail.status_code, 200)
