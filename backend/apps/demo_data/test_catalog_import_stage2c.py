"""Stage 2C tests for taxonomy seeding, 700-product import, rollback, recovery, and cleanup."""

import copy
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.core.files.storage import storages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.catalog.models import (
    Brand,
    Category,
    ModerationStatus,
    Product,
    ProductMedia,
    ProductVariant,
    VendorOffer,
)
from apps.catalog.offer_services import create_vendor_offer
from apps.catalog.services import CatalogServiceError
from apps.catalog.validators import validate_product_image
from apps.demo_data.catalog_importer import (
    CatalogImportError,
    default_staging_bundle_dir,
    import_demo_catalog,
)
from apps.demo_data.cleanup import DemoCleanupError, cleanup_demo_dataset
from apps.demo_data.models import BatchStatus, DemoEntityType, DemoImportBatch, DemoImportRecord
from apps.demo_data.safety import (
    DemoDataSafetyError,
    compute_media_digest,
    compute_product_digest,
    compute_variant_digest,
    verify_demo_database_identity,
)
from apps.demo_data.seeding import seed_demo_taxonomy
from apps.orders.models import Order
from apps.vendors.models import Vendor, VendorStatus


def _isolated_media_settings(media_dir):
    return {
        "MEDIA_ROOT": media_dir,
        "PRIVATE_MEDIA_ROOT": media_dir,
        "STORAGES": {
            "default": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
                "OPTIONS": {"location": str(media_dir)},
            },
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            "private": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
                "OPTIONS": {"location": str(media_dir), "base_url": None},
            },
        },
    }


def _copy_subset_staging_dir(target_dir, count=3):
    src_dir = default_staging_bundle_dir()
    dst = Path(target_dir) / "subset"
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "images").mkdir(exist_ok=True)

    for fname in (
        "source_provenance_report.json",
        "attribution_and_licence_report.json",
        "category_brand_reconciliation_report.json",
        "product_review.csv",
        "rejected_records.csv",
    ):
        shutil.copy2(src_dir / fname, dst / fname)

    all_products = [
        json.loads(line)
        for line in (src_dir / "products.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    subset_products = all_products[:count]
    ext_ids = {p["external_id"] for p in subset_products}

    all_variants = [
        json.loads(line)
        for line in (src_dir / "variants.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    subset_variants = [v for v in all_variants if v["product_external_id"] in ext_ids]

    asset_manifest = json.loads((src_dir / "asset_manifest.json").read_text(encoding="utf-8"))
    subset_assets = [a for a in asset_manifest["assets"] if a["product_external_id"] in ext_ids]
    for a in subset_assets:
        shutil.copy2(src_dir / a["relative_path"], dst / a["relative_path"])

    (dst / "products.jsonl").write_text(
        "\n".join(json.dumps(p, sort_keys=True) for p in subset_products) + "\n",
        encoding="utf-8",
    )
    (dst / "variants.jsonl").write_text(
        "\n".join(json.dumps(v, sort_keys=True) for v in subset_variants) + "\n",
        encoding="utf-8",
    )
    asset_manifest_sub = dict(asset_manifest)
    asset_manifest_sub["image_count"] = len(subset_assets)
    asset_manifest_sub["assets"] = subset_assets
    (dst / "asset_manifest.json").write_text(json.dumps(asset_manifest_sub), encoding="utf-8")

    summary = json.loads(
        (src_dir / "extraction_validation_summary.json").read_text(encoding="utf-8")
    )
    summary["totals"]["canonical_products"] = len(subset_products)
    summary["totals"]["variants"] = len(subset_variants)
    summary["totals"]["staged_images"] = len(subset_assets)
    summary["artifact_sha256"] = {
        fname: hashlib.sha256((dst / fname).read_bytes()).hexdigest()
        for fname in (
            "products.jsonl",
            "variants.jsonl",
            "asset_manifest.json",
            "source_provenance_report.json",
            "attribution_and_licence_report.json",
            "category_brand_reconciliation_report.json",
            "product_review.csv",
            "rejected_records.csv",
        )
    }
    (dst / "extraction_validation_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    return dst


class CatalogSafetyAndPreflightTests(TestCase):
    """Test DB safety verification, missing taxonomy blocks, and confirmation requirements."""

    def test_verify_demo_database_identity_and_prod_guard(self):
        ident = verify_demo_database_identity()
        self.assertTrue(ident["database_name"].startswith("test_clickbuy"))
        self.assertEqual(ident["engine"], "django.db.backends.postgresql")

        with patch.dict("os.environ", {"DJANGO_SETTINGS_MODULE": "config.settings.prod"}):
            with self.assertRaises(DemoDataSafetyError):
                verify_demo_database_identity()

    def test_requires_confirm_flag_and_seeded_taxonomy(self):
        with self.assertRaises(CatalogImportError):
            import_demo_catalog(dry_run=False, confirm_demo_import=False)

        with self.assertRaises(CatalogImportError):
            import_demo_catalog(dry_run=True)

        with self.assertRaises(CommandError):
            call_command("import_demo_catalog")


class FullCatalogImportAndLifecycleTests(TestCase):
    """Verify full 700-product dry-run, real import, lifecycle states, digests, and cleanup."""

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
            slug="qa-prod-unchanged",
            title={"en": "QA Existing Product"},
            moderation_status=ModerationStatus.APPROVED,
        )
        self.qa_vendor = Vendor.objects.create(
            name="QA Approved Seller",
            slug="qa-approved-seller",
            status=VendorStatus.APPROVED,
        )
        seed_demo_taxonomy(dry_run=False)

    def test_dry_run_over_700_products_leaves_zero_db_or_media_writes(self):
        with tempfile.TemporaryDirectory() as media_dir:
            summary = import_demo_catalog(dry_run=True)
            self.assertEqual(summary["counts"]["products_created"], 700)
            self.assertEqual(summary["counts"]["variants_created"], 1145)
            self.assertEqual(summary["counts"]["media_created"], 700)
            self.assertEqual(list(Path(media_dir).rglob("*.webp")), [])

        self.assertEqual(Product.objects.count(), 1)
        self.assertEqual(ProductVariant.objects.count(), 0)
        self.assertEqual(ProductMedia.objects.count(), 0)
        self.assertEqual(
            DemoImportRecord.objects.filter(entity_type=DemoEntityType.PRODUCT).count(), 0
        )

    def test_full_700_import_lifecycle_offers_digests_idempotency_and_cleanup(self):
        with tempfile.TemporaryDirectory() as media_dir:
            orig_storages = dict(getattr(storages, "_storages", {}))
            storages._storages.clear()
            try:
                with override_settings(**_isolated_media_settings(media_dir)):
                    summary = import_demo_catalog(dry_run=False, confirm_demo_import=True)

                    self.assertEqual(summary["batch_id"], "clickbuy-demo-v1")
                    self.assertEqual(summary["counts"]["products_created"], 700)
                    self.assertEqual(summary["counts"]["variants_created"], 1145)
                    self.assertEqual(summary["counts"]["media_created"], 700)
                    self.assertEqual(summary["category_counts_total_leaves"], 26)
                    self.assertEqual(
                        summary["lifecycle_counts"],
                        {
                            "approved": 660,
                            "changes_requested": 10,
                            "draft": 5,
                            "pending_review": 15,
                            "rejected": 6,
                            "suspended": 4,
                        },
                    )

                    # Verify DB counts + zero vendors/offers/customers/orders created
                    self.assertEqual(Product.objects.exclude(slug="qa-prod-unchanged").count(), 700)
                    self.assertEqual(ProductVariant.objects.count(), 1145)
                    self.assertEqual(ProductMedia.objects.count(), 700)
                    self.assertEqual(Vendor.objects.count(), 1)  # QA vendor only
                    self.assertEqual(VendorOffer.objects.count(), 0)
                    self.assertEqual(User.objects.count(), 0)
                    self.assertEqual(Order.objects.count(), 0)

                    # Verify each staged media file is readable & passes validate_product_image
                    sample_media = ProductMedia.objects.select_related("product", "variant").first()
                    with sample_media.image.open("rb") as fh:
                        stored_bytes = fh.read()
                    self.assertGreater(len(stored_bytes), 0)
                    validate_product_image(
                        SimpleUploadedFile(
                            sample_media.image.name,
                            stored_bytes,
                            content_type="image/webp",
                        )
                    )

                    # Verify mutable digest stability before & after manual edits
                    sample_prod = sample_media.product
                    sample_var = sample_prod.variants.get(is_default=True)
                    prod_rec = DemoImportRecord.objects.get(
                        entity_type=DemoEntityType.PRODUCT,
                        target_pk=str(sample_prod.pk),
                    )
                    var_rec = DemoImportRecord.objects.get(
                        entity_type=DemoEntityType.PRODUCT_VARIANT,
                        target_pk=str(sample_var.pk),
                    )
                    media_rec = DemoImportRecord.objects.get(
                        entity_type=DemoEntityType.PRODUCT_MEDIA,
                        target_pk=str(sample_media.pk),
                    )
                    self.assertEqual(compute_product_digest(sample_prod), prod_rec.payload_sha256)
                    self.assertEqual(compute_variant_digest(sample_var), var_rec.payload_sha256)
                    self.assertEqual(compute_media_digest(sample_media), media_rec.payload_sha256)

                    # Verify lifecycle-only products CANNOT be attached to VendorOffer
                    for bad_status in (
                        "pending_review",
                        "changes_requested",
                        "draft",
                        "rejected",
                        "suspended",
                    ):
                        bad_var = ProductVariant.objects.filter(
                            product__moderation_status=bad_status
                        ).first()
                        self.assertIsNotNone(bad_var)
                        with self.assertRaises(CatalogServiceError):
                            create_vendor_offer(
                                vendor=self.qa_vendor,
                                actor=None,
                                data={
                                    "product_variant": bad_var,
                                    "vendor_sku": f"QA-BAD-{bad_status}",
                                    "price": "999.00",
                                },
                            )

                    # Verify idempotent re-run creates 0 duplicates
                    rerun = import_demo_catalog(dry_run=False, confirm_demo_import=True)
                    self.assertEqual(rerun["counts"].get("products_created", 0), 0)
                    self.assertEqual(rerun["counts"]["products_reused_unchanged"], 700)

                    # Manual edit protection on both re-import AND cleanup
                    sample_prod.title = {"en": "Manually Edited Imported Title"}
                    sample_prod.save(update_fields=["title", "updated_at"])
                    edit_run = import_demo_catalog(dry_run=False, confirm_demo_import=True)
                    self.assertEqual(edit_run["counts"]["products_skipped_manual_edit"], 1)
                    sample_prod.refresh_from_db()
                    self.assertEqual(sample_prod.title["en"], "Manually Edited Imported Title")

                    # Cleanup dry-run detects manually edited product & requires confirmation
                    clean_dry = cleanup_demo_dataset(batch_id="clickbuy-demo-v1", execute=False)
                    self.assertTrue(clean_dry["dry_run"])
                    self.assertGreater(clean_dry["eligible_count"], 2000)
                    self.assertGreaterEqual(clean_dry["blocked_count"], 1)
                    with self.assertRaises(DemoCleanupError):
                        cleanup_demo_dataset(
                            batch_id="clickbuy-demo-v1", execute=True, confirm_batch="wrong"
                        )

                    # Execute cleanup -> removes unblocked batch records & leaves edited + QA intact
                    clean_res = cleanup_demo_dataset(
                        batch_id="clickbuy-demo-v1",
                        execute=True,
                        confirm_batch="clickbuy-demo-v1",
                    )
                    self.assertFalse(clean_res["dry_run"])
                    self.assertGreater(clean_res["deleted_count"], 2000)
                    self.assertTrue(Product.objects.filter(slug="qa-prod-unchanged").exists())
                    self.assertTrue(Product.objects.filter(pk=sample_prod.pk).exists())
                    self.assertEqual(Product.objects.count(), 2)
            finally:
                storages._storages.clear()
                storages._storages.update(orig_storages)


class FailureRecoveryConflictAndMediaValidationTests(TestCase):
    """Test missing/corrupt staged assets, atomic rollback, interrupted resume, and conflicts."""

    def setUp(self):
        seed_demo_taxonomy(dry_run=False)

    def test_missing_staged_image_fails_preflight_before_db_writes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sub_dir = _copy_subset_staging_dir(tmpdir, count=2)
            first_img = next((sub_dir / "images").glob("*.webp"))
            first_img.unlink()

            with self.assertRaises(CatalogImportError):
                import_demo_catalog(
                    staging_dir=sub_dir,
                    dry_run=False,
                    confirm_demo_import=True,
                )
            self.assertEqual(Product.objects.count(), 0)

    def test_interrupted_import_cleans_uncommitted_media_and_recovers_on_rerun(self):
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as media_dir:
            sub_dir = _copy_subset_staging_dir(tmpdir, count=3)
            orig_storages = dict(getattr(storages, "_storages", {}))
            storages._storages.clear()
            try:
                with override_settings(**_isolated_media_settings(media_dir)):
                    # Fail on the 2nd product after its media upload
                    with self.assertRaises(CatalogImportError):
                        import_demo_catalog(
                            staging_dir=sub_dir,
                            dry_run=False,
                            confirm_demo_import=True,
                            fail_after_product_count=1,
                        )

                    batch = DemoImportBatch.objects.get(batch_id="clickbuy-demo-v1")
                    self.assertEqual(batch.status, BatchStatus.PARTIAL)
                    self.assertEqual(Product.objects.count(), 1)
                    self.assertEqual(ProductMedia.objects.count(), 1)
                    # Critically: failed #2 media file was unlinked from disk on rollback!
                    stored_webps = list(Path(media_dir).rglob("*.webp"))
                    self.assertEqual(len(stored_webps), 1)

                    # Resume without error -> finishes remaining 2 products without duplicating #1
                    resumed = import_demo_catalog(
                        staging_dir=sub_dir,
                        dry_run=False,
                        confirm_demo_import=True,
                    )
                    self.assertEqual(resumed["counts"]["products_reused_unchanged"], 1)
                    self.assertEqual(resumed["counts"]["products_created"], 2)
                    self.assertEqual(Product.objects.count(), 3)
                    self.assertEqual(len(list(Path(media_dir).rglob("*.webp"))), 3)
                    batch.refresh_from_db()
                    self.assertEqual(batch.status, BatchStatus.COMPLETED)
            finally:
                storages._storages.clear()
                storages._storages.update(orig_storages)

    def test_manifest_mismatch_and_preexisting_product_conflict_protection(self):
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as media_dir:
            sub_dir = _copy_subset_staging_dir(tmpdir, count=2)
            first_prod = json.loads(
                (sub_dir / "products.jsonl").read_text(encoding="utf-8").splitlines()[0]
            )
            cat = Category.objects.get(slug=first_prod["category_slug"])
            brand = Brand.objects.get(slug=first_prod["brand_slug"])
            Product.objects.create(
                category=cat,
                brand=brand,
                slug=first_prod["slug"],
                title={"en": "Preexisting Unrelated Product"},
                moderation_status=ModerationStatus.APPROVED,
            )

            orig_storages = dict(getattr(storages, "_storages", {}))
            storages._storages.clear()
            try:
                with override_settings(**_isolated_media_settings(media_dir)):
                    res = import_demo_catalog(
                        staging_dir=sub_dir,
                        dry_run=False,
                        confirm_demo_import=True,
                    )
                    self.assertEqual(res["counts"]["conflicted"], 1)
                    self.assertEqual(res["counts"]["products_created"], 1)
                    self.assertEqual(
                        Product.objects.get(slug=first_prod["slug"]).title["en"],
                        "Preexisting Unrelated Product",
                    )

                    # Manifest version mismatch refused without upgrade flag
                    manifest_file = Path(tmpdir) / "alt_manifest.json"
                    raw_manifest = json.loads(
                        (
                            Path(__file__).resolve().parents[3]
                            / "docs"
                            / "demo-data"
                            / "dataset-manifest.example.json"
                        ).read_text(encoding="utf-8")
                    )
                    alt = copy.deepcopy(raw_manifest)
                    alt["manifest_version"] = "1.2.0"
                    manifest_file.write_text(json.dumps(alt), encoding="utf-8")
                    with self.assertRaises(CatalogImportError):
                        import_demo_catalog(
                            manifest_path=manifest_file,
                            staging_dir=sub_dir,
                            dry_run=False,
                            confirm_demo_import=True,
                        )
            finally:
                storages._storages.clear()
                storages._storages.update(orig_storages)
