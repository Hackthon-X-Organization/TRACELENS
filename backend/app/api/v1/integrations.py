"""Integration routes: registry listing, encrypted key storage, health checks."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.audit import ACTION_INTEGRATION_CALL, record_audit
from ...database.session import get_db
from ...integrations import (
    INTEGRATION_REGISTRY,
    get_api_key,
    health_check,
    update_integration_config,
)
from ...models import Integration, User
from ...schemas.operations import IntegrationOut, IntegrationUpdateIn
from ..deps import get_current_user, require_admin

router = APIRouter()


def _integration_out(db: Session, row: Integration) -> dict:
    out = IntegrationOut.model_validate(row).model_dump()
    requires_key = bool((row.config_public or {}).get("requires_key"))
    if requires_key:
        out["configured"] = bool(get_api_key(db, row.name))
    else:
        out["configured"] = True
    out["config_public"] = row.config_public or {}
    # secrets are never returned
    return out


@router.get("/integrations", response_model=list[dict])
async def list_integrations_route(user: User = Depends(get_current_user),
                                  db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Integration).order_by(Integration.created_at)).all()
    return [_integration_out(db, row) for row in rows]


@router.put("/integrations/{name}", response_model=dict)
async def update_integration_route(name: str, payload: IntegrationUpdateIn,
                                   user: User = Depends(require_admin),
                                   db: Session = Depends(get_db)) -> dict:
    """Administrator only. Secrets are Fernet-encrypted at rest and never returned."""
    if name not in INTEGRATION_REGISTRY:
        raise HTTPException(status_code=404, detail=f"Unknown integration '{name}'")
    api_key = None
    if isinstance(payload.config, dict):
        api_key = payload.config.get("api_key")
    row = update_integration_config(db, name, enabled=payload.enabled, api_key=api_key)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Integration '{name}' is not seeded yet")
    record_audit(db, user_id=user.id, username=user.email, action=ACTION_INTEGRATION_CALL,
                 target=name, meta={"kind": "integration.update", "enabled": row.enabled,
                                    "key_configured": bool(get_api_key(db, name))})
    db.commit()
    return _integration_out(db, row)


@router.post("/integrations/{name}/health-check", response_model=dict)
async def integration_health_check_route(name: str, user: User = Depends(require_admin),
                                         db: Session = Depends(get_db)) -> dict:
    """Administrator only: tiny real request + persist status."""
    result = health_check(db, name)
    return result
