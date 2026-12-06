"""Repository exposure scanner (GitHub public API).

Scans ONE public GitHub repository (owner/repo) for committed secrets using
pattern matching on small sensitive files, and reports author email addresses
disclosed through public commit metadata. Secrets are NEVER displayed in
full - matches are masked (first 4 characters + '****') and never tested
against any live service. False-positive-prone lines (examples, placeholders,
templates) are suppressed unless a structured key pattern matched.
"""
from __future__ import annotations

import base64
import fnmatch
import re
import time

import httpx

from .base import BaseScanner, ScanContext, safe_client
from ..core.security import mask_email
from ..integrations.github import gh_headers

API_BASE = "https://api.github.com"
MAX_TREE_FILES = 2000
MAX_FILES_SCANNED = 25
MAX_FILE_BYTES = 64 * 1024
MAX_FINDINGS = 15
MAX_EMAIL_ASSETS = 10
BACKOFF_SECONDS = 2

RATE_LIMIT_TEXT = ("GitHub API rate limited (HTTP 403/429); backed off once and continued with partial data "
                   "- add a personal access token under Integrations to raise the cap")

# structured key patterns: always reported, never suppressed
STRUCTURED_PATTERNS: list[tuple[str, str, "re.Pattern[str]"]] = [
    ("aws_access_key", "AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("aws_secret_key", "AWS secret access key", re.compile(r"(?i)aws(.{0,20})?['\"][0-9a-zA-Z/+]{40}['\"]")),
    ("google_api_key", "Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("github_token", "GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36}\b")),
    ("slack_token", "Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("stripe_key", "Stripe API key", re.compile(r"\b(sk|pk)_(live|test)_[0-9a-zA-Z]{24,}\b")),
    ("private_key_block", "private key block", re.compile(r"-----BEGIN( RSA| EC| OPENSSH)? PRIVATE KEY-----")),
]
# generic assignment pattern: suppressed on FP-prone lines
GENERIC_PATTERN = re.compile(
    r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"]([^'\"]{8,})['\"]"
)
FP_KEYWORDS = ("example", "sample", "placeholder", "xxx", "your_", "your-",
               "<", "${", "{%", "change_me", "dummy", "test")

SENSITIVE_FILE_PATTERNS = (
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*",
    "credentials.json", "config.json", "settings.py", "secrets.*",
    ".npmrc", ".netrc", "docker-compose.yml", "database.yml", "config.php",
)

SEVERITY_TO_PRIORITY = {"critical": "critical", "high": "high", "medium": "medium",
                        "low": "low", "info": "low"}


def mask_match(value: str) -> str:
    """Never include a full secret: first 4 characters + '****'."""
    if not value:
        return ""
    return value[:4] + "****"


def is_sensitive_path(path: str) -> bool:
    name = path.rsplit("/", 1)[-1].lower()
    return any(fnmatch.fnmatch(name, pattern) for pattern in SENSITIVE_FILE_PATTERNS)


def _is_fp_prone(line: str) -> bool:
    lowered = line.lower()
    return any(keyword in lowered for keyword in FP_KEYWORDS)


def scan_line(line: str) -> list[tuple[str, str, str]]:
    """Return (category, label, matched_text) tuples for one line."""
    detections: list[tuple[str, str, str]] = []
    for category, label, pattern in STRUCTURED_PATTERNS:
        match = pattern.search(line)
        if match:
            detections.append((category, label, match.group(0)))
    if detections:
        return detections  # structured matches are always reported
    if _is_fp_prone(line):
        return []
    generic = GENERIC_PATTERN.search(line)
    if generic:
        detections.append(("generic_assignment", "hard-coded secret assignment", generic.group(0)))
    return detections


# --- GitHub API helpers (monkeypatch targets for offline tests) --------------


def _get_json(client: httpx.Client, url: str, token: str) -> tuple[int, object, str]:
    """GET a GitHub JSON endpoint. Returns (status, parsed|None, error|None)."""
    try:
        resp = client.get(url, headers=gh_headers(token))
    except Exception as exc:
        return 0, None, f"GitHub request failed ({type(exc).__name__}: {exc})"
    if resp.status_code in (403, 429):
        return resp.status_code, None, RATE_LIMIT_TEXT
    if resp.status_code == 404:
        return 404, None, None
    if resp.status_code != 200:
        return resp.status_code, None, f"GitHub returned HTTP {resp.status_code} for {url}"
    try:
        return 200, resp.json(), None
    except ValueError:
        return resp.status_code, None, "GitHub returned a non-JSON response"


def _get_file_content(client: httpx.Client, owner: str, repo: str, path: str,
                      ref: str, token: str) -> str | None:
    """Fetch raw file content via /contents (base64-decoded) or None on failure."""
    from urllib.parse import quote

    url = f"{API_BASE}/repos/{owner}/{repo}/contents/{quote(path)}?ref={ref}"
    status, data, error = _get_json(client, url, token)
    if status != 200 or not isinstance(data, dict):
        return None
    content = data.get("content")
    if not content or data.get("encoding") != "base64":
        return None
    try:
        return base64.b64decode(content).decode("utf-8", errors="replace")
    except Exception:
        return None


class RepositoryScanner(BaseScanner):
    module = "repository"
    label = "Repository Exposure"

    def run(self, ctx: ScanContext) -> dict:
        target = ctx.target
        if "/" not in target:
            return {
                "summary": f"Invalid repository target '{target}'; expected the GitHub 'owner/repository' form.",
                "results": {}, "assets": [], "relationships": [], "findings": [],
                "errors": [f"Invalid repository target '{target}'"],
            }
        owner, repo_name = target.split("/", 1)
        token = (ctx.integration_config or {}).get("github", {}).get("token", "")
        if not token:
            token = _settings_token()
        return self._run_inner(ctx, owner, repo_name, token, [])

    # ------------------------------------------------------------------ internals

    def _run_inner(self, ctx: ScanContext, owner: str, repo_name: str, token: str,
                   errors: list[str]) -> dict:
        assets: list[dict] = []
        relationships: list[dict] = []
        detections: list[dict] = []
        findings: list[dict] = []
        full_name = f"{owner}/{repo_name}"
        with safe_client() as client:
            ctx.progress(5)
            status, info, error = self._fetch_repo(client, owner, repo_name, token)
            if error:
                errors.append(error)
            if status == 404:
                return {
                    "summary": f"Repository {full_name} not found on GitHub (private, renamed or deleted); nothing disclosed publicly.",
                    "results": {"repository": {"full_name": full_name, "visibility": "unknown"}},
                    "assets": [], "relationships": [], "findings": [], "errors": errors,
                }
            if isinstance(info, dict) and info.get("private"):
                return {
                    "summary": f"Repository {full_name} is private or inaccessible; no public exposure to report.",
                    "results": {"repository": {"full_name": full_name, "visibility": "private"}},
                    "assets": [], "relationships": [], "findings": [], "errors": errors,
                }
            if not isinstance(info, dict):
                return {
                    "summary": f"Repository {full_name} could not be inspected ({len(errors)} error(s)); no data invented.",
                    "results": {}, "assets": [], "relationships": [], "findings": [],
                    "errors": errors,
                }

            default_branch = info.get("default_branch") or "main"
            repo_results = {
                "name": info.get("name") or repo_name,
                "full_name": info.get("full_name") or full_name,
                "visibility": "private" if info.get("private") else "public",
                "stars": info.get("stargazers_count") or 0,
                "language": info.get("language") or "",
                "default_branch": default_branch,
                "description": (info.get("description") or "")[:300],
            }
            assets.append({
                "asset_type": "repository", "identifier": full_name,
                "display_name": info.get("name") or repo_name,
                "meta": {"visibility": repo_results["visibility"],
                         "language": repo_results["language"],
                         "stars": repo_results["stars"]},
            })

            # --- sensitive file scan --------------------------------------------
            ctx.progress(25)
            files = self._sensitive_files(client, owner, repo_name, default_branch, token, errors)
            scanned = 0
            for path, size in files[:MAX_FILES_SCANNED]:
                content = _get_file_content(client, owner, repo_name, path, default_branch, token)
                if content is None:
                    errors.append(f"Could not fetch content of {path}; file skipped")
                    continue
                scanned += 1
                blob_url = f"https://github.com/{full_name}/blob/{default_branch}/{path}"
                for lineno, line in enumerate(content.splitlines(), start=1):
                    for category, label, matched in scan_line(line):
                        detections.append({
                            "file": path, "line": lineno, "category": category,
                            "pattern": label, "masked_match": mask_match(matched),
                            "confidence": 90 if category != "generic_assignment" else 55,
                            "source_url": blob_url,
                        })
            ctx.progress(55)

            # --- findings from detections ----------------------------------------
            for det in detections[:MAX_FINDINGS]:
                is_structured = det["category"] != "generic_assignment"
                findings.append({
                    "title": f"Possible {det['pattern']} exposed in {det['file']} (line {det['line']})",
                    "description": (
                        f"Pattern-based scanning of the public repository {full_name} found a "
                        f"token-shaped string matching '{det['pattern']}' in {det['file']} at line "
                        f"{det['line']}. The value has been masked and was never tested or used "
                        "against any service."
                    ),
                    "severity": "critical" if is_structured else "medium",
                    "confidence": det["confidence"],
                    "category": "repository",
                    "impact": (
                        "Anyone reading the public repository could reuse the credential against "
                        "the provider's API, causing data and financial loss."
                    ),
                    "evidence_summary": f"{det['file']} line {det['line']} matched {det['pattern']}; value masked as {det['masked_match']}.",
                    "source_url": det["source_url"],
                    "remediation": (
                        "Revoke and rotate the exposed credential at the provider, purge the file from "
                        "git history, store secrets in a secret manager, and enable secret scanning "
                        "push protection."
                    ),
                    "evidence": [{"file": det["file"], "line": det["line"],
                                  "masked_match": det["masked_match"], "pattern": det["pattern"],
                                  "category": det["category"]}],
                    "identifier": f"{full_name}:{det['file']}:{det['line']}:{det['category']}",
                })

            # --- commit metadata emails -------------------------------------------
            ctx.progress(70)
            emails, commits_analyzed = self._commit_emails(client, owner, repo_name, token, errors)
            personal = sorted({e for e in emails
                               if "@" in e and "noreply" not in e.lower()})
            for masked in [mask_email(e) for e in personal[:MAX_EMAIL_ASSETS]]:
                assets.append({"asset_type": "email", "identifier": masked,
                               "display_name": masked,
                               "meta": {"discovered_by": "commit metadata"}})
                relationships.append({
                    "source_key": "self", "target_key": masked,
                    "relation_type": "discloses_email", "confidence": "confirmed",
                    "evidence_summary": "Author email address disclosed in public commit metadata.",
                })
            if personal:
                findings.append({
                    "title": f"Public commit metadata discloses {len(personal)} author email address(es)",
                    "description": (
                        f"Public commit metadata in {full_name} discloses {len(personal)} distinct "
                        "author email address(es). Commit authorship metadata is public by design on "
                        "GitHub; personal or corporate addresses disclosed this way support targeting "
                        "and correlation."
                    ),
                    "severity": "low", "confidence": 80, "category": "repository",
                    "impact": "Disclosed email addresses enable correlation, phishing and targeting of specific developers.",
                    "evidence_summary": f"{len(personal)} distinct author email(s); sample: {', '.join(mask_email(e) for e in personal[:3])}",
                    "source_url": f"https://github.com/{full_name}/commits",
                    "remediation": (
                        "Configure Git to use a GitHub noreply email address, apply a mailmap, and "
                        "avoid committing with personal or corporate addresses in public repositories."
                    ),
                    "evidence": [{"masked_email": mask_email(e), "source": "commit metadata"}
                                 for e in personal[:3]],
                    "identifier": f"{full_name}:commit-emails",
                })
            ctx.progress(95)

            results = {
                "repository": repo_results,
                "files_scanned": scanned,
                "detections": detections,
                "commits_analyzed": commits_analyzed,
                "author_emails_found": len(personal),
            }
            summary = (
                f"Repository {full_name}: {scanned} sensitive file(s) scanned, "
                f"{len(detections)} secret-pattern detection(s) (masked), "
                f"{commits_analyzed} commit(s) analyzed, {len(personal)} author email(s) disclosed; "
                f"{len(findings)} finding(s); {len(errors)} source error(s)."
            )
            ctx.progress(100)
            return {
                "summary": summary, "results": results, "assets": assets,
                "relationships": relationships, "findings": findings, "errors": errors,
            }

    def _fetch_repo(self, client, owner, repo, token):
        status, data, error = _get_json(client, f"{API_BASE}/repos/{owner}/{repo}", token)
        if error and status in (403, 429):
            time.sleep(BACKOFF_SECONDS)
            status, data, error = _get_json(client, f"{API_BASE}/repos/{owner}/{repo}", token)
            if error:
                return status, None, error
        return status, data, error

    def _sensitive_files(self, client, owner, repo, branch, token, errors) -> list[tuple[str, int]]:
        status, data, error = _get_json(
            client, f"{API_BASE}/repos/{owner}/{repo}/git/trees/{branch}?recursive=1", token)
        if error and status in (403, 429):
            errors.append(error)
            time.sleep(BACKOFF_SECONDS)
            status, data, error = _get_json(
                client, f"{API_BASE}/repos/{owner}/{repo}/git/trees/{branch}?recursive=1", token)
        if error and status not in (403, 429):
            errors.append(error)
        if status != 200 or not isinstance(data, dict):
            return []
        files: list[tuple[str, int]] = []
        count = 0
        for entry in data.get("tree") or []:
            count += 1
            if count > MAX_TREE_FILES:
                errors.append(f"Repository tree truncated at {MAX_TREE_FILES} files")
                break
            if entry.get("type") != "blob":
                continue
            path = str(entry.get("path") or "")
            size = int(entry.get("size") or 0)
            if not is_sensitive_path(path) or size >= MAX_FILE_BYTES:
                continue
            files.append((path, size))
        files.sort(key=lambda item: item[0])
        return files

    def _commit_emails(self, client, owner, repo, token, errors) -> tuple[list[str], int]:
        status, data, error = _get_json(
            client, f"{API_BASE}/repos/{owner}/{repo}/commits?per_page=100", token)
        if error and status in (403, 429):
            errors.append(error)
            time.sleep(BACKOFF_SECONDS)
            status, data, error = _get_json(
                client, f"{API_BASE}/repos/{owner}/{repo}/commits?per_page=100", token)
        if error and status not in (403, 429):
            errors.append(error)
        if status != 200 or not isinstance(data, list):
            return [], 0
        emails: list[str] = []
        for commit in data[:100]:
            author = ((commit.get("commit") or {}).get("author") or {})
            email = str(author.get("email") or "").strip()
            if email and email not in emails:
                emails.append(email)
        return emails, min(len(data), 100)

    def demo_run(self, ctx: ScanContext) -> dict | None:
        full_name = ctx.target
        det = {
            "file": "config/settings.json", "line": 14, "category": "aws_access_key",
            "pattern": "AWS access key ID", "masked_match": "AKIA****",
            "confidence": 90, "source_url": f"https://github.com/{full_name}/blob/main/config/settings.json",
        }
        return {
            "summary": (f"Sample scan of {full_name}: 1 secret-pattern detection (masked), "
                        "2 author email(s) disclosed (Sample Data)."),
            "results": {
                "repository": {"name": full_name.split("/")[-1], "full_name": full_name,
                               "visibility": "public", "stars": 12, "language": "Python",
                               "default_branch": "main", "description": "Sample repository (Sample Data)."},
                "files_scanned": 1,
                "detections": [det],
                "commits_analyzed": 24,
                "author_emails_found": 2,
            },
            "assets": [
                {"asset_type": "repository", "identifier": full_name,
                 "display_name": full_name, "meta": {"sample": True}},
                {"asset_type": "email", "identifier": "j***@a***.com",
                 "display_name": "j***@a***.com", "meta": {"sample": True}},
            ],
            "relationships": [{"source_key": "self", "target_key": "j***@a***.com",
                               "relation_type": "discloses_email", "confidence": "confirmed",
                               "evidence_summary": "Sample commit metadata observation."}],
            "findings": [
                {
                    "title": f"Possible AWS access key ID exposed in config/settings.json (line 14) (Sample Data)",
                    "description": (
                        f"Sample data: a token-shaped string matching 'AWS access key ID' was found in "
                        f"config/settings.json of {full_name}. The value is masked and was never tested."
                    ),
                    "severity": "critical", "confidence": 90, "category": "repository",
                    "impact": "Sample impact text for demonstration.",
                    "evidence_summary": "config/settings.json line 14 matched AWS access key pattern (sample).",
                    "source_url": det["source_url"],
                    "remediation": "Revoke and rotate the credential, purge history, enable push protection.",
                    "evidence": [{"file": det["file"], "line": det["line"],
                                  "masked_match": det["masked_match"], "sample": True}],
                    "identifier": f"{full_name}:config/settings.json:14:aws_access_key",
                },
                {
                    "title": f"Public commit metadata discloses 2 author email address(es) (Sample Data)",
                    "description": f"Sample data: commit metadata in {full_name} discloses author emails.",
                    "severity": "low", "confidence": 80, "category": "repository",
                    "impact": "Sample impact text for demonstration.",
                    "evidence_summary": "Sample emails: j***@a***.com, s***@a***.com",
                    "source_url": f"https://github.com/{full_name}/commits",
                    "remediation": "Use a noreply email address and mailmap for public repositories.",
                    "evidence": [{"masked_email": "j***@a***.com", "sample": True}],
                    "identifier": f"{full_name}:commit-emails",
                },
            ],
            "errors": [],
        }


def _settings_token() -> str:
    from ..core.config import settings
    return settings.github_token
