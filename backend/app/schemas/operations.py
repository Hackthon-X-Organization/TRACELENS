"""Remediation, monitoring, reports and integrations schemas."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

# re-exports kept here for import-location compatibility
from .finding import RemediationTaskOut  # noqa: F401
from .platform import DemoSeedOut, GraphOut  # noqa: F401

PRIORITIES = ("critical", "high", "medium", "low")
INTERVALS = ("daily", "weekly", "monthly")
REPORT_FORMATS = ("pdf", "html", "json")


class RemediationCreateIn(BaseModel):
    finding_id: str = Field(min_length=1)
    assignee_id: str | None = None
    priority: str = "medium"
    notes: str = Field(default="", max_length=4000)
    due_date: date | None = None

    @model_validator(mode="after")
    def check(self) -> "RemediationCreateIn":
        if self.priority not in PRIORITIES:
            raise ValueError(f"priority must be one of {PRIORITIES}")
        return self


class RemediationUpdateIn(BaseModel):
    status: str | None = None  # open|in_progress|pending|resolved
    notes: str | None = Field(default=None, max_length=4000)
    due_date: date | None = None
    assignee_id: str | None = None
    remediation_evidence: str | None = Field(default=None, max_length=4000)


class MonitoringScheduleIn(BaseModel):
    assessment_id: str = Field(min_length=1)
    interval: str = "weekly"
    active: bool = True

    @model_validator(mode="after")
    def check(self) -> "MonitoringScheduleIn":
        if self.interval not in INTERVALS:
            raise ValueError(f"interval must be one of {INTERVALS}")
        return self


class MonitoringScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    assessment_id: str
    interval: str
    active: bool
    next_run: datetime | None = None
    last_run_at: datetime | None = None


class MonitoringComparison(BaseModel):
    assessment_id: str
    assessment_name: str
    previous_date: datetime | None = None
    current_date: datetime | None = None
    previous_score: float | None = None
    current_score: float | None = None
    score_delta: float = 0.0
    new_findings: int = 0
    resolved_findings: int = 0
    unchanged_findings: int = 0


class ReportGenerateIn(BaseModel):
    assessment_id: str = Field(min_length=1)
    format: str = "pdf"
    title: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def check(self) -> "ReportGenerateIn":
        if self.format not in REPORT_FORMATS:
            raise ValueError(f"format must be one of {REPORT_FORMATS}")
        return self


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    assessment_id: str
    workspace_id: str
    format: str
    title: str
    file_path: str
    generated_by: str | None = None
    created_at: datetime


class IntegrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    display_name: str
    enabled: bool
    status: str
    last_checked_at: datetime | None = None
    last_error: str = ""
    configured: bool = False
    config_public: dict = {}


class IntegrationUpdateIn(BaseModel):
    enabled: bool | None = None
    config: dict = Field(default_factory=dict, description="api_key and other secrets; encrypted at rest")
