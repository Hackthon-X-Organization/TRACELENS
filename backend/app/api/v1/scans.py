"""Scan routes: the 5 module endpoints, job polling and the static module list."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.scope import InvalidTarget, ScopeViolation
from ...database.session import get_db
from ...models import Assessment, ScanJob, ScanResult, User
from ...schemas.scan import JobQueuedOut, ScanJobOut, ScanRequest
from ...services.assessment_service import AssessmentNotFound
from ...services.common import get_user_workspace_ids
from ...services.scan_service import queue_scan
from ..deps import get_current_user, rate_limit_dependency, require_write_access

router = APIRouter()

MODULE_INFO = [
    {
        "module": "username",
        "label": "Username Intelligence",
        "description": ("Checks whether the same username exists on major public platforms "
                        "(GitHub, Reddit, HackerNews, GitLab) via their official public APIs."),
    },
    {
        "module": "email",
        "label": "Email Exposure",
        "description": ("Checks the public breach registry (Have I Been Pwned) for the address; "
                        "the address is masked in all output and passwords are never fetched."),
    },
    {
        "module": "domain",
        "label": "Domain Intelligence",
        "description": ("DNS records, mail security posture (SPF/DMARC/DKIM), RDAP registration, "
                        "certificate transparency and TLS certificate checks."),
    },
    {
        "module": "repository",
        "label": "Repository Exposure",
        "description": ("Scans a public GitHub repository (owner/repo) for committed secrets "
                        "and author email disclosure in commit metadata."),
    },
    {
        "module": "footprint",
        "label": "Digital Footprint",
        "description": ("Aggregated public footprint across sources with category buckets; "
                        "correlation requires verification."),
    },
]


def _queue_for_module(module: str, payload: ScanRequest, user: User, db: Session) -> JobQueuedOut:
    try:
        job = queue_scan(db, user, module, payload.assessment_id, payload.target)
    except AssessmentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ScopeViolation as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InvalidTarget as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return JobQueuedOut(job_id=job.id, assessment_id=job.assessment_id, module=job.module,
                        target=job.target, status=job.status)


@router.post("/scans/username", response_model=JobQueuedOut, dependencies=[Depends(rate_limit_dependency)])
async def scan_username(payload: ScanRequest, user: User = Depends(require_write_access),
                        db: Session = Depends(get_db)) -> JobQueuedOut:
    return _queue_for_module("username", payload, user, db)


@router.post("/scans/email", response_model=JobQueuedOut, dependencies=[Depends(rate_limit_dependency)])
async def scan_email(payload: ScanRequest, user: User = Depends(require_write_access),
                     db: Session = Depends(get_db)) -> JobQueuedOut:
    return _queue_for_module("email", payload, user, db)


@router.post("/scans/domain", response_model=JobQueuedOut, dependencies=[Depends(rate_limit_dependency)])
async def scan_domain(payload: ScanRequest, user: User = Depends(require_write_access),
                      db: Session = Depends(get_db)) -> JobQueuedOut:
    return _queue_for_module("domain", payload, user, db)


@router.post("/scans/repository", response_model=JobQueuedOut, dependencies=[Depends(rate_limit_dependency)])
async def scan_repository(payload: ScanRequest, user: User = Depends(require_write_access),
                          db: Session = Depends(get_db)) -> JobQueuedOut:
    return _queue_for_module("repository", payload, user, db)


@router.post("/scans/footprint", response_model=JobQueuedOut, dependencies=[Depends(rate_limit_dependency)])
async def scan_footprint(payload: ScanRequest, user: User = Depends(require_write_access),
                         db: Session = Depends(get_db)) -> JobQueuedOut:
    return _queue_for_module("footprint", payload, user, db)


def _job_checked(job_id: str, user: User, db: Session) -> ScanJob:
    job = db.get(ScanJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Scan job not found")
    assessment = db.get(Assessment, job.assessment_id)
    if assessment is None or assessment.workspace_id not in get_user_workspace_ids(db, user):
        raise HTTPException(status_code=404, detail="Scan job not found")
    return job


def _job_out(db: Session, job: ScanJob, include_result: bool = True) -> dict:
    result: dict | None = None
    if include_result:
        result_row = db.scalar(select(ScanResult).where(ScanResult.scan_job_id == job.id))
        if result_row is not None:
            result = dict(result_row.result or {})
            result.setdefault("summary", job.summary)
            result["findings_created"] = result_row.findings_created
            result["is_demo"] = bool(result.get("is_demo", False))
            result["job_id"] = job.id
            result["module"] = job.module
            result["target"] = job.target
    return {
        "id": job.id,
        "assessment_id": job.assessment_id,
        "module": job.module,
        "target": job.target,
        "status": job.status,
        "progress": job.progress,
        "summary": job.summary,
        "error": job.error,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "created_at": job.created_at,
        "result": result,
    }


@router.get("/scans/jobs/{job_id}", response_model=ScanJobOut)
async def get_job_route(job_id: str, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)) -> ScanJobOut:
    job = _job_checked(job_id, user, db)
    return ScanJobOut.model_validate(_job_out(db, job))


@router.get("/scans/jobs", response_model=list[ScanJobOut])
async def list_jobs_route(assessment_id: str = Query(default=None),
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> list[ScanJobOut]:
    workspace_ids = get_user_workspace_ids(db, user)
    if not workspace_ids:
        return []
    query = (
        select(ScanJob).join(Assessment, ScanJob.assessment_id == Assessment.id)
        .where(Assessment.workspace_id.in_(workspace_ids))
    )
    if assessment_id:
        assessment = db.get(Assessment, assessment_id)
        if assessment is None or assessment.workspace_id not in workspace_ids:
            raise HTTPException(status_code=404, detail="Assessment not found")
        query = query.where(ScanJob.assessment_id == assessment_id)
    jobs = db.scalars(query.order_by(ScanJob.created_at.desc()).limit(100)).all()
    return [ScanJobOut.model_validate(_job_out(db, j)) for j in jobs]


@router.get("/scans/modules")
async def scan_modules() -> list[dict]:
    return MODULE_INFO
