"""Extraction adapters for Stage 2B demo product staging."""

from .base import BaseSourceAdapter, ExtractionResult, RawSourceRecord
from .dummyjson import DummyJsonAdapter
from .kaggle import KaggleBlockedAdapter
from .openfacts import OpenBeautyFactsAdapter, OpenFoodFactsAdapter
from .openicecat import OpenIcecatAdapter
from .synthetic import SyntheticProductAdapter

__all__ = [
    "BaseSourceAdapter",
    "DummyJsonAdapter",
    "ExtractionResult",
    "KaggleBlockedAdapter",
    "OpenBeautyFactsAdapter",
    "OpenFoodFactsAdapter",
    "OpenIcecatAdapter",
    "RawSourceRecord",
    "SyntheticProductAdapter",
]
