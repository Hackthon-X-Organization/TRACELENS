"""Scope validation and enforcement tests."""
from __future__ import annotations

import pytest

from app.core.scope import (
    InvalidTarget,
    ScopeViolation,
    is_same_or_subdomain,
    normalize_domain,
    validate_format,
    validate_module_allowed,
    validate_scope_target,
)


def test_normalize_domain():
    assert normalize_domain("Example.COM") == "example.com"
    assert normalize_domain("https://sub.example.com/path:8080") == "sub.example.com"
    assert normalize_domain("*.example.com.") == "*.example.com"


def test_subdomain_matching():
    assert is_same_or_subdomain("example.com", "example.com")
    assert is_same_or_subdomain("a.b.example.com", "example.com")
    assert not is_same_or_subdomain("notexample.com", "example.com")
    assert not is_same_or_subdomain("example.com.evil.io", "example.com")


def test_validate_format():
    assert validate_format("example.com", "domain") == "example.com"
    assert validate_format("@User_Name-1", "username") == "User_Name-1"
    assert validate_format("a@b.co", "email") == "a@b.co"
    assert validate_format("https://github.com/owner/repo.git", "repository") == "owner/repo"
    with pytest.raises(InvalidTarget):
        validate_format("not a domain!!", "domain")
    with pytest.raises(InvalidTarget):
        validate_format("bad email", "email")
    with pytest.raises(InvalidTarget):
        validate_format("https://gitlab.com/owner/repo", "repository")


def test_scope_target_enforcement():
    scope = ["example.com", "testuser", "owner/repo"]
    excluded = ["secret.example.com"]
    validate_scope_target("example.com", "domain", scope, excluded)
    validate_scope_target("sub.example.com", "domain", scope, excluded)
    validate_scope_target("testuser", "username", scope, excluded)
    validate_scope_target("owner/repo", "repository", scope, excluded)
    with pytest.raises(ScopeViolation):
        validate_scope_target("other.com", "domain", scope, excluded)
    with pytest.raises(ScopeViolation):
        validate_scope_target("secret.example.com", "domain", scope, excluded)
    with pytest.raises(ScopeViolation):
        validate_scope_target("otheruser", "username", scope, excluded)


def test_module_allowed():
    validate_module_allowed("domain", ["domain", "username"])
    with pytest.raises(ScopeViolation):
        validate_module_allowed("repository", ["domain"])
    with pytest.raises(ScopeViolation):
        validate_module_allowed("nope", ["all"])


def test_api_scan_outside_scope_403(client, user, auth_headers):
    ws = client.get("/api/v1/workspaces", headers=auth_headers).json()
    ws_id = ws[0]["id"]
    r = client.post("/api/v1/assessments", headers=auth_headers, json={
        "name": "Scope Test", "assessment_type": "self_audit", "workspace_id": ws_id,
        "targets": ["example.com"], "allowed_modules": ["domain"], "excluded_targets": [],
        "authorization": {"confirmed": True},
    })
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    # outside scope -> 403
    r = client.post("/api/v1/scans/domain", headers=auth_headers,
                    json={"assessment_id": aid, "target": "attacker.net"})
    assert r.status_code == 403
    # invalid format -> 422
    r = client.post("/api/v1/scans/domain", headers=auth_headers,
                    json={"assessment_id": aid, "target": "!!"})
    assert r.status_code == 422
    # module not enabled -> 403
    r = client.post("/api/v1/scans/username", headers=auth_headers,
                    json={"assessment_id": aid, "target": "someuser"})
    assert r.status_code == 403
    # inside scope -> accepted
    r = client.post("/api/v1/scans/domain", headers=auth_headers,
                    json={"assessment_id": aid, "target": "example.com"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "queued"
