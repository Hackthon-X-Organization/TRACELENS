"""Dashboard route: tenant-scoped overview."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...models import User
from ...services.dashboard_service import build_overview
from ..deps import get_current_user

router = APIRouter()


@router.get("/dashboard/overview")
async def dashboard_overview_route(workspace_id: str | None = Query(default=None),
                                   days: int = Query(default=30, ge=1, le=365),
                                   user: User = Depends(get_current_user),
                                   db: Session = Depends(get_db)) -> dict:
    if workspace_id:
        from ..deps import require_workspace_access

        require_workspace_access(workspace_id, user, db)
    return build_overview(db, user, workspace_id=workspace_id, days=days)
