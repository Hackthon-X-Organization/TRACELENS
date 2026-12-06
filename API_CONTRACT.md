# TraceLens API Contract (v1)

Base URL: `/api/v1` — JSON only, `Authorization: Bearer <jwt>` header.
Errors: `{"detail": "..."}` with proper HTTP status codes (400/401/403/404/409/422/429/500).
Long scans return a job id; poll `GET /scans/jobs/{id}`.

Response envelope conventions: lists are plain arrays or `{items,total,page,page_size}`.

## Auth
| Method | Path | Body | Response |
|---|---|---|---|
| POST | /auth/auto-session | - (loopback-only; the bundled UI signs in with this, no login screen) | `TokenOut` |
| POST | /auth/register | `{email,password,full_name?,org_name?}` | `TokenOut` |
| POST | /auth/login | `{email,password}` | `TokenOut` |
| POST | /auth/logout | - | `{ok:true,detail}` |
| GET | /auth/me | - | `UserOut` |

`TokenOut` = `{access_token, token_type:"bearer", user: UserOut, demo_login_hint: str|null}`.
`UserOut` = `{id,email,full_name,role,org_id,is_active,last_login_at}`. Roles: `administrator|security_analyst|auditor|viewer`.
Register creates an Organization (org_name or email domain) + personal Workspace + memberships. When `TRACLENS_DEMO_MODE` and no users exist, demo workspace is seeded at startup.

## Workspaces (tenant isolation)
| Method | Path | Notes |
|---|---|---|
| GET | /workspaces | workspaces the user is member of (admin: all in org) |
| POST | /workspaces | `{name,client_name?,description?}` -> WorkspaceOut; creator gets membership |
| GET | /users | administrator only; list org users |

`WorkspaceOut` = `{id,name,client_name,description,created_at}`.

## Assessments
| Method | Path | Notes |
|---|---|---|
| POST | /assessments | AssessmentCreate -> AssessmentDetail. Creates AuthorizationRecord + AssessmentScope; validates targets format; audit logged |
| GET | /assessments?workspace_id=&status=&page=&page_size= | AssessmentOut[] page |
| GET | /assessments/{id} | AssessmentDetail (scope + authorization + job_counts + finding_counts) |
| POST | /assessments/{id}/start | sets status queued->running, returns AssessmentDetail |
| GET | /assessments/{id}/status | `{status, progress:{total_jobs,completed_jobs,failed_jobs}, jobs:[ScanJobOut-lite]}` |

AssessmentCreate = `{name, client_org, assessment_type, workspace_id, targets:[], allowed_modules:[], excluded_targets:[], scope_description?, start_date?, expiration_date?, notes?, authorization:{confirmed:true, document_ref?, notes?}}`.
`assessment_type` = `self_audit|org_owned|third_party`; third_party REQUIRES `document_ref` (422 otherwise).
AssessmentOut adds `risk_score`, `risk_classification`, `is_demo`.

## Scans (job-based)
| Method | Path | Body |
|---|---|---|
| POST | /scans/username | `{assessment_id, target}` |
| POST | /scans/email | `{assessment_id, target}` |
| POST | /scans/domain | `{assessment_id, target}` |
| POST | /scans/repository | `{assessment_id, target}` (`owner/repo`) |
| POST | /scans/footprint | `{assessment_id, target}` |
| GET | /scans/jobs/{job_id} | ScanJobOut |
| GET | /scans/jobs?assessment_id= | ScanJobOut[] |
| GET | /scans/modules | `[{module,label,description}]` |

ScanRequest target is validated (format + scope + module enabled + not expired). Response `JobQueuedOut = {job_id, assessment_id, module, target, status:"queued"}`. 403 on ScopeViolation, 422 InvalidTarget.
`ScanJobOut` = `{id, assessment_id, module, target, status: queued|running|completed|failed, progress: 0-100, summary, error, started_at, finished_at, created_at, result}`.
`result` = ScanOutcome: `{summary, results:{...module-specific}, assets:[], relationships:[], findings_created:int, is_demo:bool, errors:[str], job_id, module, target}`. Email scans mask addresses (`j***@a***.com`) in results.

## Findings
| Method | Path | Notes |
|---|---|---|
| GET | /findings?assessment_id=&workspace_id=&severity=&status=&category=&module=&search=&page=&page_size= | FindingPage |
| GET | /findings/{id} | FindingDetail (+ evidence[], remediation_task) |
| PATCH | /findings/{id} | FindingUpdateIn `{status?,severity?,false_positive_reason?}` -> FindingOut; status `false_positive` requires reason; audit logged |

FindingOut = `{id, assessment_id, workspace_id, title, description, severity, confidence, category, impact, evidence_summary, source_url, detection_date, status, remediation_recommendation, module, is_demo, false_positive_reason, resolved_at, created_at}`.

## Risk
| Method | Path | Notes |
|---|---|---|
| GET | /risk/summary?assessment_id= | `{score, classification, breakdown, explanation:[str], status_counts, methodology_version}` (assessment-level; without assessment_id aggregates workspace) |
| GET | /risk/trends?assessment_id=&workspace_id= | `RiskScore[]` as `{date, score, classification, assessment_id}` sorted by computed_at |

## Remediation
| Method | Path | Notes |
|---|---|---|
| GET | /remediation?assessment_id=&workspace_id=&status= | RemediationTaskOut[] (+ finding_title/severity/status via `finding` object) |
| POST | /remediation | `{finding_id, assignee_id?, priority, notes?, due_date?}` -> RemediationTaskOut |
| PATCH | /remediation/{id} | `{status?,notes?,due_date?,assignee_id?,remediation_evidence?}` |
| POST | /remediation/{id}/verify | Re-runs the source check for the finding; returns `{verification_status: verified|failed|manual_required, after_snapshot, detail}`; sets finding remediated ONLY when verified |

## Monitoring
| Method | Path | Notes |
|---|---|---|
| POST | /monitoring/schedules | `{assessment_id, interval: daily|weekly|monthly, active}` -> MonitoringScheduleOut |
| GET | /monitoring/schedules | MonitoringScheduleOut[] (+ assessment_name) |
| PATCH | /monitoring/schedules/{id} | `{interval?, active?}` |
| GET | /monitoring/history?workspace_id= | MonitoringComparison[] |

`MonitoringComparison` = `{assessment_id, assessment_name, previous_date, current_date, previous_score, current_score, score_delta, new_findings, resolved_findings, unchanged_findings}`. Scheduler thread runs due schedules (daily/weekly/monthly), diffs findings by dedup_key, creates Notifications.

## Reports
| Method | Path | Notes |
|---|---|---|
| POST | /reports/generate | `{assessment_id, format: pdf|html|json, title?}` -> ReportOut (synchronous generation, PDF via ReportLab) |
| GET | /reports?workspace_id=&assessment_id= | ReportOut[] |
| GET | /reports/{id} | ReportOut |
| GET | /reports/{id}/download | FileResponse (pdf/html/json) with branded filename |

## SIEM / JSON export
| Method | Path | Notes |
|---|---|---|
| GET | /findings/export?assessment_id=&workspace_id= | SIEM-friendly JSON (Content-Disposition attachment) |

## Graph
| Method | Path | Notes |
|---|---|---|
| GET | /graph?assessment_id= | GraphOut `{nodes:[{id,asset_type,label,severity,risk_score,is_demo,meta}], edges:[{id,source,target,label,confidence,evidence_summary}]}` |

Severity on a node = worst active finding severity linked to that asset (via relationships / assets of scan). Edges `confidence` = `confirmed|inferred`.

## Dashboard
| Method | Path | Notes |
|---|---|---|
| GET | /dashboard/overview?workspace_id=&days=30 | OverviewOut |

OverviewOut = `{totals:{assessments, monitored_assets, newly_discovered, resolved_findings}, finding_counts:{critical,high,medium,low,info}, risk_score, risk_classification, risk_distribution:[{severity,count}], category_distribution:[{category,label,value}], risk_trend:[{date,score}], remediation_progress:{total,remediated,in_progress,open,verified,percent}, recent_activity:[{kind,title,when,is_demo}], recent_findings:[FindingOut-lite...], asset_summary:{organizations,domains,subdomains,emails,usernames,repositories,certificates,relationships}}`.
All numbers from real DB rows in the caller's workspaces only.

## Audit logs
| Method | Path | Notes |
|---|---|---|
| GET | /audit-logs?action=&assessment_id=&page=&page_size= | AuditPage. administrator + auditor only; 403 otherwise |

## Integrations
| Method | Path | Notes |
|---|---|---|
| GET | /integrations | IntegrationOut[] (configured flag; secrets never returned) |
| PUT | /integrations/{name} | IntegrationUpdateIn `{enabled?, config:{api_key?}}`; secrets Fernet-encrypted at rest; administrator only |
| POST | /integrations/{name}/health-check | `{status, detail, latency_ms}` |

Registry seeds: `hibp` (needs api_key), `github` (optional token), `crtsh`, `rdap`, `dns` (public resolvers), `mitre` (local knowledge base), `siem` (JSON export).

## MITRE ATT&CK
| Method | Path | Notes |
|---|---|---|
| GET | /mitre/map?assessment_id= | MitreItem[] + disclaimer header |

## Settings
| Method | Path | Notes |
|---|---|---|
| GET | /settings/risk-weights | `{weights, methodology_version}` |
| PUT | /settings/risk-weights | `{weights}` administrator only; triggers risk recompute |
| PUT | /settings/me | `{full_name?, password?}` profile self-service |

## Demo
| Method | Path | Notes |
|---|---|---|
| POST | /demo/seed | idempotent seeder -> `{ok, detail, credentials}` |
| GET | /health | `{status:"ok", version}` (no auth) |

## RBAC matrix (enforced in deps.py)
- viewer: read-only everything in their workspaces
- auditor: viewer + reports + audit logs
- security_analyst: everything except users/integrations-write/risk-weights
- administrator: all

## Worker pipeline (background thread pool, no external broker needed)
`workers.enqueue_job(job_id)` -> `run_scan` -> ingest outcome: assets upserted, relationships linked, findings deduped by `dedup_key` (module|category|title|identifier), Evidence stored, `progress` updated 0-100, assessment re-scored on completion, ScanResult row saved. ScanJob.status transitions queued->running->completed/failed with `error` text. Assessment status -> completed when all its jobs finish.
