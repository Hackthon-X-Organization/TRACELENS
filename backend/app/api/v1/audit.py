"""Audit log route (administrator + auditor only, read-only)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...models import AuditLog, User
from ...schemas.platform import AuditPage, AuditOut
from ..deps import require_audit_access

router = APIRouter()


def _audit_out(row: AuditLog) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "username": row.username,
        "action": row.action,
        "assessment_id": row.assessment_id,
        "target": row.target,
        "result": row.result,
        "meta": row.meta or {},
        "ip_address": row.ip_address,
        "created_at": row.created_at,
    }


@router.get("/audit-logs", response_model=AuditPage)
async def audit_logs_route(action: str | None = Query(default=None),
                           assessment_id: str | None = Query(default=None),
                           page: int = Query(default=1, ge=1),
                           page_size: int = Query(default=20, ge=1, le=100),
                           user: User = Depends(require_audit_access),
                           db: Session = Depends(get_db)) -> AuditPage:
    """Administrator + auditor only. 403 otherwise (enforced by dependency)."""
    query = select(AuditLog)
    count_query = select(func.count(AuditLog.id))
    if action:
        query = query.where(AuditLog.action == action)
        count_query = count_query.where(AuditLog.action == action)
    if assessment_id:
        query = query.where(AuditLog.assessment_id == assessment_id)
        count_query = count_query.where(AuditLog.assessment_id == assessment_id)
    total = int(db.scalar(count_query) or 0)
    rows = db.scalars(query.order_by(AuditLog.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return AuditPage(
        items=[AuditOut.model_validate(_audit_out(r)) for r in rows],
        total=total, page=page, page_size=page_size,
    )
