"""Risk engine scoring, explainability and dedup tests."""
from __future__ import annotations

from types import SimpleNamespace

from app.risk_engine import (
    DEFAULT_WEIGHTS,
    classify,
    compute_risk,
    make_dedup_key,
    normalize_weights,
)


def F(severity="medium", confidence=50, status="new", category="infrastructure", title="T"):
    return SimpleNamespace(severity=severity, confidence=confidence, status=status,
                           category=category, title=title)


def test_weights_sum_to_one():
    w = normalize_weights(None)
    assert abs(sum(w.values()) - 1.0) < 1e-9
    assert DEFAULT_WEIGHTS["credential_exposure"] == 0.30


def test_classification_thresholds():
    assert classify(0) == "Low"
    assert classify(24.9) == "Low"
    assert classify(25) == "Moderate"
    assert classify(49.9) == "Moderate"
    assert classify(50) == "High"
    assert classify(74.9) == "High"
    assert classify(75) == "Critical"
    assert classify(100) == "Critical"


def test_empty_findings_zero_score():
    r = compute_risk([])
    assert r["score"] == 0.0
    assert r["classification"] == "Low"


def test_single_critical_credential_finding():
    r = compute_risk([F("critical", 100, category="credential_exposure")])
    # 0.30 * 100 = 30 points
    assert 29.9 <= r["score"] <= 30.1
    assert r["classification"] == "Moderate"
    assert r["breakdown"]["credential_exposure"]["active_findings"] == 1


def test_confidence_scales_score():
    a = compute_risk([F("critical", 100, category="infrastructure")])
    b = compute_risk([F("critical", 50, category="infrastructure")])
    assert a["score"] > b["score"]


def test_false_positive_and_remediated_excluded():
    r = compute_risk([
        F("critical", 100, status="false_positive", category="credential_exposure"),
        F("critical", 100, status="remediated", category="infrastructure"),
    ])
    assert r["score"] == 0.0
    assert r["status_counts"]["false_positive"] == 1


def test_max_severity_per_category():
    r = compute_risk([
        F("critical", 100, category="repository"),
        F("low", 100, category="repository"),
    ])
    # only the critical counts: 0.20 * 100 = 20
    assert 19.9 <= r["score"] <= 20.1


def test_explanation_present():
    r = compute_risk([F("high", 80, category="infrastructure", title="X")])
    assert any("methodology v1.0" in line for line in r["explanation"])
    assert r["methodology_version"] == "1.0"


def test_dedup_key_stable():
    a = make_dedup_key("domain", "infrastructure", "No SPF record", "example.com")
    b = make_dedup_key("domain", "infrastructure", "no spf record ", "Example.com")
    assert a == b
    c = make_dedup_key("domain", "infrastructure", "No DMARC", "example.com")
    assert a != c
    assert len(a) == 64
