"""Manifest loading, Draft 2020-12 JSON Schema validation, and reconciliation checks."""

import hashlib
import json
import re
from pathlib import Path

from django.conf import settings


class ManifestValidationError(Exception):
    """Raised when a demo-data manifest fails schema, arithmetic, or slug parity checks."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def default_architecture_doc_path():
    """Return authoritative Stage 1.1 architecture markdown file path."""
    return Path(settings.BASE_DIR).parent / "docs" / "DEMO_DATA_INGESTION_ARCHITECTURE.md"


def default_manifest_path():
    """Return authoritative example dataset manifest path."""
    return Path(settings.BASE_DIR).parent / "docs" / "demo-data" / "dataset-manifest.example.json"


def compute_canonical_sha256(payload):
    """Compute deterministic SHA-256 hex digest over normalized JSON."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def extract_embedded_manifest_schema(architecture_doc_path=None):
    """Extract Draft 2020-12 JSON Schema embedded in DEMO_DATA_INGESTION_ARCHITECTURE.md."""
    doc_path = Path(architecture_doc_path or default_architecture_doc_path())
    content = doc_path.read_text(encoding="utf-8")
    match = re.search(
        r"##\s+8\.\s+Manifest JSON Schema.*?\n```json\s*\n(.*?)\n```",
        content,
        re.DOTALL,
    )
    if not match:
        raise ManifestValidationError(
            [f"Could not locate Section 8 JSON Schema block inside '{doc_path}'."]
        )
    try:
        schema = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise ManifestValidationError([f"Embedded JSON Schema is invalid JSON: {exc}"]) from exc

    from jsonschema import Draft202012Validator

    Draft202012Validator.check_schema(schema)
    return schema


def extract_architecture_taxonomy_rows(architecture_doc_path=None):
    """Parse Section 3 category table rows from DEMO_DATA_INGESTION_ARCHITECTURE.md."""
    doc_path = Path(architecture_doc_path or default_architecture_doc_path())
    content = doc_path.read_text(encoding="utf-8")
    section_match = re.search(
        r"##\s+3\.\s+Authoritative Category Taxonomy.*?\n(\|.*?\n(?:\|.*?\n)+)",
        content,
        re.DOTALL,
    )
    if not section_match:
        raise ManifestValidationError(
            [f"Could not locate Section 3 taxonomy table inside '{doc_path}'."]
        )

    rows = []
    row_pattern = re.compile(
        r"^\|\s*`([a-z0-9-]+)`\s*\|\s*`([a-z0-9-]+)`\s*\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|$"
    )
    for line in section_match.group(1).splitlines():
        matched = row_pattern.match(line.strip())
        if matched:
            rows.append(
                {
                    "root_slug": matched.group(1),
                    "leaf_slug": matched.group(2),
                    "leaf_name": matched.group(3).strip(),
                    "vendors": int(matched.group(4)),
                    "offers": int(matched.group(5)),
                }
            )
    if not rows:
        raise ManifestValidationError(
            [f"No category rows parsed from Section 3 taxonomy table in '{doc_path}'."]
        )
    return rows


def validate_manifest_data(manifest_data, *, architecture_doc_path=None):
    """
    Validate manifest against embedded Draft 2020-12 schema and cross-field rules.

    Raises ManifestValidationError if any schema or arithmetic invariant fails.
    """
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        raise ManifestValidationError(
            [
                "jsonschema is required for manifest validation "
                "(install backend/requirements/dev.txt)."
            ]
        ) from exc

    doc_path = Path(architecture_doc_path or default_architecture_doc_path())
    schema = extract_embedded_manifest_schema(doc_path)
    validator = Draft202012Validator(schema)

    errors = []
    for err in sorted(validator.iter_errors(manifest_data), key=lambda e: list(e.path)):
        loc = ".".join(str(part) for part in err.absolute_path) or "$"
        errors.append(f"Schema error at {loc}: {err.message}")

    if errors:
        raise ManifestValidationError(errors)

    # Cross-field vendor reconciliation
    vd = manifest_data["vendor_distribution"]
    vmix = vd["vendor_status_mix"]
    if vmix["approved_remaining"] + vmix["approved_then_suspended_qa"] != vd["total_vendors"]:
        errors.append("vendor_distribution.vendor_status_mix does not sum to total_vendors (100).")

    verticals = vd["vertical_allocation"]
    if sum(v["vendor_count"] for v in verticals) != vd["total_vendors"]:
        errors.append("Sum of vertical_allocation vendor_count does not equal total_vendors (100).")
    if sum(v["target_offers"] for v in verticals) != vd["total_target_offers"]:
        errors.append(
            "Sum of vertical_allocation target_offers does not equal total_target_offers (1000)."
        )

    manifest_pairs = {}
    root_slugs = []
    leaf_slugs = []
    for vertical in verticals:
        root_slug = vertical["root_category_slug"]
        root_slugs.append(root_slug)
        subs = vertical["subcategories"]
        if sum(s["vendors"] for s in subs) != vertical["vendor_count"]:
            errors.append(
                f"Subcategories for '{root_slug}' vendors do not sum to {vertical['vendor_count']}."
            )
        if sum(s["target_offers"] for s in subs) != vertical["target_offers"]:
            errors.append(
                f"Subcategories for '{root_slug}' offers do not sum to {vertical['target_offers']}."
            )
        for sub in subs:
            leaf_slugs.append(sub["slug"])
            manifest_pairs[sub["slug"]] = (root_slug, sub["vendors"], sub["target_offers"])

    if len(set(root_slugs)) != 8:
        errors.append(f"Expected 8 distinct root category slugs, found {len(set(root_slugs))}.")
    if len(leaf_slugs) != 26 or len(set(leaf_slugs)) != 26:
        errors.append(f"Expected 26 distinct leaf category slugs, found {len(set(leaf_slugs))}.")
    if set(root_slugs) & set(leaf_slugs):
        errors.append("Root and leaf category slugs must be disjoint.")

    # Section 3 architecture taxonomy slug & count parity
    arch_rows = extract_architecture_taxonomy_rows(doc_path)
    arch_pairs = {r["leaf_slug"]: (r["root_slug"], r["vendors"], r["offers"]) for r in arch_rows}
    if set(manifest_pairs.keys()) != set(arch_pairs.keys()):
        missing = sorted(set(arch_pairs.keys()) - set(manifest_pairs.keys()))
        extra = sorted(set(manifest_pairs.keys()) - set(arch_pairs.keys()))
        errors.append(
            f"Taxonomy slug mismatch vs architecture doc (missing={missing}, unknown={extra})."
        )
    else:
        for slug, pair in manifest_pairs.items():
            if pair != arch_pairs[slug]:
                errors.append(
                    f"Taxonomy allocation mismatch for '{slug}': "
                    f"manifest={pair}, architecture={arch_pairs[slug]}."
                )

    # Canonical product & offer arithmetic reconciliation
    ct = manifest_data["catalogue_targets"]
    overlap = ct["multi_vendor_overlap_strategy"]
    total_overlap_products = 0
    total_overlap_offers = 0
    for bucket_name, bucket in overlap.items():
        expected_offers = bucket["canonical_products"] * bucket["offers_per_product"]
        if bucket["total_offers"] != expected_offers:
            errors.append(
                f"catalogue_targets.multi_vendor_overlap_strategy.{bucket_name}: "
                f"{bucket['canonical_products']} * {bucket['offers_per_product']} != "
                f"{bucket['total_offers']}."
            )
        total_overlap_products += bucket["canonical_products"]
        total_overlap_offers += bucket["total_offers"]

    if total_overlap_products != ct["canonical_products_total"]:
        errors.append(
            f"Overlap strategy products ({total_overlap_products}) != "
            f"canonical_products_total ({ct['canonical_products_total']})."
        )
    approved_pool_products = (
        overlap["exclusive_single_vendor_approved"]["canonical_products"]
        + overlap["dual_vendor_approved"]["canonical_products"]
        + overlap["tri_vendor_approved"]["canonical_products"]
        + overlap["quad_vendor_approved"]["canonical_products"]
    )
    if approved_pool_products != ct["approved_offer_bearing_products"]:
        errors.append(
            f"Approved pool products ({approved_pool_products}) != "
            f"approved_offer_bearing_products ({ct['approved_offer_bearing_products']})."
        )
    if (
        overlap["non_offer_moderation_pool"]["canonical_products"]
        != ct["moderation_queue_zero_offer_products"]
    ):
        errors.append("non_offer_moderation_pool count != moderation_queue_zero_offer_products.")
    if ct["approved_offer_bearing_products"] + ct["moderation_queue_zero_offer_products"] != 700:
        errors.append(
            "approved_offer_bearing_products + moderation_queue_zero_offer_products must equal 700."
        )
    if total_overlap_offers != ct["vendor_offers_total"]:
        errors.append(
            f"Overlap strategy offers ({total_overlap_offers}) != "
            f"vendor_offers_total ({ct['vendor_offers_total']})."
        )

    pmix = ct["product_moderation_status_mix"]
    if sum(pmix.values()) != 700:
        errors.append(f"product_moderation_status_mix sums to {sum(pmix.values())}, expected 700.")
    non_approved = (
        pmix["pending_review"]
        + pmix["changes_requested"]
        + pmix["draft"]
        + pmix["rejected"]
        + pmix["suspended"]
    )
    if non_approved != 40:
        errors.append(f"Non-approved moderation products sum to {non_approved}, expected 40.")

    omix = ct["offer_status_and_stock_mix"]
    active_total = omix["active_in_stock"] + omix["active_out_of_stock"]
    non_active_total = omix["paused"] + omix["draft"] + omix["suspended"] + omix["archived"]
    if active_total != 900:
        errors.append(
            f"Active offers (in-stock + out-of-stock) sum to {active_total}, expected 900."
        )
    if non_active_total != 100:
        errors.append(f"Non-active offers sum to {non_active_total}, expected 100.")
    if active_total + non_active_total != 1000:
        errors.append(
            f"Total offer_status_and_stock_mix sums to {active_total + non_active_total}, "
            "expected 1000."
        )

    # Source allocation & image licensing gates
    src_records = sum(src["expected_canonical_records"] for src in manifest_data["data_sources"])
    if src_records != 700:
        errors.append(
            f"Sum of data_sources expected_canonical_records is {src_records}, expected 700."
        )

    for src in manifest_data["data_sources"]:
        if (
            src["image_approval_status"] in {"pending_review", "excluded"}
            and src["allow_image_download"]
        ):
            errors.append(
                f"Source '{src['source_id']}' has "
                f"image_approval_status='{src['image_approval_status']}' "
                "and must not set allow_image_download=true."
            )

    if errors:
        raise ManifestValidationError(errors)

    return {
        "manifest": manifest_data,
        "manifest_sha256": compute_canonical_sha256(manifest_data),
        "batch_id": manifest_data["dataset_batch_id"],
        "manifest_version": manifest_data["manifest_version"],
        "root_slugs": root_slugs,
        "leaf_slugs": leaf_slugs,
    }


def load_and_validate_manifest(manifest_path=None, *, architecture_doc_path=None):
    """Load JSON manifest from disk and run full schema + reconciliation validation."""
    resolved_path = Path(manifest_path or default_manifest_path())
    if not resolved_path.exists():
        raise ManifestValidationError([f"Manifest file not found: '{resolved_path}'."])
    try:
        manifest_data = json.loads(resolved_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestValidationError([f"Invalid JSON in '{resolved_path}': {exc}"]) from exc
    return validate_manifest_data(manifest_data, architecture_doc_path=architecture_doc_path)
