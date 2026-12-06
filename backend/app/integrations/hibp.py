"""Have I Been Pwned v3 helper: breach lookup + health check.

The HIBP API requires a paid API key (https://haveibeenpwned.com/API/v3).
Only public breach metadata is consumed - passwords are NEVER requested,
displayed or stored. The account address passed to the API is the raw
address (required by the service); all output produced by TraceLens is
masked via ``security.mask_email``.
"""
from __future__ import annotations

import re
import time

import httpx

from ..core.config import settings

API_BASE = "https://haveibeenpwned.com/api/v3"

_TAG_RE = re.compile(r"<[^>]+>")


def _headers(api_key: str) -> dict:
    headers = {
        "User-Agent": settings.scanner_user_agent,
        "Accept": "application/json",
    }
    if api_key:
        headers["hibp-api-key"] = api_key
    return headers


def fetch_breaches(email: str, api_key: str, client: httpx.Client | None = None,
                   timeout: int | None = None) -> list[dict]:
    """Return mapped breach metadata for *email*.

    200 -> list of breaches; 404 -> empty list (address not in any public breach);
    401 -> RuntimeError('invalid key'); 429 -> RuntimeError('rate limited');
    other statuses raise RuntimeError with details.
    """
    url = f"{API_BASE}/breachaccount/{email}?truncateResponse=false"
    timeout = timeout or settings.scanner_timeout_seconds

    def _do(c: httpx.Client) -> httpx.Response:
        return c.get(url, headers=_headers(api_key), timeout=timeout)

    if client is not None:
        resp = _do(client)
    else:
        with httpx.Client(follow_redirects=True) as c:
            resp = _do(c)

    if resp.status_code == 404:
        return []
    if resp.status_code == 401:
        raise RuntimeError("HIBP rejected the API key (HTTP 401 invalid key)")
    if resp.status_code == 429:
        raise RuntimeError("HIBP rate limited (HTTP 429); back off and retry later")
    if resp.status_code != 200:
        raise RuntimeError(f"HIBP returned HTTP {resp.status_code}")
    data = resp.json()
    if not isinstance(data, list):
        raise RuntimeError("HIBP returned an unexpected response body")

    breaches: list[dict] = []
    for item in data:
        description = _TAG_RE.sub(" ", str(item.get("Description") or ""))
        breaches.append({
            "name": item.get("Name") or "",
            "title": item.get("Title") or item.get("Name") or "",
            "date": item.get("BreachDate") or "",
            "description": description.strip()[:500],
            "data_classes": list(item.get("DataClasses") or []),
            "source": "haveibeenpwned.com",
        })
    breaches.sort(key=lambda b: b.get("date") or "", reverse=True)
    return breaches


def health_check(api_key: str) -> dict:
    """Tiny real request against HIBP. 200/404 = reachable; 401 = invalid key."""
    start = time.monotonic()
    if not api_key:
        return {"status": "unconfigured", "detail": "No HIBP API key configured; HIBP requires a paid key (haveibeenpwned.com).", "latency_ms": 0}
    try:
        with httpx.Client(follow_redirects=True, timeout=10,
                          headers={"User-Agent": settings.scanner_user_agent}) as client:
            resp = client.get(f"{API_BASE}/breachaccount/test@example.com",
                              headers=_headers(api_key))
        latency = int((time.monotonic() - start) * 1000)
        if resp.status_code in (200, 404):
            return {"status": "operational", "detail": "HIBP reachable and API key accepted (HTTP 404 for the probe address counts as reachable).", "latency_ms": latency}
        if resp.status_code == 401:
            return {"status": "invalid_key", "detail": "HIBP rejected the configured API key (HTTP 401).", "latency_ms": latency}
        if resp.status_code == 429:
            return {"status": "rate_limited", "detail": "HIBP rate limited the health-check probe (HTTP 429); the key itself may be fine.", "latency_ms": latency}
        return {"status": "error", "detail": f"HIBP returned HTTP {resp.status_code}.", "latency_ms": latency}
    except Exception as exc:
        latency = int((time.monotonic() - start) * 1000)
        return {"status": "unreachable", "detail": f"HIBP request failed: {type(exc).__name__}: {exc}", "latency_ms": latency}
