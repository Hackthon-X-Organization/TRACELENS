"""Report routes: synchronous generation + listing + download."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...models import Assessment, Report, User
from ...schemas.operations import ReportGenerateIn, ReportOut
from ...services.assessment_service import AssessmentNotFound, get_assessment_checked
from ...services.common import get_user_workspace_ids
from ...services.report_service import branded_filename, generate_report
from ..deps import get_current_user, rate_limit_dependency, require_report_access

router = APIRouter()

MEDIA_TYPES = {"pdf": "application/pdf", "html": "text/html", "json": "application/json"}


@router.post("/reports/generate", response_model=ReportOut, dependencies=[Depends(rate_limit_dependency)])
async def generate_report_route(payload: ReportGenerateIn,
                                user: User = Depends(require_report_access),
                                db: Session = Depends(get_db)) -> ReportOut:
    try:
        assessment = get_assessment_checked(db, payload.assessment_id, user)
    except AssessmentNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    report = generate_report(db, assessment, payload.format, payload.title, user)
    return ReportOut.model_validate(report)


@router.get("/reports", response_model=list[ReportOut])
async def list_reports_route(workspace_id: str | None = Query(default=None),
                             assessment_id: str | None = Query(default=None),
                             user: User = Depends(get_current_user),
                             db: Session = Depends(get_db)) -> list[ReportOut]:
    workspace_ids = [workspace_id] if workspace_id else get_user_workspace_ids(db, user)
    if workspace_id:
        from ..deps import require_workspace_access

        require_workspace_access(workspace_id, user, db)
    if assessment_id:
        assessment = db.get(Assessment, assessment_id)
        if assessment is None or assessment.workspace_id not in workspace_ids:
            raise HTTPException(status_code=404, detail="Assessment not found")
        rows = db.scalars(select(Report).where(Report.assessment_id == assessment_id)
                          .order_by(Report.created_at.desc())).all()
    else:
        rows = db.scalars(
            select(Report).where(Report.workspace_id.in_(workspace_ids or ["-"]))
            .order_by(Report.created_at.desc()).limit(100)
        ).all()
    return [ReportOut.model_validate(r) for r in rows]


def _report_checked(report_id: str, user: User, db: Session) -> Report:
    report = db.get(Report, report_id)
    if report is None or report.workspace_id not in get_user_workspace_ids(db, user):
        raise HTTPException(status_code=404, detail="Report not found")
    return report


@router.get("/reports/{report_id}", response_model=ReportOut)
async def get_report_route(report_id: str, user: User = Depends(get_current_user),
                           db: Session = Depends(get_db)) -> ReportOut:
    return ReportOut.model_validate(_report_checked(report_id, user, db))


@router.get("/reports/{report_id}/download")
async def download_report_route(report_id: str, user: User = Depends(get_current_user),
                                db: Session = Depends(get_db)) -> FileResponse:
    report = _report_checked(report_id, user, db)
    path = Path(report.file_path)
    if not path.is_file():
        raise HTTPException(status_code=410, detail="Report file no longer exists on disk")
    assessment = db.get(Assessment, report.assessment_id)
    filename = branded_filename(report, assessment)
    return FileResponse(
        path,
        media_type=MEDIA_TYPES.get(report.format, "application/octet-stream"),
        filename=filename,
        headers={"Cache-Control": "no-store"},
    )
