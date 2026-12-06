"""Assessment, authorization, scope, scan job and scan result models."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base, UUIDTimestampMixin

# assessment lifecycle
STATUS_DRAFT = "draft"
STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"

ASSESSMENT_TYPES = ("self_audit", "org_owned", "third_party")


class AuthorizationRecord(Base, UUIDTimestampMixin):
    __tablename__ = "authorization_records"

    assessment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessments.id"), nullable=False, index=True)
    authorization_type: Mapped[str] = mapped_column(String(30), nullable=False)  # self_audit|org_owned|third_party
    document_ref: Mapped[str] = mapped_column(String(500), default="")  # reference to signed authorization
    notes: Mapped[str] = mapped_column(Text, default="")
    confirmed_by: Mapped[str] = mapped_column(String(200), default="")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Assessment(Base, UUIDTimestampMixin):
    __tablename__ = "assessments"
    __table_args__ = (Index("ix_assessment_workspace_status", "workspace_id", "status"),)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    client_org: Mapped[str] = mapped_column(String(200), default="")
    assessment_type: Mapped[str] = mapped_column(String(30), default="self_audit", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=STATUS_DRAFT, nullable=False, index=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    owner_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    authorization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("authorization_records.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_classification: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False, index=True)


class AssessmentScope(Base, UUIDTimestampMixin):
    __tablename__ = "assessment_scopes"

    assessment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessments.id"), nullable=False, index=True)
    targets: Mapped[list] = mapped_column(JSON, default=list)  # allowed target identifiers
    allowed_modules: Mapped[list] = mapped_column(JSON, default=list)
    excluded_targets: Mapped[list] = mapped_column(JSON, default=list)
    scope_description: Mapped[str] = mapped_column(Text, default="")
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expiration_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ScanJob(Base, UUIDTimestampMixin):
    __tablename__ = "scan_jobs"
    __table_args__ = (Index("ix_scanjob_assessment", "assessment_id"),)

    assessment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessments.id"), nullable=False)
    module: Mapped[str] = mapped_column(String(30), nullable=False)
    target: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False, index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ScanResult(Base, UUIDTimestampMixin):
    __tablename__ = "scan_results"

    scan_job_id: Mapped[str] = mapped_column(String(36), ForeignKey("scan_jobs.id"), nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(30), nullable=False)
    target: Mapped[str] = mapped_column(String(500), nullable=False)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    findings_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
