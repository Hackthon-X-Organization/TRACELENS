# TraceLens Module Documentation

Every scanner is a self-contained module in `backend/app/scanners/` implementing
the `BaseScanner` interface (`run(ctx) -> outcome dict`). All modules:

- validate nothing themselves — targets arrive already format-checked and
  scope-authorized (see `app/core/scope.py`);
- use official public APIs and permitted public sources only;
- treat per-source failures gracefully: errors are collected in `errors[]`
  (never invented into results);
- mask emails (`j***@a***.com`) and secret values (`AKIA****7Q`);
- emit assets, relationships and findings consumed by the ingest pipeline
  (`app/services/scan_service.py`).

---

## Module 01 — Username Intelligence (`scanners/username.py`)

| Platform | Method | Result mapping |
|---|---|---|
| GitHub | Official REST API | 200 -> confirmed_public_profile (bio/name/company/blog), 404 -> not_found |
| Reddit | Public about.json endpoint | 200 -> confirmed, 404 -> not_found, redirect/other -> verification_required |
| HackerNews | Firebase public API | 200 -> confirmed, 404 -> not_found |
| GitLab | Public users API | 1 match -> confirmed, >1 -> possible_match |

Statuses: `confirmed_public_profile`, `possible_match`, `not_found`,
`unavailable`, `verification_required`. Confidence is derived from the
verification strength of the source. When >= 3 platforms confirm a profile, a
single informational `account_exposure` finding about username reuse is
created. **Identical usernames never imply the same individual** — results
carry an explicit note. New platforms are added by appending an adapter to
`_platform_checks()`.

## Module 02 — Email Exposure (`scanners/email.py`)

- HIBP v3 `breachaccount` with the operator API key (in-app Integrations
  config, Fernet-encrypted, or `TRACLENS_HIBP_API_KEY`).
- Without a key the module returns `configured: false` plus a static account
  security checklist — **no breach data is ever invented**.
- With a key: breach name/date/data-classes/source, exposure timeline, one
  severity-ranked finding (high when passwords were in the exposed data
  classes) with password-reset + MFA recommendations.
- Plaintext passwords are never fetched, stored, displayed or transmitted.
  Emails are masked in results, reports and logs.

## Module 03 — Domain Intelligence (`scanners/domain.py`)

Sections (all sourced live):
- **DNS**: A, AAAA, MX, NS, TXT, CNAME, SOA (dnspython, 5s timeout)
- **Email security**: SPF (TXT v=spf1), DMARC (`_dmarc.` TXT), best-effort
  DKIM on common selectors — findings only when the domain itself resolves
  (NXDOMAIN never produces "missing SPF/DMARC" findings)
- **Registration**: RDAP via `rdap.org` (registrar, dates, events)
- **Certificate transparency**: crt.sh log entries -> passive subdomains +
  issuers; development/staging hostnames surfaced as medium findings
- **TLS**: live certificate retrieval, issuer/validity/days-left; expired ->
  critical, <=30 days -> high
- **Technology**: server/X-powered-by/meta-generator fingerprints (low/medium
  confidence)
- **Security checks**: missing SPF/DMARC, cert expiry, dev-host disclosure,
  <2 nameservers

## Module 04 — Repository Exposure (`scanners/repository.py`)

- GitHub API; repository metadata; git tree enumeration (<= 2000 entries).
- Sensitive path matcher (.env, *.pem, *.key, id_rsa, credentials.json, ...).
- Up to 25 matched files downloaded and scanned line-by-line for: AWS keys,
  AWS secrets, Google API keys, GitHub tokens, Slack tokens, Stripe keys,
  private key blocks, generic secret/password assignments.
- False-positive suppression: lines containing example/sample/placeholder/
  your_/CHANGE_ME/dummy markers are skipped for generic patterns (structured
  key formats are always reported).
- Values are masked (`AKIA****7Q` style); line references and blob URLs are
  kept for triage; a finding-review workflow supports marking false positives
  with a documented reason.
- Commit metadata analysis surfaces public author emails (masked, low
  severity, remediation: noreply email / mailmap).
- **Never retrieves, tests, validates or uses discovered credentials.**

## Module 05 — Digital Footprint (`scanners/footprint.py`)

Aggregates username/repository/domain modules for an identifier and
categorizes public exposure into: professional, contact, account, repository,
infrastructure, general. Cross-platform reuse is reported as an indicator
requiring verification. Explicitly out of scope: residential addresses,
private phone numbers, family members, live locations, tracking or profiling.

## Module 06 — Risk Engine (`risk_engine/engine.py`)

Weighted, explainable, versioned (v1.0):

| Category | Weight |
|---|---|
| Credential exposure | 30% |
| Domain & infrastructure | 25% |
| Repository | 20% |
| Account exposure | 15% |
| Public information | 10% |

Category score = highest active finding severity base (critical 100 … info 10)
scaled by confidence (0.5 + 0.5 x confidence/100). False positives, remediated
and accepted-risk findings are excluded. Score = sum(weight x category score),
0-100, classified Low / Moderate / High / Critical. Every assessment stores a
full breakdown and plain-language explanation. Administrators can re-weight
categories (Settings page); changes trigger recomputation and are versioned.

## Module 07 — Attack Surface Graph (`services/graph_service.py` + React Flow)

Nodes are assets (organization, domain, subdomain, email, username, profile,
repository, certificate, technology); edges are evidence-backed relationships.
Edges render solid for confirmed and dashed for inferred. Node severity comes
from the worst active finding linked to the asset. Search filtering, node
detail panel, PNG export.

## Module 08 — Remediation Center (`services/remediation_service.py`)

Tasks attach to findings with assignee, priority, due date, notes and
evidence. `verify` re-runs the relevant scanner: `verified` only when the
specific dedup key is no longer generated, `failed` when still present,
`manual_required` when the source could not be checked. **Findings are never
auto-marked remediated without this verification.** Verified tasks keep
before/after snapshots.

## Module 09 — Monitoring (`services/monitoring_service.py` + worker loop)

Schedules run daily/weekly/monthly via the background worker. Each run
re-scans the assessment scope, diffs findings by dedup key and records
new/resolved/unchanged counts plus risk-score movement. Notifications are
emitted for important changes. Source API limits are respected (per-source
errors collected, no wholesale failures).

## Module 10 — Reporting (`reporting/generator.py`)

Branded PDF (ReportLab: cover with lens logo, executive summary, technical
findings, risk analysis, remediation plan, appendix with scope/methodology/
limitations/authorization reference), standalone HTML (Jinja2), JSON export
and SIEM-friendly findings export. Any report containing demo findings carries
a visible "DEMONSTRATION DATA" banner. Secrets are always masked.

## Module 11 — Audit Logging (`core/audit.py`)

Append-only records for logins, assessment creation, scope modification, scan
execution, integration calls, finding changes, report generation, remediation
verification and user management. Sensitive keys are redacted before
persistence. Access restricted to administrator + auditor.

## Module 12 — Workspaces & RBAC

Multi-client workspaces with strict tenant isolation (all queries filtered by
workspace membership). Roles: administrator, security_analyst, auditor,
viewer (matrix in docs/API.md).

## MITRE ATT&CK mapping (`core/mitre_map.py`)

Category-defensible techniques (T1552, T1078, T1590, T1584, T1589, T1592,
T1593...) with explanations and references, plus the standing disclaimer that
an exposure indicator is not proof of an attack or compromise.
