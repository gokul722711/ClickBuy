"""Stage 2C canonical catalogue importer consuming Stage 2B staging bundles."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import (
    Brand,
    CatalogModerationLog,
    Category,
    ModerationStatus,
    Product,
    normalize_product_title,
)
from apps.catalog.product_services import (
    add_product_variant,
    create_admin_product,
    moderate_product,
    upload_product_media,
)
from apps.catalog.services import validate_category_attribute_values

from .manifest import load_and_validate_manifest
from .models import (
    BatchStatus,
    DemoEntityType,
    DemoImportBatch,
    DemoImportRecord,
    SourceClassification,
)
from .safety import (
    compute_media_digest,
    compute_product_digest,
    compute_variant_digest,
    demo_dry_run_context,
    verify_demo_database_identity,
)
from .taxonomy import DOCUMENTED_BRANDS, LEAF_CATEGORIES, ROOT_CATEGORIES


class CatalogImportError(Exception):
    """Raised when Stage 2C preflight, DB safety, manifest, or import validation fails."""


def default_staging_bundle_dir(*, batch_id="clickbuy-demo-v1", manifest_version="1.1.0"):
    """Return authoritative Stage 2B staging directory path."""
    return (
        Path(settings.BASE_DIR)
        / "apps"
        / "demo_data"
        / "staging"
        / batch_id
        / f"v{manifest_version}"
    )


def verify_and_load_staging_bundle(staging_dir):
    """
    Validate all 10 Stage 2B artifacts, SHA-256 digests, and image files before DB writes.
    """
    stage_path = Path(staging_dir)
    if not stage_path.is_dir():
        raise CatalogImportError(f"Staging directory not found: '{stage_path}'.")

    required_files = (
        "products.jsonl",
        "variants.jsonl",
        "asset_manifest.json",
        "source_provenance_report.json",
        "attribution_and_licence_report.json",
        "category_brand_reconciliation_report.json",
        "product_review.csv",
        "rejected_records.csv",
        "extraction_validation_summary.json",
    )
    for fname in required_files:
        if not (stage_path / fname).is_file():
            raise CatalogImportError(f"Missing required staging file: '{stage_path / fname}'.")

    if not (stage_path / "images").is_dir():
        raise CatalogImportError(f"Missing required staging images dir: '{stage_path / 'images'}'.")

    summary = json.loads(
        (stage_path / "extraction_validation_summary.json").read_text(encoding="utf-8")
    )
    for fname, expected_sha in summary.get("artifact_sha256", {}).items():
        actual_sha = hashlib.sha256((stage_path / fname).read_bytes()).hexdigest()
        if actual_sha != expected_sha:
            raise CatalogImportError(
                f"Staging artifact SHA-256 mismatch for '{fname}': {actual_sha} != {expected_sha}."
            )

    products = [
        json.loads(line)
        for line in (stage_path / "products.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    variants = [
        json.loads(line)
        for line in (stage_path / "variants.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    asset_manifest = json.loads((stage_path / "asset_manifest.json").read_text(encoding="utf-8"))
    reconciliation = json.loads(
        (stage_path / "category_brand_reconciliation_report.json").read_text(encoding="utf-8")
    )

    if len(products) != summary["totals"]["canonical_products"]:
        raise CatalogImportError("products.jsonl count does not match extraction summary.")
    if len(variants) != summary["totals"]["variants"]:
        raise CatalogImportError("variants.jsonl count does not match extraction summary.")
    if len(asset_manifest.get("assets", [])) != summary["totals"]["staged_images"]:
        raise CatalogImportError("asset_manifest.json count does not match extraction summary.")

    variants_by_product = {}
    for var in variants:
        variants_by_product.setdefault(var["product_external_id"], []).append(var)

    assets_by_product = {}
    for asset in asset_manifest["assets"]:
        img_file = stage_path / asset["relative_path"]
        if not img_file.is_file():
            raise CatalogImportError(f"Missing staged image file: '{img_file}'.")
        img_sha = hashlib.sha256(img_file.read_bytes()).hexdigest()
        if img_sha != asset["normalized_sha256"]:
            raise CatalogImportError(f"Staged image checksum mismatch for '{img_file}': {img_sha}.")
        assets_by_product.setdefault(asset["product_external_id"], []).append(asset)

    return {
        "staging_dir": str(stage_path),
        "summary": summary,
        "reconciliation": reconciliation,
        "products": products,
        "variants_by_product": variants_by_product,
        "assets_by_product": assets_by_product,
    }


def _check_taxonomy_seeded():
    """Verify required curated Stage 2A categories and brands exist before product import."""
    missing_cats = []
    categories_by_slug = {}
    expected_root_slugs = {r["slug"] for r in ROOT_CATEGORIES}
    expected_leaf_slugs = {leaf[1] for leaf in LEAF_CATEGORIES}

    found_cats = {
        c.slug: c
        for c in Category.objects.select_related("parent").filter(
            slug__in=(expected_root_slugs | expected_leaf_slugs)
        )
    }
    for slug in sorted(expected_root_slugs | expected_leaf_slugs):
        if slug not in found_cats:
            missing_cats.append(slug)
        else:
            categories_by_slug[slug] = found_cats[slug]

    missing_brands = []
    expected_brand_slugs = {b["slug"] for b in DOCUMENTED_BRANDS}
    brands_by_slug = {b.slug: b for b in Brand.objects.filter(slug__in=expected_brand_slugs)}
    for slug in sorted(expected_brand_slugs):
        if slug not in brands_by_slug:
            missing_brands.append(slug)

    if missing_cats or missing_brands:
        raise CatalogImportError(
            "Stage 2A curated taxonomy must be seeded before importing catalog products "
            f"(missing categories={len(missing_cats)}, missing brands={len(missing_brands)}). "
            "Run `python manage.py seed_demo_taxonomy` first."
        )

    return categories_by_slug, brands_by_slug


def _detect_external_product_conflict(prod_doc, category, brand):
    """Detect conflicting non-batch Product matching slug, GTIN, or approved identity."""
    if Product.objects.filter(slug=prod_doc["slug"]).exists():
        return f"Pre-existing Product with slug '{prod_doc['slug']}' outside batch."

    cleaned_gtin = (prod_doc.get("gtin") or "").strip()
    if (
        cleaned_gtin
        and Product.objects.filter(
            gtin=cleaned_gtin,
            moderation_status=ModerationStatus.APPROVED,
            merged_into__isnull=True,
        ).exists()
    ):
        return f"Pre-existing approved Product with GTIN '{cleaned_gtin}'."

    if prod_doc["lifecycle_target"] in {"approved", "suspended"}:
        title_en = prod_doc["title"].get("en", "")
        norm = normalize_product_title(title_en)
        qs = Product.objects.filter(
            category=category,
            normalized_title=norm,
            moderation_status=ModerationStatus.APPROVED,
            merged_into__isnull=True,
        )
        qs = qs.filter(brand=brand) if brand is not None else qs.filter(brand__isnull=True)
        if qs.exists():
            return (
                f"Pre-existing approved Product matching (category={category.slug}, "
                f"brand={brand.slug if brand else None}, title='{title_en}')."
            )
    return None


def _apply_lifecycle_state(product, lifecycle_target):
    """Apply Stage 2B lifecycle target using actual ClickBuy moderation services & states."""
    if lifecycle_target == "approved":
        return
    if lifecycle_target == "draft":
        return
    if lifecycle_target == "changes_requested":
        moderate_product(
            admin_user=None,
            product_uuid=product.public_id,
            action="request_changes",
            reason="Synthetic demo lifecycle sample: additional variant details requested.",
        )
        product.refresh_from_db()
        return
    if lifecycle_target == "rejected":
        moderate_product(
            admin_user=None,
            product_uuid=product.public_id,
            action="reject",
            reason="Synthetic demo lifecycle sample: canonical submission rejected.",
        )
        product.refresh_from_db()
        return
    if lifecycle_target == "suspended":
        moderate_product(
            admin_user=None,
            product_uuid=product.public_id,
            action="suspend",
            reason="Synthetic demo lifecycle sample: temporarily suspended canonical item.",
        )
        product.refresh_from_db()
        product.is_active = False
        product.save(update_fields=["is_active", "updated_at"])
        return
    if lifecycle_target == "pending_review":
        validate_category_attribute_values(
            product.category,
            product.specifications,
            check_required_specs=True,
        )
        active_variants = list(product.variants.filter(is_active=True))
        if not active_variants:
            raise CatalogImportError(
                f"Pending review product '{product.slug}' requires at least one variant."
            )
        for var in active_variants:
            validate_category_attribute_values(
                product.category,
                {},
                variant_attributes=var.variant_attributes,
                check_required_specs=False,
                check_required_variants=True,
            )
        product.moderation_status = ModerationStatus.PENDING_REVIEW
        product.save(update_fields=["moderation_status", "updated_at"])
        CatalogModerationLog.objects.create(
            product=product,
            actor=None,
            from_status=ModerationStatus.DRAFT,
            to_status=ModerationStatus.PENDING_REVIEW,
            action="submitted",
            reason="Synthetic demo lifecycle sample: awaiting moderation review.",
        )
        return
    raise CatalogImportError(f"Unsupported lifecycle_target '{lifecycle_target}'.")


def _cleanup_disk_media_list(file_entries):
    """Remove un-committed media files cleanly on DB transaction failure."""
    for storage, rel_path in file_entries:
        if rel_path and storage.exists(rel_path):
            storage.delete(rel_path)


def _register_provenance_row(
    *,
    batch,
    entity_type,
    external_id,
    instance,
    payload_sha256,
    source_prov,
    image_prov=None,
    media_relative_path="",
):
    classification_map = {
        "real_public_source": SourceClassification.REAL_PUBLIC_SOURCE,
        "public_dataset_derived": SourceClassification.PUBLIC_DATASET_DERIVED,
        "synthetic": SourceClassification.SYNTHETIC,
    }
    cls_choice = classification_map.get(
        source_prov.get("classification", "synthetic"),
        SourceClassification.SYNTHETIC,
    )
    return DemoImportRecord.objects.create(
        batch=batch,
        entity_type=entity_type,
        external_id=external_id,
        target_app_label=instance._meta.app_label,
        target_model=instance._meta.model_name,
        target_public_id=getattr(instance, "public_id", None),
        target_pk=str(instance.pk),
        is_owned_by_batch=True,
        classification=cls_choice,
        source_name=source_prov.get("source_name", "")[:160],
        source_url=source_prov.get("source_url", "")[:500],
        metadata_license=source_prov.get("metadata_license", "")[:200],
        image_license=(image_prov or {}).get("image_license", "")[:200],
        attribution_text=source_prov.get("attribution_text", ""),
        media_relative_path=media_relative_path[:500],
        payload_sha256=payload_sha256,
    )


def import_demo_catalog(
    *,
    manifest_path=None,
    architecture_doc_path=None,
    staging_dir=None,
    batch_id=None,
    dry_run=True,
    confirm_demo_import=False,
    allow_manifest_upgrade=False,
    fail_after_product_count=None,
):
    """
    Import Stage 2B staged canonical products, variants, and images into ClickBuy catalogue.

    Requires dry_run=True or explicit confirm_demo_import=True.
    Does NOT create vendors, offers, inventory, stock movements, customers, or orders.
    """
    db_identity = verify_demo_database_identity()

    if not dry_run and not confirm_demo_import:
        raise CatalogImportError(
            "Explicit confirmation required for persistent demo catalog import: "
            "pass --confirm-demo-import (or run with --dry-run)."
        )

    validated = load_and_validate_manifest(
        manifest_path=manifest_path,
        architecture_doc_path=architecture_doc_path,
    )
    resolved_batch_id = batch_id or validated["batch_id"]
    manifest_version = validated["manifest_version"]
    manifest_sha256 = validated["manifest_sha256"]

    resolved_stage_dir = staging_dir or default_staging_bundle_dir(
        batch_id=resolved_batch_id,
        manifest_version=manifest_version,
    )
    bundle = verify_and_load_staging_bundle(resolved_stage_dir)
    bundle_manifest_sha = bundle["summary"].get("manifest_sha256")
    if bundle_manifest_sha != manifest_sha256:
        raise CatalogImportError(
            f"Staging bundle manifest_sha256 ({bundle_manifest_sha[:12]}...) does not match "
            f"manifest file ({manifest_sha256[:12]}...)."
        )

    categories_by_slug, brands_by_slug = _check_taxonomy_seeded()

    existing_batch = DemoImportBatch.objects.filter(batch_id=resolved_batch_id).first()
    if existing_batch is not None and not allow_manifest_upgrade:
        if (
            existing_batch.manifest_version != manifest_version
            or existing_batch.manifest_sha256 != manifest_sha256
        ):
            raise CatalogImportError(
                f"Batch '{resolved_batch_id}' already exists with version "
                f"{existing_batch.manifest_version} ({existing_batch.manifest_sha256[:12]}...), "
                f"refusing silent overwrite by version {manifest_version}. "
                "Use a new --batch or pass --allow-manifest-upgrade."
            )

    counts = Counter()
    conflicts = []
    manual_edits_preserved = []
    lifecycle_counts = Counter()
    brand_counts = Counter()
    category_counts = Counter()
    media_paths_created = []

    with demo_dry_run_context(dry_run=dry_run):
        if existing_batch is None:
            batch = DemoImportBatch.objects.create(
                batch_id=resolved_batch_id,
                manifest_version=manifest_version,
                manifest_sha256=manifest_sha256,
                status=BatchStatus.IN_PROGRESS,
                metadata_json={
                    "stage": "2C",
                    "staging_dir": bundle["staging_dir"],
                    "db_identity": db_identity,
                },
            )
        else:
            batch = existing_batch
            batch.status = BatchStatus.IN_PROGRESS
            if allow_manifest_upgrade:
                batch.manifest_version = manifest_version
                batch.manifest_sha256 = manifest_sha256
            batch.save(
                update_fields=["status", "manifest_version", "manifest_sha256", "updated_at"]
            )

        imported_this_run = 0
        try:
            for prod_doc in bundle["products"]:
                ext_id = prod_doc["external_id"]
                cat = categories_by_slug.get(prod_doc["category_slug"])
                if cat is None:
                    raise CatalogImportError(
                        f"Missing seeded category '{prod_doc['category_slug']}' for '{ext_id}'."
                    )
                brand = (
                    brands_by_slug.get(prod_doc["brand_slug"])
                    if prod_doc.get("brand_slug")
                    else None
                )
                if prod_doc.get("brand_slug") and brand is None:
                    raise CatalogImportError(
                        f"Missing seeded brand '{prod_doc['brand_slug']}' for '{ext_id}'."
                    )

                existing_rec = DemoImportRecord.objects.filter(
                    batch=batch,
                    entity_type=DemoEntityType.PRODUCT,
                    external_id=ext_id,
                ).first()

                if existing_rec is not None:
                    live_prod = (
                        Product.objects.select_related("category", "brand")
                        .prefetch_related("variants", "media")
                        .filter(pk=existing_rec.target_pk)
                        .first()
                    )
                    if live_prod is not None:
                        lifecycle_counts[live_prod.moderation_status] += 1
                        brand_counts[
                            live_prod.brand.slug if live_prod.brand_id else "unbranded"
                        ] += 1
                        category_counts[live_prod.category.slug] += 1
                        if compute_product_digest(live_prod) != existing_rec.payload_sha256:
                            counts["products_skipped_manual_edit"] += 1
                            manual_edits_preserved.append(
                                {"entity_type": "product", "external_id": ext_id}
                            )
                        else:
                            counts["products_reused_unchanged"] += 1
                        counts["variants_reused"] += live_prod.variants.count()
                        counts["media_reused"] += live_prod.media.count()
                        continue
                    # Orphaned record (target deleted outside registry): clean stale product records
                    DemoImportRecord.objects.filter(
                        batch=batch,
                        external_id__startswith=ext_id,
                    ).delete()

                conflict_reason = _detect_external_product_conflict(prod_doc, cat, brand)
                if conflict_reason:
                    counts["conflicted"] += 1
                    conflicts.append({"external_id": ext_id, "reason": conflict_reason})
                    continue

                var_docs = bundle["variants_by_product"].get(ext_id, [])
                asset_docs = bundle["assets_by_product"].get(ext_id, [])
                if not var_docs:
                    raise CatalogImportError(f"No variants staged for product '{ext_id}'.")
                if not asset_docs:
                    raise CatalogImportError(f"No media assets staged for product '{ext_id}'.")

                created_files_in_tx = []
                try:
                    with transaction.atomic():
                        publish_initial = prod_doc["lifecycle_target"] in {"approved", "suspended"}
                        admin_prod = create_admin_product(
                            actor=None,
                            data={
                                "category": cat,
                                "brand": brand,
                                "slug": prod_doc["slug"],
                                "title": prod_doc["title"],
                                "short_description": prod_doc["short_description"],
                                "description": prod_doc["description"],
                                "specifications": prod_doc["specifications"],
                                "gtin": prod_doc.get("gtin", ""),
                                "mpn": prod_doc.get("mpn", ""),
                                "is_active": True,
                                "default_variant_attributes": var_docs[0]["variant_attributes"],
                            },
                            publish=publish_initial,
                        )
                        product = Product.objects.select_related("category", "brand").get(
                            public_id=admin_prod.public_id
                        )

                        # Synchronize default variant metadata cleanly
                        default_var_doc = var_docs[0]
                        default_var = product.variants.get(is_default=True)
                        default_var.sku_code = default_var_doc["sku_code"]
                        default_var.title_suffix = default_var_doc["title_suffix"]
                        default_var.gtin = default_var_doc.get("gtin", "")
                        default_var.mpn = default_var_doc.get("mpn", "")
                        default_var.is_active = prod_doc["lifecycle_target"] != "suspended"
                        default_var.save(
                            update_fields=[
                                "sku_code",
                                "title_suffix",
                                "gtin",
                                "mpn",
                                "is_active",
                                "updated_at",
                            ]
                        )

                        created_variants = [(default_var_doc, default_var)]
                        for extra_var_doc in var_docs[1:]:
                            extra_var = add_product_variant(
                                actor=None,
                                product_uuid=product.public_id,
                                vendor=None,
                                data={
                                    "sku_code": extra_var_doc["sku_code"],
                                    "title_suffix": extra_var_doc["title_suffix"],
                                    "variant_attributes": extra_var_doc["variant_attributes"],
                                    "gtin": extra_var_doc.get("gtin", ""),
                                    "mpn": extra_var_doc.get("mpn", ""),
                                    "is_default": False,
                                    "is_active": prod_doc["lifecycle_target"] != "suspended",
                                },
                            )
                            created_variants.append((extra_var_doc, extra_var))

                        # Upload and validate staged WebP image(s) via upload_product_media
                        created_media = []
                        stage_root_path = Path(bundle["staging_dir"])
                        for asset_doc in asset_docs:
                            img_path = stage_root_path / asset_doc["relative_path"]
                            if not img_path.is_file():
                                raise CatalogImportError(
                                    f"Missing staged image '{img_path}' during import."
                                )
                            uploaded = SimpleUploadedFile(
                                asset_doc["filename"],
                                img_path.read_bytes(),
                                content_type="image/webp",
                            )
                            media = upload_product_media(
                                actor=None,
                                product_uuid=product.public_id,
                                vendor=None,
                                data={
                                    "image": uploaded,
                                    "alt_text": {"en": prod_doc["title"]["en"][:180]},
                                    "display_order": asset_doc.get("display_order", 0),
                                    "is_primary": asset_doc.get("is_primary", True),
                                    "is_active": True,
                                },
                            )
                            created_files_in_tx.append((media.image.storage, media.image.name))
                            created_media.append((asset_doc, media))

                        if (
                            fail_after_product_count is not None
                            and imported_this_run >= fail_after_product_count
                        ):
                            raise CatalogImportError(
                                "Simulated import interruption after media upload."
                            )

                        _apply_lifecycle_state(product, prod_doc["lifecycle_target"])
                        product.refresh_from_db()

                        src_prov = prod_doc["source_provenance"]
                        img_prov = prod_doc["image_provenance"]

                        _register_provenance_row(
                            batch=batch,
                            entity_type=DemoEntityType.PRODUCT,
                            external_id=ext_id,
                            instance=product,
                            payload_sha256=compute_product_digest(product),
                            source_prov=src_prov,
                            image_prov=img_prov,
                        )
                        for v_doc, v_obj in created_variants:
                            v_obj.refresh_from_db()
                            _register_provenance_row(
                                batch=batch,
                                entity_type=DemoEntityType.PRODUCT_VARIANT,
                                external_id=v_doc["external_id"],
                                instance=v_obj,
                                payload_sha256=compute_variant_digest(v_obj),
                                source_prov=src_prov,
                            )
                        for idx, (a_doc, m_obj) in enumerate(created_media):
                            m_obj.refresh_from_db()
                            media_paths_created.append(m_obj.image.name)
                            _register_provenance_row(
                                batch=batch,
                                entity_type=DemoEntityType.PRODUCT_MEDIA,
                                external_id=f"{ext_id}-m{idx + 1}",
                                instance=m_obj,
                                payload_sha256=compute_media_digest(m_obj),
                                source_prov=src_prov,
                                image_prov=a_doc,
                                media_relative_path=m_obj.image.name,
                            )
                        for mlog_idx, mlog in enumerate(product.moderation_logs.order_by("id")):
                            _register_provenance_row(
                                batch=batch,
                                entity_type=DemoEntityType.CATALOG_MODERATION_LOG,
                                external_id=f"{ext_id}-modlog-{mlog_idx + 1}",
                                instance=mlog,
                                payload_sha256=hashlib.sha256(
                                    f"{product.slug}:{mlog.action}:{mlog.to_status}".encode("utf-8")
                                ).hexdigest(),
                                source_prov=src_prov,
                            )
                except Exception:
                    _cleanup_disk_media_list(created_files_in_tx)
                    raise

                imported_this_run += 1
                counts["products_created"] += 1
                counts["variants_created"] += len(created_variants)
                counts["media_created"] += len(created_media)
                lifecycle_counts[product.moderation_status] += 1
                brand_counts[product.brand.slug if product.brand_id else "unbranded"] += 1
                category_counts[product.category.slug] += 1

        except Exception:
            batch.status = BatchStatus.PARTIAL if imported_this_run > 0 else BatchStatus.FAILED
            batch.save(update_fields=["status", "updated_at"])
            raise

        summary = {
            "batch_id": resolved_batch_id,
            "manifest_version": manifest_version,
            "manifest_sha256": manifest_sha256,
            "dry_run": dry_run,
            "db_identity": db_identity,
            "staging_dir": bundle["staging_dir"],
            "counts": dict(counts),
            "lifecycle_counts": dict(sorted(lifecycle_counts.items())),
            "brand_counts": dict(sorted(brand_counts.items())),
            "category_counts_total_leaves": len(category_counts),
            "sample_stored_media_paths": media_paths_created[:5],
            "conflicts": conflicts,
            "manual_edits_preserved": manual_edits_preserved,
        }
        batch.status = BatchStatus.PARTIAL if counts["conflicted"] > 0 else BatchStatus.COMPLETED
        batch.completed_at = timezone.now()
        batch.summary_json = summary
        batch.save(update_fields=["status", "completed_at", "summary_json", "updated_at"])

    return summary
