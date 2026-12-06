# TraceLens Security Documentation

TraceLens is itself a security-sensitive application. This document describes
the implemented controls and the operational hardening checklist.

## Application controls

| Control | Implementation |
|---|---|
| Authentication | JWT (HS256), 12h expiry, `jti` claims; bcrypt (cost 12) password hashing |
| RBAC | 4 roles enforced in `api/deps.py` on every route |
| Tenant isolation | every workspace-scoped query filtered through WorkspaceMembership; cross-tenant IDs return 404 |
| Scope enforcement | every scan target validated (format + authorized scope + module enabled + not expired) before execution |
| SSRF protection | `core/ssrf.py`: scheme allow-list, host allow-list option, resolution check rejecting private/loopback/link-local/metadata/CGNAT ranges, mixed-resolution block (DNS rebinding guard); all outbound requests go through `scanners.base.http_get`/`safe_client` |
| Response size limits | outbound bodies capped (`TRACLENS_OUTBOUND_MAX_BYTES`); request bodies capped (413) |
| Rate limiting | sliding-window limiter: global 120/min, login 10/min per IP |
| Input validation | Pydantic schemas everywhere; domain/username/email/repo regexes; SQLAlchemy ORM only (no raw SQL) |
| XSS | React escapes by default; no dangerouslySetInnerHTML; security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) |
| CSRF | token-based header auth (no cookies) — not applicable by design; CORS restricted to configured origins |
| Secret storage | integration API keys Fernet-encrypted at rest (key derived from `TRACLENS_SECRET_KEY`); secrets never returned by APIs |
| Redaction | `mask_email` / `mask_secret` / `redact_mapping` applied in results, evidence, reports, audit logs |
| Audit logging | append-only records for all security-relevant actions; sensitive keys redacted |
| Secure errors | generic 500s; detailed validation messages only; no stack traces to clients |
| No offensive capability | no exploitation, credential validation, password spraying, phishing, stealth, persistence or evasion features exist in the codebase |

## Outbound policy

Scanner traffic is restricted to:

- official public APIs (GitHub, HackerNews, GitLab, Reddit public endpoints)
- public infrastructure registries (rdap.org, crt.sh, DNS resolvers)
- HIBP v3 (requires the operator's own licensed API key)
- the authorized assessment targets themselves (TLS/HTTP fingerprinting)

Private networks, loopback, link-local (169.254.169.254 cloud metadata) and
non-public addresses are refused before any connection is attempted.

## Production hardening checklist

1. Set a unique 48+ byte `TRACLENS_SECRET_KEY`; never reuse dev secrets.
2. Switch to PostgreSQL (`TRACLENS_DATABASE_URL`); run `alembic upgrade head`.
3. Serve behind TLS (reverse proxy); TraceLens binds localhost by default.
4. Restrict CORS origins to the deployed UI origin.
5. Optionally set `TRACLENS_SCAN_ALLOWED_HOSTS` to pin assessments to
   pre-approved zones.
6. Schedule database backups (see docs/INSTALL.md) and protect them.
7. Review `python -m pip list --outdated` and dependency advisories regularly;
   pin versions in `backend/requirements.txt` for reproducible builds.
8. Keep the administrator password unique; use named analyst accounts with
   the least-privileged role; review audit logs periodically.
9. When using HIBP, respect its licensing terms; the key stays encrypted at
   rest and is never exposed in responses or logs.
10. Docker: run with the bundled compose file (non-root, no new privileges).

## Data minimization

TraceLens stores: assessment metadata, public findings, masked evidence, user
account data (email, bcrypt hash, name, role). It does not store plaintext
secrets, breach passwords, private contact data or browsing information.
Demo records are flagged `is_demo` so sample data can never contaminate real
results.

## Known limitations (documented, by design)

- DNS rebinding TOCTOU: hostnames are re-resolved by the HTTP stack after
  validation; the mixed-resolution block and optional host allow-list mitigate
  this. For strict environments pin `TRACLENS_SCAN_ALLOWED_HOSTS`.
- The in-process rate limiter is per-node; horizontal deployments should
  front it with a shared limiter.
- Background jobs use an in-process thread pool (no external broker) —
  appropriate for workstation/SOC-desktop deployments; the queue contract is
  broker-agnostic for future Celery/RQ backends.
