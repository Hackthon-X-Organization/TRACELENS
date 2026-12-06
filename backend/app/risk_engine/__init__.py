"""Exposure risk engine package."""
from .engine import (
    CATEGORY_LABELS,
    DEFAULT_WEIGHTS,
    METHODOLOGY_VERSION,
    SEVERITY_BASE,
    classify,
    compute_risk,
    make_dedup_key,
    normalize_weights,
)

__all__ = [
    "CATEGORY_LABELS", "DEFAULT_WEIGHTS", "METHODOLOGY_VERSION", "SEVERITY_BASE",
    "classify", "compute_risk", "make_dedup_key", "normalize_weights",
]
