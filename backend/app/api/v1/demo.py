"""Demo workspace seeding route (administrator only, idempotent)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.demo_seed import seed_demo_workspace
from ...database.session import get_db
from ...models import User
from ...schemas.operations import DemoSeedOut
from ..deps import require_admin

router = APIRouter()


@router.post("/demo/seed", response_model=DemoSeedOut)
async def demo_seed_route(user: User = Depends(require_admin),
                          db: Session = Depends(get_db)) -> DemoSeedOut:
    """Idempotent seeder; returns the clearly-labeled sample credentials."""
    result = seed_demo_workspace(db)
    return DemoSeedOut(ok=bool(result.get("ok")), detail=str(result.get("detail", "")),
                       credentials=result.get("credentials") or {})
