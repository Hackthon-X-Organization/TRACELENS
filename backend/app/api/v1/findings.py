"""Finding routes: tenant-scoped list/detail/patch + SIEM JSON export."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...models import User
from ...schemas.finding import FindingDetail, FindingOut, FindingPage, FindingUpdateIn
from ...services.common import get_user_workspace_ids
from ...services.finding_service import (
    build_siem_export,
    finding_detail,
    get_finding_checked,
    list_findings,
    update_finding,
)
from ..deps import get_current_user, pagination_params, rate_limit_dependency, require_write_access

router = APIRouter()


@router.get("/findings", response_model=FindingPage)
async def list_findings_route(
    assessment_id: str | None = Query(default=None),
    workspace_id: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    module: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FindingPage:
    if workspace_id:
        from ..deps import require_workspace_access

        require_workspace_access(workspace_id, user, db)
    if assessment_id:
        # tenant check: the assessment must belong to one of the user's workspaces
        from ...models import Assessment

        assessment = db.get(Assessment, assessment_id)
        if assessment is None or assessment.workspace_id not in get_user_workspace_ids(db, user):
            raise HTTPException(status_code=404, detail="Assessment not found")
    items, total = list_findings(
        db, user, workspace_id=workspace_id, assessment_id=assessment_id, severity=severity,
        status=status, category=category, module=module, search=search, page=page,
        page_size=page_size,
    )
    return FindingPage(
        items=[FindingOut.model_validate(f) for f in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/findings/export")
async def export_findings_route(
    assessment_id: str | None = Query(default=None),
    workspace_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    if workspace_id:
        from ..deps import require_workspace_access

        require_workspace_access(workspace_id, user, db)
    payload = build_siem_export(db, user, workspace_id=workspace_id, assessment_id=assessment_id)
    body = json.dumps(payload, indent=2, default=str)
    return Response(
        content=body,
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="tracelens-findings-export.json"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/findings/{finding_id}", response_model=FindingDetail)
async def get_finding_route(finding_id: str, user: User = Depends(get_current_user),
                            db: Session = Depends(get_db)) -> FindingDetail:
    try:
        finding = get_finding_checked(db, finding_id, user)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    detail = finding_detail(db, finding)
    out = FindingOut.model_validate(detail["finding"]).model_dump()
    out["evidence"] = [
        {
            "id": e.id,
            "evidence_type": e.evidence_type,
            "content": e.content or {},
            "source_url": e.source_url,
            "collected_at": e.collected_at,
        }
        for e in detail["evidence"]
    ]
    task = detail["remediation_task"]
    out["remediation_task"] = (
        {
            "id": task.id,
            "finding_id": task.finding_id,
            "assignee_id": task.assignee_id,
            "priority": task.priority,
            "status": task.status,
            "notes": task.notes,
            "due_date": task.due_date,
            "remediation_evidence": task.remediation_evidence,
            "verification_status": task.verification_status,
            "verified_at": task.verified_at,
            "before_snapshot": task.before_snapshot or {},
            "after_snapshot": task.after_snapshot or {},
        }
        if task else None
    )
    return FindingDetail.model_validate(out)


@router.patch("/findings/{finding_id}", response_model=FindingOut,
              dependencies=[Depends(rate_limit_dependency)])
async def update_finding_route(finding_id: str, payload: FindingUpdateIn,
                               user: User = Depends(require_write_access),
                               db: Session = Depends(get_db)) -> FindingOut:
    try:
        finding = get_finding_checked(db, finding_id, user)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        updated = update_finding(db, finding, user, payload.status, payload.severity,
                                 payload.false_positive_reason)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return FindingOut.model_validate(updated)
