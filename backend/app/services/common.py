"""Small shared helpers for tenant-scoped queries and status constants."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.security import mask_email
from ..models import WorkspaceMembership

SEVERITY_ORDER = ("critical", "high", "medium", "low", "info")

SEVERITY_TO_PRIORITY = {"critical": "critical", "high": "high", "medium": "medium",
                        "low": "low", "info": "low"}


def get_user_workspace_ids(db: Session, user) -> list[str]:
    """Workspace ids the user can access via memberships."""
    rows = db.scalars(
        select(WorkspaceMembership.workspace_id).where(WorkspaceMembership.user_id == user.id)
    ).all()
    return list(dict.fromkeys(rows))


def user_can_access_workspace(db: Session, user, workspace_id: str) -> bool:
    return workspace_id in get_user_workspace_ids(db, user)


def self_identifier_for(module: str, target: str) -> str:
    """Identifier used for the 'self' asset of a scan; emails are masked."""
    if module == "email":
        return mask_email(target)
    return target


def worst_severity(severities: list[str]) -> str | None:
    rank = {s: i for i, s in enumerate(SEVERITY_ORDER)}
    best: tuple[int, str] | None = None
    for s in severities:
        if s in rank and (best is None or rank[s] < best[0]):
            best = (rank[s], s)
    return best[1] if best else None
