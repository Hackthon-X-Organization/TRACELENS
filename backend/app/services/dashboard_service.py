"""Dashboard service: tenant-scoped overview metrics built from real DB rows."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database.base import utcnow
from ..models import (
    Assessment,
    Asset,
    AssetRelationship,
    Finding,
    Notification,
    RemediationTask,
    RiskScore,
    ScanJob,
)
from ..risk_engine import CATEGORY_LABELS
from .common import get_user_workspace_ids


def build_overview(db: Session, user, workspace_id: str | None = None,
                   days: int = 30) -> dict:
    workspace_ids = [workspace_id] if workspace_id else get_user_workspace_ids(db, user)
    now = utcnow()
    since = now - timedelta(days=max(1, min(days, 365)))

    assessments = db.scalars(
        select(Assessment).where(Assessment.workspace_id.in_(workspace_ids))
    ).all()
    assessment_ids = [a.id for a in assessments]
    assessment_by_id = {a.id: a for a in assessments}

    findings = db.scalars(
        select(Finding).where(Finding.workspace_id.in_(workspace_ids))
    ).all()
    active_findings = [f for f in findings if f.status != "false_positive"]

    finding_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    category_counts: dict[str, int] = {}
    for f in active_findings:
        if f.severity in finding_counts:
            finding_counts[f.severity] += 1
        category_counts[f.category] = category_counts.get(f.category, 0) + 1

    # assets (SQLite returns naive datetimes: compare on the same terms)
    asset_rows = db.scalars(
        select(Asset).where(Asset.workspace_id.in_(workspace_ids))
    ).all()
    monitored_assets = len(asset_rows)

    def _aware(dt):
        from ..database.base import utcnow
        if dt is None:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=utcnow().tzinfo)
        return dt

    since_aware = _aware(since)
    newly_discovered = sum(1 for a in asset_rows if _aware(a.first_seen) and _aware(a.first_seen) >= since_aware)
    type_counts: dict[str, int] = {}
    for a in asset_rows:
        type_counts[a.asset_type] = type_counts.get(a.asset_type, 0) + 1
    relationships_count = int(db.scalar(
        select(func.count(AssetRelationship.id))
        .where(AssetRelationship.assessment_id.in_(assessment_ids or ["-"]))
    ) or 0)

    # risk score: mean of assessment-level scores
    scores = [a.risk_score for a in assessments if a.risk_score is not None]
    risk_score = round(sum(scores) / len(scores), 1) if scores else 0.0
    classification = "Low"
    if scores:
        from ..risk_engine import classify

        classification = classify(risk_score)

    # risk trend (latest RiskScore per assessment-day within window)
    trend_points: list[dict] = []
    if assessment_ids:
        score_rows = db.scalars(
            select(RiskScore).where(
                RiskScore.assessment_id.in_(assessment_ids),
                RiskScore.computed_at >= since,
            ).order_by(RiskScore.computed_at)
        ).all()
        per_day: dict[str, float] = {}
        for row in score_rows:
            if row.computed_at is None:
                continue
            per_day[row.computed_at.date().isoformat()] = float(row.score)
        trend_points = [{"date": d, "score": s} for d, s in sorted(per_day.items())]

    # remediation progress
    finding_by_id = {f.id: f for f in findings}
    tasks = db.scalars(
        select(RemediationTask).where(RemediationTask.finding_id.in_(list(finding_by_id) or ["-"]))
    ).all()
    total_tasks = len(tasks)
    resolved_tasks = sum(1 for t in tasks if t.status == "resolved")
    in_progress_tasks = sum(1 for t in tasks if t.status == "in_progress")
    open_tasks = sum(1 for t in tasks if t.status == "open")
    verified_tasks = sum(1 for t in tasks if t.verification_status == "verified")
    percent = round((resolved_tasks / total_tasks) * 100, 1) if total_tasks else 0.0

    # recent activity: scan jobs + notifications + verifications
    activity: list[dict] = []
    if assessment_ids:
        jobs = db.scalars(
            select(ScanJob).where(ScanJob.assessment_id.in_(assessment_ids))
            .order_by(ScanJob.created_at.desc()).limit(12)
        ).all()
        for j in jobs:
            assessment = assessment_by_id.get(j.assessment_id)
            activity.append({
                "kind": "scan",
                "title": f"{j.module} scan of {j.target} - {j.status}",
                "when": j.created_at,
                "is_demo": bool(assessment.is_demo) if assessment else False,
            })
    notifications = db.scalars(
        select(Notification).where(Notification.workspace_id.in_(workspace_ids))
        .order_by(Notification.created_at.desc()).limit(8)
    ).all()
    for n in notifications:
        activity.append({
            "kind": "monitor",
            "title": n.title,
            "when": n.created_at,
            "is_demo": False,
        })
    verified = [t for t in tasks if t.verified_at is not None]
    for t in sorted(verified, key=lambda x: x.verified_at, reverse=True)[:5]:
        f = finding_by_id.get(t.finding_id)
        f_assessment = assessment_by_id.get(f.assessment_id) if f else None
        activity.append({
            "kind": "remediation",
            "title": f"Remediation {t.verification_status}: {f.title[:80]}" if f else "Remediation verified",
            "when": t.verified_at,
            "is_demo": bool(f_assessment.is_demo) if f_assessment else False,
        })
    activity.sort(key=lambda item: item["when"] or now, reverse=True)

    # recent findings (latest 6)
    recent = sorted(active_findings, key=lambda f: f.created_at, reverse=True)[:6]

    risk_distribution = [
        {"severity": sev, "count": finding_counts[sev]}
        for sev in ("critical", "high", "medium", "low", "info")
    ]
    category_distribution = [
        {"category": cat, "label": CATEGORY_LABELS.get(cat, cat), "value": count}
        for cat, count in sorted(category_counts.items(), key=lambda kv: -kv[1])
    ]

    return {
        "totals": {
            "assessments": len(assessments),
            "monitored_assets": monitored_assets,
            "newly_discovered": newly_discovered,
            "resolved_findings": sum(1 for f in findings if f.status == "remediated"),
        },
        "finding_counts": finding_counts,
        "risk_score": risk_score,
        "risk_classification": classification,
        "risk_distribution": risk_distribution,
        "category_distribution": category_distribution,
        "risk_trend": trend_points,
        "remediation_progress": {
            "total": total_tasks,
            "remediated": resolved_tasks,
            "in_progress": in_progress_tasks,
            "open": open_tasks,
            "verified": verified_tasks,
            "percent": percent,
        },
        "recent_activity": [
            {"kind": a["kind"], "title": a["title"], "when": a["when"],
             "is_demo": a["is_demo"]}
            for a in activity[:8]
        ],
        "recent_findings": [
            {
                "id": f.id,
                "assessment_id": f.assessment_id,
                "workspace_id": f.workspace_id,
                "title": f.title,
                "description": f.description,
                "severity": f.severity,
                "confidence": f.confidence,
                "category": f.category,
                "impact": f.impact,
                "evidence_summary": f.evidence_summary,
                "source_url": f.source_url,
                "detection_date": f.detection_date,
                "status": f.status,
                "remediation_recommendation": f.remediation_recommendation,
                "module": f.module,
                "is_demo": f.is_demo,
                "false_positive_reason": f.false_positive_reason,
                "resolved_at": f.resolved_at,
                "created_at": f.created_at,
            }
            for f in recent
        ],
        "asset_summary": {
            "organizations": type_counts.get("organization", 0),
            "domains": type_counts.get("domain", 0),
            "subdomains": type_counts.get("subdomain", 0),
            "emails": type_counts.get("email", 0),
            "usernames": type_counts.get("username", 0),
            "repositories": type_counts.get("repository", 0),
            "certificates": type_counts.get("certificate", 0),
            "relationships": relationships_count,
        },
    }
