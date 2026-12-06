"""Assessment routes: create with authorization/scope, list, detail, start, status."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...models import ScanJob, User
from ...schemas.assessment import AssessmentCreate, AssessmentDetail, AssessmentOut
from ...services.assessment_service import (
    AssessmentNotFound,
    assessment_detail,
    create_assessment,
    get_assessment_checked,
    job_counts,
    list_assessments,
    start_assessment,
)
from ..deps import pagination_params, rate_limit_dependency, require_write_access, get_current_user

router = APIRouter()


@router.post("/assessments", response_model=AssessmentDetail, dependencies=[Depends(rate_limit_dependency)])
async def create_assessment_route(payload: AssessmentCreate,
                                  user: User = Depends(require_write_access),
                                  db: Session = Depends(get_db)) -> AssessmentDetail:
    try:
        assessment = create_assessment(db, user, payload)
    except AssessmentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return AssessmentDetail.model_validate(assessment_detail(db, assessment))


@router.get("/assessments", response_model=list[AssessmentOut])
async def list_assessments_route(
    workspace_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AssessmentOut]:
    from ...services.common import get_user_workspace_ids

    if workspace_id:
        from ..deps import require_workspace_access

        require_workspace_access(workspace_id, user, db)
        workspace_ids = [workspace_id]
    else:
        workspace_ids = get_user_workspace_ids(db, user)
        if not workspace_ids:
            return []
    items, _total = list_assessments(db, user, workspace_ids, status, page, page_size)
    return [AssessmentOut.model_validate(a) for a in items]


@router.get("/assessments/{assessment_id}", response_model=AssessmentDetail)
async def get_assessment_route(assessment_id: str, user: User = Depends(get_current_user),
                               db: Session = Depends(get_db)) -> AssessmentDetail:
    try:
        assessment = get_assessment_checked(db, assessment_id, user)
    except AssessmentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return AssessmentDetail.model_validate(assessment_detail(db, assessment))


@router.post("/assessments/{assessment_id}/start", response_model=AssessmentDetail,
             dependencies=[Depends(rate_limit_dependency)])
async def start_assessment_route(assessment_id: str, user: User = Depends(require_write_access),
                                 db: Session = Depends(get_db)) -> AssessmentDetail:
    try:
        assessment = get_assessment_checked(db, assessment_id, user)
    except AssessmentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    assessment = start_assessment(db, assessment, user)
    return AssessmentDetail.model_validate(assessment_detail(db, assessment))


@router.get("/assessments/{assessment_id}/status")
async def assessment_status_route(assessment_id: str, user: User = Depends(get_current_user),
                                  db: Session = Depends(get_db)) -> dict:
    try:
        assessment = get_assessment_checked(db, assessment_id, user)
    except AssessmentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    counts = job_counts(db, assessment.id)
    from ...services.assessment_service import get_scope

    scope = get_scope(db, assessment.id)
    progress_pct = 0
    if counts["total"]:
        progress_pct = int(round(100 * (counts["completed"] + counts["failed"]) / counts["total"]))
    jobs = db.scalars(
        select(ScanJob).where(ScanJob.assessment_id == assessment.id).order_by(ScanJob.created_at)
    ).all()
    return {
        "status": assessment.status,
        "progress": {
            "total_jobs": counts["total"],
            "completed_jobs": counts["completed"],
            "failed_jobs": counts["failed"],
            "percent": progress_pct,
        },
        "scope": {
            "targets": scope.targets if scope else [],
            "allowed_modules": scope.allowed_modules if scope else [],
            "excluded_targets": scope.excluded_targets if scope else [],
        },
        "jobs": [
            {
                "id": j.id,
                "module": j.module,
                "target": j.target,
                "status": j.status,
                "progress": j.progress,
                "summary": j.summary,
            }
            for j in jobs
        ],
    }
