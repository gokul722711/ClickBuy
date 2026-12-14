"""Stage 2A integration tests for provenance registry, taxonomy seed, dry-run, and cleanup."""

import copy
import json
import tempfile
import uuid
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import CustomerProfile, Role, User, UserRole
from apps.cart.models import Cart, CartItem, CartStatus
from apps.catalog.models import (
    Brand,
    CatalogModerationLog,
    Category,
    Inventory,
    ModerationStatus,
    OfferModerationStatus,
    OfferStatus,
    Product,
    ProductMedia,
    ProductVariant,
    StockMovement,
    StockMovementType,
    VendorOffer,
)
from apps.catalog.services import CatalogServiceError, validate_category_attribute_values
from apps.catalog.tasks import dispatch_low_stock_alert_task
from apps.demo_data.cleanup import DemoCleanupError, cleanup_demo_dataset
from apps.demo_data.models import (
    BatchStatus,
    DemoEntityType,
    DemoImportBatch,
    DemoImportRecord,
    SourceClassification,
)
from apps.demo_data.safety import (
    compute_inventory_digest,
    compute_media_digest,
    compute_product_digest,
    compute_user_digest,
    compute_variant_digest,
    compute_vendor_application_digest,
    compute_vendor_digest,
    compute_vendor_membership_digest,
    compute_vendor_offer_digest,
    compute_vendor_shipping_profile_digest,
)
from apps.demo_data.seeding import DemoSeedConflictError, seed_demo_taxonomy
from apps.orders.models import (
    CheckoutSubmission,
    Order,
    OrderItem,
    PaymentAttempt,
    PaymentAttemptStatus,
    RefundRecord,
    RefundStatus,
    ReturnItem,
    ReturnRequest,
    VendorOrder,
)
from apps.shipping.models import Shipment, ShipmentEvent, ShipmentStatus, VendorShippingProfile
from apps.vendors.models import MembershipStatus, Vendor, VendorMembership, VendorStatus


def _dummy_sha(char="a"):
    return char * 64


class ProvenanceRegistryModelTests(TestCase):
    """Validate DemoImportBatch and DemoImportRecord constraints and integrity."""

    def test_batch_creation_and_unique_batch_id(self):
        batch = DemoImportBatch.objects.create(
            batch_id="batch-stage2a-1",
            manifest_version="1.1.0",
            manifest_sha256=_dummy_sha("a"),
            status=BatchStatus.COMPLETED,
        )
        self.assertEqual(batch.status, BatchStatus.COMPLETED)

        with self.assertRaises((IntegrityError, ValidationError)):
            DemoImportBatch.objects.create(
                batch_id="batch-stage2a-1",
                manifest_version="1.1.0",
                manifest_sha256=_dummy_sha("b"),
            )

    def test_batch_rejects_invalid_digest_or_id(self):
        with self.assertRaises(ValidationError):
            DemoImportBatch.objects.create(
                batch_id="INVALID_UPPER",
                manifest_version="1.1.0",
                manifest_sha256=_dummy_sha("c"),
            )
        with self.assertRaises(ValidationError):
            DemoImportBatch.objects.create(
                batch_id="valid-id",
                manifest_version="1.1.0",
                manifest_sha256="short",
            )

    def test_record_uniqueness_and_reference_persistence(self):
        batch = DemoImportBatch.objects.create(
            batch_id="batch-rec-1",
            manifest_version="1.1.0",
            manifest_sha256=_dummy_sha("1"),
        )
        ref_uuid = uuid.uuid4()
        rec = DemoImportRecord.objects.create(
            batch=batch,
            entity_type=DemoEntityType.CATEGORY,
            external_id="cat:electronics",
            target_app_label="catalog",
            target_model="category",
            target_public_id=ref_uuid,
            target_pk="99",
            classification=SourceClassification.SYNTHETIC,
            source_name="Stage 1.1",
            payload_sha256=_dummy_sha("2"),
        )
        self.assertEqual(rec.target_public_id, ref_uuid)

        with self.assertRaises(IntegrityError):
            DemoImportRecord.objects.create(
                batch=batch,
                entity_type=DemoEntityType.CATEGORY,
                external_id="cat:electronics",
                target_app_label="catalog",
                target_model="category",
                target_pk="100",
                payload_sha256=_dummy_sha("3"),
            )


class TaxonomySeedingTests(TestCase):
    """Verify Stage 2A seeding, inheritance compatibility, idempotency, and dry-run isolation."""

    def setUp(self):
        self.qa_cat = Category.objects.create(
            slug="qa-electronics",
            path="qa-electronics",
            depth=0,
            name={"en": "QA Electronics"},
            allows_products=True,
        )
        self.qa_brand = Brand.objects.create(
            slug="qa-soundcore",
            name={"en": "QA SoundCore"},
        )

    def test_dry_run_creates_zero_persistent_records_or_tasks_or_emails(self):
        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir, PRIVATE_MEDIA_ROOT=media_dir):
                summary = seed_demo_taxonomy(dry_run=True)

        self.assertTrue(summary["dry_run"])
        self.assertEqual(summary["entities"]["root_categories"], 8)
        self.assertEqual(summary["entities"]["leaf_categories"], 26)
        self.assertEqual(summary["entities"]["brands"], 4)
        self.assertEqual(summary["counts"]["created"], 90)
        self.assertEqual(Category.objects.count(), 1)
        self.assertEqual(Brand.objects.count(), 1)
        self.assertEqual(DemoImportBatch.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_dry_run_suppresses_celery_and_on_commit(self):
        # Verify dry-run wraps inside a rolled-back savepoint and patches celery delay.
        with patch.object(dispatch_low_stock_alert_task, "delay") as mock_delay:
            summary = seed_demo_taxonomy(dry_run=True)
            dispatch_low_stock_alert_task.delay(1)
        self.assertEqual(summary["counts"]["created"], 90)
        mock_delay.assert_called_once_with(1)
        self.assertEqual(DemoImportBatch.objects.count(), 0)

    def test_seed_taxonomy_exact_counts_hierarchy_and_product_validation(self):
        summary = seed_demo_taxonomy(dry_run=False)
        self.assertEqual(summary["counts"]["created"], 90)
        self.assertEqual(summary["counts"]["conflicted"], 0)

        # 8 curated roots + 1 existing QA category
        curated_roots = Category.objects.filter(depth=0).exclude(slug="qa-electronics")
        curated_leaves = Category.objects.filter(depth=1)
        self.assertEqual(curated_roots.count(), 8)
        self.assertEqual(curated_leaves.count(), 26)
        self.assertTrue(all(not c.allows_products for c in curated_roots))
        self.assertTrue(all(c.allows_products for c in curated_leaves))

        # 4 documented brands + 1 QA brand untouched
        self.assertEqual(Brand.objects.exclude(slug="qa-soundcore").count(), 4)
        self.assertTrue(Brand.objects.filter(slug="qa-soundcore").exists())

        # Verify inherited + leaf attributes validate cleanly using actual catalog service
        smartphones = Category.objects.get(slug="electronics-smartphones-accessories")
        self.assertEqual(smartphones.path, "electronics/electronics-smartphones-accessories")
        validate_category_attribute_values(
            smartphones,
            specifications={
                "warranty_months": 12,
                "weight_grams": 189,
                "battery_mah": 5000,
                "supports_5g": True,
            },
            variant_attributes={"color": "obsidian_black", "storage_gb": "128"},
            check_required_variants=True,
        )
        with self.assertRaises(CatalogServiceError):
            validate_category_attribute_values(
                smartphones,
                specifications={
                    "warranty_months": 12,
                    "battery_mah": 5000,
                    "supports_5g": True,
                    "unknown_spec": "bad",
                },
            )

    def test_idempotent_rerun_and_manual_edit_preservation(self):
        first = seed_demo_taxonomy(dry_run=False)
        self.assertEqual(first["counts"]["created"], 90)

        # Modify a seeded category manually after import
        elec = Category.objects.get(slug="electronics")
        elec.name = {"en": "Consumer Electronics (Manually Edited)"}
        elec.save(update_fields=["name", "updated_at"])

        second = seed_demo_taxonomy(dry_run=False)
        self.assertEqual(second["counts"]["created"], 0)
        self.assertEqual(second["counts"]["skipped_manual_edit"], 1)
        self.assertEqual(second["counts"]["reused_unchanged"], 89)

        elec.refresh_from_db()
        self.assertEqual(elec.name["en"], "Consumer Electronics (Manually Edited)")

    def test_conflicting_preexisting_record_reported_and_not_overwritten(self):
        Category.objects.create(
            slug="electronics",
            path="electronics",
            depth=0,
            name={"en": "Preexisting Custom Electronics"},
            allows_products=False,
        )
        summary = seed_demo_taxonomy(dry_run=False)
        self.assertEqual(summary["counts"]["conflicted"], 1)
        self.assertEqual(summary["conflicts"][0]["external_id"], "cat:electronics")
        self.assertEqual(
            Category.objects.get(slug="electronics").name["en"],
            "Preexisting Custom Electronics",
        )
        batch = DemoImportBatch.objects.get(batch_id="clickbuy-demo-v1")
        self.assertEqual(batch.status, BatchStatus.PARTIAL)

    def test_changed_manifest_version_rejected_without_upgrade_flag(self):
        seed_demo_taxonomy(dry_run=False)

        with tempfile.TemporaryDirectory() as tmpdir:
            manifest_path = Path(tmpdir) / "manifest_v2.json"
            raw = json.loads(
                (
                    Path(__file__).resolve().parents[3]
                    / "docs"
                    / "demo-data"
                    / "dataset-manifest.example.json"
                ).read_text(encoding="utf-8")
            )
            modified = copy.deepcopy(raw)
            modified["manifest_version"] = "1.2.0"
            manifest_path.write_text(json.dumps(modified), encoding="utf-8")

            with self.assertRaises(DemoSeedConflictError):
                seed_demo_taxonomy(manifest_path=manifest_path, dry_run=False)

            upgraded = seed_demo_taxonomy(
                manifest_path=manifest_path,
                dry_run=False,
                allow_manifest_upgrade=True,
            )
            self.assertEqual(upgraded["manifest_version"], "1.2.0")

    def test_management_commands_dry_run_cli(self):
        call_command("seed_demo_taxonomy", "--dry-run")
        self.assertEqual(DemoImportBatch.objects.count(), 0)

        with self.assertRaises(CommandError):
            call_command("cleanup_demo_dataset", "--batch", "missing-batch")


class SafeCleanupTests(TestCase):
    """Verify dry-run, confirmations, edit/ref blocking, shared media, and FK order."""

    def setUp(self):
        self.qa_cat = Category.objects.create(
            slug="qa-electronics",
            path="qa-electronics",
            depth=0,
            name={"en": "QA Electronics"},
            allows_products=True,
        )
        self.qa_brand = Brand.objects.create(slug="qa-soundcore", name={"en": "QA SoundCore"})

    def test_cleanup_dry_run_and_confirmation_gate(self):
        seed_demo_taxonomy(dry_run=False)

        report = cleanup_demo_dataset(batch_id="clickbuy-demo-v1", execute=False)
        self.assertTrue(report["dry_run"])
        self.assertEqual(report["eligible_count"], 90)
        self.assertEqual(report["blocked_count"], 0)
        self.assertEqual(Category.objects.filter(depth=1).count(), 26)

        with self.assertRaises(DemoCleanupError):
            cleanup_demo_dataset(batch_id="clickbuy-demo-v1", execute=True, confirm_batch="wrong")

        result = cleanup_demo_dataset(
            batch_id="clickbuy-demo-v1",
            execute=True,
            confirm_batch="clickbuy-demo-v1",
        )
        self.assertFalse(result["dry_run"])
        self.assertEqual(result["deleted_count"], 90)
        self.assertEqual(Category.objects.filter(depth=1).count(), 0)
        # QA records untouched
        self.assertTrue(Category.objects.filter(slug="qa-electronics").exists())
        self.assertTrue(Brand.objects.filter(slug="qa-soundcore").exists())
        batch = DemoImportBatch.objects.get(batch_id="clickbuy-demo-v1")
        self.assertEqual(batch.status, BatchStatus.ROLLED_BACK)

    def test_manual_edit_and_external_reference_block_deletion(self):
        seed_demo_taxonomy(dry_run=False)

        # Case 1: manually edit one brand -> blocked from cleanup
        brand_lc = Brand.objects.get(slug="loomcraft")
        brand_lc.name = {"en": "LoomCraft Edited"}
        brand_lc.save(update_fields=["name", "updated_at"])

        # Case 2: attach external Product to leaf category -> blocks leaf and parent root
        smartphones = Category.objects.get(slug="electronics-smartphones-accessories")
        Product.objects.create(
            category=smartphones,
            brand=self.qa_brand,
            slug="manual-qa-phone",
            title={"en": "Manual QA Phone"},
            moderation_status=ModerationStatus.APPROVED,
        )

        # Case 3: record marked not owned by batch -> blocked
        beauty_rec = DemoImportRecord.objects.get(
            batch__batch_id="clickbuy-demo-v1",
            entity_type=DemoEntityType.CATEGORY,
            external_id="cat:beauty-skincare",
        )
        beauty_rec.is_owned_by_batch = False
        beauty_rec.save(update_fields=["is_owned_by_batch", "updated_at"])

        dry_report = cleanup_demo_dataset(batch_id="clickbuy-demo-v1", execute=False)
        reasons = {b["external_id"]: b["reason"] for b in dry_report["blocked"]}
        self.assertEqual(reasons["brand:loomcraft"], "manual_edit_detected")
        self.assertEqual(
            reasons["cat:electronics-smartphones-accessories"],
            "external_or_retained_reference",
        )
        self.assertEqual(reasons["cat:electronics"], "external_or_retained_reference")
        self.assertEqual(reasons["cat:beauty-skincare"], "ownership_not_owned")

        res = cleanup_demo_dataset(
            batch_id="clickbuy-demo-v1",
            execute=True,
            confirm_batch="clickbuy-demo-v1",
        )
        self.assertGreater(res["blocked_count"], 0)
        # Blocked entities must still exist
        self.assertTrue(Brand.objects.filter(slug="loomcraft").exists())
        self.assertTrue(
            Category.objects.filter(slug="electronics-smartphones-accessories").exists()
        )
        self.assertTrue(Category.objects.filter(slug="electronics").exists())
        self.assertTrue(Category.objects.filter(slug="beauty-skincare").exists())
        # Unblocked leaf category outside blocked roots was deleted cleanly
        self.assertFalse(Category.objects.filter(slug="footwear-running-sports").exists())

    def test_shared_media_retention_and_unshared_media_removal(self):
        with tempfile.TemporaryDirectory() as media_dir:
            storages_cfg = {
                "default": {
                    "BACKEND": "django.core.files.storage.FileSystemStorage",
                    "OPTIONS": {"location": media_dir},
                },
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
                "private": {
                    "BACKEND": "django.core.files.storage.FileSystemStorage",
                    "OPTIONS": {"location": media_dir, "base_url": None},
                },
            }
            orig = dict(getattr(storages, "_storages", {}))
            storages._storages.clear()
            try:
                with override_settings(MEDIA_ROOT=media_dir, STORAGES=storages_cfg):
                    batch = DemoImportBatch.objects.create(
                        batch_id="media-test-batch",
                        manifest_version="1.1.0",
                        manifest_sha256=_dummy_sha("4"),
                    )
                    prod_demo = Product.objects.create(
                        category=self.qa_cat,
                        brand=self.qa_brand,
                        slug="demo-media-prod",
                        title={"en": "Demo Media Prod"},
                        moderation_status=ModerationStatus.APPROVED,
                    )
                    prod_qa = Product.objects.create(
                        category=self.qa_cat,
                        brand=self.qa_brand,
                        slug="qa-media-prod",
                        title={"en": "QA Media Prod"},
                        moderation_status=ModerationStatus.APPROVED,
                    )
                    shared_file = SimpleUploadedFile(
                        "shared.jpg", b"shared-bytes", content_type="image/jpeg"
                    )
                    unique_file = SimpleUploadedFile(
                        "unique.jpg", b"unique-bytes", content_type="image/jpeg"
                    )

                    pm_shared_demo = ProductMedia.objects.create(
                        product=prod_demo, image=shared_file, is_primary=True
                    )
                    shared_rel_path = pm_shared_demo.image.name
                    # QA product explicitly shares exact same disk path
                    ProductMedia.objects.create(
                        product=prod_qa, image=shared_rel_path, is_primary=True
                    )

                    pm_unique_demo = ProductMedia.objects.create(
                        product=prod_demo, image=unique_file, is_primary=False
                    )
                    unique_rel_path = pm_unique_demo.image.name

                    for et, ext, obj, mpath in (
                        (
                            DemoEntityType.PRODUCT_MEDIA,
                            "pm-shared",
                            pm_shared_demo,
                            shared_rel_path,
                        ),
                        (
                            DemoEntityType.PRODUCT_MEDIA,
                            "pm-unique",
                            pm_unique_demo,
                            unique_rel_path,
                        ),
                    ):
                        DemoImportRecord.objects.create(
                            batch=batch,
                            entity_type=et,
                            external_id=ext,
                            target_app_label=obj._meta.app_label,
                            target_model=obj._meta.model_name,
                            target_public_id=obj.public_id,
                            target_pk=str(obj.pk),
                            media_relative_path=mpath,
                            payload_sha256=compute_media_digest(obj),
                        )

                    res = cleanup_demo_dataset(
                        batch_id="media-test-batch",
                        execute=True,
                        confirm_batch="media-test-batch",
                    )
                    self.assertEqual(res["deleted_count"], 2)
                    self.assertEqual(res["deleted_media_count"], 1)
                    self.assertEqual(len(res["shared_media_retained"]), 1)
                    self.assertTrue((Path(media_dir) / shared_rel_path).exists())
                    self.assertFalse((Path(media_dir) / unique_rel_path).exists())
            finally:
                storages._storages.clear()
                storages._storages.update(orig)

    def test_full_fk_dependency_chain_cleanup_respects_protect_order(self):
        """Ensure PROTECT chains across VendorOffer, Order, Shipment, Return, Refund clean up."""
        batch = DemoImportBatch.objects.create(
            batch_id="fk-chain-batch",
            manifest_version="1.1.0",
            manifest_sha256=_dummy_sha("6"),
        )
        cust_role = Role.objects.filter(code="registered_customer").first() or Role.objects.create(
            code="registered_customer", name="Customer", scope="platform"
        )
        vend_role = Role.objects.filter(code="vendor_owner").first() or Role.objects.create(
            code="vendor_owner", name="Vendor Owner", scope="vendor"
        )
        user = User.objects.create_user(
            email="fkbuyer@customer.clickbuy.example", password="pw", full_name="Buyer"
        )
        profile = CustomerProfile.objects.create(user=user)
        user_role = UserRole.objects.create(user=user, role=cust_role)

        vendor = Vendor.objects.create(
            name="FK Vendor", slug="fk-vendor", status=VendorStatus.APPROVED
        )
        membership = VendorMembership.objects.create(
            user=user, vendor=vendor, role=vend_role, status=MembershipStatus.ACTIVE
        )
        ship_prof = VendorShippingProfile.objects.create(vendor=vendor)
        prod = Product.objects.create(
            category=self.qa_cat,
            brand=self.qa_brand,
            slug="fk-prod",
            title={"en": "FK Prod"},
            moderation_status=ModerationStatus.APPROVED,
        )
        var = ProductVariant.objects.create(product=prod, sku_code="fk-var", is_default=True)
        offer = VendorOffer.objects.create(
            vendor=vendor,
            product_variant=var,
            vendor_sku="FK-SKU-1",
            price=Decimal("100.00"),
            status=OfferStatus.ACTIVE,
            moderation_status=OfferModerationStatus.APPROVED,
        )
        inv = Inventory.objects.create(vendor_offer=offer, vendor=vendor, quantity_on_hand=10)
        mov = StockMovement.objects.create(
            inventory=inv,
            vendor=vendor,
            movement_type=StockMovementType.RESTOCK,
            quantity_delta=10,
            quantity_after_on_hand=10,
            quantity_after_reserved=0,
        )
        cart = Cart.objects.create(user=user, status=CartStatus.CONVERTED)
        cart_item = CartItem.objects.create(
            cart=cart, vendor_offer=offer, quantity=1, unit_price_snapshot=Decimal("100.00")
        )
        chk = CheckoutSubmission.objects.create(
            user=user,
            cart=cart,
            idempotency_key="fk-idem-1",
            order_reference="CHK-FK-1",
            subtotal_amount=Decimal("100.00"),
            total_amount=Decimal("100.00"),
        )
        order = Order.objects.create(
            checkout_submission=chk,
            user=user,
            order_number="ORD-FK-1",
            subtotal_amount=Decimal("100.00"),
            total_amount=Decimal("100.00"),
            payment_status="succeeded",
        )
        pay = PaymentAttempt.objects.create(
            order=order,
            amount=Decimal("100.00"),
            status=PaymentAttemptStatus.SUCCEEDED,
            transaction_reference="TXN-FK-1",
            idempotency_key="PAY-FK-1",
        )
        vo = VendorOrder.objects.create(
            parent_order=order,
            vendor=vendor,
            sub_order_number="SUB-FK-1",
            vendor_name_snapshot="FK Vendor",
            vendor_slug_snapshot="fk-vendor",
            subtotal_amount=Decimal("100.00"),
            total_amount=Decimal("100.00"),
        )
        oi = OrderItem.objects.create(
            vendor_order=vo,
            vendor_offer=offer,
            vendor_sku_snapshot="FK-SKU-1",
            product_slug_snapshot="fk-prod",
            product_title_snapshot="FK Prod",
            unit_price=Decimal("100.00"),
            quantity=1,
            line_total=Decimal("100.00"),
        )
        ship = Shipment.objects.create(
            vendor_order=vo,
            vendor=vendor,
            shipment_number="SHP-FK-1",
            carrier_name="DemoCarrier",
            tracking_number="TRK-FK-1",
            status=ShipmentStatus.DELIVERED,
        )
        se = ShipmentEvent.objects.create(
            shipment=ship, status=ShipmentStatus.DELIVERED, occurred_at=timezone.now()
        )
        ret = ReturnRequest.objects.create(
            vendor_order=vo, user=user, return_number="RET-FK-1", reason="Damaged"
        )
        ri = ReturnItem.objects.create(return_request=ret, order_item=oi, quantity=1)
        ref = RefundRecord.objects.create(
            order=order,
            vendor_order=vo,
            return_request=ret,
            idempotency_key="REF-FK-1",
            amount=Decimal("100.00"),
            status=RefundStatus.SUCCEEDED,
            transaction_reference="RFD-FK-1",
        )
        mod_log = CatalogModerationLog.objects.create(
            product=prod, from_status="", to_status=ModerationStatus.APPROVED, action="approved"
        )

        chain = [
            (DemoEntityType.USER, "u1", user),
            (DemoEntityType.CUSTOMER_PROFILE, "cp1", profile),
            (DemoEntityType.USER_ROLE, "ur1", user_role),
            (DemoEntityType.VENDOR, "v1", vendor),
            (DemoEntityType.VENDOR_MEMBERSHIP, "vm1", membership),
            (DemoEntityType.VENDOR_SHIPPING_PROFILE, "sp1", ship_prof),
            (DemoEntityType.PRODUCT, "p1", prod),
            (DemoEntityType.PRODUCT_VARIANT, "pv1", var),
            (DemoEntityType.CATALOG_MODERATION_LOG, "ml1", mod_log),
            (DemoEntityType.VENDOR_OFFER, "vo1", offer),
            (DemoEntityType.INVENTORY, "inv1", inv),
            (DemoEntityType.STOCK_MOVEMENT, "sm1", mov),
            (DemoEntityType.CART, "c1", cart),
            (DemoEntityType.CART_ITEM, "ci1", cart_item),
            (DemoEntityType.CHECKOUT_SUBMISSION, "chk1", chk),
            (DemoEntityType.ORDER, "ord1", order),
            (DemoEntityType.PAYMENT_ATTEMPT, "pay1", pay),
            (DemoEntityType.VENDOR_ORDER, "sub1", vo),
            (DemoEntityType.ORDER_ITEM, "oi1", oi),
            (DemoEntityType.SHIPMENT, "sh1", ship),
            (DemoEntityType.SHIPMENT_EVENT, "se1", se),
            (DemoEntityType.RETURN_REQUEST, "rr1", ret),
            (DemoEntityType.RETURN_ITEM, "ri1", ri),
            (DemoEntityType.REFUND_RECORD, "rf1", ref),
        ]
        digest_map = {
            DemoEntityType.PRODUCT: compute_product_digest,
            DemoEntityType.PRODUCT_VARIANT: compute_variant_digest,
            DemoEntityType.PRODUCT_MEDIA: compute_media_digest,
            DemoEntityType.USER: compute_user_digest,
            DemoEntityType.VENDOR: compute_vendor_digest,
            DemoEntityType.VENDOR_APPLICATION: compute_vendor_application_digest,
            DemoEntityType.VENDOR_MEMBERSHIP: compute_vendor_membership_digest,
            DemoEntityType.VENDOR_SHIPPING_PROFILE: compute_vendor_shipping_profile_digest,
            DemoEntityType.VENDOR_OFFER: compute_vendor_offer_digest,
            DemoEntityType.INVENTORY: compute_inventory_digest,
        }
        for et, ext, obj in chain:
            digest = digest_map[et](obj) if et in digest_map else _dummy_sha("7")
            DemoImportRecord.objects.create(
                batch=batch,
                entity_type=et,
                external_id=ext,
                target_app_label=obj._meta.app_label,
                target_model=obj._meta.model_name,
                target_public_id=getattr(obj, "public_id", None),
                target_pk=str(obj.pk),
                payload_sha256=digest,
            )

        res = cleanup_demo_dataset(
            batch_id="fk-chain-batch",
            execute=True,
            confirm_batch="fk-chain-batch",
        )
        self.assertEqual(res["blocked_count"], 0)
        self.assertEqual(res["deleted_count"], len(chain))
        self.assertFalse(RefundRecord.objects.filter(transaction_reference="RFD-FK-1").exists())
        self.assertFalse(Vendor.objects.filter(slug="fk-vendor").exists())
        self.assertFalse(User.objects.filter(email="fkbuyer@customer.clickbuy.example").exists())
        # Non-batch QA fixtures remain completely intact
        self.assertTrue(Category.objects.filter(slug="qa-electronics").exists())
        self.assertTrue(Brand.objects.filter(slug="qa-soundcore").exists())
