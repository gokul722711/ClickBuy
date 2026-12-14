"""Offline automated tests for Stage 2B extraction, licensing, normalization, and staging."""

import csv
import io
import json
import tempfile
import urllib.error
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase
from PIL import Image

from apps.catalog.models import Brand, Category, Product, ProductMedia, ProductVariant
from apps.demo_data.adapters import (
    DummyJsonAdapter,
    KaggleBlockedAdapter,
    OpenBeautyFactsAdapter,
    OpenFoodFactsAdapter,
    OpenIcecatAdapter,
    RawSourceRecord,
)
from apps.demo_data.http_client import HttpClientError, ResilientHttpClient
from apps.demo_data.image_staging import (
    ImageStagingError,
    stage_product_image,
    validate_and_inspect_image_bytes,
)
from apps.demo_data.licensing import evaluate_source_rights
from apps.demo_data.manifest import load_and_validate_manifest
from apps.demo_data.models import DemoImportBatch
from apps.demo_data.normalization import (
    NormalizationError,
    conservative_deduplicate,
    normalize_raw_product,
)
from apps.demo_data.staging_pipeline import run_product_staging_pipeline


class _FakeHttpResponse:
    def __init__(self, body_bytes, status=200):
        self._body = body_bytes
        self.status = status

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _make_valid_image_bytes(*, fmt="JPEG", size=(700, 700), color=(40, 120, 200)):
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


class HttpClientAndLicensingTests(TestCase):
    """Test retries, backoff, rate limits, disk cache, and separated metadata/image licensing."""

    def test_retries_backoff_rate_limit_and_local_cache(self):
        calls = []
        sleeps = []
        clock_val = [10.0]

        def fake_clock():
            return clock_val[0]

        def fake_sleep(sec):
            sleeps.append(sec)
            clock_val[0] += sec

        payload_bytes = json.dumps({"products": [{"id": 1}]}).encode("utf-8")

        def fake_opener(req, timeout=None):
            calls.append((req.full_url, timeout))
            if len(calls) == 1:
                raise urllib.error.HTTPError(req.full_url, 503, "Busy", {}, None)
            return _FakeHttpResponse(payload_bytes, status=200)

        with tempfile.TemporaryDirectory() as cache_dir:
            client = ResilientHttpClient(
                cache_dir=cache_dir,
                timeout=4.5,
                max_retries=2,
                backoff_seconds=0.5,
                min_interval_seconds=0.2,
                opener=fake_opener,
                sleep_fn=fake_sleep,
                clock_fn=fake_clock,
            )
            data1, cached1 = client.get_json("https://example.invalid/api", source_id="test_src")
            self.assertFalse(cached1)
            self.assertEqual(data1["products"][0]["id"], 1)
            self.assertEqual(len(calls), 2)
            self.assertGreaterEqual(len(sleeps), 1)
            self.assertEqual(calls[0][1], 4.5)

            # Second request hits cache with zero extra network calls
            data2, cached2 = client.get_json("https://example.invalid/api", source_id="test_src")
            self.assertTrue(cached2)
            self.assertEqual(data2, data1)
            self.assertEqual(len(calls), 2)

    def test_retries_exhausted_raises_clean_error(self):
        def failing_opener(req, timeout=None):
            raise TimeoutError("timed out")

        client = ResilientHttpClient(
            max_retries=1,
            backoff_seconds=0.0,
            min_interval_seconds=0.0,
            opener=failing_opener,
            sleep_fn=lambda _: None,
        )
        with self.assertRaises(HttpClientError):
            client.get_json("https://example.invalid/fail", source_id="fail_src")

    def test_licensing_gates_separate_metadata_and_images(self):
        manifest = load_and_validate_manifest()["manifest"]
        by_id = {s["source_id"]: s for s in manifest["data_sources"]}

        kaggle_decision = evaluate_source_rights(by_id["kaggle_fashion_product_images"])
        self.assertFalse(kaggle_decision.metadata_allowed)
        self.assertFalse(kaggle_decision.image_download_allowed)
        self.assertEqual(kaggle_decision.metadata_approval_status, "excluded")

        dj_decision = evaluate_source_rights(by_id["dummyjson_products"])
        self.assertTrue(dj_decision.metadata_allowed)
        self.assertFalse(dj_decision.image_download_allowed)
        self.assertEqual(dj_decision.image_approval_status, "pending_review")

        off_decision = evaluate_source_rights(by_id["open_food_facts"])
        self.assertTrue(off_decision.metadata_allowed)
        self.assertTrue(off_decision.image_download_allowed)
        self.assertIn("ODbL", off_decision.attribution_text)
        self.assertIn("CC BY-SA", off_decision.attribution_text)

        ice_unauth = evaluate_source_rights(by_id["open_icecat"], open_icecat_authorized=False)
        self.assertFalse(ice_unauth.metadata_allowed)
        ice_auth = evaluate_source_rights(by_id["open_icecat"], open_icecat_authorized=True)
        self.assertTrue(ice_auth.metadata_allowed)
        self.assertTrue(ice_auth.image_download_allowed)


class SourceAdaptersTests(TestCase):
    """Test every extraction adapter independently with mocked responses and failure paths."""

    def setUp(self):
        self.sources = {
            s["source_id"]: s for s in load_and_validate_manifest()["manifest"]["data_sources"]
        }

    def test_dummyjson_adapter_metadata_only_blocks_cdn_images(self):
        mock_payload = {
            "products": [
                {
                    "id": 101,
                    "title": "Sample 5G Phone Template",
                    "description": "Mock template",
                    "category": "smartphones",
                    "price": 199.99,
                    "weight": 2,
                    "brand": "ExternalMock",
                    "thumbnail": "https://cdn.dummyjson.com/products/phone.jpg",
                    "images": ["https://cdn.dummyjson.com/products/phone1.jpg"],
                },
                {"id": 102, "title": "", "category": "smartphones"},
            ]
        }

        def opener(req, timeout=None):
            return _FakeHttpResponse(json.dumps(mock_payload).encode("utf-8"))

        adapter = DummyJsonAdapter(
            http_client=ResilientHttpClient(opener=opener, min_interval_seconds=0)
        )
        rights = evaluate_source_rights(self.sources["dummyjson_products"])
        res = adapter.extract(
            quotas_by_category={"electronics-smartphones-accessories": 2},
            rights_decision=rights,
            retrieved_at="2026-12-14T12:00:00Z",
        )
        self.assertEqual(len(res.records), 1)
        self.assertEqual(len(res.rejected), 1)
        rec = res.records[0]
        self.assertEqual(rec.raw_image_url, "")
        self.assertFalse(rec.allow_image_download)
        self.assertEqual(rec.gtin, "")

    def test_open_food_and_beauty_adapters_preserve_odbl_and_filter_bad_records(self):
        off_payload = {
            "products": [
                {
                    "code": "8901234567890",
                    "product_name_en": "Assam Gold Tea",
                    "brands": "AssamEstate",
                    "quantity": "250 g",
                    "categories_tags": ["en:beverages", "en:teas"],
                    "image_front_url": "https://images.openfoodfacts.org/tea.jpg",
                },
                {
                    "code": "bad",
                    "product_name": "",
                },
            ]
        }
        obf_payload = {
            "products": [
                {
                    "code": "8909998887776",
                    "product_name_en": "Aloe Soothing Gel",
                    "brands": "BotanicTest",
                    "quantity": "150 ml",
                    "categories_tags": ["en:skincare"],
                    "image_front_url": "https://images.openbeautyfacts.org/aloe.jpg",
                    "images_rights": "all-rights-reserved",
                }
            ]
        }

        def off_opener(req, timeout=None):
            return _FakeHttpResponse(json.dumps(off_payload).encode("utf-8"))

        def obf_opener(req, timeout=None):
            return _FakeHttpResponse(json.dumps(obf_payload).encode("utf-8"))

        off_res = OpenFoodFactsAdapter(
            http_client=ResilientHttpClient(opener=off_opener, min_interval_seconds=0)
        ).extract(
            quotas_by_category={"grocery-pantry-beverages": 5, "grocery-snacks-staples": 5},
            rights_decision=evaluate_source_rights(self.sources["open_food_facts"]),
            retrieved_at="2026-12-14T12:00:00Z",
        )
        self.assertEqual(len(off_res.records), 1)
        self.assertEqual(len(off_res.rejected), 1)
        self.assertTrue(off_res.records[0].allow_image_download)
        self.assertIn("ODbL", off_res.records[0].attribution_text)

        obf_res = OpenBeautyFactsAdapter(
            http_client=ResilientHttpClient(opener=obf_opener, min_interval_seconds=0)
        ).extract(
            quotas_by_category={"beauty-skincare": 5},
            rights_decision=evaluate_source_rights(self.sources["open_beauty_facts"]),
            retrieved_at="2026-12-14T12:00:00Z",
        )
        self.assertEqual(len(obf_res.records), 1)
        # Restricted image flag automatically blocked CC BY-SA download
        self.assertFalse(obf_res.records[0].allow_image_download)

    def test_open_icecat_and_kaggle_gates(self):
        kaggle_res = KaggleBlockedAdapter().extract(
            quotas_by_category={"clothing-mens-apparel": 5},
            rights_decision=evaluate_source_rights(self.sources["kaggle_fashion_product_images"]),
            retrieved_at="2026-12-14T12:00:00Z",
        )
        self.assertEqual(kaggle_res.status, "excluded")
        self.assertEqual(len(kaggle_res.records), 0)

        ice_payload = {
            "items": [
                {
                    "icecat_id": "IC-1",
                    "title": "Authorized Sponsor Laptop",
                    "category_slug": "electronics-laptops-notebooks",
                    "brand_slug": "voltpeak",
                    "is_open_icecat_sponsor": True,
                },
                {
                    "icecat_id": "IC-2",
                    "title": "Non-Sponsor Brand Laptop",
                    "category_slug": "electronics-laptops-notebooks",
                    "is_open_icecat_sponsor": False,
                },
            ]
        }
        ice_adapter = OpenIcecatAdapter(
            http_client=ResilientHttpClient(
                opener=lambda req, timeout=None: _FakeHttpResponse(
                    json.dumps(ice_payload).encode("utf-8")
                ),
                min_interval_seconds=0,
            ),
            authorized=True,
            feed_url="https://data.icecat.biz/mock",
        )
        ice_res = ice_adapter.extract(
            quotas_by_category={"electronics-laptops-notebooks": 5},
            rights_decision=evaluate_source_rights(
                self.sources["open_icecat"], open_icecat_authorized=True
            ),
            retrieved_at="2026-12-14T12:00:00Z",
        )
        self.assertEqual(len(ice_res.records), 1)
        self.assertEqual(len(ice_res.rejected), 1)


class NormalizationAndImageValidationTests(TestCase):
    """Test attribute compatibility, conservative deduplication, and corrupt image rejection."""

    def _raw_phone(
        self,
        *,
        ext_suffix="1",
        title="AetherTech Nova Phone",
        gtin="",
        model_number="",
        specs=None,
        variants=None,
    ):
        return RawSourceRecord(
            source_id="synthetic_and_pillow_studio",
            source_name="Synthetic",
            source_record_id=f"syn-{ext_suffix}",
            source_url="",
            retrieved_at="2026-12-14T12:00:00Z",
            classification="synthetic",
            raw_title=title,
            raw_description="Synthetic demo listing",
            raw_short_description="Short synthetic listing",
            category_slug="electronics-smartphones-accessories",
            brand_slug="aethertech",
            source_brand="AetherTech",
            model_name=title,
            model_number=model_number,
            gtin=gtin,
            mpn="",
            specifications=specs
            if specs is not None
            else {"warranty_months": 12, "battery_mah": 5000, "supports_5g": True},
            variant_candidates=variants
            if variants is not None
            else [{"color": "obsidian_black", "storage_gb": "128"}],
            reference_price_inr="24999.00",
        )

    def test_rejects_unknown_spec_or_duplicate_variant_axis(self):
        with self.assertRaises(NormalizationError):
            normalize_raw_product(
                self._raw_phone(
                    specs={
                        "warranty_months": 12,
                        "battery_mah": 5000,
                        "supports_5g": True,
                        "color": "obsidian_black",  # variant axis forbidden in specs
                    }
                ),
                dataset_batch_id="clickbuy-demo-v1",
                external_id="cb-bad-1",
                planned_offer_count=1,
                lifecycle_target="approved",
            )

        with self.assertRaises(NormalizationError):
            normalize_raw_product(
                self._raw_phone(
                    variants=[
                        {"color": "obsidian_black", "storage_gb": "128"},
                        {"color": "obsidian_black", "storage_gb": "128"},
                    ]
                ),
                dataset_batch_id="clickbuy-demo-v1",
                external_id="cb-bad-2",
                planned_offer_count=1,
                lifecycle_target="approved",
            )

    def test_conservative_deduplication_preserves_distinct_models(self):
        p1, _ = normalize_raw_product(
            self._raw_phone(ext_suffix="1", title="AetherTech Nova 12"),
            dataset_batch_id="clickbuy-demo-v1",
            external_id="cb-1",
            planned_offer_count=1,
            lifecycle_target="approved",
        )
        # Similar name ("Nova 12 Max") must NOT be merged
        p2, _ = normalize_raw_product(
            self._raw_phone(ext_suffix="2", title="AetherTech Nova 12 Max"),
            dataset_batch_id="clickbuy-demo-v1",
            external_id="cb-2",
            planned_offer_count=1,
            lifecycle_target="approved",
        )
        # Exact (category, brand, normalized_title) duplicate MUST be caught
        p3, _ = normalize_raw_product(
            self._raw_phone(ext_suffix="3", title="AetherTech   Nova 12"),
            dataset_batch_id="clickbuy-demo-v1",
            external_id="cb-3",
            planned_offer_count=1,
            lifecycle_target="approved",
        )
        accepted, rejected = conservative_deduplicate([p1, p2, p3])
        self.assertEqual([p["external_id"] for p in accepted], ["cb-1", "cb-2"])
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0]["external_id"], "cb-3")

    def test_rejects_corrupt_empty_wrong_aspect_and_mismatched_images(self):
        # Empty bytes
        with self.assertRaises(ImageStagingError):
            validate_and_inspect_image_bytes(b"", filename="a.jpg", content_type="image/jpeg")

        # Corrupt garbage bytes
        with self.assertRaises(ImageStagingError):
            validate_and_inspect_image_bytes(
                b"not-an-image", filename="corrupt.jpg", content_type="image/jpeg"
            )

        # PNG content disguised as .jpg
        png_bytes = _make_valid_image_bytes(fmt="PNG", size=(700, 700))
        with self.assertRaises(ImageStagingError):
            validate_and_inspect_image_bytes(
                png_bytes, filename="mismatch.jpg", content_type="image/jpeg"
            )

        # Undersized (< 600px)
        tiny_jpg = _make_valid_image_bytes(fmt="JPEG", size=(200, 200))
        with self.assertRaises(ImageStagingError):
            validate_and_inspect_image_bytes(
                tiny_jpg, filename="tiny.jpg", content_type="image/jpeg"
            )

        # Extreme aspect ratio (> 2.0)
        wide_jpg = _make_valid_image_bytes(fmt="JPEG", size=(1500, 600))
        with self.assertRaises(ImageStagingError):
            validate_and_inspect_image_bytes(
                wide_jpg, filename="wide.jpg", content_type="image/jpeg"
            )

        # Valid JPEG converts cleanly to WebP in staging dir
        with tempfile.TemporaryDirectory() as sdir:
            good_jpg = _make_valid_image_bytes(fmt="JPEG", size=(800, 800))
            meta = stage_product_image(
                staging_root=sdir,
                product_external_id="cb-demo-test",
                root_category_slug="electronics",
                product_slug="test-phone",
                brand_name="AetherTech",
                title_text="Test Phone",
                downloaded_bytes=good_jpg,
                downloaded_filename="good.jpg",
                downloaded_content_type="image/jpeg",
                source_id="open_food_facts",
                image_url="https://example.invalid/good.jpg",
                image_license="CC BY-SA 3.0",
                image_approval_status="conditional",
                attribution_text="Open Food Facts CC BY-SA 3.0",
            )
            self.assertEqual(meta["mime_type"], "image/webp")
            self.assertTrue((Path(sdir) / meta["relative_path"]).exists())


class FullStagingPipelineTests(TestCase):
    """Test full 700-product reconciliation, repeatability, attribution, and DB isolation."""

    def test_offline_staging_pipeline_reconciles_700_products_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as base1, tempfile.TemporaryDirectory() as base2:
            summary1 = run_product_staging_pipeline(staging_base_dir=base1, live_sources=False)
            summary2 = run_product_staging_pipeline(staging_base_dir=base2, live_sources=False)

        self.assertEqual(summary1["totals"]["canonical_products"], 700)
        self.assertEqual(summary1["totals"]["approved_offer_bearing"], 660)
        self.assertEqual(summary1["totals"]["lifecycle_queue"], 40)
        self.assertEqual(summary1["totals"]["planned_offers"], 1000)
        self.assertEqual(summary1["totals"]["staged_images"], 700)
        self.assertGreaterEqual(summary1["totals"]["variants"], 1006)

        # Deterministic idempotent artifact SHA-256 across independent staging directories
        self.assertEqual(summary1["artifact_sha256"], summary2["artifact_sha256"])

        # Confirm zero DB writes across catalogue & provenance models
        self.assertEqual(Product.objects.count(), 0)
        self.assertEqual(ProductVariant.objects.count(), 0)
        self.assertEqual(ProductMedia.objects.count(), 0)
        self.assertEqual(Category.objects.count(), 0)
        self.assertEqual(Brand.objects.count(), 0)
        self.assertEqual(DemoImportBatch.objects.count(), 0)

    def test_mocked_live_pipeline_records_cc_by_sa_images_and_corrupt_rejections(self):
        good_jpg = _make_valid_image_bytes(fmt="JPEG", size=(720, 720), color=(30, 140, 80))
        off_payload = {
            "products": [
                {
                    "code": "8901010101011",
                    "product_name_en": "Malabar Roast Coffee",
                    "brands": "MalabarEstate",
                    "quantity": "250 g",
                    "categories_tags": ["en:beverages"],
                    "image_front_url": "https://images.openfoodfacts.org/valid.jpg",
                },
                {
                    "code": "8901010101028",
                    "product_name_en": "Spiced Trail Mix",
                    "brands": "HarvestCo",
                    "quantity": "200 g",
                    "categories_tags": ["en:snacks"],
                    "image_front_url": "https://images.openfoodfacts.org/corrupt.jpg",
                },
            ]
        }

        def opener(req, timeout=None):
            if "openfoodfacts.org/api/v2/search" in req.full_url:
                return _FakeHttpResponse(json.dumps(off_payload).encode("utf-8"))
            if req.full_url.endswith("valid.jpg"):
                return _FakeHttpResponse(good_jpg)
            if req.full_url.endswith("corrupt.jpg"):
                return _FakeHttpResponse(b"corrupt-bytes")
            raise urllib.error.HTTPError(req.full_url, 503, "Offline Mock", {}, None)

        with tempfile.TemporaryDirectory() as sdir:
            call_command(
                "stage_demo_products",
                output_base=sdir,
            )
            # Also invoke pipeline with mocked HTTP client directly to test OFF + fallback
            mock_client = ResilientHttpClient(
                cache_dir=Path(sdir) / "mock_cache",
                opener=opener,
                max_retries=0,
                min_interval_seconds=0,
            )
            summary = run_product_staging_pipeline(
                staging_base_dir=sdir,
                live_sources=True,
                retrieved_at="2026-12-14T12:00:00Z",
                http_client=mock_client,
            )
            self.assertEqual(summary["totals"]["canonical_products"], 700)
            self.assertEqual(summary["totals"]["planned_offers"], 1000)

            attr_report = json.loads(
                Path(summary["output_files"]["attribution_and_licence_report_json"]).read_text(
                    encoding="utf-8"
                )
            )
            self.assertTrue(
                any(
                    "Open Food Facts" in notice
                    for notice in attr_report["odbl_and_cc_by_sa_notices"]
                )
            )
            self.assertTrue(
                any(
                    entry["source_id"] == "open_food_facts" and "CC BY-SA" in entry["image_license"]
                    for entry in attr_report["staged_image_breakdown_by_source_and_licence"]
                )
            )

            with Path(summary["output_files"]["rejected_records_csv"]).open(encoding="utf-8") as fh:
                rej_rows = list(csv.DictReader(fh))
            self.assertTrue(any(r["stage"] == "image_validation" for r in rej_rows))
