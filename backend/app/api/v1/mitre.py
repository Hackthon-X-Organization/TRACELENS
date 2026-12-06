"""MITRE ATT&CK mapping route (defensive, contextual only)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.mitre_map import DISCLAIMER, map_findings
from ...database.session import get_db
from ...models import Finding, User
from ...services.assessment_service import AssessmentNotFound, get_assessment_checked
from ..deps import get_current_user

router = APIRouter()


@router.get("/mitre/map")
async def mitre_map_route(assessment_id: str = Query(...),
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> dict:
    try:
        get_assessment_checked(db, assessment_id, user)
    except AssessmentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    findings = db.scalars(
        select(Finding).where(Finding.assessment_id == assessment_id)
    ).all()
    techniques = map_findings(findings)
    return {"disclaimer": DISCLAIMER, "count": len(techniques), "items": techniques}
