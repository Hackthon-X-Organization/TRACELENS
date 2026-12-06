"""Asset and asset relationship models (attack surface graph)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base, UUIDTimestampMixin

ASSET_TYPES = (
    "organization",
    "domain",
    "subdomain",
    "email",
    "username",
    "profile",
    "repository",
    "certificate",
    "ip",
    "technology",
)

REL_CONFIRMED = "confirmed"
REL_INFERRED = "inferred"


class Asset(Base, UUIDTimestampMixin):
    __tablename__ = "assets"
    __table_args__ = (
        Index("ix_asset_assessment_type", "assessment_id", "asset_type"),
        Index("ix_asset_workspace", "workspace_id"),
    )

    assessment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessments.id"), nullable=False)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(30), nullable=False)
    identifier: Mapped[str] = mapped_column(String(500), nullable=False)
    display_name: Mapped[str] = mapped_column(String(300), default="")
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    first_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False)


class AssetRelationship(Base, UUIDTimestampMixin):
    __tablename__ = "asset_relationships"
    __table_args__ = (Index("ix_rel_assessment", "assessment_id"),)

    assessment_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessments.id"), nullable=False)
    source_id: Mapped[str] = mapped_column(String(36), ForeignKey("assets.id"), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), ForeignKey("assets.id"), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(40), default="related_to", nullable=False)
    confidence: Mapped[str] = mapped_column(String(20), default=REL_CONFIRMED, nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, default="")
