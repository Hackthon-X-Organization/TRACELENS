"""Risk routes: assessment/workspace-level summary and score trends."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...models import Assessment, Finding, RiskScore, User
from ...risk_engine import METHODOLOGY_VERSION, compute_risk
from ...services.assessment_service import AssessmentNotFound, get_assessment_checked
from ...services.common import get_user_workspace_ids
from ...services.scan_service import get_risk_weights
from ..deps import get_current_user

router = APIRouter()


@router.get("/risk/summary")
async def risk_summary(assessment_id: str | None = Query(default=None),
                       workspace_id: str | None = Query(default=None),
                       user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)) -> dict:
    if assessment_id:
        try:
            assessment = get_assessment_checked(db, assessment_id, user)
        except AssessmentNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        findings = db.scalars(select(Finding).where(Finding.assessment_id == assessment.id)).all()
    else:
        workspace_ids = [workspace_id] if workspace_id else get_user_workspace_ids(db, user)
        if workspace_id:
            from ..deps import require_workspace_access

            require_workspace_access(workspace_id, user, db)
        assessments = db.scalars(
            select(Assessment).where(Assessment.workspace_id.in_(workspace_ids or ["-"]))
        ).all()
        ids = [a.id for a in assessments]
        findings = db.scalars(
            select(Finding).where(Finding.assessment_id.in_(ids or ["-"]))
        ).all() if ids else []
    result = compute_risk(findings, get_risk_weights(db))
    return {
        "score": result["score"],
        "classification": result["classification"],
        "breakdown": result["breakdown"],
        "explanation": result["explanation"],
        "status_counts": result["status_counts"],
        "methodology_version": METHODOLOGY_VERSION,
    }


@router.get("/risk/trends")
async def risk_trends(assessment_id: str | None = Query(default=None),
                      workspace_id: str | None = Query(default=None),
                      user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> list[dict]:
    if assessment_id:
        try:
            assessment = get_assessment_checked(db, assessment_id, user)
        except AssessmentNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        assessment_ids = [assessment.id]
    else:
        workspace_ids = [workspace_id] if workspace_id else get_user_workspace_ids(db, user)
        if workspace_id:
            from ..deps import require_workspace_access

            require_workspace_access(workspace_id, user, db)
        assessments = db.scalars(
            select(Assessment).where(Assessment.workspace_id.in_(workspace_ids or ["-"]))
        ).all()
        assessment_ids = [a.id for a in assessments]
    rows = db.scalars(
        select(RiskScore).where(RiskScore.assessment_id.in_(assessment_ids or ["-"]))
        .order_by(RiskScore.computed_at)
    ).all()
    return [
        {
            "date": row.computed_at,
            "score": row.score,
            "classification": row.classification,
            "assessment_id": row.assessment_id,
        }
        for row in rows
    ]
