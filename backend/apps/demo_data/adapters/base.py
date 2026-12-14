"""Shared adapter contracts and raw source record structures."""

from dataclasses import dataclass, field


@dataclass
class RawSourceRecord:
    """Raw extracted record prior to Stage 2B canonical normalization."""

    source_id: str
    source_name: str
    source_record_id: str
    source_url: str
    retrieved_at: str
    classification: str
    raw_title: str
    raw_description: str
    raw_short_description: str
    category_slug: str
    brand_slug: str
    source_brand: str
    model_name: str
    model_number: str
    gtin: str
    mpn: str
    specifications: dict
    variant_candidates: list
    reference_price_inr: str
    raw_image_url: str = ""
    raw_image_license: str = ""
    metadata_license: str = ""
    metadata_approval_status: str = ""
    image_approval_status: str = ""
    attribution_text: str = ""
    allow_image_download: bool = False
    raw_payload: dict = field(default_factory=dict)
    substituted_from_source: str = ""
    substitution_reason: str = ""


@dataclass
class ExtractionResult:
    """Result bundle returned by any Stage 2B extraction adapter."""

    source_id: str
    records: list = field(default_factory=list)
    rejected: list = field(default_factory=list)
    substituted_count: int = 0
    requests_made: int = 0
    cache_hits: int = 0
    status: str = "ok"
    notes: str = ""


class BaseSourceAdapter:
    """Base contract for independently testable Stage 2B extraction adapters."""

    source_id = ""

    def extract(self, *, quotas_by_category, rights_decision, retrieved_at):
        """Extract raw records up to requested category quotas."""
        raise NotImplementedError
