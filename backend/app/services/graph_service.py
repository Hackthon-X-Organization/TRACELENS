"""Graph service: attack-surface graph for one assessment.

Node severity = worst ACTIVE finding severity linked to the asset, either via
the module <-> asset-type mapping or when the asset identifier appears in the
finding's searchable text (source URL, evidence summary). risk_score is the
assessment's risk score whenever a severity is present.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Assessment, Asset, AssetRelationship, Finding
from .common import worst_severity

MODULE_BY_ASSET_TYPE = {
    "domain": "domain",
    "subdomain": "domain",
    "certificate": "domain",
    "username": "username",
    "profile": "username",
    "email": "email",
    "repository": "repository",
}

ACTIVE_EXCLUDED = ("false_positive", "remediated", "accepted_risk")


def build_graph(db: Session, assessment_id: str) -> dict:
    assets = db.scalars(
        select(Asset).where(Asset.assessment_id == assessment_id).order_by(Asset.created_at)
    ).all()
    relationships = db.scalars(
        select(AssetRelationship).where(AssetRelationship.assessment_id == assessment_id)
    ).all()
    findings = db.scalars(
        select(Finding).where(
            Finding.assessment_id == assessment_id,
            Finding.status.not_in(ACTIVE_EXCLUDED),
        )
    ).all()

    # searchable text per finding (identifier matching happens case-insensitively)
    finding_texts: list[tuple[Finding, str]] = []
    for f in findings:
        text = " ".join(filter(None, [f.source_url or "", f.title or "",
                                      f.evidence_summary or ""])).lower()
        finding_texts.append((f, text))

    assessment = db.get(Assessment, assessment_id)
    risk_score = float(assessment.risk_score) if assessment and assessment.risk_score is not None else None

    nodes: list[dict] = []
    for asset in assets:
        module = MODULE_BY_ASSET_TYPE.get(asset.asset_type)
        identifier_lower = asset.identifier.lower()
        linked_severities: list[str] = []
        for f, text in finding_texts:
            if module and f.module == module:
                linked_severities.append(f.severity)
            elif identifier_lower and identifier_lower in text:
                linked_severities.append(f.severity)
        severity = worst_severity(linked_severities)
        nodes.append({
            "id": asset.id,
            "asset_type": asset.asset_type,
            "label": asset.display_name or asset.identifier,
            "severity": severity,
            "risk_score": risk_score if severity else None,
            "is_demo": asset.is_demo,
            "meta": asset.meta or {},
        })

    edges = [
        {
            "id": r.id,
            "source": r.source_id,
            "target": r.target_id,
            "label": r.relation_type,
            "confidence": r.confidence,
            "evidence_summary": r.evidence_summary,
        }
        for r in relationships
    ]
    return {"nodes": nodes, "edges": edges}
