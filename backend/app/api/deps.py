"""FastAPI dependencies: authentication, tenant isolation, RBAC, rate limiting
and pagination."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.ratelimit import limiter
from ..core.security import decode_access_token
from ..database.session import get_db
from ..models import ROLES, User, Workspace, WorkspaceMembership
from ..models.user import ROLE_ADMIN, ROLE_ANALYST, ROLE_AUDITOR, ROLE_VIEWER
from ..services.common import get_user_workspace_ids

_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                         detail=detail,
                         headers={"WWW-Authenticate": "Bearer"})


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Bearer token -> active user. 401 on missing/invalid tokens."""
    if credentials is None or not credentials.credentials:
        raise _unauthorized("Not authenticated: missing bearer token")
    payload = decode_access_token(credentials.credentials)
    if not payload or not payload.get("sub"):
        raise _unauthorized("Invalid or expired authentication token")
    user = db.get(User, str(payload["sub"]))
    if user is None:
        raise _unauthorized("User no longer exists")
    if not user.is_active:
        raise _unauthorized("Account is inactive")
    return user


def get_user_workspaces(db: Session, user: User) -> list[Workspace]:
    """Workspaces the user is a member of (administrators also see their org's)."""
    member_ids = get_user_workspace_ids(db, user)
    workspaces: list[Workspace] = []
    if member_ids:
        rows = db.scalars(select(Workspace).where(Workspace.id.in_(member_ids))).all()
        workspaces.extend(rows)
    if user.role == ROLE_ADMIN and user.org_id:
        org_rows = db.scalars(
            select(Workspace).where(Workspace.org_id == user.org_id, Workspace.id.not_in(member_ids or ["-"]))
        ).all()
        workspaces.extend(org_rows)
    return workspaces


def require_workspace_access(workspace_id: str, user: User, db: Session) -> Workspace:
    """403 unless the user is a member of the workspace (org admins excepted)."""
    workspace = db.get(Workspace, workspace_id)
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    membership = db.scalar(
        select(WorkspaceMembership).where(
            WorkspaceMembership.user_id == user.id,
            WorkspaceMembership.workspace_id == workspace_id,
        )
    )
    if membership is None:
        is_org_admin = user.role == ROLE_ADMIN and user.org_id and workspace.org_id == user.org_id
        if not is_org_admin:
            raise HTTPException(status_code=403, detail="You do not have access to this workspace")
    return workspace


def require_roles(*roles: str):
    """Dependency factory enforcing one of the given org roles."""
    allowed = tuple(roles)

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"This action requires one of the roles: {', '.join(allowed)}",
            )
        return user

    return _checker


require_write_access = require_roles(ROLE_ADMIN, ROLE_ANALYST)
require_report_access = require_roles(ROLE_ADMIN, ROLE_ANALYST, ROLE_AUDITOR)
require_audit_access = require_roles(ROLE_ADMIN, ROLE_AUDITOR)
require_admin = require_roles(ROLE_ADMIN)


def client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit_dependency(request: Request) -> None:
    """Global per-IP limiter used as a dependency on API routers."""
    limit = settings.rate_limit_per_minute
    if not limiter.hit(f"ip:{client_ip(request)}", limit):
        raise HTTPException(status_code=429, detail="Rate limit exceeded; slow down and retry shortly")


def login_rate_limit(request: Request) -> None:
    """Stricter limiter for credential endpoints."""
    limit = settings.login_rate_limit_per_minute
    if not limiter.hit(f"login:{client_ip(request)}", limit):
        raise HTTPException(status_code=429,
                            detail="Too many login attempts; wait a minute and retry")


def pagination_params(
    page: int = Query(1, ge=1, description="1-based page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
) -> tuple[int, int]:
    return page, page_size


__all__ = [
    "get_current_user",
    "get_user_workspaces",
    "require_workspace_access",
    "require_roles",
    "require_write_access",
    "require_report_access",
    "require_audit_access",
    "require_admin",
    "rate_limit_dependency",
    "login_rate_limit",
    "pagination_params",
    "client_ip",
    "ROLES",
]
