"""Explicitly blocked adapter for Kaggle assets pending independent licensing clearance."""

from .base import BaseSourceAdapter, ExtractionResult


class KaggleBlockedAdapter(BaseSourceAdapter):
    """Blocks Kaggle Fashion download/extraction per Stage 2B policy until cleared."""

    source_id = "kaggle_fashion_product_images"

    def extract(self, *, quotas_by_category, rights_decision, retrieved_at):
        return ExtractionResult(
            source_id=self.source_id,
            records=[],
            rejected=[],
            status="excluded",
            notes=(
                "Blocked by Stage 2B licensing policy: Kaggle datasets/images excluded until "
                "third-party licensing is independently cleared."
            ),
        )
