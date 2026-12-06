"""Username intelligence scanner.

Checks whether the same public username exists on major platforms using ONLY
their official public APIs. Identical usernames are reported as exposure
indicators - they are NOT proof that the accounts belong to the same person.

Per-platform results follow the shared ScanOutcome contract (see base.py):
{platform, username, profile_url, status, evidence{public fields only},
 confidence, last_checked, source}
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from functools import partial
from typing import Any, Callable

import httpx

from .base import BaseScanner, ScanContext, http_get, safe_client
from ..core.config import settings
from ..integrations.github import gh_headers

# Pause between platform calls to stay polite with public APIs.
PLATFORM_DELAY_SECONDS = 1.0

CONFIDENCE_BY_STATUS = {
    "confirmed_public_profile": 90,
    "possible_match": 40,
    "not_found": 70,
    "verification_required": 25,
    "unavailable": 10,
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _result(platform: str, username: str, profile_url: str, status: str,
            evidence: dict | None = None, source: str = "") -> dict:
    return {
        "platform": platform,
        "username": username,
        "profile_url": profile_url,
        "status": status,
        "evidence": {k: str(v) for k, v in (evidence or {}).items() if v},
        "confidence": CONFIDENCE_BY_STATUS.get(status, 25),
        "last_checked": _now_iso(),
        "source": source,
    }


# --- platform adapters (official public APIs only) --------------------------


def _check_github(client: httpx.Client, username: str, token: str = "") -> dict:
    """GitHub REST API: /users/{u}. 200 = public profile exists.

    Uses the configured personal access token when available: anonymous quota
    (60 requests/hour per IP) is routinely exhausted on shared networks, which
    made this platform fail with 403 for most users. A token raises the cap to
    5000/hour and is stored Fernet-encrypted under Integrations.
    """
    headers = gh_headers(token)
    resp = http_get(f"https://api.github.com/users/{username}", client=client, headers=headers)
    if resp.status_code == 404:
        return _result("GitHub", username, f"https://github.com/{username}", "not_found",
                       source="api.github.com")
    resp.raise_for_status()
    data = resp.json()
    if not data.get("login"):
        return _result("GitHub", username, f"https://github.com/{username}", "verification_required",
                       source="api.github.com")
    evidence = {
        "name": data.get("name"),
        "bio": data.get("bio"),
        "company": data.get("company"),
        "website": data.get("blog"),
        "public_repos": data.get("public_repos"),
    }
    return _result("GitHub", username, f"https://github.com/{username}",
                   "confirmed_public_profile", evidence=evidence, source="api.github.com")


def _check_reddit(client: httpx.Client, username: str) -> dict:
    """Reddit public JSON: /user/{u}/about.json."""
    url = f"https://www.reddit.com/user/{username}/about.json"
    try:
        resp = http_get(url, client=client)
    except httpx.HTTPStatusError:
        raise
    if resp.status_code == 404:
        return _result("Reddit", username, f"https://www.reddit.com/user/{username}", "not_found",
                       source="reddit.com")
    if resp.status_code != 200:
        return _result("Reddit", username, f"https://www.reddit.com/user/{username}",
                       "verification_required",
                       source="reddit.com")
    try:
        data = resp.json().get("data") or {}
    except ValueError:
        return _result("Reddit", username, f"https://www.reddit.com/user/{username}",
                       "verification_required", source="reddit.com")
    if not data.get("name"):
        return _result("Reddit", username, f"https://www.reddit.com/user/{username}",
                       "not_found", source="reddit.com")
    evidence = {"display_name": data.get("title"), "bio": data.get("public_description"),
                "verified": data.get("verified")}
    return _result("Reddit", username, f"https://www.reddit.com/user/{username}",
                   "confirmed_public_profile", evidence=evidence, source="reddit.com")


def _check_hackernews(client: httpx.Client, username: str) -> dict:
    """HackerNews Firebase API: /v0/user/{u}.json.

    HN usernames cannot contain dots or spaces; the API answers 400 for such
    targets, which is a definitive 'cannot exist here' rather than a source
    failure - map it to not_found so the platform does not pollute the error
    list.
    """
    url = f"https://hacker-news.firebaseio.com/v0/user/{username}.json"
    resp = http_get(url, client=client)
    if resp.status_code in (400, 404):
        return _result("HackerNews", username, f"https://news.ycombinator.com/user?id={username}",
                       "not_found", evidence={"note": "username not valid on HackerNews"},
                       source="hacker-news.firebaseio.com")
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict) or not data.get("id"):
        # HN returns 200 with an error body for some missing users
        return _result("HackerNews", username, f"https://news.ycombinator.com/user?id={username}",
                       "not_found", source="hacker-news.firebaseio.com")
    about = str(data.get("about") or "")
    if "<" in about:
        # strip simple markup so only readable public text is kept
        import re
        about = re.sub(r"<[^>]+>", " ", about)
    evidence = {"karma": data.get("karma"), "bio": about.strip()[:300],
                "created": data.get("created")}
    return _result("HackerNews", username, f"https://news.ycombinator.com/user?id={username}",
                   "confirmed_public_profile", evidence=evidence,
                   source="hacker-news.firebaseio.com")


def _check_gitlab(client: httpx.Client, username: str) -> dict:
    """GitLab API: /users?username={u}. Exactly one match = confirmed."""
    resp = http_get(f"https://gitlab.com/api/v4/users?username={username}", client=client)
    resp.raise_for_status()
    users = resp.json() if isinstance(resp.json(), list) else []
    profile_url = f"https://gitlab.com/{username}"
    if len(users) == 1:
        user = users[0]
        evidence = {"name": user.get("name"), "bio": user.get("bio"),
                    "website": user.get("website_url"), "public_email": user.get("public_email")}
        return _result("GitLab", username, profile_url, "confirmed_public_profile",
                       evidence=evidence, source="gitlab.com")
    if len(users) > 1:
        return _result("GitLab", username, profile_url, "possible_match", source="gitlab.com")
    return _result("GitLab", username, profile_url, "not_found", source="gitlab.com")


def _platform_checks(token: str = "") -> list[tuple[str, Callable[[httpx.Client, str], dict]]]:
    return [
        ("GitHub", partial(_check_github, token=token)),
        ("Reddit", _check_reddit),
        ("HackerNews", _check_hackernews),
        ("GitLab", _check_gitlab),
    ]


class UsernameScanner(BaseScanner):
    module = "username"
    label = "Username Intelligence"

    def run(self, ctx: ScanContext) -> dict:
        username = ctx.target
        errors: list[str] = []
        platforms: list[dict] = []
        token = (ctx.integration_config or {}).get("github", {}).get("token", "") or settings.github_token
        checks = _platform_checks(token)
        with safe_client() as client:
            for idx, (name, fn) in enumerate(checks):
                if idx:
                    time.sleep(PLATFORM_DELAY_SECONDS)
                ctx.progress(5 + int(85 * idx / max(1, len(checks))))
                try:
                    platforms.append(fn(client, username))
                except httpx.HTTPStatusError as exc:
                    code = exc.response.status_code
                    if code in (403, 429) and name == "GitHub" and not token:
                        errors.append(
                            f"{name}: rate limited (HTTP {code}) - add a personal access token "
                            "under Integrations to raise the request cap"
                        )
                    elif code in (403, 429):
                        errors.append(f"{name}: rate limited (HTTP {code}); platform skipped this check")
                    else:
                        errors.append(f"{name}: source returned HTTP {code}")
                except Exception as exc:  # per-platform failures never abort the scan
                    errors.append(f"{name}: source unavailable ({type(exc).__name__}: {exc})")
        ctx.progress(90)

        confirmed = [p for p in platforms if p["status"] == "confirmed_public_profile"]
        possible = [p for p in platforms if p["status"] == "possible_match"]

        results = {
            "platforms": platforms,
            "reuse_detected": len(confirmed) >= 2,
            "note": "identical usernames do not prove same person",
        }
        summary = (
            f"Username '{username}' checked on {len(platforms)} public platform(s): "
            f"{len(confirmed)} confirmed public profile(s), {len(possible)} possible match(es), "
            f"{len(platforms) - len(confirmed) - len(possible)} not found, {len(errors)} source error(s)."
        )

        assets: list[dict] = [
            {"asset_type": "username", "identifier": username,
             "display_name": username, "meta": {"platforms_confirmed": len(confirmed)}}
        ]
        for p in confirmed:
            assets.append({
                "asset_type": "profile",
                "identifier": p["profile_url"],
                "display_name": f"{p['platform']} profile - {username}",
                "meta": {"platform": p["platform"], "status": p["status"], "source": p["source"]},
            })
        relationships = [
            {
                "source_key": "self",
                "target_key": p["profile_url"],
                "relation_type": "has_profile",
                "confidence": "confirmed",
                "evidence_summary": f"Public API of {p['source']} returned a profile for '{username}'.",
            }
            for p in confirmed
        ]

        findings: list[dict] = []
        if len(confirmed) >= 3:
            names = ", ".join(p["platform"] for p in confirmed)
            findings.append({
                "title": f"Username reuse across {len(confirmed)} public platforms",
                "description": (
                    f"The username '{username}' appears on {len(confirmed)} public platforms "
                    f"({names}). Identical usernames are NOT proof that the accounts belong to the "
                    "same person; this is an exposure indicator that requires verification before "
                    "any action is taken."
                ),
                "severity": "medium",
                "confidence": 60,
                "category": "account_exposure",
                "impact": (
                    "Cross-platform username reuse makes account correlation, password guessing "
                    "and targeted social engineering easier for an adversary."
                ),
                "evidence_summary": f"Confirmed public profiles on: {names}.",
                "source_url": confirmed[0]["profile_url"],
                "remediation": (
                    "Use distinct usernames per service, review public bios for personal details, "
                    "and enable privacy options on personal accounts."
                ),
                "evidence": [
                    {"platform": p["platform"], "profile_url": p["profile_url"],
                     "status": p["status"], "source": p["source"], "checked_at": p["last_checked"]}
                    for p in confirmed
                ],
                "identifier": username,
            })

        return {
            "summary": summary,
            "results": results,
            "assets": assets,
            "relationships": relationships,
            "findings": findings,
            "errors": errors,
        }

    def demo_run(self, ctx: ScanContext) -> dict | None:
        """Clearly-labeled sample outcome for demonstration assessments only."""
        sample = [
            _result("GitHub", ctx.target, f"https://github.com/{ctx.target}",
                    "confirmed_public_profile",
                    {"name": "Sample User", "bio": "Security Engineer (sample data)",
                     "company": "Acme Corp (sample)"}, "api.github.com"),
            _result("HackerNews", ctx.target, f"https://news.ycombinator.com/user?id={ctx.target}",
                    "confirmed_public_profile", {"karma": 128}, "hacker-news.firebaseio.com"),
            _result("GitLab", ctx.target, f"https://gitlab.com/{ctx.target}",
                    "confirmed_public_profile", {}, "gitlab.com"),
            _result("Reddit", ctx.target, f"https://www.reddit.com/user/{ctx.target}",
                    "not_found", source="reddit.com"),
        ]
        confirmed = [p for p in sample if p["status"] == "confirmed_public_profile"]
        names = ", ".join(p["platform"] for p in confirmed)
        return {
            "summary": (f"Sample scan: username '{ctx.target}' appears on {len(confirmed)} "
                        "public platforms (Sample Data)."),
            "results": {"platforms": sample, "reuse_detected": True,
                        "note": "identical usernames do not prove same person (Sample Data)"},
            "assets": (
                [{"asset_type": "username", "identifier": ctx.target,
                  "display_name": ctx.target, "meta": {"sample": True}}]
                + [{"asset_type": "profile", "identifier": p["profile_url"],
                    "display_name": f"{p['platform']} profile (Sample Data)",
                    "meta": {"platform": p["platform"], "sample": True}} for p in confirmed]
            ),
            "relationships": [
                {"source_key": "self", "target_key": p["profile_url"],
                 "relation_type": "has_profile", "confidence": "confirmed",
                 "evidence_summary": "Sample API observation (Sample Data)."}
                for p in confirmed
            ],
            "findings": [{
                "title": f"Username reuse across {len(confirmed)} public platforms (Sample Data)",
                "description": (
                    f"Sample data: the username '{ctx.target}' appears on {names}. Identical "
                    "usernames are not proof of the same person (Sample Data)."
                ),
                "severity": "medium",
                "confidence": 60,
                "category": "account_exposure",
                "impact": "Sample impact text for demonstration.",
                "evidence_summary": f"Sample profiles on: {names}.",
                "source_url": confirmed[0]["profile_url"],
                "remediation": "Use distinct usernames per service and review public bios.",
                "evidence": [{"platform": p["platform"], "profile_url": p["profile_url"],
                              "sample": True} for p in confirmed],
                "identifier": ctx.target,
            }],
            "errors": [],
        }
