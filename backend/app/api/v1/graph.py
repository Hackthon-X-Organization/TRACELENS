"""Attack-surface graph route."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...models import Assessment, User, Workspace, WorkspaceMembership
from ...schemas.operations import GraphOut
from ...services.assessment_service import AssessmentNotFound, get_assessment_checked
from ...services.graph_service import build_graph
from ..deps import get_current_user

router = APIRouter()


def _latest_accessible_assessment_id(db: Session, user: User) -> str | None:
    """Most recently created assessment across the caller's workspaces."""
    workspace_ids = db.scalars(
        select(WorkspaceMembership.workspace_id).where(WorkspaceMembership.user_id == user.id)
    ).all()
    if not workspace_ids:
        return None
    return db.scalar(
        select(Assessment.id)
        .where(Assessment.workspace_id.in_(workspace_ids))
        .order_by(Assessment.created_at.desc())
        .limit(1)
    )


@router.get("/graph", response_model=GraphOut)
async def graph_route(assessment_id: str | None = Query(default=None),
                      user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> GraphOut:
    if assessment_id is None:
        # graceful default: latest assessment visible to the caller
        assessment_id = _latest_accessible_assessment_id(db, user)
        if assessment_id is None:
            return GraphOut(nodes=[], edges=[])
    try:
        get_assessment_checked(db, assessment_id, user)
    except AssessmentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    data = build_graph(db, assessment_id)
    return GraphOut.model_validate(data)
