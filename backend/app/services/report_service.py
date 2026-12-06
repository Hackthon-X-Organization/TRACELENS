"""Report service: generate branded PDF/HTML/JSON reports for an assessment."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.audit import ACTION_REPORT_GENERATE, record_audit
from ..core.config import settings
from ..models import (
    Assessment,
    AssessmentScope,
    AuthorizationRecord,
    Finding,
    RemediationTask,
    Report,
    RiskScore,
)
from ..reporting.generator import generate_html, generate_json, generate_pdf
from .scan_service import get_risk_weights, recompute_assessment_risk

logger = logging.getLogger("tracelens.report")

FORMAT_EXTENSIONS = {"pdf": "pdf", "html": "html", "json": "json"}


def _risk_dict(db: Session, assessment: Assessment) -> dict:
    row = db.scalar(
        select(RiskScore).where(RiskScore.assessment_id == assessment.id)
        .order_by(RiskScore.computed_at.desc())
    )
    if row is not None:
        return {
            "score": row.score,
            "classification": row.classification,
            "breakdown": row.breakdown or {},
            "explanation": (row.explanation or "").splitlines(),
            "status_counts": {},
            "methodology_version": row.methodology_version,
        }
    findings = db.scalars(select(Finding).where(Finding.assessment_id == assessment.id)).all()
    return recompute_assessment_risk(db, assessment, get_risk_weights(db))


def generate_report(db: Session, assessment: Assessment, fmt: str, title: str, user) -> Report:
    from fastapi import HTTPException

    if fmt not in FORMAT_EXTENSIONS:
        raise HTTPException(status_code=422, detail=f"format must be one of {sorted(FORMAT_EXTENSIONS)}")

    findings = db.scalars(
        select(Finding).where(Finding.assessment_id == assessment.id)
        .order_by(Finding.created_at.desc())
    ).all()
    scope = db.scalar(select(AssessmentScope).where(AssessmentScope.assessment_id == assessment.id))
    authorization = (
        db.get(AuthorizationRecord, assessment.authorization_id)
        if assessment.authorization_id else None
    )
    finding_ids = [f.id for f in findings]
    tasks = db.scalars(
        select(RemediationTask).where(RemediationTask.finding_id.in_(finding_ids or ["-"]))
    ).all()
    risk = _risk_dict(db, assessment)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    ext = FORMAT_EXTENSIONS[fmt]
    out_dir = settings.reports_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"tracelens-{assessment.id[:8]}-{stamp}.{ext}"

    if fmt == "pdf":
        generate_pdf(assessment, findings, risk, scope, authorization, list(tasks), out_path)
    elif fmt == "html":
        html = generate_html(assessment, findings, risk, scope, authorization, list(tasks))
        out_path.write_text(html, encoding="utf-8")
    else:
        import json

        payload = generate_json(assessment, findings, risk, scope, authorization, list(tasks))
        out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    report = Report(
        assessment_id=assessment.id,
        workspace_id=assessment.workspace_id,
        format=fmt,
        title=(title or f"TraceLens Report - {assessment.name}")[:300],
        file_path=str(out_path),
        generated_by=user.id,
    )
    db.add(report)
    db.flush()

    record_audit(
        db,
        user_id=user.id,
        username=user.email,
        action=ACTION_REPORT_GENERATE,
        assessment_id=assessment.id,
        target=report.title[:200],
        meta={"format": fmt, "report_id": report.id, "findings": len(findings)},
    )
    db.commit()
    db.refresh(report)
    return report


def branded_filename(report: Report, assessment: Assessment | None) -> str:
    slug = "assessment"
    if assessment is not None:
        slug = "".join(c if c.isalnum() else "-" for c in assessment.name.lower()).strip("-")[:60]
    stamp = report.created_at.strftime("%Y%m%d") if report.created_at else datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"TraceLens-{slug or 'assessment'}-{stamp}.{FORMAT_EXTENSIONS.get(report.format, 'txt')}"
