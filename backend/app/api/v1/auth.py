"""Auth + workspace + org-user routes."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.audit import ACTION_LOGIN, ACTION_LOGIN_FAILED, ACTION_REGISTER, ACTION_USER_MANAGEMENT, record_audit
from ...core.config import settings
from ...core.security import create_access_token, hash_password, verify_password
from ...database.base import utcnow
from ...database.session import get_db
from ...models import Organization, ROLE_ADMIN, ROLES, User, Workspace, WorkspaceMembership
from ...schemas.auth import LoginIn, MessageOut, RegisterIn, TokenOut, UserOut
from ...schemas.platform import WorkspaceCreateIn, WorkspaceOut, UserCreateIn
from ..deps import client_ip, get_current_user, login_rate_limit, rate_limit_dependency, require_admin, require_workspace_access

router = APIRouter()

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _unique_slug(db: Session, base: str) -> str:
    slug = _SLUG_RE.sub("-", base.lower()).strip("-")[:180] or "org"
    candidate = slug
    suffix = 1
    while db.scalar(select(Organization.id).where(Organization.slug == candidate)):
        suffix += 1
        candidate = f"{slug}-{suffix}"[:198]
    return candidate


def _token_response(db: Session, user: User, demo_hint: str | None = None) -> TokenOut:
    token = create_access_token(user.id, user.role, user.org_id or "")
    return TokenOut(
        access_token=token,
        token_type="bearer",
        user=UserOut.model_validate(user),
        demo_login_hint=demo_hint,
    )


@router.post("/auth/register", response_model=TokenOut, status_code=200,
             dependencies=[Depends(rate_limit_dependency)])
async def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    """Register a user: creates an Organization + personal Workspace + admin membership."""
    if len(payload.password) < 10:
        raise HTTPException(status_code=422, detail="Password must be at least 10 characters long")
    email = str(payload.email).lower().strip()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    org_name = (payload.org_name or "").strip()
    if not org_name:
        domain_part = email.split("@")[-1].split(".")[0]
        org_name = domain_part or "Personal Org"

    org = Organization(name=org_name[:200], slug=_unique_slug(db, org_name))
    db.add(org)
    db.flush()

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name or "",
        role=ROLE_ADMIN,
        org_id=org.id,
    )
    db.add(user)
    db.flush()

    workspace = Workspace(
        name=f"{org_name} Workspace",
        client_name=org_name,
        description=f"Personal workspace created at registration for {email}.",
        org_id=org.id,
    )
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMembership(user_id=user.id, workspace_id=workspace.id, role=ROLE_ADMIN))

    record_audit(db, user_id=user.id, username=user.email, action=ACTION_REGISTER,
                 meta={"org": org.name}, ip=client_ip(request))
    db.commit()
    db.refresh(user)
    return _token_response(db, user)


@router.post("/auth/login", response_model=TokenOut, dependencies=[Depends(login_rate_limit)])
async def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    email = str(payload.email).lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    demo_hint = None
    if settings.demo_mode:
        demo_hint = "Demo workspace (labeled sample data): analyst@tracelens.local / Analyst123!"
    if user is None or not verify_password(payload.password, user.password_hash):
        record_audit(db, username=email, action=ACTION_LOGIN_FAILED, result="failed",
                     ip=client_ip(request))
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        record_audit(db, user_id=user.id, username=user.email, action=ACTION_LOGIN_FAILED,
                     result="inactive", ip=client_ip(request))
        raise HTTPException(status_code=401, detail="Account is inactive")
    user.last_login_at = utcnow()
    record_audit(db, user_id=user.id, username=user.email, action=ACTION_LOGIN,
                 ip=client_ip(request))
    db.commit()
    return _token_response(db, user, demo_hint)


@router.post("/auth/auto-session", response_model=TokenOut)
async def auto_session(request: Request, db: Session = Depends(get_db)) -> TokenOut:
    """Silently sign in the local administrator - no credentials, no login screen.

    TraceLens is a single-machine desktop application: the server binds to
    127.0.0.1 only, and this endpoint additionally rejects any request that
    does not originate from the loopback interface. Anyone who can reach it is
    already sitting at the operator's own machine, so the UI skips the login
    step entirely and lands directly on the dashboard.
    """
    ip = client_ip(request)
    if not (ip.startswith("127.") or ip == "::1"):
        raise HTTPException(status_code=403, detail="Auto-session is restricted to local (loopback) access")
    user = None
    if settings.bootstrap_admin_email:
        user = db.scalar(select(User).where(User.email == settings.bootstrap_admin_email))
    if user is None:
        user = db.scalar(
            select(User).where(User.role == ROLE_ADMIN).order_by(User.created_at)
        )
    if user is None or not user.is_active:
        raise HTTPException(status_code=503, detail="No active administrator account exists yet; retry shortly")
    user.last_login_at = utcnow()
    record_audit(db, user_id=user.id, username=user.email, action=ACTION_LOGIN,
                 meta={"auto": True}, ip=ip)
    db.commit()
    return _token_response(db, user)


@router.post("/auth/logout", response_model=MessageOut)
async def logout(request: Request, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> MessageOut:
    record_audit(db, user_id=user.id, username=user.email, action="auth.logout",
                 ip=client_ip(request))
    return MessageOut(ok=True, detail="Logged out; discard the bearer token client-side.")


@router.get("/auth/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)


# --- workspaces ---------------------------------------------------------------


@router.get("/workspaces", response_model=list[WorkspaceOut])
async def list_workspaces(user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> list[WorkspaceOut]:
    from ..deps import get_user_workspaces

    rows = get_user_workspaces(db, user)
    return [WorkspaceOut.model_validate(w) for w in rows]


@router.post("/workspaces", response_model=WorkspaceOut, status_code=200,
             dependencies=[Depends(rate_limit_dependency)])
async def create_workspace(payload: WorkspaceCreateIn, user: User = Depends(get_current_user),
                           db: Session = Depends(get_db)) -> WorkspaceOut:
    workspace = Workspace(
        name=payload.name.strip(),
        client_name=payload.client_name or "",
        description=payload.description or "",
        org_id=user.org_id,
    )
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMembership(user_id=user.id, workspace_id=workspace.id,
                               role=user.role if user.role in ROLES else ROLE_ADMIN))
    record_audit(db, user_id=user.id, username=user.email, action=ACTION_USER_MANAGEMENT,
                 target=workspace.name, meta={"workspace_id": workspace.id, "kind": "workspace.create"})
    db.commit()
    db.refresh(workspace)
    return WorkspaceOut.model_validate(workspace)


@router.get("/users", response_model=list[UserOut])
async def list_users(user: User = Depends(require_admin),
                     db: Session = Depends(get_db)) -> list[UserOut]:
    """Administrator only: list users of the caller's organization."""
    query = select(User)
    if user.org_id:
        query = query.where(User.org_id == user.org_id)
    rows = db.scalars(query.order_by(User.created_at)).all()
    return [UserOut.model_validate(u) for u in rows]


@router.post("/users", response_model=UserOut, status_code=200)
async def create_user(payload: UserCreateIn, user: User = Depends(require_admin),
                      db: Session = Depends(get_db)) -> UserOut:
    """Administrator only: create a user inside the organization."""
    if payload.role not in ROLES:
        raise HTTPException(status_code=422, detail=f"role must be one of {ROLES}")
    email = payload.email.lower().strip()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    new_user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name or "",
        role=payload.role,
        org_id=user.org_id,
    )
    db.add(new_user)
    record_audit(db, user_id=user.id, username=user.email, action=ACTION_USER_MANAGEMENT,
                 target=email, meta={"kind": "user.create", "role": payload.role})
    db.commit()
    db.refresh(new_user)
    return UserOut.model_validate(new_user)
