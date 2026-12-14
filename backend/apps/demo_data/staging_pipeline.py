"""Orchestration pipeline for Stage 2B product extraction, normalization, and media staging."""

import csv
import datetime
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from django.conf import settings

from .adapters import (
    DummyJsonAdapter,
    KaggleBlockedAdapter,
    OpenBeautyFactsAdapter,
    OpenFoodFactsAdapter,
    OpenIcecatAdapter,
    SyntheticProductAdapter,
)
from .http_client import HttpClientError, ResilientHttpClient
from .image_staging import ImageStagingError, stage_product_image
from .licensing import evaluate_source_rights
from .manifest import load_and_validate_manifest
from .normalization import NormalizationError, conservative_deduplicate, normalize_raw_product
from .safety import ensure_non_production_environment

# Exact Stage 1.1 Section 4B vertical canonical targets: (approved_offer_bearing, lifecycle_queue)
VERTICAL_CANONICAL_TARGETS = {
    "electronics": (305, 20),
    "clothing-apparel": (82, 4),
    "footwear": (54, 3),
    "beauty-cosmetics": (55, 4),
    "home-kitchen": (58, 3),
    "sports-fitness": (42, 3),
    "watches-bags-accessories": (32, 2),
    "grocery-lifestyle": (32, 1),
}

LIFECYCLE_BUCKET_COUNTS = (
    ("pending_review", 15),
    ("changes_requested", 10),
    ("draft", 5),
    ("rejected", 6),
    ("suspended", 4),
)

OFFER_MULTIPLIER_BUCKETS = (
    (4, 40),
    (3, 40),
    (2, 140),
    (1, 440),
)

DEFAULT_FIXED_TIMESTAMP = "2026-12-14T12:00:00Z"


class StagingPipelineError(Exception):
    """Raised when Stage 2B reconciliation or invariant checks fail."""


def default_staging_base_dir():
    """Return base staging path inside backend/apps/demo_data/staging/."""
    return Path(settings.BASE_DIR) / "apps" / "demo_data" / "staging"


def _apportion_counts(total, weights):
    """Hamilton largest-remainder integer apportionment summing strictly to `total`."""
    weight_sum = sum(weights)
    exact = [(total * w) / weight_sum for w in weights]
    floors = [int(x) for x in exact]
    remainder = total - sum(floors)
    order = sorted(
        range(len(weights)),
        key=lambda i: (-(exact[i] - floors[i]), i),
    )
    for idx in order[:remainder]:
        floors[idx] += 1
    return floors


def _build_category_slots(manifest):
    """Build exact 700 category/lifecycle/offer/planned-source slots reconciled with manifest."""
    category_approved_slots = []
    category_lifecycle_slots = []
    leaf_weights_by_root = {}

    for vertical in manifest["vendor_distribution"]["vertical_allocation"]:
        root_slug = vertical["root_category_slug"]
        subs = vertical["subcategories"]
        approved_target, queue_target = VERTICAL_CANONICAL_TARGETS[root_slug]
        weights = [sub["target_offers"] for sub in subs]
        approved_per_leaf = _apportion_counts(approved_target, weights)
        queue_per_leaf = _apportion_counts(queue_target, weights)
        leaf_weights_by_root[root_slug] = []

        for idx, sub in enumerate(subs):
            leaf_slug = sub["slug"]
            leaf_weights_by_root[root_slug].append(
                (leaf_slug, approved_per_leaf[idx], queue_per_leaf[idx])
            )
            for _ in range(approved_per_leaf[idx]):
                category_approved_slots.append((root_slug, leaf_slug))
            for _ in range(queue_per_leaf[idx]):
                category_lifecycle_slots.append((root_slug, leaf_slug))

    assert len(category_approved_slots) == 660
    assert len(category_lifecycle_slots) == 40

    # Spread offer multipliers across verticals while summing to (40, 40, 140, 440).
    # Deterministic interleaved stride ordering keeps multi-vendor items well distributed.
    n_app = len(category_approved_slots)
    interleaved_indices = []
    step = 11
    seen = set()
    pos = 0
    while len(interleaved_indices) < n_app:
        while pos in seen:
            pos = (pos + 1) % n_app
        seen.add(pos)
        interleaved_indices.append(pos)
        pos = (pos + step) % n_app

    offer_counts_by_idx = [1] * n_app
    cursor = 0
    for mult, count in OFFER_MULTIPLIER_BUCKETS:
        for _ in range(count):
            offer_counts_by_idx[interleaved_indices[cursor]] = mult
            cursor += 1

    lifecycle_statuses = []
    for status, cnt in LIFECYCLE_BUCKET_COUNTS:
        lifecycle_statuses.extend([status] * cnt)

    # Combine into indexed slot specs before source assignment
    slot_specs = []
    leaf_counters = Counter()
    for idx, (root_slug, leaf_slug) in enumerate(category_approved_slots):
        leaf_counters[leaf_slug] += 1
        slot_specs.append(
            {
                "slot_number": idx + 1,
                "root_category_slug": root_slug,
                "category_slug": leaf_slug,
                "leaf_slot_index": leaf_counters[leaf_slug],
                "planned_offer_count": offer_counts_by_idx[idx],
                "lifecycle_target": "approved",
                "planned_source_id": None,
            }
        )
    for idx, (root_slug, leaf_slug) in enumerate(category_lifecycle_slots):
        leaf_counters[leaf_slug] += 1
        slot_specs.append(
            {
                "slot_number": 660 + idx + 1,
                "root_category_slug": root_slug,
                "category_slug": leaf_slug,
                "leaf_slot_index": leaf_counters[leaf_slug],
                "planned_offer_count": 0,
                "lifecycle_target": lifecycle_statuses[idx],
                "planned_source_id": None,
            }
        )

    # Assign manifest expected_canonical_records deterministically onto eligible verticals
    # Specific sources assigned first; synthetic_and_pillow_studio gets remaining 307 slots.
    source_map = {s["source_id"]: s for s in manifest["data_sources"]}
    specific_order = (
        "open_icecat",
        "open_beauty_facts",
        "open_food_facts",
        "kaggle_fashion_product_images",
        "dummyjson_products",
    )
    for sid in specific_order:
        src = source_map[sid]
        needed = src["expected_canonical_records"]
        eligible_roots = set(src["target_verticals"])
        for spec in slot_specs:
            if needed == 0:
                break
            if spec["planned_source_id"] is None and spec["root_category_slug"] in eligible_roots:
                spec["planned_source_id"] = sid
                needed -= 1
        if needed != 0:
            raise StagingPipelineError(
                f"Insufficient slots across {eligible_roots} to allocate {sid} ({needed} leftover)."
            )

    for spec in slot_specs:
        if spec["planned_source_id"] is None:
            spec["planned_source_id"] = "synthetic_and_pillow_studio"

    return slot_specs


def _write_json_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _write_jsonl_atomic(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    tmp.replace(path)


def _write_csv_atomic(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    tmp.replace(path)


def _file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_product_staging_pipeline(
    *,
    manifest_path=None,
    architecture_doc_path=None,
    staging_base_dir=None,
    live_sources=False,
    seed=20261214,
    retrieved_at=None,
    http_client=None,
    adapters_override=None,
    open_icecat_authorized=False,
):
    """
    Execute Stage 2B extraction, licensing enforcement, normalization, and image staging.

    Does NOT write to Django database tables or Django MEDIA_ROOT.
    """
    ensure_non_production_environment()

    validated = load_and_validate_manifest(
        manifest_path=manifest_path,
        architecture_doc_path=architecture_doc_path,
    )
    manifest = validated["manifest"]
    batch_id = validated["batch_id"]
    manifest_version = validated["manifest_version"]
    manifest_sha256 = validated["manifest_sha256"]

    staging_root = (
        Path(staging_base_dir or default_staging_base_dir()) / batch_id / f"v{manifest_version}"
    )
    staging_root.mkdir(parents=True, exist_ok=True)

    run_timestamp = retrieved_at or (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
        if live_sources
        else DEFAULT_FIXED_TIMESTAMP
    )

    client = http_client or ResilientHttpClient(cache_dir=staging_root / "raw_cache")

    rights_by_source = {}
    for src in manifest["data_sources"]:
        rights_by_source[src["source_id"]] = evaluate_source_rights(
            src,
            open_icecat_authorized=open_icecat_authorized,
        )

    adapters = {
        "kaggle_fashion_product_images": KaggleBlockedAdapter(),
        "open_icecat": OpenIcecatAdapter(
            http_client=client,
            authorized=open_icecat_authorized,
            feed_url=os.environ.get("OPEN_ICECAT_FEED_URL"),
        ),
        "open_beauty_facts": OpenBeautyFactsAdapter(http_client=client),
        "open_food_facts": OpenFoodFactsAdapter(http_client=client),
        "dummyjson_products": DummyJsonAdapter(http_client=client),
        "synthetic_and_pillow_studio": SyntheticProductAdapter(seed=seed),
    }
    if adapters_override:
        adapters.update(adapters_override)

    slot_specs = _build_category_slots(manifest)

    # Calculate per-source category quotas
    quotas_by_source_cat = defaultdict(Counter)
    for spec in slot_specs:
        quotas_by_source_cat[spec["planned_source_id"]][spec["category_slug"]] += 1

    # Extract from permitted external sources when live_sources=True (or adapters_override supplied)
    extracted_pool_by_source_cat = defaultdict(lambda: defaultdict(list))
    rejected_records = []
    source_execution_stats = {}

    for src in manifest["data_sources"]:
        sid = src["source_id"]
        if sid == "synthetic_and_pillow_studio":
            continue
        decision = rights_by_source[sid]
        quotas = dict(quotas_by_source_cat[sid])
        should_query_external = (
            live_sources
            or (adapters_override is not None and sid in adapters_override)
            or sid in {"kaggle_fashion_product_images", "open_icecat"}
        )

        if not should_query_external:
            source_execution_stats[sid] = {
                "planned_records": src["expected_canonical_records"],
                "extracted_valid": 0,
                "rejected_during_extraction": 0,
                "substituted_to_synthetic": src["expected_canonical_records"],
                "status": "offline_substituted",
                "notes": (
                    "Offline deterministic mode (--live-sources disabled); "
                    f"quota fulfilled via synthetic replacements ({decision.decision_reason})."
                ),
            }
            continue

        res = adapters[sid].extract(
            quotas_by_category=quotas,
            rights_decision=decision,
            retrieved_at=run_timestamp,
        )
        for rej in res.rejected:
            rejected_records.append(
                {
                    "external_id": "",
                    "source_id": sid,
                    "source_record_id": rej.get("source_record_id", ""),
                    "category_slug": "",
                    "title": "",
                    "stage": "extraction",
                    "reason": rej.get("reason", ""),
                }
            )
        for raw_rec in res.records:
            extracted_pool_by_source_cat[sid][raw_rec.category_slug].append(raw_rec)

        source_execution_stats[sid] = {
            "planned_records": src["expected_canonical_records"],
            "extracted_valid": len(res.records),
            "rejected_during_extraction": len(res.rejected),
            "substituted_to_synthetic": max(
                0, src["expected_canonical_records"] - len(res.records)
            ),
            "requests_made": res.requests_made,
            "cache_hits": res.cache_hits,
            "status": res.status,
            "notes": res.notes,
        }

    # Resolve raw records for all 700 slots, substituting cleanly via SyntheticProductAdapter.
    synthetic_adapter = adapters["synthetic_and_pillow_studio"]
    synthetic_rights = rights_by_source["synthetic_and_pillow_studio"]
    slot_raw_pairs = []
    synthetic_slots_needed = []

    for spec in slot_specs:
        psid = spec["planned_source_id"]
        cat_slug = spec["category_slug"]
        pool = extracted_pool_by_source_cat[psid][cat_slug]
        if pool:
            slot_raw_pairs.append((spec, pool.pop(0)))
        else:
            reason = (
                source_execution_stats.get(psid, {}).get("notes")
                or "Direct synthetic verified allocation"
            )
            synthetic_slots_needed.append((spec, reason))

    synthetic_res = synthetic_adapter.generate_slot_records(
        slot_allocations=[
            (
                spec["category_slug"],
                spec["leaf_slot_index"],
                spec["planned_source_id"],
                reason,
            )
            for spec, reason in synthetic_slots_needed
        ],
        retrieved_at=run_timestamp,
        rights_decision=synthetic_rights,
    )
    for (spec, _), syn_raw in zip(synthetic_slots_needed, synthetic_res.records):
        slot_raw_pairs.append((spec, syn_raw))

    slot_raw_pairs.sort(key=lambda pair: pair[0]["slot_number"])

    # Track synthetic direct vs substituted statistics
    syn_manifest_count = next(
        s["expected_canonical_records"]
        for s in manifest["data_sources"]
        if s["source_id"] == "synthetic_and_pillow_studio"
    )
    source_execution_stats["synthetic_and_pillow_studio"] = {
        "planned_records": syn_manifest_count,
        "extracted_valid": len(synthetic_res.records),
        "direct_synthetic_records": syn_manifest_count,
        "substitution_records_supplied": synthetic_res.substituted_count,
        "rejected_during_extraction": 0,
        "substituted_to_synthetic": 0,
        "status": "ok",
        "notes": synthetic_rights.decision_reason,
    }

    # Normalize & validate all 700 products + stage verified images
    normalized_products = []
    variants_by_product = {}

    for spec, raw_rec in slot_raw_pairs:
        ext_id = f"cb-demo-p{spec['slot_number']:04d}"
        try:
            prod_doc, var_list = normalize_raw_product(
                raw_rec,
                dataset_batch_id=batch_id,
                external_id=ext_id,
                planned_offer_count=spec["planned_offer_count"],
                lifecycle_target=spec["lifecycle_target"],
            )
        except NormalizationError as exc:
            rejected_records.append(
                {
                    "external_id": ext_id,
                    "source_id": raw_rec.source_id,
                    "source_record_id": raw_rec.source_record_id,
                    "category_slug": raw_rec.category_slug,
                    "title": raw_rec.raw_title,
                    "stage": "normalization",
                    "reason": str(exc),
                }
            )
            continue
        normalized_products.append(prod_doc)
        variants_by_product[ext_id] = var_list

    deduped_products, dup_rejected = conservative_deduplicate(normalized_products)
    for dup in dup_rejected:
        rejected_records.append({**dup, "stage": "deduplication"})

    # Stage images for every canonical product (verifying downloads or rendering Pillow WebP).
    final_products = []
    final_variants = []
    asset_manifest_entries = []

    for prod in deduped_products:
        img_prov = prod["image_provenance"]
        src_prov = prod["source_provenance"]
        downloaded_bytes = None
        dl_name = ""
        dl_ctype = ""

        if img_prov["allow_image_download"] and img_prov["source_image_url"]:
            try:
                body, _ = client.get_bytes(
                    img_prov["source_image_url"],
                    source_id=src_prov["source_id"],
                    is_binary=True,
                )
                downloaded_bytes = body
                dl_name = "downloaded.jpg"
                dl_ctype = "image/jpeg"
            except HttpClientError as exc:
                rejected_records.append(
                    {
                        "external_id": prod["external_id"],
                        "source_id": src_prov["source_id"],
                        "source_record_id": src_prov["source_record_id"],
                        "category_slug": prod["category_slug"],
                        "title": prod["title"]["en"],
                        "stage": "image_download",
                        "reason": (
                            f"Image download failed ({exc}); fell back to Pillow studio WebP."
                        ),
                    }
                )
                downloaded_bytes = None

        if downloaded_bytes is not None:
            try:
                asset_meta = stage_product_image(
                    staging_root=staging_root,
                    product_external_id=prod["external_id"],
                    root_category_slug=prod["root_category_slug"],
                    product_slug=prod["slug"],
                    brand_name=prod["brand_slug"] or "ClickBuy",
                    title_text=prod["title"]["en"],
                    downloaded_bytes=downloaded_bytes,
                    downloaded_filename=dl_name,
                    downloaded_content_type=dl_ctype,
                    source_id=src_prov["source_id"],
                    image_url=img_prov["source_image_url"],
                    image_license=img_prov["image_license"],
                    image_approval_status=img_prov["image_approval_status"],
                    attribution_text=src_prov["attribution_text"],
                )
            except ImageStagingError as exc:
                rejected_records.append(
                    {
                        "external_id": prod["external_id"],
                        "source_id": src_prov["source_id"],
                        "source_record_id": src_prov["source_record_id"],
                        "category_slug": prod["category_slug"],
                        "title": prod["title"]["en"],
                        "stage": "image_validation",
                        "reason": (
                            f"Downloaded asset rejected ({exc}); fell back to Pillow studio WebP."
                        ),
                    }
                )
                downloaded_bytes = None

        if downloaded_bytes is None:
            asset_meta = stage_product_image(
                staging_root=staging_root,
                product_external_id=prod["external_id"],
                root_category_slug=prod["root_category_slug"],
                product_slug=prod["slug"],
                brand_name=prod["brand_slug"] or "ClickBuy",
                title_text=prod["title"]["en"],
            )

        prod["staged_media"] = [asset_meta]
        final_products.append(prod)
        final_variants.extend(variants_by_product[prod["external_id"]])
        asset_manifest_entries.append(asset_meta)

    # Reconcile final totals
    lifecycle_counts = Counter(p["lifecycle_target"] for p in final_products)
    offer_bucket_counts = Counter(p["planned_offer_count"] for p in final_products)
    root_counts = Counter(p["root_category_slug"] for p in final_products)
    leaf_counts = Counter(p["category_slug"] for p in final_products)
    brand_counts = Counter(p["brand_slug"] or "unbranded" for p in final_products)
    actual_source_counts = Counter(p["source_provenance"]["source_id"] for p in final_products)
    image_source_counts = Counter(
        (a["source_id"], a["image_license"], a["image_approval_status"])
        for a in asset_manifest_entries
    )
    planned_offer_total = sum(p["planned_offer_count"] for p in final_products)

    if len(final_products) != 700:
        raise StagingPipelineError(
            f"Reconciliation failure: staged {len(final_products)} canonical products, "
            "expected 700."
        )
    if (
        lifecycle_counts["approved"] != 660
        or (len(final_products) - lifecycle_counts["approved"]) != 40
    ):
        raise StagingPipelineError(
            f"Reconciliation failure: approved={lifecycle_counts['approved']} (expected 660)."
        )
    if planned_offer_total != 1000:
        raise StagingPipelineError(
            f"Reconciliation failure: planned offers={planned_offer_total}, expected 1000."
        )

    # Write all 10 required staging deliverables
    products_path = staging_root / "products.jsonl"
    variants_path = staging_root / "variants.jsonl"
    asset_manifest_path = staging_root / "asset_manifest.json"
    source_report_path = staging_root / "source_provenance_report.json"
    attribution_report_path = staging_root / "attribution_and_licence_report.json"
    reconcile_report_path = staging_root / "category_brand_reconciliation_report.json"
    review_csv_path = staging_root / "product_review.csv"
    rejected_csv_path = staging_root / "rejected_records.csv"
    summary_path = staging_root / "extraction_validation_summary.json"

    _write_jsonl_atomic(products_path, final_products)
    _write_jsonl_atomic(variants_path, final_variants)
    _write_json_atomic(
        asset_manifest_path,
        {
            "dataset_batch_id": batch_id,
            "manifest_version": manifest_version,
            "image_count": len(asset_manifest_entries),
            "validation_policy": {
                "allowed_formats": ["WEBP"],
                "min_edge_px": 600,
                "max_edge_px": 4096,
                "max_bytes": 5 * 1024 * 1024,
                "django_validator": "apps.catalog.validators.validate_product_image",
            },
            "assets": asset_manifest_entries,
        },
    )

    _write_json_atomic(
        source_report_path,
        {
            "dataset_batch_id": batch_id,
            "manifest_version": manifest_version,
            "manifest_sha256": manifest_sha256,
            "retrieved_at": run_timestamp,
            "live_sources_enabled": live_sources,
            "planned_vs_actual_sources": source_execution_stats,
            "actual_product_counts_by_source": dict(sorted(actual_source_counts.items())),
            "excluded_sources": manifest["excluded_sources"]
            + [
                {
                    "source_id": "kaggle_fashion_product_images",
                    "approval_status": "excluded_for_stage2b",
                    "reason": (
                        "Stage 2B policy excludes Kaggle datasets/images until licensing is "
                        "cleared; slots fulfilled cleanly by synthetic generator."
                    ),
                }
            ],
        },
    )

    _write_json_atomic(
        attribution_report_path,
        {
            "dataset_batch_id": batch_id,
            "manifest_version": manifest_version,
            "source_rights_evaluations": {
                sid: {
                    "metadata_allowed": d.metadata_allowed,
                    "image_download_allowed": d.image_download_allowed,
                    "metadata_approval_status": d.metadata_approval_status,
                    "image_approval_status": d.image_approval_status,
                    "metadata_license": d.metadata_license,
                    "image_license": d.image_license,
                    "attribution_required": d.attribution_required,
                    "attribution_text": d.attribution_text,
                    "decision_reason": d.decision_reason,
                }
                for sid, d in sorted(rights_by_source.items())
            },
            "staged_image_breakdown_by_source_and_licence": [
                {
                    "source_id": sid,
                    "image_license": lic,
                    "image_approval_status": st,
                    "count": cnt,
                }
                for (sid, lic, st), cnt in sorted(image_source_counts.items())
            ],
            "odbl_and_cc_by_sa_notices": sorted(
                {
                    p["source_provenance"]["attribution_text"]
                    for p in final_products
                    if p["source_provenance"]["attribution_text"]
                }
            ),
        },
    )

    _write_json_atomic(
        reconcile_report_path,
        {
            "dataset_batch_id": batch_id,
            "manifest_version": manifest_version,
            "total_canonical_products": len(final_products),
            "total_variants": len(final_variants),
            "planned_offer_total": planned_offer_total,
            "lifecycle_status_counts": dict(sorted(lifecycle_counts.items())),
            "planned_offer_multiplier_distribution": {
                str(k): v for k, v in sorted(offer_bucket_counts.items())
            },
            "root_category_counts": dict(sorted(root_counts.items())),
            "leaf_category_counts": dict(sorted(leaf_counts.items())),
            "brand_counts": dict(sorted(brand_counts.items())),
            "reconciled_with_manifest": True,
        },
    )

    _write_csv_atomic(
        review_csv_path,
        [
            "external_id",
            "slug",
            "title",
            "root_category_slug",
            "category_slug",
            "brand_slug",
            "reference_price_inr",
            "planned_offer_count",
            "lifecycle_target",
            "variant_count",
            "classification",
            "source_id",
            "substituted_from_source",
            "image_path",
            "image_approval_status",
        ],
        [
            {
                "external_id": p["external_id"],
                "slug": p["slug"],
                "title": p["title"]["en"],
                "root_category_slug": p["root_category_slug"],
                "category_slug": p["category_slug"],
                "brand_slug": p["brand_slug"] or "",
                "reference_price_inr": p["reference_price_inr"],
                "planned_offer_count": p["planned_offer_count"],
                "lifecycle_target": p["lifecycle_target"],
                "variant_count": len(variants_by_product[p["external_id"]]),
                "classification": p["source_provenance"]["classification"],
                "source_id": p["source_provenance"]["source_id"],
                "substituted_from_source": p["source_provenance"]["substituted_from_source"],
                "image_path": p["staged_media"][0]["relative_path"],
                "image_approval_status": p["staged_media"][0]["image_approval_status"],
            }
            for p in final_products
        ],
    )

    _write_csv_atomic(
        rejected_csv_path,
        [
            "external_id",
            "source_id",
            "source_record_id",
            "category_slug",
            "title",
            "stage",
            "reason",
        ],
        rejected_records,
    )

    summary = {
        "status": "completed",
        "dataset_batch_id": batch_id,
        "manifest_version": manifest_version,
        "manifest_sha256": manifest_sha256,
        "seed": seed,
        "live_sources_enabled": live_sources,
        "retrieved_at": run_timestamp,
        "staging_directory": str(staging_root),
        "totals": {
            "canonical_products": len(final_products),
            "approved_offer_bearing": lifecycle_counts["approved"],
            "lifecycle_queue": len(final_products) - lifecycle_counts["approved"],
            "variants": len(final_variants),
            "staged_images": len(asset_manifest_entries),
            "planned_offers": planned_offer_total,
            "rejected_records": len(rejected_records),
        },
        "output_files": {
            "products_jsonl": str(products_path),
            "variants_jsonl": str(variants_path),
            "images_dir": str(staging_root / "images"),
            "asset_manifest_json": str(asset_manifest_path),
            "source_provenance_report_json": str(source_report_path),
            "attribution_and_licence_report_json": str(attribution_report_path),
            "category_brand_reconciliation_report_json": str(reconcile_report_path),
            "product_review_csv": str(review_csv_path),
            "rejected_records_csv": str(rejected_csv_path),
            "summary_json": str(summary_path),
        },
        "artifact_sha256": {
            "products.jsonl": _file_sha256(products_path),
            "variants.jsonl": _file_sha256(variants_path),
            "asset_manifest.json": _file_sha256(asset_manifest_path),
            "source_provenance_report.json": _file_sha256(source_report_path),
            "attribution_and_licence_report.json": _file_sha256(attribution_report_path),
            "category_brand_reconciliation_report.json": _file_sha256(reconcile_report_path),
            "product_review.csv": _file_sha256(review_csv_path),
            "rejected_records.csv": _file_sha256(rejected_csv_path),
        },
    }
    _write_json_atomic(summary_path, summary)
    return summary
