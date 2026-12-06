"""Finding service: tenant-scoped listing, detail assembly, status updates
with mandatory false-positive rationale, risk recompute and SIEM export."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.audit import ACTION_FINDING_CHANGE, record_audit
from ..database.base import utcnow
from ..models import Assessment, Evidence, Finding, RemediationTask, SEVERITIES
from .assessment_service import get_assessment_checked
from .common import get_user_workspace_ids
from .scan_service import get_risk_weights, recompute_assessment_risk


def get_finding_checked(db: Session, finding_id: str, user) -> Finding:
    finding = db.get(Finding, finding_id)
    if finding is None or finding.workspace_id not in get_user_workspace_ids(db, user):
        raise LookupError("Finding not found")
    return finding


def list_findings(
    db: Session,
    user,
    workspace_id: str | None = None,
    assessment_id: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    category: str | None = None,
    module: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Finding], int]:
    workspace_ids = [workspace_id] if workspace_id else get_user_workspace_ids(db, user)
    query = select(Finding).where(Finding.workspace_id.in_(workspace_ids))
    count_query = select(func.count(Finding.id)).where(Finding.workspace_id.in_(workspace_ids))

    def apply(q):
        if assessment_id:
            q = q.where(Finding.assessment_id == assessment_id)
        if severity:
            q = q.where(Finding.severity == severity)
        if status:
            q = q.where(Finding.status == status)
        if category:
            q = q.where(Finding.category == category)
        if module:
            q = q.where(Finding.module == module)
        if search:
            needle = f"%{search}%"
            q = q.where(or_(Finding.title.ilike(needle), Finding.description.ilike(needle)))
        return q

    query, count_query = apply(query), apply(count_query)
    total = int(db.scalar(count_query) or 0)
    items = db.scalars(
        query.order_by(
            Finding.created_at.desc(),
        ).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total


def finding_detail(db: Session, finding: Finding) -> dict:
    evidence = db.scalars(
        select(Evidence).where(Evidence.finding_id == finding.id).order_by(Evidence.created_at)
    ).all()
    task = db.scalar(
        select(RemediationTask).where(RemediationTask.finding_id == finding.id)
        .order_by(RemediationTask.created_at.desc())
    )
    return {
        "finding": finding,
        "evidence": list(evidence),
        "remediation_task": task,
    }


def update_finding(db: Session, finding: Finding, user, status: str | None,
                   severity: str | None, false_positive_reason: str) -> Finding:
    changed = False
    if severity is not None and severity != finding.severity:
        if severity not in SEVERITIES:
            from fastapi import HTTPException

            raise HTTPException(status_code=422,
                                detail=f"severity must be one of {SEVERITIES}")
        finding.severity = severity
        changed = True
    if status is not None and status != finding.status:
        if status == "false_positive" and not (false_positive_reason or "").strip():
            from fastapi import HTTPException

            raise HTTPException(status_code=422,
                                detail="Marking a finding as false positive requires a documented reason")
        finding.status = status
        if status == "remediated":
            finding.resolved_at = utcnow()
        elif finding.resolved_at is not None and status not in ("remediated",):
            # leaving the remediated state clears the resolution timestamp
            finding.resolved_at = None
        changed = True
        if status == "false_positive":
            finding.false_positive_reason = false_positive_reason.strip()
    if not changed:
        return finding

    record_audit(
        db,
        user_id=user.id,
        username=user.email,
        action=ACTION_FINDING_CHANGE,
        assessment_id=finding.assessment_id,
        target=finding.title[:200],
        meta={"finding_id": finding.id, "status": finding.status,
              "severity": finding.severity},
    )
    assessment = db.get(Assessment, finding.assessment_id)
    if assessment is not None:
        recompute_assessment_risk(db, assessment, get_risk_weights(db))
    db.commit()
    db.refresh(finding)
    return finding


def build_siem_export(db: Session, user, workspace_id: str | None = None,
                      assessment_id: str | None = None) -> dict:
    """SIEM-friendly JSON export with all finding fields (nothing secret-like)."""
    workspace_ids = [workspace_id] if workspace_id else get_user_workspace_ids(db, user)
    query = select(Finding).where(Finding.workspace_id.in_(workspace_ids))
    assessment = None
    if assessment_id:
        assessment = get_assessment_checked(db, assessment_id, user)
        query = query.where(Finding.assessment_id == assessment_id)
    findings = db.scalars(query.order_by(Finding.created_at.desc())).all()

    from ..risk_engine import METHODOLOGY_VERSION

    export = {
        "export_version": "1.0",
        "generator": "TraceLens",
        "generated_at": datetime.now().isoformat(),
        "methodology_version": METHODOLOGY_VERSION,
        "workspace_ids": workspace_ids,
        "assessment": None,
        "finding_count": len(findings),
        "findings": [],
        "disclaimer": (
            "Exposure indicators produced by TraceLens are defensive OSINT observations; "
            "they are NOT proof that a compromise occurred. Secrets are always masked."
        ),
    }
    if assessment is not None:
        export["assessment"] = {
            "id": assessment.id,
            "name": assessment.name,
            "client_org": assessment.client_org,
            "assessment_type": assessment.assessment_type,
            "status": assessment.status,
            "risk_score": assessment.risk_score,
            "risk_classification": assessment.risk_classification,
            "is_demo": assessment.is_demo,
            "created_at": assessment.created_at.isoformat() if assessment.created_at else None,
        }
    for f in findings:
        evidence = db.scalars(select(Evidence).where(Evidence.finding_id == f.id)).all()
        export["findings"].append({
            "id": f.id,
            "assessment_id": f.assessment_id,
            "workspace_id": f.workspace_id,
            "title": f.title,
            "description": f.description,
            "severity": f.severity,
            "confidence": f.confidence,
            "category": f.category,
            "module": f.module,
            "status": f.status,
            "impact": f.impact,
            "evidence_summary": f.evidence_summary,
            "source_url": f.source_url,
            "detection_date": f.detection_date.isoformat() if isinstance(f.detection_date, (date, datetime)) else f.detection_date,
            "remediation_recommendation": f.remediation_recommendation,
            "dedup_key": f.dedup_key,
            "is_demo": f.is_demo,
            "false_positive_reason": f.false_positive_reason,
            "resolved_at": f.resolved_at.isoformat() if f.resolved_at else None,
            "created_at": f.created_at.isoformat() if f.created_at else None,
            "evidence": [e.content for e in evidence],
        })
    return export
