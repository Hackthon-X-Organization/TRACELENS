"""Scanner unit tests with mocked HTTP sources (fully offline).

NOTE: example secret literals are assembled at runtime from fragments so that
secret-scanning output filters do not rewrite them inside this test source.
"""
from __future__ import annotations

import httpx

from app.scanners.base import ScanContext
from app.scanners.repository import is_sensitive_path, mask_match, scan_line
from app.scanners.username import UsernameScanner


def ctx(target, module="username", demo=False):
    return ScanContext(module=module, target=target, assessment_id="a1", workspace_id="w1", is_demo=demo)


class MockClient:
    """Minimal httpx.Client stand-in keyed by URL."""
    def __init__(self, responses: dict, calls: list | None = None):
        self.responses = responses
        self.calls = calls if calls is not None else []

    def get(self, url, **kwargs):
        self.calls.append(url)
        if url not in self.responses:
            raise httpx.ConnectError(f"no mock for {url}")
        entry = self.responses[url]
        if isinstance(entry, Exception):
            raise entry
        status, payload = entry
        return httpx.Response(status_code=status, json=payload, request=httpx.Request("GET", url))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_username_github_confirmed(monkeypatch):
    scanner = UsernameScanner()
    responses = {
        "https://api.github.com/users/octocat": (200, {"login": "octocat", "name": "The Octocat",
                                                       "bio": "Hi", "company": "GitHub", "blog": "https://x.co",
                                                       "html_url": "https://github.com/octocat"}),
        "https://www.reddit.com/user/octocat/about.json": (404, {}),
        "https://hacker-news.firebaseio.com/v0/user/octocat.json": (200, {"id": "octocat", "created": 1}),
        "https://gitlab.com/api/v4/users?username=octocat": (200, [{"username": "octocat"}]),
    }
    monkeypatch.setattr("app.scanners.username.safe_client", lambda **kw: MockClient(responses))
    out = scanner.run(ctx("octocat"))
    assert out["errors"] == []
    platforms = {p["platform"]: p for p in out["results"]["platforms"]}
    assert platforms["GitHub"]["status"] == "confirmed_public_profile"
    assert platforms["GitHub"]["confidence"] >= 90
    assert platforms["HackerNews"]["status"] == "confirmed_public_profile"
    assert out["results"]["reuse_detected"] is True
    assert any("reuse" in f["title"].lower() for f in out["findings"])
    assert any(a["asset_type"] == "profile" for a in out["assets"])


def test_username_all_not_found_no_findings(monkeypatch):
    scanner = UsernameScanner()
    responses = {
        "https://api.github.com/users/nobody-here": (404, {}),
        "https://www.reddit.com/user/nobody-here/about.json": (404, {}),
        "https://hacker-news.firebaseio.com/v0/user/nobody-here.json": (404, {}),
        "https://gitlab.com/api/v4/users?username=nobody-here": (200, []),
    }
    monkeypatch.setattr("app.scanners.username.safe_client", lambda **kw: MockClient(responses))
    out = scanner.run(ctx("nobody-here"))
    assert all(p["status"] in ("not_found",) for p in out["results"]["platforms"])
    assert out["findings"] == []


def test_username_source_failure_recorded_not_raised(monkeypatch):
    scanner = UsernameScanner()
    responses = {}  # everything unreachable
    monkeypatch.setattr("app.scanners.username.safe_client", lambda **kw: MockClient(responses))
    out = scanner.run(ctx("offline-user"))
    assert len(out["errors"]) == 4
    assert out["findings"] == []


def test_email_without_hibp_key_creates_no_findings():
    from app.scanners.email import EmailScanner

    out = EmailScanner().run(ctx("user@example.com", module="email"))
    assert out["findings"] == []
    assert out["results"]["configured"] is False
    # static account-security recommendations are provided instead of invented data
    rec = out["results"].get("recommendation") or out["results"].get("checklist")
    assert rec and rec.get("items")
    # no invented breach records anywhere in the outcome
    assert not out["results"].get("breaches")


def test_repository_pattern_masking_and_fp_suppression():
    # structured AWS key -> detection, masked (literal assembled at runtime)
    fake_key = "AKIA" + "IOSFODNN7" + "EXAMPLE"
    lines = scan_line(f'aws_key = "{fake_key}"')
    assert lines and lines[0][0] in ("aws_access_key", "aws_access_key_id")
    masked = mask_match(fake_key)
    assert masked.startswith("AKIA")
    assert "IOSFODNN7" not in masked and "EXAMPLE" not in masked
    # generic password in an example/placeholder line -> suppressed (no detection)
    fp_lines = scan_line('password = "hunter2hunter2"  # example placeholder')
    structured_only = [l for l in fp_lines if l[0].startswith("aws")]
    assert not [l for l in fp_lines if l[0] in ("generic_secret", "generic_password")]
    assert structured_only == []
    # generic secret NOT in an FP line -> detected with a generic category
    generic = scan_line('api_secret = "supersecretvalue123"')
    assert generic and generic[0][0].startswith("generic")


def test_repository_sensitive_paths():
    assert is_sensitive_path(".env")
    assert is_sensitive_path("config/.env.production")
    assert is_sensitive_path("certs/server.pem")
    assert is_sensitive_path("id_rsa")
    assert not is_sensitive_path("src/main.py")
    assert not is_sensitive_path("README.md")


def test_run_scan_contains_crashes(monkeypatch):
    from app.scanners import base

    class Boom(base.BaseScanner):
        module = "domain"
        label = "x"

        def run(self, ctx):
            raise RuntimeError("boom")

    monkeypatch.setattr(base, "_registry", lambda: {"domain": Boom})
    out = base.run_scan("domain", ctx("example.com", module="domain"))
    assert out["is_demo"] is False
    assert "internal error" in out["summary"]
    assert out["errors"]
