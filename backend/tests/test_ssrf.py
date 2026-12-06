"""SSRF protection tests."""
from __future__ import annotations

import pytest

from app.core.ssrf import SSRFBlocked, is_public_hostname, validate_public_url


def test_rejects_non_http_schemes():
    for url in ("file:///etc/passwd", "ftp://example.com", "gopher://x.io", "javascript:alert(1)",
                "data:text/html,x", "http:/malformed"):
        with pytest.raises(SSRFBlocked):
            validate_public_url(url)


def test_rejects_missing_host():
    with pytest.raises(SSRFBlocked):
        validate_public_url("http://")


def test_rejects_literal_private_and_metadata_ips(monkeypatch):
    import socket

    monkeypatch.setattr("app.core.ssrf.resolve_host", lambda host: [host])
    for ip in ("127.0.0.1", "10.0.0.5", "192.168.1.10", "172.16.0.9", "169.254.169.254",
               "0.0.0.0", "100.64.1.1", "::1", "fd00::1", "224.0.0.1"):
        with pytest.raises(SSRFBlocked):
            validate_public_url(f"http://{ip}/x")


def test_rejects_hostname_resolving_private(monkeypatch):
    monkeypatch.setattr("app.core.ssrf.resolve_host", lambda host: ["10.1.2.3"])
    with pytest.raises(SSRFBlocked):
        validate_public_url("http://internal.corp/x")


def test_rejects_mixed_resolution(monkeypatch):
    # one private address among public ones must still block (rebinding guard)
    monkeypatch.setattr("app.core.ssrf.resolve_host", lambda host: ["8.8.8.8", "192.168.0.1"])
    with pytest.raises(SSRFBlocked):
        validate_public_url("http://rebind.io/x")


def test_accepts_public(monkeypatch):
    monkeypatch.setattr("app.core.ssrf.resolve_host", lambda host: ["93.184.216.34"])
    assert validate_public_url("https://example.com/x") == "https://example.com/x"


def test_unresolvable_rejected(monkeypatch):
    import socket

    def boom(host):
        raise OSError("resolution failed")

    monkeypatch.setattr("app.core.ssrf.resolve_host", boom)
    with pytest.raises(SSRFBlocked):
        validate_public_url("http://does-not-exist.invalid/x")


def test_is_public_hostname(monkeypatch):
    monkeypatch.setattr("app.core.ssrf.resolve_host", lambda host: ["93.184.216.34"])
    assert is_public_hostname("example.com") is True
    monkeypatch.setattr("app.core.ssrf.resolve_host", lambda host: ["127.0.0.1"])
    assert is_public_hostname("localhost") is False
