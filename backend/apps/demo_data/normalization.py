"""Canonical product normalization, attribute compatibility checking, and deduplication."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from django.utils.text import slugify

from apps.catalog.models import compute_attribute_signature, normalize_product_title

from .taxonomy import CATEGORY_ATTRIBUTES, DOCUMENTED_BRANDS, LEAF_CATEGORIES, ROOT_CATEGORIES


class NormalizationError(Exception):
    """Raised when a raw source record cannot safely normalize into ClickBuy schema."""


LEAF_TO_ROOT = {leaf_slug: root_slug for root_slug, leaf_slug, _, _ in LEAF_CATEGORIES}
ROOT_SLUGS = {r["slug"] for r in ROOT_CATEGORIES}
BRAND_SLUGS = {b["slug"] for b in DOCUMENTED_BRANDS}


def build_effective_attribute_map():
    """Construct inherited attribute lookup matching apps.catalog.selectors cleanly without DB."""
    attrs_by_category = {}
    for attr in CATEGORY_ATTRIBUTES:
        attrs_by_category.setdefault(attr["category_slug"], {})[attr["code"]] = attr

    effective_by_leaf = {}
    for root_slug, leaf_slug, _, _ in LEAF_CATEGORIES:
        merged = {}
        for code, attr in attrs_by_category.get(root_slug, {}).items():
            if attr.get("inherit_to_children", True):
                merged[code] = attr
        for code, attr in attrs_by_category.get(leaf_slug, {}).items():
            merged[code] = attr
        effective_by_leaf[leaf_slug] = merged
    return effective_by_leaf


EFFECTIVE_ATTRIBUTES_BY_LEAF = build_effective_attribute_map()


def _validate_single_value(attr, raw_val):
    dtype = attr["data_type"]
    rules = attr.get("validation_rules", {})
    allowed = {opt[0] for opt in attr.get("options", ())}

    if dtype == "text":
        if not isinstance(raw_val, str) or not raw_val.strip():
            return "Expected a non-empty text string."
        if "max_length" in rules and len(raw_val) > int(rules["max_length"]):
            return f"Length exceeds max_length {rules['max_length']}."
        return None

    if dtype == "integer":
        if isinstance(raw_val, bool) or not isinstance(raw_val, int):
            return "Expected an integer."
        if "min" in rules and raw_val < int(rules["min"]):
            return f"Must be >= {rules['min']}."
        if "max" in rules and raw_val > int(rules["max"]):
            return f"Must be <= {rules['max']}."
        return None

    if dtype == "decimal":
        if isinstance(raw_val, bool):
            return "Expected a decimal number."
        try:
            num = Decimal(str(raw_val))
        except InvalidOperation, ValueError:
            return "Expected a decimal number."
        if "min" in rules and num < Decimal(str(rules["min"])):
            return f"Must be >= {rules['min']}."
        if "max" in rules and num > Decimal(str(rules["max"])):
            return f"Must be <= {rules['max']}."
        return None

    if dtype == "boolean":
        return None if isinstance(raw_val, bool) else "Expected a boolean."

    if dtype == "date":
        if not isinstance(raw_val, str):
            return "Expected an ISO date string."
        try:
            date.fromisoformat(raw_val)
            return None
        except ValueError:
            return "Invalid ISO date."

    if dtype == "select":
        if not isinstance(raw_val, str) or raw_val not in allowed:
            return f"Value '{raw_val}' not in allowed options {sorted(allowed)}."
        return None

    if dtype == "multi_select":
        if not isinstance(raw_val, list) or not raw_val:
            return "Expected non-empty option list."
        bad = [v for v in raw_val if not isinstance(v, str) or v not in allowed]
        if bad:
            return f"Invalid option(s): {bad}."
        return None

    return None


def validate_attributes_in_memory(category_slug, specifications, variant_attributes_list):
    """
    Validate specifications and variant dicts against Stage 2A schema rules without DB access.
    """
    if category_slug not in EFFECTIVE_ATTRIBUTES_BY_LEAF:
        raise NormalizationError(f"Unknown or non-sellable category slug '{category_slug}'.")

    effective = EFFECTIVE_ATTRIBUTES_BY_LEAF[category_slug]
    spec_schema = {c: a for c, a in effective.items() if not a.get("is_variant_axis", False)}
    var_schema = {c: a for c, a in effective.items() if a.get("is_variant_axis", False)}

    unknown_specs = sorted(set(specifications.keys()) - set(spec_schema.keys()))
    if unknown_specs:
        raise NormalizationError(
            f"Unknown or variant-axis attribute keys in specifications: {unknown_specs}."
        )

    for code, attr in spec_schema.items():
        if attr.get("is_required", False) and code not in specifications:
            raise NormalizationError(
                f"Missing required specification '{code}' for '{category_slug}'."
            )
        if code in specifications:
            err = _validate_single_value(attr, specifications[code])
            if err:
                raise NormalizationError(f"Specification '{code}': {err}")

    if not variant_attributes_list:
        raise NormalizationError("At least one canonical variant candidate is required.")

    seen_signatures = set()
    for var_attrs in variant_attributes_list:
        unknown_vars = sorted(set(var_attrs.keys()) - set(var_schema.keys()))
        if unknown_vars:
            raise NormalizationError(
                f"Unknown or non-variant attribute keys in variant_attributes: {unknown_vars}."
            )
        for code, attr in var_schema.items():
            if attr.get("is_required", False) and code not in var_attrs:
                raise NormalizationError(
                    f"Missing required variant axis '{code}' for '{category_slug}'."
                )
            if code in var_attrs:
                err = _validate_single_value(attr, var_attrs[code])
                if err:
                    raise NormalizationError(f"Variant axis '{code}': {err}")

        sig = compute_attribute_signature(var_attrs)
        if sig in seen_signatures:
            raise NormalizationError(
                f"Duplicate variant attribute combination detected: {var_attrs}."
            )
        seen_signatures.add(sig)


def normalize_raw_product(
    raw,
    *,
    dataset_batch_id,
    external_id,
    planned_offer_count,
    lifecycle_target,
):
    """
    Normalize RawSourceRecord into canonical product & variant staging dictionaries.
    """
    title_clean = re.sub(r"\s+", " ", (raw.raw_title or "").strip())
    if not title_clean:
        raise NormalizationError("Empty product title.")

    cat_slug = raw.category_slug
    if cat_slug not in LEAF_TO_ROOT:
        raise NormalizationError(
            f"Category slug '{cat_slug}' is not a valid Stage 2A leaf category."
        )

    brand_slug = raw.brand_slug or ""
    if brand_slug and brand_slug not in BRAND_SLUGS:
        raise NormalizationError(f"Brand slug '{brand_slug}' is not in documented Stage 2A brands.")

    gtin_clean = re.sub(r"\D", "", str(raw.gtin or "")) if raw.gtin else ""
    if raw.gtin and len(gtin_clean) not in {8, 12, 13, 14}:
        raise NormalizationError(f"Invalid non-empty GTIN format '{raw.gtin}'.")

    mpn_clean = (raw.mpn or "").strip()[:64]
    specs = dict(raw.specifications or {})
    var_candidates = list(raw.variant_candidates or [{}])
    validate_attributes_in_memory(cat_slug, specs, var_candidates)

    try:
        ref_price = Decimal(str(raw.reference_price_inr))
        if ref_price <= 0:
            raise InvalidOperation
    except (InvalidOperation, ValueError) as exc:
        raise NormalizationError(
            f"Invalid INR reference price '{raw.reference_price_inr}'."
        ) from exc

    slug_base = slugify(f"{title_clean}-{external_id}")[:200]
    short_desc = re.sub(r"\s+", " ", (raw.raw_short_description or title_clean).strip())[:300]
    full_desc = (raw.raw_description or short_desc).strip()

    variants = []
    for idx, var_attrs in enumerate(var_candidates):
        sig = compute_attribute_signature(var_attrs)
        suffix_parts = [f"{k}={v}" for k, v in sorted(var_attrs.items())]
        suffix_text = " · ".join(suffix_parts) if suffix_parts else "Standard"
        var_ext_id = f"{external_id}-v{idx + 1}"
        sku_code = slugify(f"{slug_base[:95]}-v{idx + 1}")[:120]
        variants.append(
            {
                "external_id": var_ext_id,
                "product_external_id": external_id,
                "sku_code": sku_code,
                "title_suffix": {"en": suffix_text},
                "variant_attributes": dict(var_attrs),
                "attribute_signature": sig,
                "gtin": gtin_clean if idx == 0 else "",
                "mpn": mpn_clean,
                "is_default": idx == 0,
                "is_active": lifecycle_target != "suspended",
                "planned_offer_count": planned_offer_count,
            }
        )

    product_doc = {
        "external_id": external_id,
        "dataset_batch_id": dataset_batch_id,
        "slug": slug_base,
        "title": {"en": title_clean},
        "normalized_title": normalize_product_title(title_clean),
        "short_description": {"en": short_desc},
        "description": {"en": full_desc},
        "category_slug": cat_slug,
        "root_category_slug": LEAF_TO_ROOT[cat_slug],
        "brand_slug": brand_slug or None,
        "source_brand": raw.source_brand,
        "model_name": (raw.model_name or title_clean)[:200],
        "model_number": (raw.model_number or "")[:64],
        "gtin": gtin_clean,
        "mpn": mpn_clean,
        "specifications": specs,
        "reference_price_inr": f"{ref_price:.2f}",
        "planned_offer_count": planned_offer_count,
        "lifecycle_target": lifecycle_target,
        "is_active": lifecycle_target != "suspended",
        "source_provenance": {
            "classification": raw.classification,
            "source_id": raw.source_id,
            "source_name": raw.source_name,
            "source_record_id": raw.source_record_id,
            "source_url": raw.source_url,
            "retrieved_at": raw.retrieved_at,
            "metadata_license": raw.metadata_license,
            "metadata_approval_status": raw.metadata_approval_status,
            "attribution_text": raw.attribution_text,
            "substituted_from_source": raw.substituted_from_source,
            "substitution_reason": raw.substitution_reason,
        },
        "image_provenance": {
            "source_image_url": raw.raw_image_url,
            "image_license": raw.raw_image_license,
            "image_approval_status": raw.image_approval_status,
            "allow_image_download": bool(raw.allow_image_download),
        },
    }

    return product_doc, variants


def conservative_deduplicate(normalized_products):
    """
    Detect conservative duplicate canonical products without merging merely similar titles.

    Matches only on exact non-empty GTIN, exact (category, brand, model_number), or exact
    (category, brand, normalized_title). Returns (unique_products, duplicates_rejected).
    """
    seen_gtin = {}
    seen_model = {}
    seen_identity = {}
    accepted = []
    rejected = []

    for prod in normalized_products:
        cat = prod["category_slug"]
        brand = prod["brand_slug"] or ""
        gtin = prod["gtin"]
        model_no = (prod["model_number"] or "").strip().lower()
        norm_title = prod["normalized_title"]

        dup_reason = ""
        if gtin and gtin in seen_gtin:
            dup_reason = f"Duplicate GTIN '{gtin}' already claimed by {seen_gtin[gtin]}."
        elif model_no and (cat, brand, model_no) in seen_model:
            dup_reason = (
                f"Duplicate (category, brand, model_number) matching "
                f"{seen_model[(cat, brand, model_no)]}."
            )
        elif (cat, brand, norm_title) in seen_identity:
            dup_reason = (
                f"Duplicate exact (category, brand, normalized_title) matching "
                f"{seen_identity[(cat, brand, norm_title)]}."
            )

        if dup_reason:
            rejected.append(
                {
                    "external_id": prod["external_id"],
                    "source_id": prod["source_provenance"]["source_id"],
                    "source_record_id": prod["source_provenance"]["source_record_id"],
                    "category_slug": cat,
                    "title": prod["title"]["en"],
                    "reason": dup_reason,
                }
            )
            continue

        if gtin:
            seen_gtin[gtin] = prod["external_id"]
        if model_no:
            seen_model[(cat, brand, model_no)] = prod["external_id"]
        seen_identity[(cat, brand, norm_title)] = prod["external_id"]
        accepted.append(prod)

    return accepted, rejected
