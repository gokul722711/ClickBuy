"""Open Food Facts and Open Beauty Facts extraction adapters with ODbL / CC BY-SA enforcement."""

import re

from apps.demo_data.http_client import HttpClientError

from .base import BaseSourceAdapter, ExtractionResult, RawSourceRecord


def _parse_int_quantity(qty_text, *, default=250, min_val=5, max_val=50000):
    match = re.search(r"(\d+)", str(qty_text or ""))
    if not match:
        return default
    val = int(match.group(1))
    return max(min_val, min(max_val, val))


def _is_gtin_valid_format(code):
    cleaned = re.sub(r"\D", "", str(code or ""))
    return cleaned if len(cleaned) in {8, 12, 13, 14} else ""


class _BaseOpenFactsAdapter(BaseSourceAdapter):
    """Shared logic for Open Food Facts and Open Beauty Facts v2/search APIs."""

    api_url = ""
    source_name = ""
    default_brand_slug = "purebotanics"

    def __init__(self, *, http_client):
        self.http_client = http_client

    def _map_category_and_specs(self, item, quotas_remaining):
        raise NotImplementedError

    def extract(self, *, quotas_by_category, rights_decision, retrieved_at):
        if not rights_decision.metadata_allowed:
            return ExtractionResult(
                source_id=self.source_id,
                status="blocked",
                notes=rights_decision.decision_reason,
            )
        if rights_decision.attribution_required and not rights_decision.attribution_text.strip():
            return ExtractionResult(
                source_id=self.source_id,
                status="blocked",
                notes="Missing mandatory ODbL/CC BY-SA attribution text.",
            )

        try:
            payload, from_cache = self.http_client.get_json(self.api_url, source_id=self.source_id)
        except HttpClientError as exc:
            return ExtractionResult(
                source_id=self.source_id,
                status="error",
                notes=f"{self.source_name} unavailable ({exc}); eligible slots substituted.",
            )

        remaining = dict(quotas_by_category)
        records = []
        rejected = []

        for item in payload.get("products", []):
            title = str(item.get("product_name_en") or item.get("product_name") or "").strip()
            gtin = _is_gtin_valid_format(item.get("code"))
            if not title or not gtin:
                rejected.append(
                    {
                        "source_id": self.source_id,
                        "source_record_id": str(item.get("code") or "missing-code"),
                        "reason": "Missing English product_name or valid numeric GTIN/barcode.",
                    }
                )
                continue

            mapped = self._map_category_and_specs(item, remaining)
            if mapped is None:
                continue
            cat_slug, specs, ref_price = mapped
            remaining[cat_slug] -= 1

            # Only permit CC BY-SA contributor image if rights gate permits AND not restricted
            img_url = ""
            if rights_decision.image_download_allowed:
                candidate_url = str(
                    item.get("image_front_url") or item.get("image_url") or ""
                ).strip()
                rights_flag = str(item.get("images_rights", "")).lower()
                if (
                    candidate_url.startswith("https://")
                    and "all-rights-reserved" not in rights_flag
                ):
                    img_url = candidate_url

            records.append(
                RawSourceRecord(
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_record_id=gtin,
                    source_url=f"{self.base_item_url}/{gtin}",
                    retrieved_at=retrieved_at,
                    classification="real_public_source",
                    raw_title=title,
                    raw_description=str(item.get("generic_name") or title).strip(),
                    raw_short_description=f"{title} ({item.get('quantity') or 'Standard Pack'})",
                    category_slug=cat_slug,
                    brand_slug=self.default_brand_slug,
                    source_brand=str(item.get("brands", "")).strip(),
                    model_name=title,
                    model_number="",
                    gtin=gtin,
                    mpn="",
                    specifications=specs,
                    variant_candidates=[{}],
                    reference_price_inr=ref_price,
                    raw_image_url=img_url,
                    raw_image_license=(
                        rights_decision.image_license if img_url else "Pillow studio fallback"
                    ),
                    metadata_license=rights_decision.metadata_license,
                    metadata_approval_status=rights_decision.metadata_approval_status,
                    image_approval_status=rights_decision.image_approval_status
                    if img_url
                    else "verified",
                    attribution_text=rights_decision.attribution_text,
                    allow_image_download=bool(img_url),
                    raw_payload={"code": gtin, "categories_tags": item.get("categories_tags", [])},
                )
            )

        return ExtractionResult(
            source_id=self.source_id,
            records=records,
            rejected=rejected,
            requests_made=0 if from_cache else 1,
            cache_hits=1 if from_cache else 0,
            status="ok",
            notes=rights_decision.decision_reason,
        )


class OpenFoodFactsAdapter(_BaseOpenFactsAdapter):
    """Open Food Facts adapter for grocery & packaged food metadata/CC BY-SA images."""

    source_id = "open_food_facts"
    source_name = "Open Food Facts"
    base_item_url = "https://world.openfoodfacts.org/product"
    api_url = (
        "https://world.openfoodfacts.org/api/v2/search"
        "?countries_tags_en=india&fields=code,product_name,product_name_en,brands,quantity,"
        "generic_name,categories_tags,image_front_url,image_url&page_size=50"
    )

    def _map_category_and_specs(self, item, quotas_remaining):
        tags = " ".join(str(t).lower() for t in item.get("categories_tags", []))
        if "beverage" in tags or "tea" in tags or "coffee" in tags or "juice" in tags:
            preferred = "grocery-pantry-beverages"
        else:
            preferred = "grocery-snacks-staples"

        fallback = (
            "grocery-snacks-staples"
            if preferred == "grocery-pantry-beverages"
            else "grocery-pantry-beverages"
        )
        cat_slug = (
            preferred
            if quotas_remaining.get(preferred, 0) > 0
            else fallback
            if quotas_remaining.get(fallback, 0) > 0
            else None
        )
        if cat_slug is None:
            return None

        grams = _parse_int_quantity(item.get("quantity"), default=250, min_val=10, max_val=50000)
        return cat_slug, {"net_weight_grams": grams, "shelf_life_months": 12}, "249.00"


class OpenBeautyFactsAdapter(_BaseOpenFactsAdapter):
    """Open Beauty Facts adapter for skincare & fragrance metadata/CC BY-SA images."""

    source_id = "open_beauty_facts"
    source_name = "Open Beauty Facts"
    base_item_url = "https://world.openbeautyfacts.org/product"
    api_url = (
        "https://world.openbeautyfacts.org/api/v2/search"
        "?fields=code,product_name,product_name_en,brands,quantity,generic_name,"
        "categories_tags,image_front_url,image_url&page_size=60"
    )

    def _map_category_and_specs(self, item, quotas_remaining):
        tags = " ".join(str(t).lower() for t in item.get("categories_tags", []))
        if "perfume" in tags or "fragrance" in tags or "shampoo" in tags or "hair" in tags:
            preferred = "beauty-haircare-fragrance"
        else:
            preferred = "beauty-skincare"

        fallback = (
            "beauty-haircare-fragrance" if preferred == "beauty-skincare" else "beauty-skincare"
        )
        cat_slug = (
            preferred
            if quotas_remaining.get(preferred, 0) > 0
            else fallback
            if quotas_remaining.get(fallback, 0) > 0
            else None
        )
        if cat_slug is None:
            return None

        vol_ml = _parse_int_quantity(item.get("quantity"), default=100, min_val=5, max_val=5000)
        return cat_slug, {"volume_ml": vol_ml, "skin_type": "all"}, "599.00"
