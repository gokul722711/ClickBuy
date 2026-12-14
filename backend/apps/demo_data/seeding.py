"""Idempotent Stage 2A curated taxonomy, attribute, option, and brand seeding."""

from django.apps import apps
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import AttributeOption, Brand, Category, CategoryAttribute
from apps.catalog.services import (
    create_attribute_option,
    create_brand,
    create_category,
    create_category_attribute,
)

from .manifest import load_and_validate_manifest
from .models import (
    BatchStatus,
    DemoEntityType,
    DemoImportBatch,
    DemoImportRecord,
    SourceClassification,
)
from .safety import (
    compute_attribute_digest,
    compute_brand_digest,
    compute_category_digest,
    compute_option_digest,
    demo_dry_run_context,
    ensure_non_production_environment,
)
from .taxonomy import (
    CATEGORY_ATTRIBUTES,
    DOCUMENTED_BRANDS,
    LEAF_CATEGORIES,
    ROOT_CATEGORIES,
)


class DemoSeedConflictError(Exception):
    """Raised when an existing batch manifest digest or version conflicts."""


def _init_summary(batch_id, manifest_version, manifest_sha256, dry_run):
    return {
        "batch_id": batch_id,
        "manifest_version": manifest_version,
        "manifest_sha256": manifest_sha256,
        "dry_run": dry_run,
        "counts": {
            "created": 0,
            "reused_unchanged": 0,
            "skipped_manual_edit": 0,
            "conflicted": 0,
        },
        "entities": {
            "root_categories": 0,
            "leaf_categories": 0,
            "category_attributes": 0,
            "attribute_options": 0,
            "brands": 0,
        },
        "conflicts": [],
        "manual_edits_preserved": [],
    }


def _register_record(
    *,
    batch,
    entity_type,
    external_id,
    instance,
    payload_sha256,
    is_owned_by_batch,
):
    return DemoImportRecord.objects.create(
        batch=batch,
        entity_type=entity_type,
        external_id=external_id,
        target_app_label=instance._meta.app_label,
        target_model=instance._meta.model_name,
        target_public_id=getattr(instance, "public_id", None),
        target_pk=str(instance.pk),
        is_owned_by_batch=is_owned_by_batch,
        classification=SourceClassification.SYNTHETIC,
        source_name="ClickBuy Stage 1.1 Architecture & Manifest",
        source_url="",
        metadata_license="Internal project-generated synthetic taxonomy",
        image_license="",
        attribution_text="",
        media_relative_path="",
        payload_sha256=payload_sha256,
    )


def _process_entity(
    *,
    batch,
    entity_type,
    external_id,
    curated_digest,
    existing_lookup,
    create_fn,
    digest_fn,
    summary,
    entity_bucket,
):
    """Idempotently create, reuse, preserve manual edits on, or report conflicts for an entity."""
    record = DemoImportRecord.objects.filter(
        batch=batch,
        entity_type=entity_type,
        external_id=external_id,
    ).first()

    if record is not None:
        model_cls = apps.get_model(record.target_app_label, record.target_model)
        live_obj = model_cls.objects.filter(pk=record.target_pk).first()
        if live_obj is not None:
            live_digest = digest_fn(live_obj)
            summary["entities"][entity_bucket] += 1
            if live_digest != record.payload_sha256:
                summary["counts"]["skipped_manual_edit"] += 1
                summary["manual_edits_preserved"].append(
                    {"entity_type": entity_type, "external_id": external_id}
                )
                return live_obj
            summary["counts"]["reused_unchanged"] += 1
            return live_obj
        record.delete()

    existing_obj = existing_lookup()
    if existing_obj is not None:
        live_digest = digest_fn(existing_obj)
        if live_digest == curated_digest:
            _register_record(
                batch=batch,
                entity_type=entity_type,
                external_id=external_id,
                instance=existing_obj,
                payload_sha256=curated_digest,
                is_owned_by_batch=False,
            )
            summary["counts"]["reused_unchanged"] += 1
            summary["entities"][entity_bucket] += 1
            return existing_obj

        summary["counts"]["conflicted"] += 1
        summary["conflicts"].append(
            {
                "entity_type": entity_type,
                "external_id": external_id,
                "existing_pk": str(existing_obj.pk),
                "reason": (
                    "Existing record attributes diverge from Stage 1.1 definition; preserved."
                ),
            }
        )
        return existing_obj

    created_obj = create_fn()
    _register_record(
        batch=batch,
        entity_type=entity_type,
        external_id=external_id,
        instance=created_obj,
        payload_sha256=curated_digest,
        is_owned_by_batch=True,
    )
    summary["counts"]["created"] += 1
    summary["entities"][entity_bucket] += 1
    return created_obj


def seed_demo_taxonomy(
    *,
    manifest_path=None,
    architecture_doc_path=None,
    batch_id=None,
    dry_run=True,
    allow_manifest_upgrade=False,
):
    """
    Validate manifest and idempotently seed Stage 2A categories, attributes, options, and brands.
    """
    ensure_non_production_environment()

    validated = load_and_validate_manifest(
        manifest_path=manifest_path,
        architecture_doc_path=architecture_doc_path,
    )
    resolved_batch_id = batch_id or validated["batch_id"]
    manifest_version = validated["manifest_version"]
    manifest_sha256 = validated["manifest_sha256"]

    existing_batch = DemoImportBatch.objects.filter(batch_id=resolved_batch_id).first()
    if existing_batch is not None and not allow_manifest_upgrade:
        if (
            existing_batch.manifest_version != manifest_version
            or existing_batch.manifest_sha256 != manifest_sha256
        ):
            raise DemoSeedConflictError(
                f"Batch '{resolved_batch_id}' already exists with version "
                f"{existing_batch.manifest_version} ({existing_batch.manifest_sha256[:12]}...), "
                f"refusing silent overwrite by version {manifest_version} "
                f"({manifest_sha256[:12]}...). Use a new batch_id or pass --allow-manifest-upgrade."
            )

    summary = _init_summary(resolved_batch_id, manifest_version, manifest_sha256, dry_run)

    with demo_dry_run_context(dry_run=dry_run):
        with transaction.atomic():
            if existing_batch is None:
                batch = DemoImportBatch.objects.create(
                    batch_id=resolved_batch_id,
                    manifest_version=manifest_version,
                    manifest_sha256=manifest_sha256,
                    status=BatchStatus.IN_PROGRESS,
                    metadata_json={
                        "stage": "2A",
                        "root_categories": len(ROOT_CATEGORIES),
                        "leaf_categories": len(LEAF_CATEGORIES),
                        "brands": len(DOCUMENTED_BRANDS),
                    },
                )
            else:
                batch = DemoImportBatch.objects.select_for_update().get(pk=existing_batch.pk)
                batch.status = BatchStatus.IN_PROGRESS
                if allow_manifest_upgrade:
                    batch.manifest_version = manifest_version
                    batch.manifest_sha256 = manifest_sha256
                batch.save(
                    update_fields=[
                        "status",
                        "manifest_version",
                        "manifest_sha256",
                        "updated_at",
                    ]
                )

            categories_by_slug = {}

            # 1. Seed 8 root container categories (depth=0, allows_products=False)
            for root_def in ROOT_CATEGORIES:
                root_payload = {
                    "slug": root_def["slug"],
                    "parent_slug": None,
                    "name": root_def["name"],
                    "description": root_def["description"],
                    "allows_products": False,
                    "is_active": True,
                    "display_order": root_def["display_order"],
                }
                digest = compute_category_digest(root_payload)
                cat = _process_entity(
                    batch=batch,
                    entity_type=DemoEntityType.CATEGORY,
                    external_id=f"cat:{root_def['slug']}",
                    curated_digest=digest,
                    existing_lookup=lambda s=root_def["slug"]: (
                        Category.objects.select_related("parent").filter(slug=s).first()
                    ),
                    create_fn=lambda p=root_payload: create_category(
                        actor=None,
                        data={
                            "parent": None,
                            "slug": p["slug"],
                            "name": p["name"],
                            "description": p["description"],
                            "allows_products": False,
                            "is_active": True,
                            "display_order": p["display_order"],
                        },
                    ),
                    digest_fn=compute_category_digest,
                    summary=summary,
                    entity_bucket="root_categories",
                )
                categories_by_slug[root_def["slug"]] = cat

            # 2. Seed 26 sellable leaf categories (depth=1, allows_products=True)
            for parent_slug, leaf_slug, leaf_title, display_order in LEAF_CATEGORIES:
                parent_cat = categories_by_slug[parent_slug]
                leaf_payload = {
                    "slug": leaf_slug,
                    "parent_slug": parent_slug,
                    "name": {"en": leaf_title},
                    "description": {},
                    "allows_products": True,
                    "is_active": True,
                    "display_order": display_order,
                }
                digest = compute_category_digest(leaf_payload)
                cat = _process_entity(
                    batch=batch,
                    entity_type=DemoEntityType.CATEGORY,
                    external_id=f"cat:{leaf_slug}",
                    curated_digest=digest,
                    existing_lookup=lambda s=leaf_slug: (
                        Category.objects.select_related("parent").filter(slug=s).first()
                    ),
                    create_fn=lambda p=leaf_payload, pc=parent_cat: create_category(
                        actor=None,
                        data={
                            "parent": pc,
                            "slug": p["slug"],
                            "name": p["name"],
                            "description": {},
                            "allows_products": True,
                            "is_active": True,
                            "display_order": p["display_order"],
                        },
                    ),
                    digest_fn=compute_category_digest,
                    summary=summary,
                    entity_bucket="leaf_categories",
                )
                categories_by_slug[leaf_slug] = cat

            # 3. Seed CategoryAttributes & AttributeOptions
            for attr_def in CATEGORY_ATTRIBUTES:
                cat = categories_by_slug[attr_def["category_slug"]]
                attr_digest = compute_attribute_digest(attr_def)
                attr_ext_id = f"attr:{attr_def['category_slug']}:{attr_def['code']}"
                attr_obj = _process_entity(
                    batch=batch,
                    entity_type=DemoEntityType.CATEGORY_ATTRIBUTE,
                    external_id=attr_ext_id,
                    curated_digest=attr_digest,
                    existing_lookup=lambda c=cat, code=attr_def["code"]: (
                        CategoryAttribute.objects.select_related("category")
                        .filter(category=c, code=code)
                        .first()
                    ),
                    create_fn=lambda c=cat, ad=attr_def: create_category_attribute(
                        actor=None,
                        category=c,
                        data={
                            "code": ad["code"],
                            "labels": ad["labels"],
                            "data_type": ad["data_type"],
                            "unit": ad["unit"],
                            "validation_rules": ad["validation_rules"],
                            "is_required": ad["is_required"],
                            "is_searchable": ad["is_searchable"],
                            "is_filterable": ad["is_filterable"],
                            "is_displayable": ad["is_displayable"],
                            "is_variant_axis": ad["is_variant_axis"],
                            "inherit_to_children": ad["inherit_to_children"],
                            "display_order": ad["display_order"],
                            "is_active": True,
                        },
                    ),
                    digest_fn=compute_attribute_digest,
                    summary=summary,
                    entity_bucket="category_attributes",
                )

                for opt_value, opt_label, opt_order in attr_def["options"]:
                    opt_data = {
                        "value": opt_value,
                        "labels": {"en": opt_label},
                        "metadata": {},
                        "display_order": opt_order,
                        "is_active": True,
                    }
                    opt_digest = compute_option_digest(
                        opt_data,
                        attribute_code=attr_def["code"],
                        category_slug=attr_def["category_slug"],
                    )
                    opt_ext_id = f"opt:{attr_def['category_slug']}:{attr_def['code']}:{opt_value}"
                    _process_entity(
                        batch=batch,
                        entity_type=DemoEntityType.ATTRIBUTE_OPTION,
                        external_id=opt_ext_id,
                        curated_digest=opt_digest,
                        existing_lookup=lambda a=attr_obj, v=opt_value: (
                            AttributeOption.objects.select_related("attribute__category")
                            .filter(attribute=a, value=v)
                            .first()
                        ),
                        create_fn=lambda a=attr_obj, od=opt_data: create_attribute_option(
                            actor=None,
                            attribute_uuid=a.public_id,
                            data=od,
                        ),
                        digest_fn=compute_option_digest,
                        summary=summary,
                        entity_bucket="attribute_options",
                    )

            # 4. Seed documented Brands
            for brand_def in DOCUMENTED_BRANDS:
                brand_payload = {
                    "slug": brand_def["slug"],
                    "name": brand_def["name"],
                    "description": brand_def["description"],
                    "is_active": True,
                }
                brand_digest = compute_brand_digest(brand_payload)
                _process_entity(
                    batch=batch,
                    entity_type=DemoEntityType.BRAND,
                    external_id=f"brand:{brand_def['slug']}",
                    curated_digest=brand_digest,
                    existing_lookup=lambda s=brand_def["slug"]: Brand.objects.filter(
                        slug=s
                    ).first(),
                    create_fn=lambda bp=brand_payload: create_brand(
                        actor=None,
                        data=bp,
                    ),
                    digest_fn=compute_brand_digest,
                    summary=summary,
                    entity_bucket="brands",
                )

            batch.status = (
                BatchStatus.PARTIAL
                if summary["counts"]["conflicted"] > 0
                else BatchStatus.COMPLETED
            )
            batch.completed_at = timezone.now()
            batch.summary_json = summary
            batch.save(update_fields=["status", "completed_at", "summary_json", "updated_at"])

    return summary
