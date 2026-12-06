"""GitHub API helper: auth headers, rate-limit health check.

Uses the official public REST API (https://api.github.com) only. A token is
optional; unauthenticated requests are subject to stricter rate limits
(always send a User-Agent, GitHub requires one).
"""
from __future__ import annotations

import time

import httpx

from ..core.config import settings

API_BASE = "https://api.github.com"


def gh_headers(token: str = "") -> dict:
    """Standard headers for GitHub REST API calls."""
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": settings.scanner_user_agent,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def health_check(token: str) -> dict:
    """GET /rate_limit - works with or without a token."""
    start = time.monotonic()
    try:
        with httpx.Client(follow_redirects=True, timeout=10) as client:
            resp = client.get(f"{API_BASE}/rate_limit", headers=gh_headers(token))
        latency = int((time.monotonic() - start) * 1000)
        if resp.status_code == 200:
            data = resp.json().get("resources", {}).get("core", {})
            remaining = data.get("remaining")
            limit = data.get("limit")
            detail = "GitHub API reachable."
            if remaining is not None:
                detail += f" Rate limit: {remaining}/{limit} requests remaining."
            return {"status": "operational", "detail": detail, "latency_ms": latency}
        if resp.status_code in (403, 429):
            return {"status": "rate_limited", "detail": "GitHub API rate limited the probe (HTTP 403/429).", "latency_ms": latency}
        return {"status": "error", "detail": f"GitHub API returned HTTP {resp.status_code}.", "latency_ms": latency}
    except Exception as exc:
        latency = int((time.monotonic() - start) * 1000)
        return {"status": "unreachable", "detail": f"GitHub API request failed: {type(exc).__name__}: {exc}", "latency_ms": latency}
