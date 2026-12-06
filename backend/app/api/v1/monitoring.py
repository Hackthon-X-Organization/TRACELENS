"""Monitoring routes: schedules + comparison history."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...models import User
from ...schemas.operations import MonitoringScheduleIn, MonitoringScheduleOut
from ...services.assessment_service import AssessmentNotFound
from ...services.monitoring_service import (
    create_schedule,
    get_schedule_checked,
    history,
    list_schedules,
    update_schedule,
)
from ..deps import get_current_user, rate_limit_dependency, require_write_access

router = APIRouter()


@router.post("/monitoring/schedules", response_model=dict, dependencies=[Depends(rate_limit_dependency)])
async def create_schedule_route(payload: MonitoringScheduleIn,
                                user: User = Depends(require_write_access),
                                db: Session = Depends(get_db)) -> dict:
    try:
        schedule = create_schedule(db, user, payload.assessment_id, payload.interval, payload.active)
    except AssessmentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _schedule_out(db, schedule)


@router.get("/monitoring/schedules", response_model=list[dict])
async def list_schedules_route(workspace_id: str | None = Query(default=None),
                               user: User = Depends(get_current_user),
                               db: Session = Depends(get_db)) -> list[dict]:
    if workspace_id:
        from ..deps import require_workspace_access

        require_workspace_access(workspace_id, user, db)
    pairs = list_schedules(db, user, workspace_id=workspace_id)
    return [_schedule_out(db, pair["schedule"]) for pair in pairs]


class MonitoringPatchIn(BaseModel):
    interval: str | None = None
    active: bool | None = None


@router.patch("/monitoring/schedules/{schedule_id}", response_model=dict)
async def update_schedule_route(schedule_id: str, payload: MonitoringPatchIn,
                                user: User = Depends(require_write_access),
                                db: Session = Depends(get_db)) -> dict:
    try:
        schedule = get_schedule_checked(db, schedule_id, user)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        schedule = update_schedule(db, schedule, payload.interval, payload.active)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _schedule_out(db, schedule)


@router.get("/monitoring/history", response_model=list[dict])
async def monitoring_history_route(workspace_id: str | None = Query(default=None),
                                   user: User = Depends(get_current_user),
                                   db: Session = Depends(get_db)) -> list[dict]:
    if workspace_id:
        from ..deps import require_workspace_access

        require_workspace_access(workspace_id, user, db)
    return history(db, user, workspace_id=workspace_id)


def _schedule_out(db: Session, schedule) -> dict:
    from ...models import Assessment

    assessment = db.get(Assessment, schedule.assessment_id)
    out = MonitoringScheduleOut.model_validate(schedule).model_dump()
    out["assessment_name"] = assessment.name if assessment else ""
    return out
