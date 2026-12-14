"""Licensing & rights policy gate separating metadata permission from image rights."""

from dataclasses import dataclass

PERMITTED_SOURCE_STATUSES = {"verified", "conditional"}
BLOCKED_SOURCE_STATUSES = {"pending_review", "excluded"}

# Sources explicitly forbidden in Stage 2B regardless of compilation MIT labels.
STAGE_2B_DISABLED_SOURCES = frozenset({"kaggle_fashion_product_images", "amazon_reviews_2023"})


@dataclass(frozen=True)
class SourceRightsDecision:
    """Evaluated rights policy for a single manifest source entry."""

    source_id: str
    metadata_allowed: bool
    image_download_allowed: bool
    metadata_approval_status: str
    image_approval_status: str
    metadata_license: str
    image_license: str
    attribution_required: bool
    attribution_text: str
    decision_reason: str


def build_attribution_text(source_entry):
    """Build deterministic attribution text when source terms require attribution."""
    sid = source_entry["source_id"]
    if sid == "open_food_facts":
        return (
            "Metadata: Contains data from Open Food Facts, available under ODbL 1.0 / DbCL 1.0. "
            "Images (where used): Contributor photos licensed under CC BY-SA 3.0."
        )
    if sid == "open_beauty_facts":
        return (
            "Metadata: Contains data from Open Beauty Facts, available under ODbL 1.0 / DbCL 1.0. "
            "Images (where used): Contributor photos licensed under CC BY-SA 3.0."
        )
    if sid == "open_icecat":
        return "Open Icecat Open Content License (participating sponsoring brands only)."
    if sid == "dummyjson_products":
        return (
            "Schema template adapted from DummyJSON mock schema (MIT project codebase); "
            "external CDN product images excluded."
        )
    if sid == "kaggle_fashion_product_images":
        return "Excluded under Stage 2B policy pending independent clearing of dataset assets."
    return ""


def evaluate_source_rights(source_entry, *, open_icecat_authorized=False):
    """Evaluate metadata and image rights independently for a manifest source."""
    sid = source_entry["source_id"]
    meta_status = source_entry["metadata_approval_status"]
    img_status = source_entry["image_approval_status"]
    allow_img_flag = bool(source_entry.get("allow_image_download", False))

    if sid in STAGE_2B_DISABLED_SOURCES:
        return SourceRightsDecision(
            source_id=sid,
            metadata_allowed=False,
            image_download_allowed=False,
            metadata_approval_status="excluded",
            image_approval_status="excluded",
            metadata_license=source_entry["metadata_license"],
            image_license=source_entry["image_license"],
            attribution_required=True,
            attribution_text=build_attribution_text(source_entry),
            decision_reason=(
                f"Source '{sid}' excluded for Stage 2B until licensing/assets are cleared."
            ),
        )

    if sid == "open_icecat" and not open_icecat_authorized:
        return SourceRightsDecision(
            source_id=sid,
            metadata_allowed=False,
            image_download_allowed=False,
            metadata_approval_status="conditional",
            image_approval_status="conditional",
            metadata_license=source_entry["metadata_license"],
            image_license=source_entry["image_license"],
            attribution_required=True,
            attribution_text=build_attribution_text(source_entry),
            decision_reason=(
                "Optional Open Icecat integration skipped: credentials and sponsoring-brand "
                "authorization not enabled for this run."
            ),
        )

    metadata_allowed = meta_status in PERMITTED_SOURCE_STATUSES
    image_download_allowed = (
        metadata_allowed and allow_img_flag and (img_status in PERMITTED_SOURCE_STATUSES)
    )

    reason_parts = []
    if metadata_allowed:
        reason_parts.append(f"metadata permitted ({meta_status})")
    else:
        reason_parts.append(f"metadata blocked ({meta_status})")

    if image_download_allowed:
        reason_parts.append(f"image staging permitted ({img_status})")
    else:
        reason_parts.append(
            f"remote images blocked ({img_status}, allow_image_download={allow_img_flag}); "
            "use verified Pillow studio renders"
        )

    return SourceRightsDecision(
        source_id=sid,
        metadata_allowed=metadata_allowed,
        image_download_allowed=image_download_allowed,
        metadata_approval_status=meta_status,
        image_approval_status=img_status,
        metadata_license=source_entry["metadata_license"],
        image_license=source_entry["image_license"],
        attribution_required=bool(source_entry.get("attribution_required", False)),
        attribution_text=build_attribution_text(source_entry),
        decision_reason="; ".join(reason_parts),
    )
