"""Digital footprint aggregator.

Aggregates the public footprint of an identifier (a username or a domain) by
REUSING the other scanners through ``run_scan`` with child ScanContexts
(username + repository sources for usernames; the domain scanner for domains),
then categorizes every item into professional / contact / account /
repository / infrastructure / general buckets.

Correlation is explicitly advisory: the results note states that correlation
requires verification. Collecting home addresses, phone numbers, family
members or physical locations is OUT OF SCOPE and never performed.
"""
from __future__ import annotations

import re

from .base import BaseScanner, ScanContext
from ..core.config import settings
from ..core.security import mask_email
from ..core.scope import DOMAIN_RE, normalize_domain

CATEGORIES = ("professional", "contact", "account", "repository", "infrastructure", "general")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
OUT_OF_SCOPE_NOTE = (
    "Home addresses, phone numbers, family members and physical locations are "
    "explicitly OUT OF SCOPE for TraceLens footprint scans and are never collected."
)


def _child_ctx(ctx: ScanContext, module: str) -> ScanContext:
    return ScanContext(
        module=module,
        target=ctx.target,
        assessment_id=ctx.assessment_id,
        workspace_id=ctx.workspace_id,
        is_demo=ctx.is_demo,
        progress_cb=ctx.progress_cb,
        integration_config=ctx.integration_config,
    )


def _github_repos(username: str, token: str, errors: list[str]) -> list[dict]:
    """List a GitHub user's public repositories (official API, newest first)."""
    from .base import http_get
    headers = {"Accept": "application/vnd.github+json", "User-Agent": settings.scanner_user_agent}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        resp = http_get(f"https://api.github.com/users/{username}/repos?per_page=20&sort=updated",
                        headers=headers)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        data = resp.json()
        repos = []
        for item in data[:20]:
            repos.append({
                "repo": item.get("full_name") or "",
                "url": item.get("html_url") or "",
                "description": (item.get("description") or "")[:200],
                "language": item.get("language") or "",
                "stars": item.get("stargazers_count") or 0,
                "source": "api.github.com",
            })
        return repos
    except Exception as exc:
        errors.append(f"GitHub repository list: source unavailable ({type(exc).__name__}: {exc})")
        return []


def _emails_in_text(value: str) -> list[str]:
    return [m.group(0).lower() for m in EMAIL_RE.finditer(value or "")]


class FootprintScanner(BaseScanner):
    module = "footprint"
    label = "Digital Footprint"

    def run(self, ctx: ScanContext) -> dict:
        # deferred import: base.py imports this module before run_scan exists
        from .base import run_scan

        raw_target = ctx.target.strip().lstrip("@")
        normalized_domain = normalize_domain(raw_target)
        is_domain = bool(DOMAIN_RE.match(normalized_domain))
        target = normalized_domain if is_domain else raw_target
        errors: list[str] = []
        categories: dict[str, list] = {c: [] for c in CATEGORIES}

        child_outcomes: list[dict] = []
        if is_domain:
            ctx.progress(10)
            child_outcomes.append(run_scan("domain", _child_ctx(ctx, "domain")))
            ctx.progress(70)
        else:
            ctx.progress(10)
            child_outcomes.append(run_scan("username", _child_ctx(ctx, "username")))
            ctx.progress(45)
            github_login = ""
            for p in child_outcomes[0].get("results", {}).get("platforms", []):
                if p.get("platform") == "GitHub" and p.get("status") == "confirmed_public_profile":
                    github_login = p.get("username") or raw_target
                    break
            if github_login:
                token = (ctx.integration_config or {}).get("github", {}).get("token", "")
                categories["repository"] = _github_repos(github_login, token, errors)

        # --- categorize child results ----------------------------------------
        account_items: list[dict] = []
        platforms = []
        for outcome in child_outcomes:
            platforms.extend(outcome.get("results", {}).get("platforms", []) or [])
        confirmed_platforms = []
        for p in platforms:
            if p.get("status") in ("confirmed_public_profile", "possible_match"):
                item = {"platform": p.get("platform"), "profile_url": p.get("profile_url"),
                        "status": p.get("status"), "confidence": p.get("confidence"),
                        "source": p.get("source")}
                account_items.append(item)
                if p.get("status") == "confirmed_public_profile":
                    confirmed_platforms.append(p)
                for key in ("name", "company"):
                    value = (p.get("evidence") or {}).get(key)
                    if value:
                        categories["professional"].append({
                            "detail": value, "platform": p.get("platform"),
                            "source": p.get("profile_url")})
                for key in ("bio", "display_name"):
                    value = (p.get("evidence") or {}).get(key)
                    if value:
                        categories["general"].append({
                            "detail": value[:300], "platform": p.get("platform"),
                            "source": p.get("profile_url")})
                for key in ("website", "blog"):
                    value = (p.get("evidence") or {}).get(key)
                    if value:
                        categories["general"].append({
                            "detail": value, "platform": p.get("platform"),
                            "source": p.get("profile_url")})
                for email in _emails_in_text(str(p.get("evidence") or {})):
                    categories["contact"].append({
                        "email": mask_email(email), "platform": p.get("platform"),
                        "source": p.get("profile_url")})

        # domain-specific categorization
        for outcome in child_outcomes:
            results = outcome.get("results", {})
            if "ct" in results:
                for host in (results.get("ct") or {}).get("subdomains", [])[:50]:
                    categories["infrastructure"].append({
                        "detail": host, "source": "crt.sh"})
                for issuer in (results.get("ct") or {}).get("issuers", []):
                    categories["infrastructure"].append({
                        "detail": f"certificate issuer: {issuer}", "source": "crt.sh"})
                for tech in results.get("technology", []):
                    categories["infrastructure"].append({
                        "detail": f"technology: {tech.get('name')} ({tech.get('source')})",
                        "source": "http headers"})
                dns = results.get("dns") or {}
                for ns in dns.get("NS", [])[:10]:
                    categories["infrastructure"].append({"detail": f"nameserver: {ns}",
                                                         "source": "DNS"})
                for mx in dns.get("MX", [])[:10]:
                    categories["infrastructure"].append({"detail": f"mail exchanger: {mx}",
                                                         "source": "DNS"})
                rdap = results.get("rdap") or {}
                if rdap.get("registrar"):
                    categories["general"].append({
                        "detail": f"registrar: {rdap['registrar']}", "source": "rdap.org"})
                for masked_email in rdap.get("public_emails", []):
                    categories["contact"].append({"email": masked_email, "source": "rdap.org"})

        categories["account"] = account_items

        # --- merge child assets / relationships / findings ---------------------
        assets: list[dict] = []
        seen_assets: set[tuple[str, str]] = set()
        relationships: list[dict] = []
        findings: list[dict] = []
        seen_findings: set[tuple[str, str]] = set()
        for outcome in child_outcomes:
            for a in outcome.get("assets", []):
                key = (a.get("asset_type"), a.get("identifier"))
                if key not in seen_assets:
                    seen_assets.add(key)
                    assets.append(a)
            for r in outcome.get("relationships", []):
                relationships.append(r)
            for f in outcome.get("findings", []):
                key = (f.get("title"), f.get("identifier"))
                if key not in seen_findings:
                    seen_findings.add(key)
                    findings.append(f)

        # --- footprint's own findings -----------------------------------------
        if len(confirmed_platforms) >= 3:
            names = ", ".join(p.get("platform") or "?" for p in confirmed_platforms)
            findings.append({
                "title": f"Cross-platform public exposure detected ({len(confirmed_platforms)} platforms)",
                "description": (
                    f"The identifier '{target}' exposes a public footprint across "
                    f"{len(confirmed_platforms)} platforms ({names}). Correlation requires "
                    "verification: identical identifiers are not proof of the same person or org."
                ),
                "severity": "medium", "confidence": 60, "category": "account_exposure",
                "impact": "A broad public footprint supports correlation, profiling and targeted social engineering.",
                "evidence_summary": f"Confirmed public profiles on: {names}.",
                "source_url": confirmed_platforms[0].get("profile_url") or "",
                "remediation": ("Review which public profiles are necessary, trim personal details from "
                                "public bios, and disable unused accounts."),
                "evidence": [{"platform": p.get("platform"), "profile_url": p.get("profile_url")}
                             for p in confirmed_platforms],
                "identifier": target,
            })
        github_profile = next((p for p in confirmed_platforms if p.get("platform") == "GitHub"), None)
        if github_profile:
            company = (github_profile.get("evidence") or {}).get("company")
            bio = (github_profile.get("evidence") or {}).get("bio")
            if company or bio:
                findings.append({
                    "title": "Public bio discloses employer/role details",
                    "description": (
                        "A public profile biography discloses employer or role details, increasing "
                        "targeting accuracy for pretexting and spear phishing."
                    ),
                    "severity": "low", "confidence": 70, "category": "public_information",
                    "impact": "Public professional details support pretexting and targeted phishing.",
                    "evidence_summary": f"Public bio/company: {company or ''} {bio or ''}".strip()[:200],
                    "source_url": github_profile.get("profile_url") or "",
                    "remediation": "Trim employer/role details from public bios where they are not professionally required.",
                    "evidence": [{"company": company or "", "bio": (bio or "")[:200],
                                  "platform": "GitHub"}],
                    "identifier": target,
                })

        reuse_detected = bool(
            (child_outcomes and child_outcomes[0].get("results", {}).get("reuse_detected"))
            or len(confirmed_platforms) >= 2
        )
        filled = {c: len(items) for c, items in categories.items()}
        summary = (
            f"Public footprint for '{target}' ("
            + ", ".join(f"{c}: {n}" for c, n in filled.items() if n)
            + f"); reuse indicator: {'yes' if reuse_detected else 'no'}; {len(errors)} source error(s). "
            + "Correlation requires verification."
        )
        results = {
            "identifier": target,
            "categories": categories,
            "reuse_detected": reuse_detected,
            "note": "correlation requires verification",
            "out_of_scope": OUT_OF_SCOPE_NOTE,
        }
        ctx.progress(100)
        return {
            "summary": summary,
            "results": results,
            "assets": assets,
            "relationships": relationships,
            "findings": findings,
            "errors": errors,
        }

    def demo_run(self, ctx: ScanContext) -> dict | None:
        target = ctx.target
        categories = {
            "professional": [{"detail": "Acme Corp (sample)", "platform": "GitHub",
                              "source": "https://github.com/" + target}],
            "contact": [],
            "account": [
                {"platform": "GitHub", "profile_url": f"https://github.com/{target}",
                 "status": "confirmed_public_profile", "confidence": 90, "source": "api.github.com"},
                {"platform": "HackerNews", "profile_url": f"https://news.ycombinator.com/user?id={target}",
                 "status": "confirmed_public_profile", "confidence": 90,
                 "source": "hacker-news.firebaseio.com"},
                {"platform": "GitLab", "profile_url": f"https://gitlab.com/{target}",
                 "status": "confirmed_public_profile", "confidence": 90, "source": "gitlab.com"},
            ],
            "repository": [{"repo": f"{target}/sample-project", "url": f"https://github.com/{target}/sample-project",
                            "description": "Sample repository", "language": "Python", "stars": 3,
                            "source": "api.github.com"}],
            "infrastructure": [{"detail": f"staging.demo.tracelens.example", "source": "crt.sh"}],
            "general": [{"detail": "Security Engineer at Acme Corp (sample)", "platform": "GitHub",
                         "source": "https://github.com/" + target}],
        }
        return {
            "summary": (f"Sample footprint for '{target}': 3 public profiles, 1 repository, "
                        "1 infrastructure item (Sample Data). Correlation requires verification."),
            "results": {
                "identifier": target,
                "categories": categories,
                "reuse_detected": True,
                "note": "correlation requires verification (Sample Data)",
                "out_of_scope": OUT_OF_SCOPE_NOTE,
            },
            "assets": [{"asset_type": "username", "identifier": target, "display_name": target,
                        "meta": {"sample": True}}],
            "relationships": [],
            "findings": [
                {
                    "title": "Cross-platform public exposure detected (3 platforms) (Sample Data)",
                    "description": "Sample data: the identifier exposes a footprint across 3 public platforms.",
                    "severity": "medium", "confidence": 60, "category": "account_exposure",
                    "impact": "Sample impact text for demonstration.",
                    "evidence_summary": "Sample profiles on GitHub, HackerNews, GitLab.",
                    "source_url": f"https://github.com/{target}",
                    "remediation": "Review which public profiles are necessary and trim personal details.",
                    "evidence": [{"sample": True}], "identifier": target,
                },
                {
                    "title": "Public bio discloses employer/role details (Sample Data)",
                    "description": "Sample data: a public bio discloses employer and role.",
                    "severity": "low", "confidence": 70, "category": "public_information",
                    "impact": "Sample impact text for demonstration.",
                    "evidence_summary": "Sample bio: 'Security Engineer at Acme Corp'.",
                    "source_url": f"https://github.com/{target}",
                    "remediation": "Trim employer/role details from public bios.",
                    "evidence": [{"sample": True}], "identifier": target,
                },
            ],
            "errors": [],
        }
