"""Remediation service: task lifecycle with verification-gated resolution.

A task may ONLY be marked resolved through the verification path, which
re-runs the source scanner for the finding's assessment target and confirms
the specific finding no longer regenerates. If the scan errors, the task is
left as manual_required - never auto-resolved.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.audit import ACTION_REMEDIATION_VERIFY, record_audit
from ..database.base import utcnow
from ..models import Assessment, Finding, RemediationTask, ScanJob
from ..risk_engine import make_dedup_key
from ..scanners.base import ScanContext, get_scanner, run_scan
from .common import SEVERITY_TO_PRIORITY
from .finding_service import get_finding_checked
from .assessment_service import get_scope
from .scan_service import get_risk_weights, recompute_assessment_risk

logger = logging.getLogger("tracelens.remediation")

REMEDIATION_STATUSES = ("open", "in_progress", "pending", "resolved")


def create_task(db: Session, user, finding_id: str, priority: str | None = None,
                assignee_id: str | None = None, notes: str = "", due_date=None) -> RemediationTask:
    finding = get_finding_checked(db, finding_id, user)
    if not priority:
        priority = SEVERITY_TO_PRIORITY.get(finding.severity, "medium")
    task = RemediationTask(
        finding_id=finding.id,
        assignee_id=assignee_id,
        priority=priority,
        status="open",
        notes=notes or "",
        due_date=due_date,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def get_task_checked(db: Session, task_id: str, user) -> RemediationTask:
    task = db.get(RemediationTask, task_id)
    if task is None:
        raise LookupError("Remediation task not found")
    finding = db.get(Finding, task.finding_id)
    if finding is None or finding.workspace_id not in _workspace_ids(db, user):
        raise LookupError("Remediation task not found")
    return task


def _workspace_ids(db: Session, user) -> set[str]:
    from .common import get_user_workspace_ids

    return set(get_user_workspace_ids(db, user))


def list_tasks(db: Session, user, workspace_id: str | None = None,
               assessment_id: str | None = None, status: str | None = None) -> list[dict]:
    workspace_ids = [workspace_id] if workspace_id else sorted(_workspace_ids(db, user))
    findings = db.scalars(select(Finding).where(Finding.workspace_id.in_(workspace_ids))).all()
    finding_ids = [f.id for f in findings]
    if not finding_ids:
        return []
    query = select(RemediationTask).where(RemediationTask.finding_id.in_(finding_ids))
    if status:
        query = query.where(RemediationTask.status == status)
    tasks = db.scalars(query.order_by(RemediationTask.created_at.desc())).all()
    finding_by_id = {f.id: f for f in findings}
    if assessment_id:
        tasks = [t for t in tasks
                 if (finding_by_id.get(t.finding_id) is not None
                     and finding_by_id[t.finding_id].assessment_id == assessment_id)]
    out = []
    for t in tasks:
        f = finding_by_id.get(t.finding_id)
        out.append({"task": t, "finding": f})
    return out


def update_task(db: Session, task: RemediationTask, status: str | None, notes: str | None,
                due_date, assignee_id: str | None, remediation_evidence: str | None) -> RemediationTask:
    if status is not None:
        if status not in REMEDIATION_STATUSES:
            from fastapi import HTTPException

            raise HTTPException(status_code=422,
                                detail=f"status must be one of {REMEDIATION_STATUSES}")
        task.status = status
    if notes is not None:
        task.notes = notes
    if due_date is not None:
        task.due_date = due_date
    if assignee_id is not None:
        task.assignee_id = assignee_id
    if remediation_evidence is not None:
        task.remediation_evidence = remediation_evidence
    db.commit()
    db.refresh(task)
    return task


def _verification_target(db: Session, assessment: Assessment, module: str) -> str | None:
    """Target to re-scan: the latest job's target for that module, else the first
    scope target valid for the module."""
    job = db.scalar(
        select(ScanJob)
        .where(ScanJob.assessment_id == assessment.id, ScanJob.module == module)
        .order_by(ScanJob.created_at.desc())
    )
    if job is not None:
        return job.target
    scope = get_scope(db, assessment.id)
    if scope is None:
        return None
    from ..core.scope import InvalidTarget, validate_format

    for target in scope.targets or []:
        try:
            return validate_format(target, module)
        except InvalidTarget:
            continue
    return None


def verify_task(db: Session, task: RemediationTask, user) -> dict:
    """Re-run the source check for the finding. Resolution requires verification."""
    finding = db.get(Finding, task.finding_id)
    if finding is None:
        raise LookupError("Finding for this task no longer exists")
    assessment = db.get(Assessment, finding.assessment_id)
    if assessment is None:
        raise LookupError("Assessment for this finding no longer exists")

    now = utcnow()
    task.before_snapshot = {
        "ran_at": now.isoformat(),
        "finding_status": finding.status,
        "severity": finding.severity,
        "dedup_key": finding.dedup_key,
    }

    module = finding.module or ""
    detail = ""
    try:
        get_scanner(module)
    except KeyError:
        outcome = None
        detail = f"No scanner registered for module '{module}'; manual verification required."
    else:
        target = _verification_target(db, assessment, module)
        if not target:
            outcome = None
            detail = "No target available to re-run the check; manual verification required."
        else:
            ctx = ScanContext(
                module=module, target=target, assessment_id=assessment.id,
                workspace_id=assessment.workspace_id, is_demo=bool(assessment.is_demo),
            )
            outcome = run_scan(module, ctx)

    generated_keys: set[str] = set()
    errors: list[str] = []
    summary = ""
    if outcome is not None:
        summary = str(outcome.get("summary") or "")
        errors = [str(e) for e in (outcome.get("errors") or [])]
        for f in outcome.get("findings", []):
            if not isinstance(f, dict) or not f.get("title"):
                continue
            category = f.get("category") if f.get("category") in (
                "credential_exposure", "infrastructure", "repository",
                "account_exposure", "public_information") else "public_information"
            generated_keys.add(make_dedup_key(
                module, category, str(f["title"]), str(f.get("identifier") or target or "")))

    related_findings_count = len(generated_keys)

    if outcome is None:
        verification_status = "manual_required"
        detail = detail or "The verification scan could not be executed."
    elif errors:
        verification_status = "manual_required"
        detail = ("The verification scan completed with source errors; results are not "
                  f"conclusive ({len(errors)} error(s): {errors[0][:150]}).")
    elif finding.dedup_key in generated_keys:
        verification_status = "failed"
        detail = "The exposure indicator is still present in the re-run scan; task remains open."
    else:
        verification_status = "verified"
        detail = "Re-run scan no longer generates this finding; the remediation is verified."

    task.verification_status = verification_status
    task.verified_at = now
    task.after_snapshot = {
        "ran_at": now.isoformat(),
        "summary": summary,
        "errors": errors[:10],
        "related_findings_count": related_findings_count,
    }

    if verification_status == "verified":
        task.status = "resolved"
        finding.status = "remediated"
        finding.resolved_at = now
        recompute_assessment_risk(db, assessment, get_risk_weights(db))

    record_audit(
        db,
        user_id=user.id,
        username=user.email,
        action=ACTION_REMEDIATION_VERIFY,
        assessment_id=assessment.id,
        target=finding.title[:200],
        result="success" if verification_status == "verified" else "inconclusive",
        meta={"task_id": task.id, "verification_status": verification_status,
              "module": module},
    )
    db.commit()
    db.refresh(task)
    return {
        "verification_status": verification_status,
        "after_snapshot": task.after_snapshot,
        "detail": detail,
    }
