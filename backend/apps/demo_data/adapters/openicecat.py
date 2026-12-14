"""Optional Open Icecat adapter (disabled unless authorized credentials & rights exist)."""

from apps.demo_data.http_client import HttpClientError

from .base import BaseSourceAdapter, ExtractionResult, RawSourceRecord


class OpenIcecatAdapter(BaseSourceAdapter):
    """Optional Open Icecat adapter requiring explicit authorization and brand verification."""

    source_id = "open_icecat"

    def __init__(self, *, http_client, authorized=False, feed_url=None, auth_headers=None):
        self.http_client = http_client
        self.authorized = authorized
        self.feed_url = feed_url
        self.auth_headers = auth_headers or {}

    def extract(self, *, quotas_by_category, rights_decision, retrieved_at):
        if not self.authorized or not rights_decision.metadata_allowed or not self.feed_url:
            return ExtractionResult(
                source_id=self.source_id,
                status="skipped",
                notes=rights_decision.decision_reason,
            )

        try:
            payload, from_cache = self.http_client.get_json(
                self.feed_url,
                source_id=self.source_id,
                extra_headers=self.auth_headers,
            )
        except HttpClientError as exc:
            return ExtractionResult(
                source_id=self.source_id,
                status="error",
                notes=f"Open Icecat unavailable ({exc}); skipped cleanly.",
            )

        remaining = dict(quotas_by_category)
        records = []
        rejected = []

        for item in payload.get("items", []):
            is_sponsor = bool(item.get("is_open_icecat_sponsor", False))
            cat_slug = item.get("category_slug", "electronics-laptops-notebooks")
            if not is_sponsor:
                rejected.append(
                    {
                        "source_id": self.source_id,
                        "source_record_id": str(item.get("icecat_id") or "unknown"),
                        "reason": ("Excluded: brand is not verified as an Open Icecat sponsor."),
                    }
                )
                continue
            if remaining.get(cat_slug, 0) <= 0:
                continue

            remaining[cat_slug] -= 1
            records.append(
                RawSourceRecord(
                    source_id=self.source_id,
                    source_name="Open Icecat Product Catalog",
                    source_record_id=f"icecat-{item['icecat_id']}",
                    source_url=str(item.get("url", "https://icecat.com")),
                    retrieved_at=retrieved_at,
                    classification="real_public_source",
                    raw_title=item["title"],
                    raw_description=item.get("description", item["title"]),
                    raw_short_description=item.get("short_description", item["title"]),
                    category_slug=cat_slug,
                    brand_slug=item.get("brand_slug", "aethertech"),
                    source_brand=item.get("brand_name", ""),
                    model_name=item.get("model_name", item["title"]),
                    model_number=item.get("mpn", ""),
                    gtin=item.get("gtin", ""),
                    mpn=item.get("mpn", ""),
                    specifications=item.get(
                        "specifications", {"warranty_months": 12, "weight_grams": 1200}
                    ),
                    variant_candidates=item.get("variants", [{"color": "obsidian_black"}]),
                    reference_price_inr=str(item.get("reference_price_inr", "49999.00")),
                    raw_image_url=item.get("image_url", "")
                    if rights_decision.image_download_allowed
                    else "",
                    raw_image_license=rights_decision.image_license,
                    metadata_license=rights_decision.metadata_license,
                    metadata_approval_status=rights_decision.metadata_approval_status,
                    image_approval_status=rights_decision.image_approval_status,
                    attribution_text=rights_decision.attribution_text,
                    allow_image_download=bool(
                        rights_decision.image_download_allowed and item.get("image_url")
                    ),
                    raw_payload=item,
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
