"""Scan service: job queueing with full scope enforcement and the ingest
pipeline that turns a ScanOutcome into assets, relationships, findings,
evidence, risk scores and assessment status transitions.

Ingest is idempotent and safe under SQLite: one session per job, findings
deduplicated by a stable dedup key per assessment, assets upserted.
"""
from __future__ import annotations

import logging
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.audit import ACTION_SCAN_EXECUTE, record_audit
from ..core.config import settings
from ..core.scope import (
    VALID_MODULES,
    InvalidTarget,
    ScopeViolation,
    validate_format,
    validate_module_allowed,
    validate_scope_target,
)
from ..database.base import as_utc, utcnow
from ..models import (
    Assessment,
    Asset,
    AssetRelationship,
    Evidence,
    Finding,
    RiskScore,
    ScanJob,
    ScanResult,
)
from ..models.asset import ASSET_TYPES
from ..models.assessment import STATUS_COMPLETED, STATUS_FAILED, STATUS_QUEUED, STATUS_RUNNING
from ..models.finding import CATEGORIES, SEVERITIES
from ..risk_engine import compute_risk, make_dedup_key
from ..scanners.base import ScanContext, run_scan
from .assessment_service import get_assessment_checked, get_scope
from .common import self_identifier_for

logger = logging.getLogger("tracelens.scan")

SELF_ASSET_TYPE = {
    "username": "username",
    "email": "email",
    "domain": "domain",
    "repository": "repository",
}


def footprint_self_asset_type(target: str) -> str:
    if "." in target and "/" not in target:
        return "domain"
    return "username"


def get_risk_weights(db: Session) -> dict[str, float] | None:
    """Stored admin-configured risk weights (Setting row 'risk_weights')."""
    from ..models import Setting

    row = db.scalar(select(Setting).where(Setting.key == "risk_weights"))
    if row and isinstance(row.value, dict):
        weights = row.value.get("weights")
        if isinstance(weights, dict) and weights:
            return weights
    return None


def get_integration_config_safe(db: Session) -> dict[str, dict]:
    """Integration credentials for scanner contexts; never raises."""
    try:
        from ..integrations import get_integration_config

        return get_integration_config(db)
    except Exception:
        logger.exception("failed to load integration config; using empty config")
        return {}


def queue_scan(db: Session, user, module: str, assessment_id: str, target: str) -> ScanJob:
    """Validate module/target against the assessment scope, create a queued job,
    audit and hand it to the worker pool."""
    if module not in VALID_MODULES:
        raise ScopeViolation(f"Unknown module '{module}'")
    assessment = get_assessment_checked(db, assessment_id, user)  # 404 when not accessible
    scope = get_scope(db, assessment.id)
    if scope is None:
        raise ScopeViolation("Assessment has no scope record")

    if scope.expiration_date is not None:
        if utcnow() > as_utc(scope.expiration_date):
            raise ScopeViolation(
                "The authorization for this assessment expired on "
                f"{scope.expiration_date.date().isoformat()}; queueing new scans is not permitted"
            )

    try:
        validate_module_allowed(module, scope.allowed_modules)
    except ScopeViolation as exc:
        raise ScopeViolation(str(exc)) from exc

    try:
        normalized = validate_format(target, module)
    except InvalidTarget as exc:
        raise InvalidTarget(str(exc)) from exc

    if assessment.is_demo:
        # Demonstration assessments return clearly-labeled sample data via
        # demo_run() and never contact a real source, so the authorized-scope
        # target list does not restrict which identifier can be explored.
        # Format validation above still applies.
        pass
    else:
        try:
            validate_scope_target(normalized, module, scope.targets or [], scope.excluded_targets or [])
        except ScopeViolation as exc:
            raise ScopeViolation(str(exc)) from exc

    job = ScanJob(assessment_id=assessment.id, module=module, target=normalized, status=STATUS_QUEUED)
    db.add(job)
    db.flush()

    if assessment.status == "draft":
        assessment.status = STATUS_QUEUED

    record_audit(
        db,
        user_id=user.id,
        username=user.email,
        action=ACTION_SCAN_EXECUTE,
        assessment_id=assessment.id,
        target=normalized,
        meta={"module": module, "job_id": job.id},
    )
    db.commit()
    db.refresh(job)

    from .. import workers

    workers.enqueue(job.id)
    return job


def refresh_assessment_status(db: Session, assessment: Assessment) -> str:
    """Recompute assessment status from its jobs. Never called for job-less
    (draft) assessments."""
    rows = db.execute(
        select(ScanJob.status, func.count(ScanJob.id))
        .where(ScanJob.assessment_id == assessment.id)
        .group_by(ScanJob.status)
    ).all()
    counts = {status: int(n) for status, n in rows}
    if not counts:
        return assessment.status
    if counts.get("queued", 0) or counts.get("running", 0):
        new_status = STATUS_RUNNING
        if assessment.started_at is None:
            assessment.started_at = utcnow()
    elif counts.get("completed", 0):
        new_status = STATUS_COMPLETED
        if assessment.completed_at is None:
            assessment.completed_at = utcnow()
    else:
        new_status = STATUS_FAILED
        if assessment.completed_at is None:
            assessment.completed_at = utcnow()
    assessment.status = new_status
    return new_status


def recompute_assessment_risk(db: Session, assessment: Assessment,
                              weights: dict[str, float] | None = None) -> dict:
    """Recompute the weighted risk score, store a RiskScore row and update the
    assessment summary columns. Caller commits."""
    findings = db.scalars(select(Finding).where(Finding.assessment_id == assessment.id)).all()
    result = compute_risk(findings, weights)
    db.add(RiskScore(
        assessment_id=assessment.id,
        score=result["score"],
        classification=result["classification"],
        breakdown=result["breakdown"],
        explanation="\n".join(result["explanation"]),
        methodology_version=result["methodology_version"],
        computed_at=utcnow(),
    ))
    assessment.risk_score = result["score"]
    assessment.risk_classification = result["classification"]
    return result


def _upsert_asset(db: Session, assessment: Assessment, asset_type: str, identifier: str,
                  display_name: str, meta: dict, is_demo: bool) -> Asset:
    existing = db.scalar(
        select(Asset).where(
            Asset.assessment_id == assessment.id,
            Asset.identifier == identifier,
            Asset.asset_type == asset_type,
        )
    )
    now = utcnow()
    if existing is not None:
        if isinstance(meta, dict) and meta:
            merged = dict(existing.meta or {})
            merged.update(meta)
            existing.meta = merged
        if display_name and not existing.display_name:
            existing.display_name = display_name
        existing.last_seen = now
        return existing
    asset = Asset(
        assessment_id=assessment.id,
        workspace_id=assessment.workspace_id,
        asset_type=asset_type,
        identifier=identifier[:500],
        display_name=(display_name or identifier)[:300],
        meta=meta if isinstance(meta, dict) else {},
        first_seen=now,
        last_seen=now,
        is_demo=is_demo,
    )
    db.add(asset)
    db.flush()
    return asset


def ingest_outcome(db: Session, job: ScanJob, outcome: dict, ctx: ScanContext | None) -> int:
    """Ingest one completed scan outcome. Idempotent: re-ingesting a completed
    job is a no-op. Commits at the end."""
    if job.status == "completed":
        return 0
    assessment = db.get(Assessment, job.assessment_id)
    if assessment is None:
        logger.error("ingest: assessment %s missing for job %s", job.assessment_id, job.id)
        return 0
    is_demo = bool(ctx.is_demo) if ctx else bool(assessment.is_demo)
    module = job.module
    now = utcnow()

    self_type = SELF_ASSET_TYPE.get(module) or footprint_self_asset_type(job.target)
    self_identifier = self_identifier_for(module, job.target)
    self_asset = _upsert_asset(db, assessment, self_type, self_identifier, self_identifier,
                               {"source": "scan target", "module": module}, is_demo)

    # --- assets ---------------------------------------------------------------
    for a in outcome.get("assets", []):
        asset_type = str(a.get("asset_type") or "").strip()
        identifier = str(a.get("identifier") or "").strip()
        if not asset_type or not identifier or asset_type not in ASSET_TYPES:
            continue
        _upsert_asset(db, assessment, asset_type, identifier,
                      str(a.get("display_name") or identifier), a.get("meta") or {}, is_demo)

    # identifier -> asset map for relationship resolution (whole assessment)
    id_map: dict[str, Asset] = {}
    for asset in db.scalars(select(Asset).where(Asset.assessment_id == assessment.id)).all():
        id_map.setdefault(asset.identifier, asset)
    id_map.setdefault(self_identifier, self_asset)

    # --- relationships ----------------------------------------------------------
    existing_rel_keys = {
        (r.source_id, r.target_id, r.relation_type)
        for r in db.scalars(
            select(AssetRelationship).where(AssetRelationship.assessment_id == assessment.id)
        ).all()
    }
    for r in outcome.get("relationships", []):
        source_asset = id_map.get(str(r.get("source_key") or "")) or (
            self_asset if r.get("source_key") == "self" else None)
        target_asset = id_map.get(str(r.get("target_key") or "")) or (
            self_asset if r.get("target_key") == "self" else None)
        if source_asset is None or target_asset is None or source_asset.id == target_asset.id:
            continue
        key = (source_asset.id, target_asset.id, str(r.get("relation_type") or "related_to"))
        if key in existing_rel_keys:
            continue
        existing_rel_keys.add(key)
        db.add(AssetRelationship(
            assessment_id=assessment.id,
            source_id=source_asset.id,
            target_id=target_asset.id,
            relation_type=key[2][:40],
            confidence="confirmed" if r.get("confidence") == "confirmed" else "inferred",
            evidence_summary=str(r.get("evidence_summary") or "")[:2000],
        ))

    # --- findings ------------------------------------------------------------------
    existing_keys = set(db.scalars(
        select(Finding.dedup_key).where(Finding.assessment_id == assessment.id)
    ).all())
    created = 0
    for f in outcome.get("findings", []):
        if not isinstance(f, dict) or not f.get("title"):
            continue
        title = str(f["title"])[:300]
        severity = f.get("severity") if f.get("severity") in SEVERITIES else "medium"
        category = f.get("category") if f.get("category") in CATEGORIES else "public_information"
        identifier = str(f.get("identifier") or self_identifier)
        dedup_key = make_dedup_key(module, category, title, identifier)
        # Deduplicate within the assessment: never resurrect false positives and
        # never duplicate an existing active finding with the same key.
        if dedup_key in existing_keys:
            continue
        existing_keys.add(dedup_key)
        try:
            confidence = max(0, min(100, int(f.get("confidence", 50))))
        except (TypeError, ValueError):
            confidence = 50
        finding = Finding(
            assessment_id=assessment.id,
            workspace_id=assessment.workspace_id,
            title=title,
            description=str(f.get("description") or "")[:8000],
            severity=severity,
            confidence=confidence,
            category=category,
            impact=str(f.get("impact") or "")[:4000],
            evidence_summary=str(f.get("evidence_summary") or "")[:4000],
            source_url=str(f.get("source_url") or "")[:1000],
            detection_date=date.today(),
            status="new",
            remediation_recommendation=str(f.get("remediation") or f.get("remediation_recommendation") or "")[:4000],
            module=module,
            dedup_key=dedup_key,
            is_demo=is_demo,
        )
        db.add(finding)
        db.flush()
        created += 1
        for ev in (f.get("evidence") or [])[:25]:
            if isinstance(ev, dict):
                from ..core.security import redact_mapping

                content = redact_mapping(ev)
                evidence_type = str(ev.get("evidence_type") or "observation")[:40]
            else:
                content = {"value": str(ev)[:2000]}
                evidence_type = "observation"
            db.add(Evidence(
                finding_id=finding.id,
                evidence_type=evidence_type,
                content=content,
                source_url=str(f.get("source_url") or "")[:1000],
                collected_at=now,
            ))

    # --- scan result + job completion ------------------------------------------
    db.add(ScanResult(
        scan_job_id=job.id,
        module=module,
        target=job.target,
        result=_json_safe(outcome),
        findings_created=created,
    ))
    job.status = "completed"
    job.progress = 100
    job.summary = str(outcome.get("summary") or "")[:2000]
    job.error = ""
    job.finished_at = now

    refresh_assessment_status(db, assessment)
    recompute_assessment_risk(db, assessment, get_risk_weights(db))
    db.commit()
    logger.info("ingested job %s (%s/%s): %d finding(s)", job.id, module, job.target, created)
    return created


def _json_safe(value):
    """Ensure the outcome dict is JSON-serializable for the ScanResult row."""
    import json

    try:
        return json.loads(json.dumps(value, default=str))
    except (TypeError, ValueError):
        return {"summary": str(value)[:2000]}


def mark_job_failed(db: Session, job: ScanJob, error: str) -> None:
    """Mark a job failed and settle the assessment status."""
    assessment = db.get(Assessment, job.assessment_id)
    job.status = "failed"
    job.error = (error or "Scan failed")[:2000]
    job.finished_at = utcnow()
    job.progress = 100
    if assessment is not None:
        refresh_assessment_status(db, assessment)
        recompute_assessment_risk(db, assessment, get_risk_weights(db))
    db.commit()


def run_scan_synchronously(db: Session, module: str, target: str, assessment: Assessment,
                           integration_config: dict | None = None) -> tuple[ScanJob, dict]:
    """Create a job, run the scanner inline and ingest the outcome. Used by the
    monitoring scheduler (never by the API, which uses the worker pool)."""
    job = ScanJob(assessment_id=assessment.id, module=module, target=target, status="running")
    db.add(job)
    db.flush()
    ctx = ScanContext(
        module=module,
        target=target,
        assessment_id=assessment.id,
        workspace_id=assessment.workspace_id,
        is_demo=bool(assessment.is_demo),
        integration_config=integration_config or {},
    )
    outcome = run_scan(module, ctx)
    ingest_outcome(db, job, outcome, ctx)
    db.refresh(job)
    return job, outcome
