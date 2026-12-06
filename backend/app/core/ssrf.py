"""SSRF protection for every outbound request made by TraceLens.

Scanners must never reach private networks, loopback addresses, link-local
ranges (including cloud metadata endpoints) or non-public addresses. Every
URL passes :func:`validate_public_url` before any request is issued.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from .config import settings


class SSRFBlocked(Exception):
    """Raised when a target URL would violate the outbound security policy."""


def _is_blocked_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local  # includes 169.254.169.254 cloud metadata
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or addr in ipaddress.ip_network("100.64.0.0/10")  # CGNAT / internal
    )


def resolve_host(host: str) -> list[str]:
    """Resolve a hostname and return the unique IP addresses."""
    infos = socket.getaddrinfo(host, None)
    return sorted({info[4][0] for info in infos})


def is_public_hostname(host: str) -> bool:
    """True when *host* resolves exclusively to public internet addresses."""
    try:
        ips = resolve_host(host)
    except OSError:
        return False
    return bool(ips) and all(not _is_blocked_ip(ip) for ip in ips)


def validate_public_url(url: str) -> str:
    """Validate that *url* is a public http(s) target. Returns the URL or raises."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise SSRFBlocked(f"Blocked URL scheme '{parsed.scheme or '(none)'}': only http/https is permitted")
    host = parsed.hostname
    if not host:
        raise SSRFBlocked("Blocked URL without a hostname")

    # Optional operator allow-list (TRACLENS_SCAN_ALLOWED_HOSTS).
    allowed = settings.allowed_host_list
    if allowed:
        lowered = host.lower().strip(".")
        if lowered not in allowed and not any(lowered.endswith("." + h) for h in allowed):
            raise SSRFBlocked(f"Host '{host}' is not in the configured outbound allow-list")

    try:
        ips = resolve_host(host)
    except OSError as exc:
        raise SSRFBlocked(f"Could not resolve host '{host}'") from exc
    if not ips:
        raise SSRFBlocked(f"Host '{host}' did not resolve to any address")
    for ip in ips:
        if _is_blocked_ip(ip):
            raise SSRFBlocked(
                f"Host '{host}' resolves to a non-public address ({ip}); "
                "private networks and cloud metadata endpoints are blocked"
            )
    return url
