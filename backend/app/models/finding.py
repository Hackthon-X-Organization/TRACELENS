"""Finding, evidence, risk score and remediation task models."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base, UUIDTimestampMixin

SEVERITIES = ("critical", "high", "medium", "low", "info")
CATEGORIES = ("credential_exposure", "infrastructure", "repository", "account_exposure", "public_information")
FINDING_STATUSES = ("new", "confirmed", "false_positive", "in_progress", "remediated", "accepted_risk")

PRIORITIES = ("critical", "high", "medium", "low")


class Finding(Base, UUIDTimestampMixin):
    __tablename__ = "findings"
    __table_args__ = (
        Index("ix_finding_assessment_severity", "assessment_id", "severity"),
        Index("ix_finding_workspace_status", "workspace_id", "status"),
        Index("ix_finding_dedup", "assessment_id", "dedup_key"),
    )

    assessment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessments.id"), nullable=False)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(15), default="medium", nullable=False)
    confidence: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    category: Mapped[str] = mapped_column(String(30), default="public_information", nullable=False)
    impact: Mapped[str] = mapped_column(Text, default="")
    evidence_summary: Mapped[str] = mapped_column(Text, default="")
    source_url: Mapped[str] = mapped_column(String(1000), default="")
    detection_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="new", nullable=False, index=True)
    remediation_recommendation: Mapped[str] = mapped_column(Text, default="")
    module: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False)
    false_positive_reason: Mapped[str] = mapped_column(Text, default="")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Evidence(Base, UUIDTimestampMixin):
    __tablename__ = "evidence"

    finding_id: Mapped[str] = mapped_column(String(36), ForeignKey("findings.id"), nullable=False, index=True)
    evidence_type: Mapped[str] = mapped_column(String(40), default="observation", nullable=False)
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    source_url: Mapped[str] = mapped_column(String(1000), default="")
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RiskScore(Base, UUIDTimestampMixin):
    __tablename__ = "risk_scores"

    assessment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessments.id"), nullable=False, index=True)
    score: Mapped[float] = mapped_column(default=0.0, nullable=False)
    classification: Mapped[str] = mapped_column(String(20), default="Low", nullable=False)
    breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    explanation: Mapped[str] = mapped_column(Text, default="")
    methodology_version: Mapped[str] = mapped_column(String(10), default="1.0", nullable=False)
    computed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RemediationTask(Base, UUIDTimestampMixin):
    __tablename__ = "remediation_tasks"

    finding_id: Mapped[str] = mapped_column(String(36), ForeignKey("findings.id"), nullable=False, index=True)
    assignee_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    priority: Mapped[str] = mapped_column(String(15), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    remediation_evidence: Mapped[str] = mapped_column(Text, default="")
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified", nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    before_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    after_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
