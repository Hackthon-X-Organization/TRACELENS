"""Remediation routes: task CRUD with verification-gated resolution."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...models import Finding, User
from ...schemas.operations import RemediationCreateIn, RemediationTaskOut, RemediationUpdateIn
from ...services.remediation_service import (
    create_task,
    get_task_checked,
    list_tasks,
    update_task,
    verify_task,
)
from ..deps import get_current_user, rate_limit_dependency, require_write_access

router = APIRouter()


def _task_out(db: Session, pair: dict) -> dict:
    task = pair["task"]
    finding = pair["finding"]
    base = RemediationTaskOut.model_validate(task).model_dump()
    base["finding"] = (
        {
            "id": finding.id,
            "title": finding.title,
            "severity": finding.severity,
            "status": finding.status,
            "assessment_id": finding.assessment_id,
            "is_demo": finding.is_demo,
        }
        if finding else None
    )
    return base


@router.get("/remediation", response_model=list[dict])
async def list_remediation_route(assessment_id: str | None = Query(default=None),
                                 workspace_id: str | None = Query(default=None),
                                 status: str | None = Query(default=None),
                                 user: User = Depends(get_current_user),
                                 db: Session = Depends(get_db)) -> list[dict]:
    if workspace_id:
        from ..deps import require_workspace_access

        require_workspace_access(workspace_id, user, db)
    pairs = list_tasks(db, user, workspace_id=workspace_id, assessment_id=assessment_id, status=status)
    return [_task_out(db, pair) for pair in pairs]


@router.post("/remediation", response_model=dict, dependencies=[Depends(rate_limit_dependency)])
async def create_remediation_route(payload: RemediationCreateIn,
                                   user: User = Depends(require_write_access),
                                   db: Session = Depends(get_db)) -> dict:
    try:
        task = create_task(
            db, user, payload.finding_id,
            priority=payload.priority if "priority" in payload.model_fields_set else None,
            assignee_id=payload.assignee_id, notes=payload.notes, due_date=payload.due_date,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    from ...services.remediation_service import get_task_checked

    task = get_task_checked(db, task.id, user)
    finding = db.get(Finding, task.finding_id)
    return _task_out(db, {"task": task, "finding": finding})


@router.patch("/remediation/{task_id}", response_model=dict)
async def update_remediation_route(task_id: str, payload: RemediationUpdateIn,
                                   user: User = Depends(require_write_access),
                                   db: Session = Depends(get_db)) -> dict:
    try:
        task = get_task_checked(db, task_id, user)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        task = update_task(db, task, payload.status, payload.notes, payload.due_date,
                           payload.assignee_id, payload.remediation_evidence)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finding = db.get(Finding, task.finding_id)
    return _task_out(db, {"task": task, "finding": finding})


@router.post("/remediation/{task_id}/verify", dependencies=[Depends(rate_limit_dependency)])
async def verify_remediation_route(task_id: str, user: User = Depends(require_write_access),
                                   db: Session = Depends(get_db)) -> dict:
    try:
        task = get_task_checked(db, task_id, user)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        return verify_task(db, task, user)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
