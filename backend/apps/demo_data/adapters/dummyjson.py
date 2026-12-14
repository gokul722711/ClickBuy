"""DummyJSON metadata-only adapter (strictly excludes DummyJSON CDN product images)."""

from decimal import Decimal

from apps.demo_data.http_client import HttpClientError

from .base import BaseSourceAdapter, ExtractionResult, RawSourceRecord

DUMMYJSON_CATEGORY_MAP = {
    "smartphones": "electronics-smartphones-accessories",
    "laptops": "electronics-laptops-notebooks",
    "tablets": "electronics-tablets-ereaders",
    "mobile-accessories": "electronics-smartphones-accessories",
    "kitchen-accessories": "home-kitchen-appliances",
    "home-decoration": "home-cookware-living",
    "sports-accessories": "sports-outdoor-team",
}

USD_TO_INR_FACTOR = Decimal("84.00")


class DummyJsonAdapter(BaseSourceAdapter):
    """Extracts sanitized mock product metadata from DummyJSON without downloading CDN images."""

    source_id = "dummyjson_products"
    api_url = "https://dummyjson.com/products?limit=100&skip=0"

    def __init__(self, *, http_client):
        self.http_client = http_client

    def extract(self, *, quotas_by_category, rights_decision, retrieved_at):
        if not rights_decision.metadata_allowed:
            return ExtractionResult(
                source_id=self.source_id,
                status="blocked",
                notes=rights_decision.decision_reason,
            )

        try:
            payload, from_cache = self.http_client.get_json(self.api_url, source_id=self.source_id)
        except HttpClientError as exc:
            return ExtractionResult(
                source_id=self.source_id,
                status="error",
                notes=f"DummyJSON unavailable ({exc}); eligible slots substituted synthetically.",
            )

        remaining = dict(quotas_by_category)
        records = []
        rejected = []

        for item in payload.get("products", []):
            raw_cat = str(item.get("category", "")).strip().lower()
            mapped_cat = DUMMYJSON_CATEGORY_MAP.get(raw_cat)
            if not mapped_cat or remaining.get(mapped_cat, 0) <= 0:
                continue

            item_id = item.get("id")
            title = str(item.get("title", "")).strip()
            if not item_id or not title:
                rejected.append(
                    {
                        "source_id": self.source_id,
                        "source_record_id": str(item_id or "unknown"),
                        "reason": "Missing id or title in DummyJSON item.",
                    }
                )
                continue

            remaining[mapped_cat] -= 1
            raw_price = Decimal(str(item.get("price", "29.99")))
            inr_price = max(
                Decimal("199.00"), (raw_price * USD_TO_INR_FACTOR).quantize(Decimal("0.01"))
            )
            weight_g = max(50, int(float(item.get("weight", 1) or 1) * 100))

            # Build strictly schema-conformant specs; keep DummyJSON CDN image URLs disabled.
            if mapped_cat == "electronics-smartphones-accessories":
                specs = {
                    "warranty_months": 12,
                    "weight_grams": weight_g,
                    "battery_mah": 4500,
                    "supports_5g": True,
                }
                variants = [{"color": "obsidian_black", "storage_gb": "128"}]
                brand_slug = "aethertech"
            elif mapped_cat.startswith("electronics-"):
                specs = {"warranty_months": 12, "weight_grams": weight_g}
                variants = [{"color": "glacier_silver"}]
                brand_slug = "voltpeak"
            elif mapped_cat.startswith("home-"):
                specs = {"warranty_months": 12}
                variants = [{"color": "glacier_silver"}]
                brand_slug = "purebotanics"
            else:
                specs = {"weight_grams": weight_g}
                variants = [{"color": "obsidian_black"}]
                brand_slug = "voltpeak"

            records.append(
                RawSourceRecord(
                    source_id=self.source_id,
                    source_name="DummyJSON Products API",
                    source_record_id=f"dummyjson-{item_id}",
                    source_url=f"https://dummyjson.com/products/{item_id}",
                    retrieved_at=retrieved_at,
                    classification="public_dataset_derived",
                    raw_title=title,
                    raw_description=str(item.get("description", "")).strip()
                    or f"Schema-adapted item based on DummyJSON template #{item_id}.",
                    raw_short_description=f"{title} — derived demo catalog listing.",
                    category_slug=mapped_cat,
                    brand_slug=brand_slug,
                    source_brand=str(item.get("brand", "")).strip(),
                    model_name=title,
                    model_number="",
                    gtin="",
                    mpn="",
                    specifications=specs,
                    variant_candidates=variants,
                    reference_price_inr=str(inr_price),
                    raw_image_url="",
                    raw_image_license=rights_decision.image_license,
                    metadata_license=rights_decision.metadata_license,
                    metadata_approval_status=rights_decision.metadata_approval_status,
                    image_approval_status="verified",
                    attribution_text=rights_decision.attribution_text,
                    allow_image_download=False,
                    raw_payload={"id": item_id, "category": raw_cat},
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
