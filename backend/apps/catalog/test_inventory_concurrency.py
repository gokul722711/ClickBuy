"""PostgreSQL multi-threaded concurrency tests preventing overselling."""

from concurrent.futures import ThreadPoolExecutor

from django.db import connections
from django.test import TransactionTestCase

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
from apps.catalog.offer_services import reserve_inventory_batch
from apps.catalog.services import CatalogServiceError
from apps.vendors.models import Vendor, VendorStatus


class InventoryConcurrencyTests(TransactionTestCase):
    """Verify PostgreSQL select_for_update prevents concurrent inventory overselling."""

    def setUp(self):
        self.vendor = Vendor.objects.create(
            name="Concurrent Vendor",
            slug="concurrent-vendor",
            status=VendorStatus.APPROVED,
        )
        self.category = Category.objects.create(
            slug="gadgets", path="gadgets", depth=0, name={"en": "Gadgets"}
        )
        self.brand = Brand.objects.create(slug="volt", name={"en": "Volt"})
        self.product = Product.objects.create(
            category=self.category,
            brand=self.brand,
            slug="volt-powerbank",
            title={"en": "Volt Powerbank"},
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
        )
        self.variant = ProductVariant.objects.create(
            product=self.product,
            variant_attributes={},
            is_default=True,
        )
        self.offer = VendorOffer.objects.create(
            vendor=self.vendor,
            product_variant=self.variant,
            vendor_sku="VOLT-CONC-1",
            price="1999.00",
            status=OfferStatus.ACTIVE,
            moderation_status=OfferModerationStatus.APPROVED,
        )
        self.inventory = Inventory.objects.create(
            vendor_offer=self.offer,
            vendor=self.vendor,
            quantity_on_hand=5,
            quantity_reserved=0,
            low_stock_threshold=1,
        )

    def test_concurrent_reservations_never_oversell(self):
        offer_id = self.offer.id

        def attempt_reserve(idx):
            connections.close_all()
            try:
                reserve_inventory_batch(
                    [{"vendor_offer_id": offer_id, "quantity": 2}],
                    reference_type="concurrency_test",
                    reference_id=f"REQ-{idx}",
                )
                return "ok"
            except CatalogServiceError as exc:
                return exc.code
            finally:
                connections.close_all()

        # 4 threads x 2 units each against 5 available units -> strictly 2 succeed, 2 conflict
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(attempt_reserve, range(4)))

        self.inventory.refresh_from_db()
        self.assertEqual(outcomes.count("ok"), 2, outcomes)
        self.assertEqual(outcomes.count("insufficient_stock"), 2, outcomes)
        self.assertEqual(self.inventory.quantity_on_hand, 5)
        self.assertEqual(self.inventory.quantity_reserved, 4)
        self.assertEqual(self.inventory.quantity_available, 1)
        self.assertEqual(
            StockMovement.objects.filter(
                inventory=self.inventory, movement_type=StockMovementType.RESERVE
            ).count(),
            2,
        )
