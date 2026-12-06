"""Scan request/response schemas (all scanner modules)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ScanRequest(BaseModel):
    """Common scan request. Target is validated against the assessment scope."""
    assessment_id: str = Field(min_length=1)
    target: str = Field(min_length=1, max_length=300)


class JobQueuedOut(BaseModel):
    job_id: str
    assessment_id: str
    module: str
    target: str
    status: str = "queued"


class ScanJobOut(BaseModel):
    id: str
    assessment_id: str
    module: str
    target: str
    status: str
    progress: int
    summary: str
    error: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    result: dict[str, Any] | None = None
