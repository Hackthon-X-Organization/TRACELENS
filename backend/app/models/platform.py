"""Monitoring schedules, notifications, reports, audit logs, integrations, settings."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base, UUIDTimestampMixin

INTERVALS = ("daily", "weekly", "monthly")


class MonitoringSchedule(Base, UUIDTimestampMixin):
    __tablename__ = "monitoring_schedules"

    assessment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessments.id"), nullable=False, index=True)
    interval: Mapped[str] = mapped_column(String(15), default="weekly", nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    next_run: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(Base, UUIDTimestampMixin):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notification_workspace", "workspace_id"),)

    workspace_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("workspaces.id"), nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    type: Mapped[str] = mapped_column(String(40), default="info", nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    message: Mapped[str] = mapped_column(Text, default="")
    read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Report(Base, UUIDTimestampMixin):
    __tablename__ = "reports"

    assessment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessments.id"), nullable=False, index=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), nullable=False)
    format: Mapped[str] = mapped_column(String(10), default="pdf", nullable=False)  # pdf|html|json
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    file_path: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    generated_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)


class AuditLog(Base, UUIDTimestampMixin):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_action", "action"), Index("ix_audit_user", "user_id"))

    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    assessment_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    target: Mapped[str | None] = mapped_column(String(500), nullable=True)
    result: Mapped[str] = mapped_column(String(30), default="success", nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Integration(Base, UUIDTimestampMixin):
    __tablename__ = "integrations"

    name: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)  # hibp|github|crtsh|rdap|dns|mitre|siem
    display_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    config_encrypted: Mapped[str] = mapped_column(Text, default="")  # Fernet-encrypted JSON of secrets
    config_public: Mapped[dict] = mapped_column(JSON, default=dict)  # non-secret config
    status: Mapped[str] = mapped_column(String(30), default="unconfigured", nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")


class Setting(Base, UUIDTimestampMixin):
    __tablename__ = "settings"
    __table_args__ = (UniqueConstraint("key", name="uq_setting_key"),)

    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
