"""Scanner framework: base classes, safe HTTP helpers and the module registry.

Contract used by every scanner (consumed by the ingest pipeline):

ScanOutcome dict
{
  "summary": str,                       # one-line human summary
  "results": dict,                      # module-specific structured output
  "assets": [ {"asset_type": str, "identifier": str, "display_name": str, "meta": dict} ],
  "relationships": [ {"source_key": str, "target_key": str, "relation_type": str,
                      "confidence": "confirmed"|"inferred", "evidence_summary": str} ],
  "findings": [ {"title": str, "description": str, "severity": str, "confidence": int,
                 "category": str, "impact": str, "evidence_summary": str, "source_url": str,
                 "remediation": str, "evidence": [dict], "identifier": str} ],
  "errors": [str],                      # non-fatal source failures (rate limits etc.)
}

``source_key``/``target_key`` reference asset identifiers within this scan;
the literal string "self" refers to the scan target.
"""
from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable

import httpx

from ..core.config import settings
from ..core.ssrf import SSRFBlocked, validate_public_url

logger = logging.getLogger("tracelens.scanners")

MODULES = ("username", "email", "domain", "repository", "footprint")


@dataclass
class ScanContext:
    """Runtime context handed to a scanner."""
    module: str
    target: str
    assessment_id: str
    workspace_id: str
    is_demo: bool = False
    progress_cb: Callable[[int], None] | None = None
    integration_config: dict[str, dict] = field(default_factory=dict)

    def progress(self, pct: int) -> None:
        if self.progress_cb:
            try:
                self.progress_cb(max(0, min(100, int(pct))))
            except Exception:  # pragma: no cover
                logger.debug("progress callback failed", exc_info=True)


def safe_client(**kwargs: Any) -> httpx.Client:
    """HTTP client with secure defaults for outbound requests."""
    kwargs.setdefault("timeout", settings.scanner_timeout_seconds)
    kwargs.setdefault("follow_redirects", True)
    kwargs.setdefault("headers", {"User-Agent": settings.scanner_user_agent})
    return httpx.Client(**kwargs)


def http_get(url: str, *, client: httpx.Client | None = None, **kwargs: Any) -> httpx.Response:
    """GET a public URL with SSRF protection and response-size limiting."""
    validate_public_url(url)
    kwargs.setdefault("headers", {"User-Agent": settings.scanner_user_agent})
    if client is not None:
        return client.get(url, **kwargs)
    with safe_client() as c:
        resp = c.get(url, **kwargs)
        if len(resp.content) > settings.outbound_max_bytes:
            raise ValueError(f"Response from {url} exceeded the size limit")
        return resp


class BaseScanner(ABC):
    """A scanner module. Subclasses implement run()."""
    module: str = ""
    label: str = ""

    @abstractmethod
    def run(self, ctx: ScanContext) -> dict:
        """Execute the scan and return a ScanOutcome dict. Must never raise on
        individual source failures - collect them in ``errors`` instead."""

    def demo_run(self, ctx: ScanContext) -> dict | None:
        """Optional clearly-labeled sample outcome used when offline demo mode
        is explicitly enabled for a demonstration assessment (is_demo=True).
        Returns None when no demo data is defined; real sources are then used."""
        return None


_REGISTRY: dict[str, type["BaseScanner"]] | None = None
_REGISTRY_LOCK = threading.Lock()

_SCANNER_CLASSES = (
    ("username", "username", "UsernameScanner"),
    ("email", "email", "EmailScanner"),
    ("domain", "domain", "DomainScanner"),
    ("repository", "repository", "RepositoryScanner"),
    ("footprint", "footprint", "FootprintScanner"),
)


def _registry() -> dict[str, type["BaseScanner"]]:
    """Lazy scanner registry (imported on first use to avoid circular imports).

    Thread-safe: several worker threads typically pick up the first batch of
    scan jobs simultaneously (e.g. all modules of a new assessment). Without
    the lock, a thread that loses the init race saw a half-built registry and
    its job failed with "No scanner registered for module ...".
    """
    global _REGISTRY
    if _REGISTRY is None:
        with _REGISTRY_LOCK:
            if _REGISTRY is None:
                import importlib

                registry: dict[str, type["BaseScanner"]] = {}
                for module_name, class_module, class_name in _SCANNER_CLASSES:
                    mod = importlib.import_module(f".{class_module}", __package__)
                    registry[module_name] = getattr(mod, class_name)
                _REGISTRY = registry
    return _REGISTRY


def get_scanner(module: str) -> BaseScanner:
    cls = _registry().get(module)
    if cls is None:
        raise KeyError(f"No scanner registered for module '{module}'")
    return cls()


def run_scan(module: str, ctx: ScanContext) -> dict:
    """Run one scanner with demo-mode support and full error containment."""
    scanner = get_scanner(module)
    try:
        if ctx.is_demo:
            demo = scanner.demo_run(ctx)
            if demo is not None:
                demo.setdefault("errors", [])
                demo["is_demo"] = True
                return demo
        outcome = scanner.run(ctx)
        outcome.setdefault("summary", "")
        outcome.setdefault("results", {})
        outcome.setdefault("assets", [])
        outcome.setdefault("relationships", [])
        outcome.setdefault("findings", [])
        outcome.setdefault("errors", [])
        outcome["is_demo"] = False
        return outcome
    except SSRFBlocked as exc:
        logger.warning("scan blocked by SSRF protection: %s", exc)
        return {"summary": f"Blocked by outbound security policy: {exc}", "results": {},
                "assets": [], "relationships": [], "findings": [], "errors": [str(exc)], "is_demo": False}
    except Exception as exc:  # scanner crashes must never take the worker down
        logger.exception("scanner '%s' crashed", module)
        return {"summary": f"Scan failed with an internal error: {exc}", "results": {},
                "assets": [], "relationships": [], "findings": [], "errors": [str(exc)], "is_demo": False}
