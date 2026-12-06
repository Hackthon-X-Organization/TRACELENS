# TraceLens API Reference

Base URL: `/api/v1` (versioned REST, JSON only). Interactive docs available at
`/docs` when `TRACLENS_ENVIRONMENT=development`.

## Authentication

All endpoints except `/health` and `/api/v1/auth/*` session endpoints require
`Authorization: Bearer <access_token>`. Tokens are HS256 JWTs with 12-hour
validity (`TRACLENS_ACCESS_TOKEN_EXPIRE_MINUTES`).

Desktop installs have **no login screen**: the bundled UI silently calls
`POST /auth/auto-session` (loopback-only) to obtain a local session and renews
it transparently when a request answers 401.

## Endpoint index

### Auth
| Method | Path | Notes |
|---|---|---|
| POST | `/auth/auto-session` | credential-less local sign-in; only serves loopback (127.x/::1) clients; audited |
| POST | `/auth/register` | creates org + personal workspace; returns token (API clients; unused by the bundled UI) |
| POST | `/auth/login` | credential sign-in (kept for API clients); rate-limited 10/min/IP; audited |
| POST | `/auth/logout` | audited |
| GET | `/auth/me` | current user profile |

### Workspaces / users
| Method | Path | Notes |
|---|---|---|
| GET / POST | `/workspaces` | membership-scoped; creator becomes member |
| GET | `/users` | administrator only |

### Assessments
| Method | Path | Notes |
|---|---|---|
| POST | `/assessments` | creates authorization record + scope; validates targets |
| GET | `/assessments` | filters: workspace_id, status, page, page_size |
| GET | `/assessments/{id}` | detail incl. scope + authorization + counts |
| POST | `/assessments/{id}/start` | draft/queued -> running |
| GET | `/assessments/{id}/status` | job progress snapshot |

### Scans (background jobs)
| Method | Path | Notes |
|---|---|---|
| POST | `/scans/username` | `{assessment_id, target}` |
| POST | `/scans/email` | HIBP (needs key) |
| POST | `/scans/domain` | DNS/RDAP/CT/TLS/tech |
| POST | `/scans/repository` | GitHub `owner/repo` |
| POST | `/scans/footprint` | aggregation |
| GET | `/scans/jobs/{id}` | job status + result |
| GET | `/scans/jobs?assessment_id=` | job history |
| GET | `/scans/modules` | module registry |

Targets are validated for format, authorized scope, module enablement and
expiration. Violations return 403 (scope) / 422 (format).

### Findings
| Method | Path | Notes |
|---|---|---|
| GET | `/findings` | filters: assessment_id, workspace_id, severity, status, category, module, search |
| GET | `/findings/{id}` | detail + evidence + remediation task |
| PATCH | `/findings/{id}` | status/severity; `false_positive` requires a documented reason |
| GET | `/findings/export` | SIEM-friendly JSON attachment |

### Risk
| Method | Path | Notes |
|---|---|---|
| GET | `/risk/summary?assessment_id=` | score, classification, breakdown, explanation |
| GET | `/risk/trends` | score history |

### Remediation
| Method | Path | Notes |
|---|---|---|
| GET / POST | `/remediation` | list / create task |
| PATCH | `/remediation/{id}` | status, notes, assignee, due date |
| POST | `/remediation/{id}/verify` | re-runs the source check; only a verified check marks the finding remediated |

### Monitoring
| Method | Path | Notes |
|---|---|---|
| POST / GET | `/monitoring/schedules` | daily/weekly/monthly schedules |
| PATCH | `/monitoring/schedules/{id}` | interval / active toggle |
| GET | `/monitoring/history` | new / resolved / unchanged diffs + score movement |

### Reports
| Method | Path | Notes |
|---|---|---|
| POST | `/reports/generate` | `{assessment_id, format: pdf|html|json, title?}` |
| GET | `/reports` | list |
| GET | `/reports/{id}/download` | branded file download |

### Graph / MITRE / Dashboard
| Method | Path | Notes |
|---|---|---|
| GET | `/graph?assessment_id=` | nodes + edges (confirmed/inferred) |
| GET | `/mitre/map?assessment_id=` | contextual ATT&CK mappings + disclaimer |
| GET | `/dashboard/overview` | all dashboard statistics (tenant-scoped) |

### Audit / Integrations / Settings
| Method | Path | Notes |
|---|---|---|
| GET | `/audit-logs` | administrator + auditor only |
| GET / PUT | `/integrations/{name}` | hibp, github, crtsh, rdap, dns, mitre, siem |
| POST | `/integrations/{name}/health-check` | live status + latency |
| GET / PUT | `/settings/risk-weights` | administrator only; triggers recompute |
| PUT | `/settings/me` | profile / password change |
| POST | `/demo/seed` | idempotent labeled demo workspace |
| GET | `/health` | no auth |

## RBAC matrix

| Capability | viewer | auditor | security_analyst | administrator |
|---|---|---|---|---|
| Read dashboards/findings/reports | yes | yes | yes | yes |
| Run scans / edit findings / remediation | no | no | yes | yes |
| Generate reports | no | yes | yes | yes |
| Read audit logs | no | yes | no | yes |
| Manage users / integrations / risk weights | no | no | no | yes |

## Error format

Errors return `{"detail": "<human readable message>"}` with appropriate
status codes: 400 (bad request), 401 (auth), 403 (scope/RBAC), 404 (not
found or tenant-invisible), 409 (conflict), 413 (body too large), 422
(validation), 429 (rate limited), 500 (internal).
