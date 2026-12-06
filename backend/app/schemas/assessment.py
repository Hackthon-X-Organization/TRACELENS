"""Assessment / authorization / scope schemas."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

VALID_TYPES = ("self_audit", "org_owned", "third_party")


class AuthorizationIn(BaseModel):
    confirmed: bool = Field(description="Must be true; a checkbox alone is NOT proof for third_party")
    document_ref: str = Field(default="", max_length=500, description="Reference to a signed authorization record")
    notes: str = Field(default="", max_length=2000)


class AssessmentCreate(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    client_org: str = Field(default="", max_length=200)
    assessment_type: str = VALID_TYPES[0]
    workspace_id: str = Field(min_length=1)
    targets: list[str] = Field(min_length=1)
    allowed_modules: list[str] = Field(min_length=1)
    excluded_targets: list[str] = Field(default_factory=list)
    scope_description: str = Field(default="", max_length=2000)
    start_date: date | None = None
    expiration_date: date | None = None
    notes: str = Field(default="", max_length=4000)
    authorization: AuthorizationIn

    @model_validator(mode="after")
    def check_authorization(self) -> "AssessmentCreate":
        if not self.authorization.confirmed:
            raise ValueError("authorization.confirmed must be true to create an assessment")
        if self.assessment_type == "third_party" and not self.authorization.document_ref.strip():
            raise ValueError(
                "Third-party assessments require a documented authorization record reference; "
                "a checkbox alone is not proof of authorization"
            )
        return self


class ScopeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    targets: list[str] = []
    allowed_modules: list[str] = []
    excluded_targets: list[str] = []
    scope_description: str = ""
    start_date: date | None = None
    expiration_date: date | None = None


class AssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    client_org: str
    assessment_type: str
    status: str
    workspace_id: str
    owner_id: str
    notes: str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    risk_score: float | None = None
    risk_classification: str | None = None
    is_demo: bool = False
    created_at: datetime


class AuthorizationOut(BaseModel):
    authorization_type: str = ""
    document_ref: str = ""
    notes: str = ""
    confirmed_by: str = ""
    confirmed_at: datetime | None = None
    expires_at: datetime | None = None


class AssessmentDetail(AssessmentOut):
    scope: ScopeOut | None = None
    authorization: AuthorizationOut | None = None
    job_counts: dict[str, int] = {}
    finding_counts: dict[str, int] = {}
