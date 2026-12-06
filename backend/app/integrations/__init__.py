"""Integration registry and health checks.

Seeds the supported integrations (hibp, github, crtsh, rdap, dns, mitre,
siem), resolves stored API keys (Fernet-encrypted at rest) and performs tiny
real health-check requests. Secrets are never returned by any public API.
"""
from __future__ import annotations

import json
import logging
import time

import httpx
import dns.resolver
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import github as github_integration
from . import hibp as hibp_integration
from ..core.config import settings
from ..core.security import decrypt_secret, encrypt_secret
from ..database.base import utcnow
from ..models import Integration

logger = logging.getLogger("tracelens.integrations")

INTEGRATION_REGISTRY: dict[str, dict] = {
    "hibp": {
        "display_name": "Have I Been Pwned",
        "description": "Public breach registry (HIBP v3). Requires a paid API key from haveibeenpwned.com; passwords are never fetched or stored.",
        "docs_url": "https://haveibeenpwned.com/API/v3",
        "requires_key": True,
    },
    "github": {
        "display_name": "GitHub",
        "description": "Official GitHub REST API for username profiles and public repository scanning. A personal access token raises rate limits; it is optional.",
        "docs_url": "https://docs.github.com/rest",
        "requires_key": False,
    },
    "crtsh": {
        "display_name": "Certificate Transparency (crt.sh)",
        "description": "Public certificate transparency log search used to enumerate subdomains and certificate issuers.",
        "docs_url": "https://crt.sh/",
        "requires_key": False,
    },
    "rdap": {
        "display_name": "RDAP Registration Data",
        "description": "Registration Data Access Protocol lookups for domain registrar and lifecycle events.",
        "docs_url": "https://rdap.org/",
        "requires_key": False,
    },
    "dns": {
        "display_name": "DNS (public resolvers)",
        "description": "Public DNS queries (A, AAAA, MX, NS, TXT, CNAME, SOA) for infrastructure and mail-security posture.",
        "docs_url": "https://dnspython.readthedocs.io/",
        "requires_key": False,
    },
    "mitre": {
        "display_name": "MITRE ATT&CK Mapping",
        "description": "Local defensive mapping of exposure categories to ATT&CK techniques. Runs entirely offline.",
        "docs_url": "https://attack.mitre.org/",
        "requires_key": False,
    },
    "siem": {
        "display_name": "SIEM / JSON Export",
        "description": "SIEM-friendly JSON export of findings with masked secrets. Runs entirely offline.",
        "docs_url": "",
        "requires_key": False,
    },
}


# --- registry seeding --------------------------------------------------------


def ensure_integrations_seeded(db: Session) -> None:
    """Insert any missing integration rows. Idempotent."""
    try:
        existing = set(db.scalars(select(Integration.name)).all())
        for name, info in INTEGRATION_REGISTRY.items():
            if name in existing:
                continue
            db.add(Integration(
                name=name,
                display_name=info["display_name"],
                enabled=True,
                config_encrypted="",
                config_public={
                    "description": info["description"],
                    "docs_url": info["docs_url"],
                    "requires_key": info["requires_key"],
                },
                status="unconfigured" if info["requires_key"] else "operational",
            ))
        db.commit()
    except Exception:  # pragma: no cover - seeding must not break startup
        db.rollback()
        logger.exception("failed to seed integration registry")


# --- key resolution ----------------------------------------------------------


def _stored_api_key(integration: Integration) -> str:
    """Decrypt config_encrypted JSON {'api_key': ...} into a plain key."""
    raw = integration.config_encrypted or ""
    if not raw:
        return ""
    try:
        parsed = json.loads(decrypt_secret(raw) or "{}")
    except ValueError:
        return ""
    value = parsed.get("api_key") or ""
    return str(value)


def get_api_key(db: Session, name: str) -> str:
    """Resolve the API key for an integration (stored value first, then env fallback)."""
    key = ""
    try:
        integration = db.scalar(select(Integration).where(Integration.name == name))
        if integration is not None:
            key = _stored_api_key(integration)
    except Exception:  # pragma: no cover
        logger.exception("failed to read integration '%s'", name)
    if not key and name == "hibp":
        key = settings.hibp_api_key
    if not key and name == "github":
        key = settings.github_token
    return key


def get_integration_config(db: Session) -> dict[str, dict]:
    """Integration credentials for scanner contexts: {'hibp': {'api_key': ...}, 'github': {'token': ...}}."""
    return {
        "hibp": {"api_key": get_api_key(db, "hibp")},
        "github": {"token": get_api_key(db, "github")},
    }


def update_integration_config(db: Session, name: str, *, enabled: bool | None = None,
                              api_key: str | None = None) -> Integration | None:
    """Store an API key (Fernet-encrypted) and/or toggle an integration."""
    integration = db.scalar(select(Integration).where(Integration.name == name))
    if integration is None:
        return None
    if enabled is not None:
        integration.enabled = bool(enabled)
    if api_key is not None:
        integration.config_encrypted = encrypt_secret(json.dumps({"api_key": api_key}))
        integration.status = "unconfigured" if not api_key else integration.status
        integration.last_error = ""
    db.commit()
    db.refresh(integration)
    return integration


# --- health checks -----------------------------------------------------------


def _check_crtsh() -> dict:
    start = time.monotonic()
    try:
        with httpx.Client(follow_redirects=True, timeout=10,
                          headers={"User-Agent": settings.scanner_user_agent}) as client:
            resp = client.get("https://crt.sh/?q=example.com&output=json")
        latency = int((time.monotonic() - start) * 1000)
        if resp.status_code == 200:
            return {"status": "operational", "detail": "crt.sh reachable (certificate transparency search).", "latency_ms": latency}
        if resp.status_code == 429:
            return {"status": "rate_limited", "detail": "crt.sh rate limited the probe (HTTP 429).", "latency_ms": latency}
        return {"status": "error", "detail": f"crt.sh returned HTTP {resp.status_code}.", "latency_ms": latency}
    except Exception as exc:
        latency = int((time.monotonic() - start) * 1000)
        return {"status": "unreachable", "detail": f"crt.sh request failed: {type(exc).__name__}: {exc}", "latency_ms": latency}


def _check_rdap() -> dict:
    start = time.monotonic()
    try:
        with httpx.Client(follow_redirects=True, timeout=10,
                          headers={"User-Agent": settings.scanner_user_agent}) as client:
            resp = client.get("https://rdap.org/domain/example.com")
        latency = int((time.monotonic() - start) * 1000)
        if resp.status_code in (200, 404):
            return {"status": "operational", "detail": "rdap.org reachable.", "latency_ms": latency}
        return {"status": "error", "detail": f"rdap.org returned HTTP {resp.status_code}.", "latency_ms": latency}
    except Exception as exc:
        latency = int((time.monotonic() - start) * 1000)
        return {"status": "unreachable", "detail": f"rdap.org request failed: {type(exc).__name__}: {exc}", "latency_ms": latency}


def _check_dns() -> dict:
    start = time.monotonic()
    try:
        resolver = dns.resolver.Resolver(configure=True)
        resolver.timeout = 5
        resolver.lifetime = 5
        answers = resolver.resolve("example.com", "A")
        latency = int((time.monotonic() - start) * 1000)
        return {"status": "operational",
                "detail": f"DNS resolution OK: example.com -> {', '.join(r.to_text() for r in answers)}",
                "latency_ms": latency}
    except Exception as exc:
        latency = int((time.monotonic() - start) * 1000)
        return {"status": "unreachable", "detail": f"DNS resolution failed: {type(exc).__name__}: {exc}", "latency_ms": latency}


def health_check(db: Session, name: str) -> dict:
    """Run a tiny real check for an integration and persist its status."""
    info = INTEGRATION_REGISTRY.get(name)
    if info is None:
        return {"status": "unknown", "detail": f"Unknown integration '{name}'.", "latency_ms": 0}

    if name == "hibp":
        outcome = hibp_integration.health_check(get_api_key(db, name))
    elif name == "github":
        outcome = github_integration.health_check(get_api_key(db, name))
    elif name == "crtsh":
        outcome = _check_crtsh()
    elif name == "rdap":
        outcome = _check_rdap()
    elif name == "dns":
        outcome = _check_dns()
    else:  # mitre / siem run locally
        outcome = {"status": "operational",
                   "detail": "Local component - no external dependency.",
                   "latency_ms": 0}

    try:
        integration = db.scalar(select(Integration).where(Integration.name == name))
        if integration is not None:
            integration.status = outcome["status"]
            integration.last_checked_at = utcnow()
            integration.last_error = "" if outcome["status"] == "operational" else outcome["detail"]
            if info["requires_key"] and not get_api_key(db, name) and integration.enabled:
                integration.status = "unconfigured"
            db.commit()
    except Exception:  # pragma: no cover
        db.rollback()
        logger.exception("failed to persist health-check status for '%s'", name)

    return outcome


def mark_integration_error(db: Session, name: str, detail: str) -> None:
    """Record a non-fatal integration failure observed during a scan."""
    try:
        integration = db.scalar(select(Integration).where(Integration.name == name))
        if integration is not None:
            integration.status = "error"
            integration.last_error = detail[:1000]
            integration.last_checked_at = utcnow()
            db.commit()
    except Exception:  # pragma: no cover
        db.rollback()


# re-export for convenience
__all__ = [
    "INTEGRATION_REGISTRY",
    "ensure_integrations_seeded",
    "get_api_key",
    "get_integration_config",
    "update_integration_config",
    "health_check",
    "mark_integration_error",
]
