"""Settings routes: risk weights (admin) + self-service profile."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.audit import ACTION_USER_MANAGEMENT, record_audit
from ...core.security import hash_password, verify_password
from ...database.session import get_db
from ...models import Assessment, Setting, User
from ...risk_engine import DEFAULT_WEIGHTS, METHODOLOGY_VERSION, normalize_weights
from ...schemas.auth import UserOut
from ..deps import get_current_user, require_admin
from ...services.scan_service import get_risk_weights, recompute_assessment_risk

router = APIRouter()


@router.get("/settings/risk-weights")
async def get_risk_weights_route(user: User = Depends(get_current_user),
                                 db: Session = Depends(get_db)) -> dict:
    stored = get_risk_weights(db)
    weights = normalize_weights(stored) if stored else dict(DEFAULT_WEIGHTS)
    return {"weights": weights, "methodology_version": METHODOLOGY_VERSION}


class RiskWeightsIn(BaseModel):
    weights: dict[str, float] = Field(..., description="Category weights; normalized to sum 1.0")


@router.put("/settings/risk-weights")
async def put_risk_weights_route(payload: RiskWeightsIn,
                                 user: User = Depends(require_admin),
                                 db: Session = Depends(get_db)) -> dict:
    """Administrator only. Triggers recomputation for every assessment in the org's workspaces."""
    for key, value in payload.weights.items():
        if key not in DEFAULT_WEIGHTS:
            raise HTTPException(status_code=422,
                                detail=f"Unknown weight category '{key}'; allowed: {sorted(DEFAULT_WEIGHTS)}")
        if not isinstance(value, (int, float)) or value < 0 or value > 1:
            raise HTTPException(status_code=422,
                                detail=f"Weight for '{key}' must be a number between 0 and 1")
    weights = normalize_weights(payload.weights)

    row = db.scalar(select(Setting).where(Setting.key == "risk_weights"))
    if row is None:
        row = Setting(key="risk_weights", value={"weights": weights})
        db.add(row)
    else:
        row.value = {"weights": weights}

    from ...services.common import get_user_workspace_ids

    workspace_ids = get_user_workspace_ids(db, user)
    assessments = db.scalars(
        select(Assessment).where(Assessment.workspace_id.in_(workspace_ids or ["-"]))
    ).all()
    for assessment in assessments:
        recompute_assessment_risk(db, assessment, weights)
    record_audit(db, user_id=user.id, username=user.email, action=ACTION_USER_MANAGEMENT,
                 target="risk_weights", meta={"kind": "settings.risk_weights",
                                              "assessments": len(assessments)})
    db.commit()
    return {"weights": weights, "methodology_version": METHODOLOGY_VERSION,
            "recomputed_assessments": len(assessments)}


class ProfileUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, max_length=128)


@router.put("/settings/me", response_model=UserOut)
async def update_profile_route(payload: ProfileUpdateIn,
                               user: User = Depends(get_current_user),
                               db: Session = Depends(get_db)) -> UserOut:
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.password is not None:
        if len(payload.password) < 10:
            raise HTTPException(status_code=422, detail="Password must be at least 10 characters long")
        if verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=422,
                                detail="New password must differ from the current password")
        user.password_hash = hash_password(payload.password)
    record_audit(db, user_id=user.id, username=user.email, action=ACTION_USER_MANAGEMENT,
                 target=user.email, meta={"kind": "settings.profile"})
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)
