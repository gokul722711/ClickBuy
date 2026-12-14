"""Conservative, FK-safe, batch-scoped cleanup service for demo provenance records."""

from collections import defaultdict

from django.apps import apps
from django.core.files.storage import storages
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import ProductMedia
from apps.vendors.models import VendorApplicationDocument

from .models import BatchStatus, DemoEntityType, DemoImportBatch, DemoImportRecord
from .safety import (
    compute_attribute_digest,
    compute_brand_digest,
    compute_category_digest,
    compute_inventory_digest,
    compute_media_digest,
    compute_option_digest,
    compute_product_digest,
    compute_user_digest,
    compute_variant_digest,
    compute_vendor_application_digest,
    compute_vendor_digest,
    compute_vendor_membership_digest,
    compute_vendor_offer_digest,
    compute_vendor_shipping_profile_digest,
    ensure_non_production_environment,
)


class DemoCleanupError(Exception):
    """Raised when batch cleanup cannot proceed safely or lacks confirmation."""


# Strict reverse dependency order honoring all PostgreSQL on_delete=PROTECT relations.
CLEANUP_ENTITY_ORDER = (
    DemoEntityType.REFUND_RECORD,
    DemoEntityType.RETURN_STATUS_HISTORY,
    DemoEntityType.RETURN_ITEM,
    DemoEntityType.RETURN_REQUEST,
    DemoEntityType.SHIPMENT_EVENT,
    DemoEntityType.SHIPMENT,
    DemoEntityType.PAYMENT_ATTEMPT,
    DemoEntityType.ORDER_STATUS_HISTORY,
    DemoEntityType.ORDER_ITEM,
    DemoEntityType.VENDOR_ORDER,
    DemoEntityType.ORDER,
    DemoEntityType.CHECKOUT_SUBMISSION,
    DemoEntityType.CART_ITEM,
    DemoEntityType.CART,
    DemoEntityType.CATALOG_MODERATION_LOG,
    DemoEntityType.STOCK_MOVEMENT,
    DemoEntityType.INVENTORY,
    DemoEntityType.VENDOR_OFFER,
    DemoEntityType.PRODUCT_MEDIA,
    DemoEntityType.PRODUCT_VARIANT,
    DemoEntityType.PRODUCT,
    DemoEntityType.VENDOR_SHIPPING_PROFILE,
    DemoEntityType.VENDOR_APPLICATION_DOCUMENT,
    DemoEntityType.VENDOR_APPLICATION_HISTORY,
    DemoEntityType.VENDOR_APPLICATION,
    DemoEntityType.VENDOR_MEMBERSHIP,
    DemoEntityType.VENDOR,
    DemoEntityType.NOTIFICATION,
    DemoEntityType.ADDRESS,
    DemoEntityType.USER_PREFERENCE,
    DemoEntityType.USER_ROLE,
    DemoEntityType.CUSTOMER_PROFILE,
    DemoEntityType.USER,
    DemoEntityType.AUDIT_LOG,
    DemoEntityType.ATTRIBUTE_OPTION,
    DemoEntityType.CATEGORY_ATTRIBUTE,
    DemoEntityType.BRAND,
    DemoEntityType.CATEGORY,
)

ENTITY_ORDER_INDEX = {entity_type: idx for idx, entity_type in enumerate(CLEANUP_ENTITY_ORDER)}

DIGEST_COMPUTERS = {
    DemoEntityType.CATEGORY: compute_category_digest,
    DemoEntityType.BRAND: compute_brand_digest,
    DemoEntityType.CATEGORY_ATTRIBUTE: compute_attribute_digest,
    DemoEntityType.ATTRIBUTE_OPTION: compute_option_digest,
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

SELECT_RELATED_BY_MODEL = {
    ("catalog", "category"): ("parent",),
    ("catalog", "categoryattribute"): ("category",),
    ("catalog", "attributeoption"): ("attribute__category",),
    ("catalog", "product"): ("category", "brand"),
    ("catalog", "productvariant"): ("product",),
    ("catalog", "productmedia"): ("product", "variant"),
    ("catalog", "vendoroffer"): ("vendor", "product_variant"),
    ("catalog", "inventory"): ("vendor", "vendor_offer"),
    ("vendors", "vendorapplication"): ("applicant", "approved_vendor"),
    ("vendors", "vendormembership"): ("user", "vendor", "role"),
    ("shipping", "vendorshippingprofile"): ("vendor",),
}


def _model_key(model_cls):
    return (model_cls._meta.app_label, model_cls._meta.model_name)


def _normalize_pks(pk_strings):
    return [int(pk) if str(pk).isdigit() else pk for pk in pk_strings]


def _extract_media_info(rec, obj):
    """Return (storage_alias, relative_path) if entity owns a public or private file."""
    path = (rec.media_relative_path or "").strip()
    if rec.entity_type == DemoEntityType.VENDOR_APPLICATION_DOCUMENT:
        if not path and getattr(obj, "file", None):
            path = obj.file.name
        return ("private", path) if path else (None, "")
    if rec.entity_type == DemoEntityType.PRODUCT_MEDIA:
        if not path and getattr(obj, "image", None):
            path = obj.image.name
        return ("default", path) if path else (None, "")
    return ("default", path) if path else (None, "")


def _prefetch_reverse_links(candidate_items):
    """Build in-memory reverse FK lookup map via one bulk query per relation."""
    pks_by_model = defaultdict(list)
    model_classes = {}
    for item in candidate_items:
        mkey = _model_key(item["model_cls"])
        model_classes[mkey] = item["model_cls"]
        pks_by_model[mkey].append(item["obj"].pk)

    reverse_links = defaultdict(list)
    for mkey, model_cls in model_classes.items():
        parent_pks = pks_by_model[mkey]
        if not parent_pks:
            continue
        for rel in model_cls._meta.related_objects:
            if rel.field.many_to_many:
                continue
            related_model = rel.related_model
            if related_model is DemoImportRecord:
                continue
            rkey = _model_key(related_model)
            attname = rel.field.attname
            rows = related_model._base_manager.filter(
                **{f"{attname}__in": parent_pks}
            ).values_list(attname, "pk")
            for parent_pk, child_pk in rows:
                if parent_pk is not None:
                    reverse_links[(mkey, str(parent_pk))].append(
                        (rkey, related_model.__name__, rel.field.name, str(child_pk))
                    )
    return reverse_links


def cleanup_demo_dataset(
    *,
    batch_id,
    execute=False,
    confirm_batch=None,
    include_manually_modified=False,
):
    """
    Inspect or conservatively delete entities owned by `batch_id`.

    Defaults to read-only dry-run mode. Actual deletion requires execute=True and
    confirm_batch == batch_id.
    """
    ensure_non_production_environment()

    if not batch_id or not str(batch_id).strip():
        raise DemoCleanupError("Explicit --batch <batch_id> is required.")

    if execute and confirm_batch != batch_id:
        raise DemoCleanupError(
            "Destructive cleanup refused without matching confirmation: "
            f"pass --execute --confirm-batch={batch_id}."
        )

    batch = DemoImportBatch.objects.filter(batch_id=batch_id).first()
    if batch is None:
        raise DemoCleanupError(f"DemoImportBatch '{batch_id}' does not exist.")

    records = list(DemoImportRecord.objects.filter(batch=batch).order_by("created_at", "id"))

    # Bulk preload cross-batch reference index once
    other_refs_map = defaultdict(list)
    for app_lbl, mdl, tpk, other_bid in (
        DemoImportRecord.objects.exclude(batch=batch)
        .values_list("target_app_label", "target_model", "target_pk", "batch__batch_id")
    ):
        other_refs_map[(app_lbl, mdl, tpk)].append(other_bid)

    # Bulk preload live DB objects per model with select_related
    pks_by_model = defaultdict(list)
    for rec in records:
        if rec.is_owned_by_batch and (
            rec.target_app_label,
            rec.target_model,
            rec.target_pk,
        ) not in other_refs_map:
            pks_by_model[(rec.target_app_label, rec.target_model)].append(rec.target_pk)

    loaded_objs = {}
    for (app_lbl, mdl_name), pk_list in pks_by_model.items():
        model_cls = apps.get_model(app_lbl, mdl_name)
        qs = model_cls._base_manager.all()
        sr = SELECT_RELATED_BY_MODEL.get((app_lbl, mdl_name))
        if sr:
            qs = qs.select_related(*sr)
        for obj in qs.filter(pk__in=_normalize_pks(pk_list)):
            loaded_objs[(app_lbl, mdl_name, str(obj.pk))] = (model_cls, obj)

    candidate_items = []
    blocked = []
    missing_orphans = []

    for rec in records:
        base_entry = {
            "record_pk": rec.pk,
            "entity_type": rec.entity_type,
            "external_id": rec.external_id,
            "target_model": f"{rec.target_app_label}.{rec.target_model}",
            "target_pk": rec.target_pk,
        }

        if not rec.is_owned_by_batch:
            blocked.append(
                {
                    **base_entry,
                    "reason": "ownership_not_owned",
                    "detail": "Record is marked is_owned_by_batch=False (reused external entity).",
                }
            )
            continue

        other_ids = other_refs_map.get(
            (rec.target_app_label, rec.target_model, rec.target_pk)
        )
        if other_ids:
            blocked.append(
                {
                    **base_entry,
                    "reason": "ownership_ambiguity",
                    "detail": f"Entity also referenced by DemoImportBatch {other_ids}.",
                }
            )
            continue

        found = loaded_objs.get((rec.target_app_label, rec.target_model, rec.target_pk))
        if found is None:
            missing_orphans.append(rec)
            continue
        model_cls, obj = found

        digest_fn = DIGEST_COMPUTERS.get(rec.entity_type)
        if digest_fn is not None and not include_manually_modified:
            live_digest = digest_fn(obj)
            if live_digest != rec.payload_sha256:
                blocked.append(
                    {
                        **base_entry,
                        "reason": "manual_edit_detected",
                        "detail": (
                            "Live record differs from seeded payload_sha256; "
                            "preserved against deletion."
                        ),
                    }
                )
                continue

        candidate_items.append({"record": rec, "model_cls": model_cls, "obj": obj})

    # Precompute all reverse references in bulk, then resolve blockers purely in memory.
    reverse_links = _prefetch_reverse_links(candidate_items)
    deletable_refs = defaultdict(set)
    for item in candidate_items:
        deletable_refs[_model_key(item["model_cls"])].add(item["record"].target_pk)

    changed = True
    while changed:
        changed = False
        next_candidates = []
        for item in candidate_items:
            rec = item["record"]
            mkey = _model_key(item["model_cls"])
            ref_blockers = []
            for rkey, rname, field_name, child_pk in reverse_links.get(
                (mkey, rec.target_pk), ()
            ):
                if child_pk not in deletable_refs.get(rkey, set()):
                    ref_blockers.append(
                        f"Referenced by non-deletable {rname}(pk={child_pk}) via {field_name}"
                    )
            if ref_blockers:
                deletable_refs[mkey].discard(rec.target_pk)
                blocked.append(
                    {
                        "record_pk": rec.pk,
                        "entity_type": rec.entity_type,
                        "external_id": rec.external_id,
                        "target_model": f"{rec.target_app_label}.{rec.target_model}",
                        "target_pk": rec.target_pk,
                        "reason": "external_or_retained_reference",
                        "detail": "; ".join(ref_blockers),
                    }
                )
                changed = True
            else:
                next_candidates.append(item)
        candidate_items = next_candidates

    # Sort deletable items by strict reverse FK dependency order (and deepest category first).
    def _sort_key(item):
        rec = item["record"]
        obj = item["obj"]
        tier = ENTITY_ORDER_INDEX.get(rec.entity_type, 999)
        sub_order = (
            -int(getattr(obj, "depth", 0)) if rec.entity_type == DemoEntityType.CATEGORY else 0
        )
        return (tier, sub_order, -int(getattr(obj, "pk", 0)))

    ordered_items = sorted(candidate_items, key=_sort_key)

    # Evaluate shared media protection in bulk against retained DB rows.
    media_candidates = []
    seen_media = set()
    public_paths = []
    private_paths = []
    for item in ordered_items:
        storage_alias, rel_path = _extract_media_info(item["record"], item["obj"])
        if not rel_path:
            continue
        media_key = (storage_alias, rel_path)
        if media_key in seen_media:
            continue
        seen_media.add(media_key)
        media_candidates.append(media_key)
        if storage_alias == "private":
            private_paths.append(rel_path)
        else:
            public_paths.append(rel_path)

    retained_public = set()
    if public_paths:
        deleting_media_pks = _normalize_pks(deletable_refs.get(_model_key(ProductMedia), set()))
        retained_public = set(
            ProductMedia.objects.filter(image__in=public_paths)
            .exclude(pk__in=deleting_media_pks)
            .values_list("image", flat=True)
        )

    retained_private = set()
    if private_paths:
        deleting_doc_pks = _normalize_pks(
            deletable_refs.get(_model_key(VendorApplicationDocument), set())
        )
        retained_private = set(
            VendorApplicationDocument.objects.filter(file__in=private_paths)
            .exclude(pk__in=deleting_doc_pks)
            .values_list("file", flat=True)
        )

    media_to_delete = []
    shared_media_retained = []
    for storage_alias, rel_path in media_candidates:
        is_shared = (
            rel_path in retained_private
            if storage_alias == "private"
            else rel_path in retained_public
        )
        if is_shared:
            shared_media_retained.append(
                {
                    "storage": storage_alias,
                    "path": rel_path,
                    "reason": "Referenced by retained DB record outside cleanup set.",
                }
            )
        else:
            media_to_delete.append({"storage": storage_alias, "path": rel_path})

    summary = {
        "batch_id": batch_id,
        "dry_run": not execute,
        "eligible_count": len(ordered_items),
        "blocked_count": len(blocked),
        "missing_orphan_records": len(missing_orphans),
        "eligible_by_type": {},
        "blocked": blocked,
        "media_to_delete": media_to_delete,
        "shared_media_retained": shared_media_retained,
        "deleted_count": 0,
        "deleted_media_count": 0,
    }
    for item in ordered_items:
        et = item["record"].entity_type
        summary["eligible_by_type"][et] = summary["eligible_by_type"].get(et, 0) + 1

    if not execute:
        return summary

    deleted_record_pks = [orphan.pk for orphan in missing_orphans]
    with transaction.atomic():
        for item in ordered_items:
            obj = item["obj"]
            et = item["record"].entity_type
            if et == DemoEntityType.PRODUCT and getattr(obj, "merged_into_id", None) is not None:
                obj.merged_into = None
                obj.save(update_fields=["merged_into"])
            elif (
                et == DemoEntityType.VENDOR_APPLICATION
                and getattr(obj, "previous_application_id", None) is not None
            ):
                obj.previous_application = None
                obj.save(update_fields=["previous_application"])
            elif (
                et == DemoEntityType.VENDOR_APPLICATION_DOCUMENT
                and getattr(obj, "replaced_by_id", None) is not None
            ):
                obj.replaced_by = None
                obj.save(update_fields=["replaced_by"])

        for item in ordered_items:
            item["obj"].delete()
            deleted_record_pks.append(item["record"].pk)
            summary["deleted_count"] += 1

        if deleted_record_pks:
            DemoImportRecord.objects.filter(pk__in=deleted_record_pks).delete()

        remaining = DemoImportRecord.objects.filter(batch=batch, is_owned_by_batch=True).exists()
        batch.status = BatchStatus.PARTIAL if (blocked or remaining) else BatchStatus.ROLLED_BACK
        batch.completed_at = timezone.now()
        batch.summary_json = summary
        batch.save(update_fields=["status", "completed_at", "summary_json", "updated_at"])

    for media_entry in media_to_delete:
        storage = storages[media_entry["storage"]]
        if storage.exists(media_entry["path"]):
            storage.delete(media_entry["path"])
            summary["deleted_media_count"] += 1

    return summary
