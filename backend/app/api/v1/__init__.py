"""API v1 aggregate router."""
from __future__ import annotations

from fastapi import APIRouter

from . import (
    assessments,
    audit,
    auth,
    dashboard,
    demo,
    findings,
    graph,
    integrations,
    mitre,
    monitoring,
    remediation,
    reports,
    scans,
    settings,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router, tags=["auth"])
api_router.include_router(assessments.router, tags=["assessments"])
api_router.include_router(scans.router, tags=["scans"])
api_router.include_router(findings.router, tags=["findings"])
api_router.include_router(remediation.router, tags=["remediation"])
api_router.include_router(dashboard.router, tags=["dashboard"])
api_router.include_router(graph.router, tags=["graph"])
api_router.include_router(audit.router, tags=["audit"])
api_router.include_router(integrations.router, tags=["integrations"])
api_router.include_router(settings.router, tags=["settings"])
api_router.include_router(mitre.router, tags=["mitre"])
api_router.include_router(demo.router, tags=["demo"])

# risk + monitoring + reports routers
from . import monitoring as _monitoring  # noqa: E402
from . import reports as _reports  # noqa: E402
from . import risk as _risk  # noqa: E402

api_router.include_router(_risk.router, tags=["risk"])
api_router.include_router(_monitoring.router, tags=["monitoring"])
api_router.include_router(_reports.router, tags=["reports"])

__all__ = ["api_router"]
