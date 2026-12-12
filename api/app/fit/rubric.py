"""Deterministic fit rubric: weights come from settings, scores move in half points.

The score is an estimate of how well a resume covers a posting. It is not an ATS score.
See docs/FIT_RUBRIC.md for the written rubric.
"""

import math
from dataclasses import dataclass

from app.core.config import settings

RUBRIC_VERSION = "fit-rubric-v1"
MAX_SCORE = 5.0


@dataclass(frozen=True)
class Components:
    """Each value is in [0, 1], or None when the posting gives nothing to measure."""

    required: float | None
    preferred: float | None
    eligibility: float | None
    evidence: float | None


def weights() -> dict[str, float]:
    return {
        "required": settings.fit_weight_required,
        "preferred": settings.fit_weight_preferred,
        "eligibility": settings.fit_weight_eligibility,
        "evidence": settings.fit_weight_evidence,
    }


def round_to_half(value: float) -> float:
    """Round to the nearest 0.5, halves going up (no banker's rounding)."""
    return math.floor(value * 2 + 0.5) / 2


def score_from_components(components: Components) -> float | None:
    """Weighted mean of the applicable components, scaled to 0-5 in half-point steps."""
    configured = weights()
    values = {
        "required": components.required,
        "preferred": components.preferred,
        "eligibility": components.eligibility,
        "evidence": components.evidence,
    }
    total_weight = 0.0
    weighted = 0.0
    for name, value in values.items():
        if value is None:
            continue
        total_weight += configured[name]
        weighted += configured[name] * min(1.0, max(0.0, value))
    if total_weight <= 0:
        return None
    return min(MAX_SCORE, max(0.0, round_to_half(MAX_SCORE * weighted / total_weight)))
