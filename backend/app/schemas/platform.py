"""Dashboard, graph, risk, audit, workspace, user and settings schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class FindingCounts(BaseModel):
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    info: int = 0


class DashboardTotals(BaseModel):
    assessments: int = 0
    monitored_assets: int = 0
    newly_discovered: int = 0
    resolved_findings: int = 0


class RemediationProgress(BaseModel):
    total: int = 0
    remediated: int = 0
    in_progress: int = 0
    open: int = 0
    verified: int = 0
    percent: float = 0.0


class RiskPoint(BaseModel):
    date: str
    score: float


class ActivityItem(BaseModel):
    kind: str  # scan|finding|remediation|monitor|report|auth
    title: str
    when: datetime | None = None
    is_demo: bool = False


class AssetSummary(BaseModel):
    organizations: int = 0
    domains: int = 0
    subdomains: int = 0
    emails: int = 0
    usernames: int = 0
    repositories: int = 0
    certificates: int = 0
    relationships: int = 0


class OverviewOut(BaseModel):
    totals: DashboardTotals
    finding_counts: FindingCounts
    risk_score: float = 0.0
    risk_classification: str = "Low"
    risk_distribution: list[dict] = []
    category_distribution: list[dict] = []
    risk_trend: list[RiskPoint] = []
    remediation_progress: RemediationProgress
    recent_activity: list[ActivityItem] = []
    recent_findings: list[dict] = []
    asset_summary: AssetSummary


class GraphNode(BaseModel):
    id: str
    asset_type: str
    label: str
    severity: str | None = None
    risk_score: float | None = None
    is_demo: bool = False
    meta: dict = {}


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    confidence: str  # confirmed | inferred
    evidence_summary: str = ""


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class AuditOut(BaseModel):
    id: str
    user_id: str | None = None
    username: str | None = None
    action: str
    assessment_id: str | None = None
    target: str | None = None
    result: str
    meta: dict = {}
    ip_address: str | None = None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditOut]
    total: int
    page: int
    page_size: int


class WorkspaceOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    name: str
    client_name: str
    description: str
    created_at: datetime


class WorkspaceCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    client_name: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=2000)


class UserCreateIn(BaseModel):
    email: str
    password: str = Field(min_length=10, max_length=128)
    full_name: str = ""
    role: str = "viewer"


class RiskWeightsOut(BaseModel):
    weights: dict[str, float]
    methodology_version: str


class MitreItem(BaseModel):
    technique_id: str
    technique_name: str
    explanation: str
    reference_url: str
    finding_id: str
    finding_title: str
    finding_severity: str


class DemoSeedOut(BaseModel):
    ok: bool
    detail: str
    credentials: dict = {}
