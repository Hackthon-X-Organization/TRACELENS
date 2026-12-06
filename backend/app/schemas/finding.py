"""Finding schemas."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

FINDING_STATUSES = ("new", "confirmed", "false_positive", "in_progress", "remediated", "accepted_risk")


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    evidence_type: str
    content: dict
    source_url: str
    collected_at: datetime | None = None


class RemediationTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    finding_id: str
    assignee_id: str | None = None
    priority: str
    status: str
    notes: str
    due_date: date | None = None
    remediation_evidence: str = ""
    verification_status: str
    verified_at: datetime | None = None
    before_snapshot: dict = {}
    after_snapshot: dict = {}


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    assessment_id: str
    workspace_id: str
    title: str
    description: str
    severity: str
    confidence: int
    category: str
    impact: str
    evidence_summary: str
    source_url: str
    detection_date: date | None = None
    status: str
    remediation_recommendation: str
    module: str
    is_demo: bool = False
    false_positive_reason: str = ""
    resolved_at: datetime | None = None
    created_at: datetime


class FindingDetail(FindingOut):
    evidence: list[EvidenceOut] = []
    remediation_task: RemediationTaskOut | None = None


class FindingUpdateIn(BaseModel):
    status: str | None = None
    severity: str | None = None
    false_positive_reason: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def check(self) -> "FindingUpdateIn":
        if self.status is not None and self.status not in FINDING_STATUSES:
            raise ValueError(f"status must be one of {FINDING_STATUSES}")
        if self.status == "false_positive" and not self.false_positive_reason.strip():
            raise ValueError("Marking a finding as false positive requires a documented reason")
        return self


class FindingPage(BaseModel):
    items: list[FindingOut]
    total: int
    page: int
    page_size: int
