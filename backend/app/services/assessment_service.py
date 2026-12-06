"""Assessment service: creation with authorization + scope, retrieval with
tenant isolation, lifecycle transitions and detail assembly."""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.audit import ACTION_ASSESSMENT_CREATE, record_audit
from ..core.scope import (
    DOMAIN_RE,
    EMAIL_RE,
    REPO_RE,
    VALID_MODULES,
    InvalidTarget,
    validate_format,
)
from ..database.base import utcnow
from ..models import (
    Assessment,
    AssessmentScope,
    AuthorizationRecord,
    Finding,
    ScanJob,
    User,
)
from ..schemas.assessment import AssessmentCreate
from .common import user_can_access_workspace


class AssessmentNotFound(Exception):
    pass


def infer_target_module(target: str) -> str:
    """Best-fit module for a scope target: emails -> email, owner/repo ->
    repository, domains -> domain, plain words -> username."""
    t = target.strip()
    if EMAIL_RE.match(t):
        return "email"
    if "@" in t:
        return "email"  # e.g. user@host without TLD - let validate_format reject it
    if REPO_RE.match(t):
        return "repository"
    if DOMAIN_RE.match(normalize_domain_for_check(t)):
        return "domain"
    return "username"


def normalize_domain_for_check(value: str) -> str:
    v = value.strip().lower().strip(".")
    if "://" in v:
        from urllib.parse import urlparse

        v = urlparse(v).hostname or v
    return v.split("/", 1)[0].split(":", 1)[0]


def _as_datetime(value: date | None, end_of_day: bool) -> datetime | None:
    if value is None:
        return None
    if end_of_day:
        return datetime.combine(value, dtime.max, tzinfo=timezone.utc)
    return datetime.combine(value, dtime.min, tzinfo=timezone.utc)


def create_assessment(db: Session, user: User, payload: AssessmentCreate) -> Assessment:
    if not user_can_access_workspace(db, user, payload.workspace_id):
        raise AssessmentNotFound("Workspace not found or not accessible")

    assessment_type = payload.assessment_type
    if assessment_type not in ("self_audit", "org_owned", "third_party"):
        from fastapi import HTTPException

        raise HTTPException(status_code=422, detail=f"Invalid assessment type '{assessment_type}'")

    allowed_modules: list[str] = []
    for m in payload.allowed_modules:
        if m != "all" and m not in VALID_MODULES:
            from fastapi import HTTPException

            raise HTTPException(status_code=422, detail=f"Unknown module '{m}' in allowed_modules")
        if m not in allowed_modules:
            allowed_modules.append(m)

    normalized_targets: list[str] = []
    for raw in payload.targets:
        module = infer_target_module(raw)
        try:
            normalized = validate_format(raw, module)
        except InvalidTarget as exc:
            from fastapi import HTTPException

            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if normalized not in normalized_targets:
            normalized_targets.append(normalized)
    if not normalized_targets:
        from fastapi import HTTPException

        raise HTTPException(status_code=422, detail="At least one valid scope target is required")

    now = utcnow()
    assessment = Assessment(
        name=payload.name.strip(),
        client_org=payload.client_org or "",
        assessment_type=assessment_type,
        status="draft",
        workspace_id=payload.workspace_id,
        owner_id=user.id,
        notes=payload.notes or "",
        is_demo=False,
    )
    db.add(assessment)
    db.flush()

    authorization = AuthorizationRecord(
        assessment_id=assessment.id,
        authorization_type=assessment_type,
        document_ref=payload.authorization.document_ref.strip(),
        notes=payload.authorization.notes or "",
        confirmed_by=user.email,
        confirmed_at=now,
        expires_at=_as_datetime(payload.expiration_date, end_of_day=True),
    )
    db.add(authorization)
    db.flush()
    assessment.authorization_id = authorization.id

    db.add(AssessmentScope(
        assessment_id=assessment.id,
        targets=normalized_targets,
        allowed_modules=allowed_modules,
        excluded_targets=list(payload.excluded_targets or []),
        scope_description=payload.scope_description or "",
        start_date=_as_datetime(payload.start_date, end_of_day=False) or now,
        expiration_date=_as_datetime(payload.expiration_date, end_of_day=True),
    ))

    record_audit(
        db,
        user_id=user.id,
        username=user.email,
        action=ACTION_ASSESSMENT_CREATE,
        assessment_id=assessment.id,
        target=", ".join(normalized_targets[:5]) + (" ..." if len(normalized_targets) > 5 else ""),
        meta={"modules": allowed_modules, "assessment_type": assessment_type,
              "target_count": len(normalized_targets)},
    )
    db.commit()
    db.refresh(assessment)
    return assessment


def get_assessment_checked(db: Session, assessment_id: str, user: User) -> Assessment:
    """Fetch an assessment enforcing tenant isolation via WorkspaceMembership."""
    assessment = db.get(Assessment, assessment_id)
    if assessment is None or not user_can_access_workspace(db, user, assessment.workspace_id):
        raise AssessmentNotFound("Assessment not found")
    return assessment


def get_scope(db: Session, assessment_id: str) -> AssessmentScope | None:
    return db.scalar(select(AssessmentScope).where(AssessmentScope.assessment_id == assessment_id))


def job_counts(db: Session, assessment_id: str) -> dict[str, int]:
    rows = db.execute(
        select(ScanJob.status, func.count(ScanJob.id))
        .where(ScanJob.assessment_id == assessment_id)
        .group_by(ScanJob.status)
    ).all()
    counts = {status: int(n) for status, n in rows}
    total = sum(counts.values())
    return {
        "total": total,
        "queued": counts.get("queued", 0),
        "running": counts.get("running", 0),
        "completed": counts.get("completed", 0),
        "failed": counts.get("failed", 0),
    }


def finding_counts(db: Session, assessment_id: str) -> dict[str, int]:
    rows = db.execute(
        select(Finding.severity, func.count(Finding.id))
        .where(Finding.assessment_id == assessment_id, Finding.status != "false_positive")
        .group_by(Finding.severity)
    ).all()
    counts = {sev: int(n) for sev, n in rows}
    counts["total"] = sum(counts.values())
    return counts


def assessment_detail(db: Session, assessment: Assessment) -> dict:
    """Dict matching the AssessmentDetail schema (scope + authorization + counts)."""
    scope = get_scope(db, assessment.id)
    authorization = db.get(AuthorizationRecord, assessment.authorization_id) if assessment.authorization_id else None
    detail = {
        "id": assessment.id,
        "name": assessment.name,
        "client_org": assessment.client_org,
        "assessment_type": assessment.assessment_type,
        "status": assessment.status,
        "workspace_id": assessment.workspace_id,
        "owner_id": assessment.owner_id,
        "notes": assessment.notes,
        "started_at": assessment.started_at,
        "completed_at": assessment.completed_at,
        "risk_score": assessment.risk_score,
        "risk_classification": assessment.risk_classification,
        "is_demo": assessment.is_demo,
        "created_at": assessment.created_at,
        "scope": {
            "targets": scope.targets if scope else [],
            "allowed_modules": scope.allowed_modules if scope else [],
            "excluded_targets": scope.excluded_targets if scope else [],
            "scope_description": scope.scope_description if scope else "",
            "start_date": scope.start_date.date() if scope and scope.start_date else None,
            "expiration_date": scope.expiration_date.date() if scope and scope.expiration_date else None,
        } if scope else None,
        "authorization": {
            "authorization_type": authorization.authorization_type,
            "document_ref": authorization.document_ref,
            "notes": authorization.notes,
            "confirmed_by": authorization.confirmed_by,
            "confirmed_at": authorization.confirmed_at,
            "expires_at": authorization.expires_at,
        } if authorization else None,
        "job_counts": job_counts(db, assessment.id),
        "finding_counts": finding_counts(db, assessment.id),
    }
    return detail


def start_assessment(db: Session, assessment: Assessment, user: User) -> Assessment:
    if assessment.status in ("draft", "queued"):
        assessment.status = "running"
        if assessment.started_at is None:
            assessment.started_at = utcnow()
        db.commit()
        db.refresh(assessment)
    return assessment


def list_assessments(db: Session, user: User, workspace_ids: list[str], status: str | None,
                     page: int, page_size: int) -> tuple[list[Assessment], int]:
    query = select(Assessment).where(Assessment.workspace_id.in_(workspace_ids))
    count_query = select(func.count(Assessment.id)).where(Assessment.workspace_id.in_(workspace_ids))
    if status:
        query = query.where(Assessment.status == status)
        count_query = count_query.where(Assessment.status == status)
    total = int(db.scalar(count_query) or 0)
    items = db.scalars(
        query.order_by(Assessment.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total
