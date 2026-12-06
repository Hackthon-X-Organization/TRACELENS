"""TraceLens exposure risk engine (methodology v1.0).

Explainable weighted scoring:

- Credential exposure indicators  30%
- Domain / infrastructure exposure 25%
- Repository exposure             20%
- Account exposure                15%
- Public information exposure     10%

Each category contributes ``weight x category_score`` where the category
score is derived from the highest active finding severity in that category,
scaled by evidence confidence. False positives, remediated and accepted-risk
findings are excluded. Weights are configurable by administrators and stored
in the ``settings`` table; the methodology version is stored with every
RiskScore so historical assessments remain interpretable.
"""
from __future__ import annotations

import hashlib
from typing import Any, Iterable

METHODOLOGY_VERSION = "1.0"

DEFAULT_WEIGHTS: dict[str, float] = {
    "credential_exposure": 0.30,
    "infrastructure": 0.25,
    "repository": 0.20,
    "account_exposure": 0.15,
    "public_information": 0.10,
}

CATEGORY_LABELS: dict[str, str] = {
    "credential_exposure": "Credential Exposure",
    "infrastructure": "Domain & Infrastructure",
    "repository": "Repository Exposure",
    "account_exposure": "Account Exposure",
    "public_information": "Public Information",
}

SEVERITY_BASE: dict[str, int] = {"critical": 100, "high": 75, "medium": 50, "low": 25, "info": 10}

# statuses excluded from scoring
INACTIVE_STATUSES = {"false_positive", "remediated", "accepted_risk"}


def classify(score: float) -> str:
    if score >= 75:
        return "Critical"
    if score >= 50:
        return "High"
    if score >= 25:
        return "Moderate"
    return "Low"


def normalize_weights(raw: dict[str, float] | None) -> dict[str, float]:
    weights = dict(DEFAULT_WEIGHTS)
    for k, v in (raw or {}).items():
        if k in weights and isinstance(v, (int, float)) and 0 <= v <= 1:
            weights[k] = float(v)
    total = sum(weights.values()) or 1.0
    return {k: v / total for k, v in weights.items()}


def _category_score(findings: Iterable[Any]) -> tuple[float, int]:
    """Return (score, active_count) for one category."""
    active = [f for f in findings if getattr(f, "status", None) not in INACTIVE_STATUSES]
    if not active:
        return 0.0, 0
    best = 0.0
    for f in active:
        base = SEVERITY_BASE.get(getattr(f, "severity", "info"), 10)
        confidence = max(0, min(100, int(getattr(f, "confidence", 50) or 50)))
        factor = 0.5 + 0.5 * (confidence / 100.0)
        best = max(best, base * factor)
    return best, len(active)


def compute_risk(findings: Iterable[Any], weights_raw: dict[str, float] | None = None) -> dict[str, Any]:
    """Compute the explainable 0-100 weighted exposure score."""
    weights = normalize_weights(weights_raw)
    by_category: dict[str, list[Any]] = {c: [] for c in weights}
    status_counts: dict[str, int] = {}
    for f in findings:
        cat = getattr(f, "category", None)
        if cat in by_category:
            by_category[cat].append(f)
        st = getattr(f, "status", "new")
        status_counts[st] = status_counts.get(st, 0) + 1

    breakdown: dict[str, Any] = {}
    total = 0.0
    for cat, weight in weights.items():
        cat_score, active_count = _category_score(by_category[cat])
        contribution = weight * cat_score
        total += contribution
        top = sorted(
            by_category[cat],
            key=lambda f: SEVERITY_BASE.get(getattr(f, "severity", "info"), 10),
            reverse=True,
        )[:3]
        breakdown[cat] = {
            "label": CATEGORY_LABELS.get(cat, cat),
            "weight": round(weight, 4),
            "category_score": round(cat_score, 1),
            "weighted_contribution": round(contribution, 1),
            "active_findings": active_count,
            "top_titles": [getattr(f, "title", "") for f in top],
        }

    total = round(min(max(total, 0.0), 100.0), 1)
    explanation = [
        f"Score = sum(category weight x category score); methodology v{METHODOLOGY_VERSION}.",
        "Category score is driven by the highest active finding severity in the category, scaled by evidence confidence.",
        "False positives, remediated and accepted-risk findings are excluded from scoring.",
    ]
    for cat, info in breakdown.items():
        if info["active_findings"]:
            explanation.append(
                f"{info['label']}: {info['active_findings']} active finding(s), "
                f"contribution {info['weighted_contribution']:.1f} points (weight {info['weight']*100:.0f}%)."
            )
    if total == 0:
        explanation.append("No active findings: exposure score is 0.")
    return {
        "score": total,
        "classification": classify(total),
        "breakdown": breakdown,
        "explanation": explanation,
        "status_counts": status_counts,
        "methodology_version": METHODOLOGY_VERSION,
    }


def make_dedup_key(module: str, category: str, title: str, identifier: str) -> str:
    """Stable hash used to deduplicate identical findings within an assessment."""
    raw = f"{module}|{category}|{title.strip().lower()}|{identifier.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
