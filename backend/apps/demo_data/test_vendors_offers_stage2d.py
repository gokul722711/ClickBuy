"""Stage 2D tests covering 100 vendors, 6 applications, 1,000 offers, inventory, and cleanup."""

import copy
import json
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.core.files.storage import storages
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from apps.accounts.models import User, UserRole
from apps.cart.models import Cart
from apps.catalog.models import (
    Brand,
    Category,
    Inventory,
    ModerationStatus,
    OfferStatus,
    Product,
    StockMovement,
    VendorOffer,
)
from apps.catalog.offer_services import create_vendor_offer
from apps.demo_data.catalog_importer import import_demo_catalog
from apps.demo_data.cleanup import cleanup_demo_dataset
from apps.demo_data.models import (
    BatchStatus,
    DemoEntityType,
    DemoImportBatch,
    DemoImportRecord,
    SourceClassification,
)
from apps.demo_data.safety import DemoDataSafetyError
from apps.demo_data.seeding import seed_demo_taxonomy
from apps.demo_data.vendor_offer_importer import (
    VendorOfferImportError,
    import_demo_vendors_and_offers,
)
from apps.orders.models import Order
from apps.shipping.models import VendorShippingProfile
from apps.vendors.models import (
    ApplicationStatus,
    MembershipStatus,
    Vendor,
    VendorApplication,
    VendorApplicationDocument,
    VendorApplicationHistory,
    VendorMembership,
    VendorStatus,
)
from common.models import Notification


def _isolated_storage_settings(tmp_dir):
    return {
        "MEDIA_ROOT": tmp_dir,
        "PRIVATE_MEDIA_ROOT": tmp_dir,
        "STORAGES": {
            "default": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
                "OPTIONS": {"location": str(tmp_dir)},
            },
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            "private": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
                "OPTIONS": {"location": str(tmp_dir), "base_url": None},
            },
        },
    }


class Stage2DSafetyAndPreflightTests(TestCase):
    """Test confirmation flags, Stage 2C prerequisite gate, and production guard."""

    def test_requires_confirm_and_completed_stage2c(self):
        with self.assertRaises(VendorOfferImportError):
            import_demo_vendors_and_offers(dry_run=False, confirm_demo_import=False)

        with self.assertRaises(VendorOfferImportError):
            import_demo_vendors_and_offers(dry_run=True)

        with patch.dict("os.environ", {"DJANGO_SETTINGS_MODULE": "config.settings.prod"}):
            with self.assertRaises(DemoDataSafetyError):
                import_demo_vendors_and_offers(dry_run=True)

        with self.assertRaises(CommandError):
            call_command("import_demo_vendors_offers")


class Stage2DFullPipelineTests(TestCase):
    """End-to-end test over Stage 2A + 2C + 2D on full 700 products, 100 vendors, 1,000 offers."""

    def setUp(self):
        self.qa_cat = Category.objects.create(
            slug="qa-electronics",
            path="qa-electronics",
            depth=0,
            name={"en": "QA Electronics"},
            allows_products=True,
        )
        self.qa_brand = Brand.objects.create(slug="qa-soundcore", name={"en": "QA SoundCore"})
        self.qa_prod = Product.objects.create(
            category=self.qa_cat,
            brand=self.qa_brand,
            slug="qa-stage2d-product",
            title={"en": "QA Stage2D Product"},
            moderation_status=ModerationStatus.APPROVED,
        )
        from apps.catalog.models import ProductVariant

        self.qa_var = ProductVariant.objects.create(
            product=self.qa_prod, sku_code="qa-s2d-var", is_default=True, is_active=True
        )
        self.qa_vendor = Vendor.objects.create(
            name="QA Preserve Vendor",
            slug="audiohub-qa",
            status=VendorStatus.APPROVED,
        )
        self.qa_offer = create_vendor_offer(
            vendor=self.qa_vendor,
            actor=None,
            data={
                "product_variant": self.qa_var,
                "vendor_sku": "QA-PRESERVE-001",
                "price": Decimal("499.00"),
                "status": OfferStatus.ACTIVE,
                "initial_quantity": 25,
            },
        )
        seed_demo_taxonomy(dry_run=False)

    def test_dry_run_and_full_stage2d_provisioning_reconciliation_idempotency_and_cleanup(self):
        with tempfile.TemporaryDirectory() as media_dir:
            orig_storages = dict(getattr(storages, "_storages", {}))
            storages._storages.clear()
            try:
                with override_settings(**_isolated_storage_settings(media_dir)):
                    # Stage 2C full catalogue import
                    import_demo_catalog(dry_run=False, confirm_demo_import=True)

                    # Stage 2D dry-run must leave DB & storage untouched
                    dry_summary = import_demo_vendors_and_offers(dry_run=True)
                    self.assertTrue(dry_summary["dry_run"])
                    self.assertEqual(
                        dry_summary["vendor_status_counts"],
                        {"approved": 98, "suspended": 2},
                    )
                    self.assertEqual(
                        dry_summary["offer_status_counts"],
                        {
                            "active": 900,
                            "archived": 10,
                            "draft": 30,
                            "paused": 40,
                            "suspended": 20,
                        },
                    )
                    self.assertEqual(
                        dry_summary["active_offer_stock_split"],
                        {"in_stock": 880, "out_of_stock": 20},
                    )
                    self.assertEqual(Vendor.objects.count(), 1)
                    self.assertEqual(VendorOffer.objects.count(), 1)
                    self.assertEqual(VendorApplication.objects.count(), 0)

                    # Stage 2D real import
                    summary = import_demo_vendors_and_offers(
                        dry_run=False, confirm_demo_import=True
                    )
                    self.assertFalse(summary["dry_run"])
                    self.assertEqual(summary["counts"]["vendors_created"], 100)
                    self.assertEqual(summary["counts"]["applications_created"], 6)
                    self.assertEqual(summary["counts"]["offers_created"], 1000)
                    self.assertEqual(summary["counts"]["vendors_suspended"], 2)
                    self.assertEqual(summary["counts"]["offers_suspended_with_vendor"], 20)

                    # Verify exact database counts
                    self.assertEqual(Vendor.objects.exclude(slug="audiohub-qa").count(), 100)
                    self.assertEqual(
                        Vendor.objects.exclude(slug="audiohub-qa")
                        .filter(status=VendorStatus.APPROVED)
                        .count(),
                        98,
                    )
                    self.assertEqual(
                        Vendor.objects.exclude(slug="audiohub-qa")
                        .filter(status=VendorStatus.SUSPENDED)
                        .count(),
                        2,
                    )
                    self.assertEqual(VendorMembership.objects.count(), 100)
                    self.assertEqual(
                        VendorMembership.objects.filter(
                            role__code="vendor_owner", status=MembershipStatus.ACTIVE
                        ).count(),
                        100,
                    )
                    self.assertEqual(VendorShippingProfile.objects.count(), 100)

                    # Verify RBAC isolation: no staff/superuser or platform role
                    self.assertEqual(User.objects.filter(is_staff=True).count(), 0)
                    self.assertEqual(User.objects.filter(is_superuser=True).count(), 0)
                    self.assertEqual(
                        UserRole.objects.filter(role__scope="platform").count(),
                        0,
                    )

                    # Verify 100 approved applications + 6 queue applications (4 pending, 2 rej)
                    self.assertEqual(VendorApplication.objects.count(), 106)
                    self.assertEqual(
                        VendorApplication.objects.filter(status=ApplicationStatus.APPROVED).count(),
                        100,
                    )
                    self.assertEqual(
                        VendorApplication.objects.filter(
                            status__in=[
                                ApplicationStatus.SUBMITTED,
                                ApplicationStatus.UNDER_REVIEW,
                                ApplicationStatus.INFO_REQUESTED,
                            ]
                        ).count(),
                        4,
                    )
                    self.assertEqual(
                        VendorApplication.objects.filter(status=ApplicationStatus.REJECTED).count(),
                        2,
                    )
                    self.assertEqual(VendorApplicationDocument.objects.count(), 106)

                    # Verify offer status, eligibility & SKU uniqueness
                    demo_offers = VendorOffer.objects.exclude(vendor=self.qa_vendor)
                    self.assertEqual(demo_offers.count(), 1000)
                    self.assertEqual(
                        dict(Counter(demo_offers.values_list("status", flat=True))),
                        {
                            "active": 900,
                            "paused": 40,
                            "draft": 30,
                            "suspended": 20,
                            "archived": 10,
                        },
                    )
                    # All 20 suspended offers belong exclusively to the 2 suspended vendors
                    self.assertEqual(
                        demo_offers.filter(
                            status=OfferStatus.SUSPENDED,
                            vendor__status=VendorStatus.SUSPENDED,
                        ).count(),
                        20,
                    )
                    # Zero offers on the 40 lifecycle-only canonical products
                    self.assertEqual(
                        demo_offers.exclude(
                            product_variant__product__moderation_status=ModerationStatus.APPROVED
                        ).count(),
                        0,
                    )
                    # Offer distribution across products: 440x1 + 140x2 + 40x3 + 40x4
                    offers_per_product = Counter(
                        demo_offers.values_list("product_variant__product_id", flat=True)
                    )
                    arity_counts = Counter(offers_per_product.values())
                    self.assertEqual(dict(arity_counts), {1: 440, 2: 140, 3: 40, 4: 40})

                    # Exact 10 offers per vendor
                    offers_per_vendor = Counter(demo_offers.values_list("vendor_id", flat=True))
                    self.assertEqual(len(offers_per_vendor), 100)
                    self.assertTrue(all(c == 10 for c in offers_per_vendor.values()))

                    # Inventory & StockMovement reconciliation
                    self.assertEqual(
                        Inventory.objects.exclude(vendor=self.qa_vendor).count(),
                        1000,
                    )
                    self.assertEqual(
                        Inventory.objects.exclude(vendor=self.qa_vendor)
                        .filter(vendor_offer__status=OfferStatus.ACTIVE, quantity_on_hand__gt=0)
                        .count(),
                        880,
                    )
                    self.assertEqual(
                        Inventory.objects.exclude(vendor=self.qa_vendor)
                        .filter(vendor_offer__status=OfferStatus.ACTIVE, quantity_on_hand=0)
                        .count(),
                        20,
                    )
                    self.assertEqual(
                        StockMovement.objects.exclude(vendor=self.qa_vendor).count(),
                        970,
                    )

                    # Zero notifications, carts, or orders created
                    self.assertEqual(Notification.objects.count(), 0)
                    self.assertEqual(Cart.objects.count(), 0)
                    self.assertEqual(Order.objects.count(), 0)

                    # Idempotent re-run
                    rerun = import_demo_vendors_and_offers(dry_run=False, confirm_demo_import=True)
                    self.assertEqual(rerun["counts"].get("vendors_created", 0), 0)
                    self.assertEqual(rerun["counts"].get("offers_created", 0), 0)
                    self.assertEqual(rerun["counts"]["vendors_reused_unchanged"], 100)
                    self.assertEqual(rerun["counts"]["offers_reused_unchanged"], 1000)

                    # Manual edit detection preserves edited offer & vendor
                    sample_offer = demo_offers.filter(status=OfferStatus.ACTIVE).first()
                    edited_price = (sample_offer.price - Decimal("5.00")).quantize(
                        Decimal("0.01")
                    )
                    sample_offer.price = edited_price
                    sample_offer.save(update_fields=["price", "updated_at"])
                    edit_rerun = import_demo_vendors_and_offers(
                        dry_run=False, confirm_demo_import=True
                    )
                    self.assertEqual(edit_rerun["counts"]["offers_skipped_manual_edit"], 1)
                    sample_offer.refresh_from_db()
                    self.assertEqual(sample_offer.price, edited_price)

                    # Manifest mismatch rejected
                    with tempfile.TemporaryDirectory() as tmpdir:
                        alt_manifest = Path(tmpdir) / "bad_v2.json"
                        raw = json.loads(
                            (
                                Path(__file__).resolve().parents[3]
                                / "docs"
                                / "demo-data"
                                / "dataset-manifest.example.json"
                            ).read_text(encoding="utf-8")
                        )
                        bad = copy.deepcopy(raw)
                        bad["manifest_version"] = "1.2.0"
                        alt_manifest.write_text(json.dumps(bad), encoding="utf-8")
                        with self.assertRaises(VendorOfferImportError):
                            import_demo_vendors_and_offers(
                                manifest_path=alt_manifest,
                                dry_run=False,
                                confirm_demo_import=True,
                            )

                    # Include manually modified -> full cleanup leaves QA intact
                    dry_clean = cleanup_demo_dataset(batch_id="clickbuy-demo-v1", execute=False)
                    self.assertTrue(dry_clean["dry_run"])
                    self.assertGreater(dry_clean["blocked_count"], 0)

                    clean_res = cleanup_demo_dataset(
                        batch_id="clickbuy-demo-v1",
                        execute=True,
                        confirm_batch="clickbuy-demo-v1",
                        include_manually_modified=True,
                    )
                    self.assertFalse(clean_res["dry_run"])
                    self.assertEqual(clean_res["blocked_count"], 0)
                    self.assertGreater(clean_res["deleted_count"], 6000)

                    # QA records preserved, all demo records removed
                    self.assertEqual(Vendor.objects.count(), 1)
                    self.assertTrue(Vendor.objects.filter(slug="audiohub-qa").exists())
                    self.assertEqual(VendorOffer.objects.count(), 1)
                    self.assertEqual(Product.objects.count(), 1)
                    self.assertEqual(User.objects.count(), 0)
                    self.assertEqual(
                        DemoImportBatch.objects.get(batch_id="clickbuy-demo-v1").status,
                        BatchStatus.ROLLED_BACK,
                    )
            finally:
                storages._storages.clear()
                storages._storages.update(orig_storages)

    def test_interrupted_offer_import_recovers_cleanly_on_rerun(self):
        with tempfile.TemporaryDirectory() as media_dir:
            orig_storages = dict(getattr(storages, "_storages", {}))
            storages._storages.clear()
            try:
                with override_settings(**_isolated_storage_settings(media_dir)):
                    import_demo_catalog(dry_run=False, confirm_demo_import=True)

                    with self.assertRaises(VendorOfferImportError):
                        import_demo_vendors_and_offers(
                            dry_run=False,
                            confirm_demo_import=True,
                            fail_after_offer_count=50,
                        )
                    self.assertEqual(
                        DemoImportBatch.objects.get(batch_id="clickbuy-demo-v1").status,
                        BatchStatus.PARTIAL,
                    )
                    self.assertEqual(VendorOffer.objects.exclude(vendor=self.qa_vendor).count(), 50)

                    resumed = import_demo_vendors_and_offers(
                        dry_run=False, confirm_demo_import=True
                    )
                    self.assertEqual(resumed["counts"]["offers_reused_unchanged"], 50)
                    self.assertEqual(resumed["counts"]["offers_created"], 950)
                    self.assertEqual(
                        VendorOffer.objects.exclude(vendor=self.qa_vendor).count(), 1000
                    )
                    self.assertEqual(
                        DemoImportBatch.objects.get(batch_id="clickbuy-demo-v1").status,
                        BatchStatus.COMPLETED,
                    )
            finally:
                storages._storages.clear()
                storages._storages.update(orig_storages)

    def test_in_progress_batch_recovery_validates_and_resumes_cleanly(self):
        with tempfile.TemporaryDirectory() as media_dir:
            orig_storages = dict(getattr(storages, "_storages", {}))
            storages._storages.clear()
            try:
                with override_settings(**_isolated_storage_settings(media_dir)):
                    import_demo_catalog(dry_run=False, confirm_demo_import=True)
                    batch = DemoImportBatch.objects.get(batch_id="clickbuy-demo-v1")
                    saved_summary = copy.deepcopy(batch.summary_json)

                    # 1. Incomplete Stage 2C (missing completed Stage 2C summary while IN_PROGRESS)
                    batch.status = BatchStatus.IN_PROGRESS
                    batch.summary_json = {}
                    batch.save(update_fields=["status", "summary_json", "updated_at"])
                    with self.assertRaises(VendorOfferImportError):
                        import_demo_vendors_and_offers(dry_run=True)

                    batch.status = BatchStatus.COMPLETED
                    batch.summary_json = saved_summary
                    batch.save(update_fields=["status", "summary_json", "updated_at"])

                    # 2. Simulate Stage 2D interruption leaving batch IN_PROGRESS after 20 offers
                    with self.assertRaises(VendorOfferImportError):
                        import_demo_vendors_and_offers(
                            dry_run=False,
                            confirm_demo_import=True,
                            fail_after_offer_count=20,
                        )
                    batch.refresh_from_db()
                    batch.status = BatchStatus.IN_PROGRESS
                    batch.save(update_fields=["status", "updated_at"])

                    # 3. Dangling registry PK must reject IN_PROGRESS resumption before writes
                    bogus = DemoImportRecord.objects.create(
                        batch=batch,
                        entity_type=DemoEntityType.VENDOR,
                        external_id="demo-vendor-999",
                        target_app_label="vendors",
                        target_model="vendor",
                        target_pk="999999999",
                        is_owned_by_batch=True,
                        classification=SourceClassification.SYNTHETIC,
                        source_name="test",
                        metadata_license="test",
                        payload_sha256="a" * 64,
                    )
                    with self.assertRaises(VendorOfferImportError):
                        import_demo_vendors_and_offers(dry_run=True)
                    bogus.delete()

                    # 4. Valid IN_PROGRESS batch dry-runs cleanly without mutating status
                    dry = import_demo_vendors_and_offers(dry_run=True)
                    self.assertTrue(dry["dry_run"])
                    self.assertEqual(dry["counts"]["vendors_reused_unchanged"], 100)
                    self.assertEqual(dry["counts"]["applications_reused_unchanged"], 6)
                    self.assertEqual(dry["counts"]["offers_reused_unchanged"], 20)
                    self.assertEqual(dry["counts"]["offers_created"], 980)
                    batch.refresh_from_db()
                    self.assertEqual(batch.status, BatchStatus.IN_PROGRESS)

                    # 5. Confirmed resume finishes remaining offers without duplicating entities
                    resumed = import_demo_vendors_and_offers(
                        dry_run=False, confirm_demo_import=True
                    )
                    self.assertEqual(resumed["counts"]["vendors_reused_unchanged"], 100)
                    self.assertEqual(resumed["counts"]["applications_reused_unchanged"], 6)
                    self.assertEqual(resumed["counts"]["offers_reused_unchanged"], 20)
                    self.assertEqual(resumed["counts"]["offers_created"], 980)
                    self.assertEqual(
                        resumed["vendor_status_counts"], {"approved": 98, "suspended": 2}
                    )
                    self.assertEqual(Vendor.objects.exclude(slug="audiohub-qa").count(), 100)
                    self.assertEqual(
                        VendorOffer.objects.exclude(vendor=self.qa_vendor).count(), 1000
                    )
                    self.assertEqual(User.objects.count(), 106)
                    self.assertEqual(VendorMembership.objects.count(), 100)
                    self.assertEqual(VendorApplicationDocument.objects.count(), 106)
                    self.assertGreater(VendorApplicationHistory.objects.count(), 0)
                    self.assertEqual(
                        DemoImportBatch.objects.get(batch_id="clickbuy-demo-v1").status,
                        BatchStatus.COMPLETED,
                    )
            finally:
                storages._storages.clear()
                storages._storages.update(orig_storages)
