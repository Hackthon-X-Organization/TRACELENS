"""Monitoring service: recurring re-scans of an assessment scope with
dedup-key diffing between runs, notifications for new critical/high findings
and for resolved indicators. Every schedule failure is contained."""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database.base import utcnow
from ..models import (
    Assessment,
    Finding,
    MonitoringSchedule,
    Notification,
    RiskScore,
)
from ..core.scope import InvalidTarget, ScopeViolation, validate_format, validate_scope_target
from .assessment_service import get_assessment_checked, get_scope
from .common import get_user_workspace_ids
from .scan_service import get_integration_config_safe, run_scan_synchronously

logger = logging.getLogger("tracelens.monitoring")

INTERVAL_DELTAS = {
    "daily": timedelta(days=1),
    "weekly": timedelta(days=7),
    "monthly": timedelta(days=30),
}


def create_schedule(db: Session, user, assessment_id: str, interval: str,
                    active: bool = True) -> MonitoringSchedule:
    assessment = get_assessment_checked(db, assessment_id, user)
    if interval not in INTERVAL_DELTAS:
        raise ValueError(f"interval must be one of {sorted(INTERVAL_DELTAS)}")
    schedule = MonitoringSchedule(
        assessment_id=assessment.id,
        interval=interval,
        active=active,
        next_run=utcnow() + INTERVAL_DELTAS[interval],
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return schedule


def get_schedule_checked(db: Session, schedule_id: str, user) -> MonitoringSchedule:
    schedule = db.get(MonitoringSchedule, schedule_id)
    if schedule is None:
        raise LookupError("Schedule not found")
    assessment = db.get(Assessment, schedule.assessment_id)
    if assessment is None or assessment.workspace_id not in get_user_workspace_ids(db, user):
        raise LookupError("Schedule not found")
    return schedule


def list_schedules(db: Session, user, workspace_id: str | None = None) -> list[dict]:
    workspace_ids = [workspace_id] if workspace_id else get_user_workspace_ids(db, user)
    assessments = db.scalars(
        select(Assessment).where(Assessment.workspace_id.in_(workspace_ids))
    ).all()
    by_id = {a.id: a for a in assessments}
    schedules = db.scalars(
        select(MonitoringSchedule).where(MonitoringSchedule.assessment_id.in_(list(by_id) or ["-"]))
        .order_by(MonitoringSchedule.created_at.desc())
    ).all()
    return [{"schedule": s, "assessment": by_id.get(s.assessment_id)} for s in schedules]


def update_schedule(db: Session, schedule: MonitoringSchedule, interval: str | None,
                    active: bool | None) -> MonitoringSchedule:
    if interval is not None:
        if interval not in INTERVAL_DELTAS:
            raise ValueError(f"interval must be one of {sorted(INTERVAL_DELTAS)}")
        schedule.interval = interval
        schedule.next_run = utcnow() + INTERVAL_DELTAS[interval]
    if active is not None:
        schedule.active = bool(active)
        if active and schedule.next_run is None:
            schedule.next_run = utcnow() + INTERVAL_DELTAS[schedule.interval]
    db.commit()
    db.refresh(schedule)
    return schedule


def history(db: Session, user, workspace_id: str | None = None) -> list[dict]:
    """MonitoringComparison rows computed from schedule runs (on demand)."""
    pairs = list_schedules(db, user, workspace_id)
    comparisons = []
    for pair in pairs:
        schedule, assessment = pair["schedule"], pair["assessment"]
        if assessment is None:
            continue
        current_time = schedule.last_run_at
        now = utcnow()
        active_now = {
            f.dedup_key: f
            for f in db.scalars(select(Finding).where(
                Finding.assessment_id == assessment.id,
                Finding.status != "false_positive")).all()
        }
        if current_time is not None:
            baseline = {
                f.dedup_key
                for f in db.scalars(select(Finding).where(
                    Finding.assessment_id == assessment.id,
                    Finding.status != "false_positive",
                    Finding.created_at <= current_time)).all()
            }
        else:
            baseline = set(active_now.keys())
        new_keys = set(active_now) - baseline
        resolved_keys = baseline - set(active_now)
        unchanged = baseline & set(active_now)

        prev_score_row = None
        current_score_row = None
        scores = db.scalars(
            select(RiskScore).where(RiskScore.assessment_id == assessment.id)
            .order_by(RiskScore.computed_at)
        ).all()
        for row in scores:
            if current_time is not None and row.computed_at and row.computed_at <= current_time:
                prev_score_row = row
            current_score_row = row
        prev_score = prev_score_row.score if prev_score_row else None
        current_score = current_score_row.score if current_score_row else None
        comparisons.append({
            "assessment_id": assessment.id,
            "assessment_name": assessment.name,
            "previous_date": schedule.last_run_at,
            "current_date": now,
            "previous_score": prev_score,
            "current_score": current_score,
            "score_delta": round((current_score or 0) - (prev_score or 0), 1),
            "new_findings": len(new_keys),
            "resolved_findings": len(resolved_keys),
            "unchanged_findings": len(unchanged),
        })
    return comparisons


def run_due_schedules(db: Session) -> list[dict]:
    """Find active schedules due for a run, re-run the scans for their scope,
    diff findings by dedup key and notify. Never raises."""
    now = utcnow()
    schedules = db.scalars(
        select(MonitoringSchedule).where(
            MonitoringSchedule.active == True,  # noqa: E712
            MonitoringSchedule.next_run <= now,
        )
    ).all()
    ran = []
    for schedule in schedules:
        try:
            ran.append(_run_one_schedule(db, schedule))
        except Exception:
            db.rollback()
            logger.exception("monitoring run failed for schedule %s", schedule.id)
    return ran


def _run_one_schedule(db: Session, schedule: MonitoringSchedule) -> dict:
    assessment = db.get(Assessment, schedule.assessment_id)
    if assessment is None:
        schedule.active = False
        db.commit()
        return {"schedule_id": schedule.id, "skipped": "assessment missing"}
    scope = get_scope(db, assessment.id)
    now = utcnow()
    previous_run = schedule.last_run_at

    baseline_keys = set(db.scalars(
        select(Finding.dedup_key).where(
            Finding.assessment_id == assessment.id,
            Finding.status != "false_positive",
            Finding.created_at <= (previous_run or now),
        )
    ).all())

    integration_config = get_integration_config_safe(db)
    jobs_run = 0
    if scope is not None:
        modules = scope.allowed_modules or []
        if "all" in modules:
            from ..core.scope import VALID_MODULES

            modules = list(VALID_MODULES)
        for target in scope.targets or []:
            for module in modules:
                try:
                    normalized = validate_format(target, module)
                    validate_scope_target(normalized, module,
                                          scope.targets or [], scope.excluded_targets or [])
                except (InvalidTarget, ScopeViolation):
                    continue
                try:
                    run_scan_synchronously(db, module, normalized, assessment, integration_config)
                    jobs_run += 1
                except Exception:
                    db.rollback()
                    logger.exception("monitoring re-scan failed (%s/%s)", module, normalized)

    active_now = db.scalars(
        select(Finding).where(
            Finding.assessment_id == assessment.id,
            Finding.status != "false_positive",
        )
    ).all()
    current_keys = {f.dedup_key for f in active_now}
    new_keys = current_keys - baseline_keys
    resolved_keys = baseline_keys - current_keys

    new_severe = [f for f in active_now
                  if f.dedup_key in new_keys and f.severity in ("critical", "high")]
    for f in new_severe:
        db.add(Notification(
            workspace_id=assessment.workspace_id,
            type="warning",
            title=f"Monitoring: new {f.severity} finding - {f.title[:120]}",
            message=(f"Monitoring re-scan of '{assessment.name}' detected a new {f.severity} "
                     f"finding ({f.category}). Review it in the Risk Findings view."),
        ))
    if resolved_keys:
        db.add(Notification(
            workspace_id=assessment.workspace_id,
            type="success",
            title=f"Monitoring: {len(resolved_keys)} finding(s) no longer regenerate",
            message=(f"Monitoring re-scan of '{assessment.name}' shows {len(resolved_keys)} "
                     "previously detected indicator(s) absent from the latest scan results."),
        ))

    schedule.last_run_at = now
    schedule.next_run = now + INTERVAL_DELTAS.get(schedule.interval, timedelta(days=7))
    db.commit()
    return {
        "schedule_id": schedule.id,
        "assessment_id": assessment.id,
        "jobs_run": jobs_run,
        "new_findings": len(new_keys),
        "resolved_findings": len(resolved_keys),
        "unchanged_findings": len(current_keys & baseline_keys),
    }
