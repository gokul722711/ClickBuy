"""Tests for Draft 2020-12 JSON Schema manifest validation and reconciliation rules."""

import copy
import json

from django.test import SimpleTestCase

from apps.demo_data.manifest import (
    ManifestValidationError,
    default_manifest_path,
    extract_embedded_manifest_schema,
    load_and_validate_manifest,
    validate_manifest_data,
)


class ManifestSchemaValidationTests(SimpleTestCase):
    """Verify Draft 2020-12 schema enforcement, arithmetic totals, and slug parity."""

    def setUp(self):
        self.base_manifest = json.loads(default_manifest_path().read_text(encoding="utf-8"))

    def test_authoritative_example_manifest_is_valid(self):
        result = load_and_validate_manifest()
        self.assertEqual(result["batch_id"], "clickbuy-demo-v1")
        self.assertEqual(len(result["root_slugs"]), 8)
        self.assertEqual(len(result["leaf_slugs"]), 26)
        self.assertEqual(len(result["manifest_sha256"]), 64)

        schema = extract_embedded_manifest_schema()
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")

    def test_rejects_unknown_taxonomy_slug(self):
        invalid = copy.deepcopy(self.base_manifest)
        invalid["vendor_distribution"]["vertical_allocation"][0]["subcategories"][0]["slug"] = (
            "electronics-unknown-drones"
        )
        with self.assertRaises(ManifestValidationError) as ctx:
            validate_manifest_data(invalid)
        self.assertTrue(any("Taxonomy slug mismatch" in e for e in ctx.exception.errors))

    def test_rejects_incorrect_vendor_totals(self):
        invalid = copy.deepcopy(self.base_manifest)
        invalid["vendor_distribution"]["vertical_allocation"][0]["subcategories"][0]["vendors"] = 8
        with self.assertRaises(ManifestValidationError) as ctx:
            validate_manifest_data(invalid)
        self.assertTrue(any("vendors do not sum to 50" in e for e in ctx.exception.errors))

    def test_rejects_incorrect_product_and_offer_totals(self):
        invalid = copy.deepcopy(self.base_manifest)
        invalid["catalogue_targets"]["multi_vendor_overlap_strategy"]["dual_vendor_approved"][
            "canonical_products"
        ] = 141
        with self.assertRaises(ManifestValidationError) as ctx:
            validate_manifest_data(invalid)
        self.assertTrue(any("141 * 2 != 280" in e for e in ctx.exception.errors))

    def test_rejects_invalid_source_licence_state(self):
        invalid = copy.deepcopy(self.base_manifest)
        invalid["data_sources"][0]["image_approval_status"] = "mit_auto_approved"
        with self.assertRaises(ManifestValidationError) as ctx:
            validate_manifest_data(invalid)
        self.assertTrue(any("image_approval_status" in e for e in ctx.exception.errors))

    def test_rejects_unverified_image_download_flag(self):
        invalid = copy.deepcopy(self.base_manifest)
        # Kaggle Fashion has image_approval_status="pending_review"
        for src in invalid["data_sources"]:
            if src["source_id"] == "kaggle_fashion_product_images":
                src["allow_image_download"] = True
        with self.assertRaises(ManifestValidationError) as ctx:
            validate_manifest_data(invalid)
        self.assertTrue(any("allow_image_download=true" in e for e in ctx.exception.errors))

    def test_rejects_missing_required_property(self):
        invalid = copy.deepcopy(self.base_manifest)
        del invalid["catalogue_targets"]
        with self.assertRaises(ManifestValidationError) as ctx:
            validate_manifest_data(invalid)
        self.assertTrue(
            any("'catalogue_targets' is a required property" in e for e in ctx.exception.errors)
        )

    def test_rejects_unexpected_additional_property(self):
        invalid = copy.deepcopy(self.base_manifest)
        invalid["unexpected_extra_block"] = {"foo": "bar"}
        with self.assertRaises(ManifestValidationError) as ctx:
            validate_manifest_data(invalid)
        self.assertTrue(
            any("Additional properties are not allowed" in e for e in ctx.exception.errors)
        )
