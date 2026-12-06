"""Scope enforcement: every scan target must be inside the authorized scope.

No unrestricted target discovery or scanning is permitted. Targets are
validated against the assessment's approved scope (allowed targets/modules,
excluded targets) before any scanner runs.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DOMAIN_RE = re.compile(r"^(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

VALID_MODULES = ("username", "email", "domain", "repository", "footprint")


class ScopeViolation(Exception):
    """Raised when a requested target is outside the authorized scope."""


class InvalidTarget(Exception):
    """Raised when a target does not match the format expected by a module."""


def normalize_domain(value: str) -> str:
    """Lower-case a domain and strip any scheme, port, path or trailing dot."""
    v = value.strip().lower().strip(".")
    if "://" in v:
        v = urlparse(v).hostname or v
    v = v.split("/", 1)[0].split(":", 1)[0]
    return v


def is_same_or_subdomain(child: str, parent: str) -> bool:
    return child == parent or child.endswith("." + parent.lstrip("*."))


def validate_format(target: str, module: str) -> str:
    """Validate the target format for a module; returns the normalized target."""
    t = target.strip()
    if module in ("domain", "footprint"):
        d = normalize_domain(t)
        if not DOMAIN_RE.match(d):
            raise InvalidTarget(f"'{target}' is not a valid domain name")
        return d
    if module == "email":
        e = t.lower()
        if not EMAIL_RE.match(e):
            raise InvalidTarget(f"'{target}' is not a valid email address")
        return e
    if module == "username":
        u = t.lstrip("@")
        if not USERNAME_RE.match(u):
            raise InvalidTarget("Usernames may only contain letters, digits, dots, underscores and hyphens")
        return u
    if module == "repository":
        r = t.removeprefix("https://github.com/").removeprefix("http://github.com/").rstrip("/").removesuffix(".git")
        if "github.com" in r:
            raise InvalidTarget(f"'{target}' is not a valid GitHub owner/repository reference")
        if not REPO_RE.match(r):
            raise InvalidTarget("Use the GitHub 'owner/repository' form, e.g. acme-corp/demo-project")
        return r
    raise InvalidTarget(f"Unknown module '{module}'")


def _strip_repo_prefix(value: str) -> str:
    """Normalize a scope entry for repository comparisons ('owner/Repo' form)."""
    v = value.strip()
    v = v.removeprefix("https://github.com/").removeprefix("http://github.com/")
    v = v.rstrip("/").removesuffix(".git")
    if "github.com/" in v:
        v = v.split("github.com/", 1)[-1]
    return v


def _target_matches_scope(normalized: str, module: str, scope_entry: str) -> bool:
    entry = scope_entry.strip()
    if not entry:
        return False
    if module in ("domain", "footprint"):
        norm_entry = normalize_domain(entry)
        if entry.startswith("*."):
            return is_same_or_subdomain(normalized, norm_entry)
        return is_same_or_subdomain(normalized, norm_entry)
    if module == "repository":
        # GitHub owner/repository paths are case-sensitive: compare verbatim
        # after URL-prefix stripping ('octocat/Hello-World' must match itself).
        return normalized == _strip_repo_prefix(entry)
    # username/email: platform lookups are case-insensitive
    return normalized.lower() == entry.lower().lstrip("@").removeprefix("https://github.com/")


def validate_scope_target(
    normalized: str,
    module: str,
    scope_targets: list[str],
    excluded_targets: list[str],
) -> None:
    """Raise ScopeViolation when the target is not explicitly authorized."""
    for ex in excluded_targets or []:
        if _target_matches_scope(normalized, module, ex):
            raise ScopeViolation(f"Target '{normalized}' is on the exclusion list for this assessment")
    for s in scope_targets or []:
        if _target_matches_scope(normalized, module, s):
            return
    raise ScopeViolation(
        f"Target '{normalized}' is outside the authorized scope for this assessment "
        f"(allowed: {', '.join(scope_targets) or 'none'})"
    )


def validate_module_allowed(module: str, allowed_modules: list[str]) -> None:
    if module not in VALID_MODULES:
        raise ScopeViolation(f"Unknown module '{module}'")
    if allowed_modules and module not in allowed_modules and "all" not in allowed_modules:
        raise ScopeViolation(f"Module '{module}' is not enabled for this assessment")
