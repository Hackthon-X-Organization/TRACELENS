# TraceLens Risk Scoring Methodology (v1.0)

## Purpose

TraceLens converts public exposure findings into a single explainable 0-100
score per assessment. The goal is transparency: every score ships with the
numbers that produced it, so assessments remain interpretable over time.

## Scoring model

### Weights (v1.0 defaults, administrator-adjustable)

| Category | Weight | Rationale |
|---|---|---|
| Credential exposure indicators | 30% | directly abusable (breach exposure, exposed secrets) |
| Domain & infrastructure exposure | 25% | enables spoofing/takeover/recon of owned infrastructure |
| Repository exposure | 20% | leaked code/secrets with lasting availability |
| Account exposure | 15% | correlation and social-engineering surface |
| Public information exposure | 10% | informational; rarely directly actionable |

### Category score

For each category, take the highest-severity **active** finding:

| Severity | Base points |
|---|---|
| Critical | 100 |
| High | 75 |
| Medium | 50 |
| Low | 25 |
| Info | 10 |

The base is scaled by evidence confidence:
`factor = 0.5 + 0.5 x (confidence / 100)` — a 100% confidence critical
finding contributes the full 100 points; a 50% confidence one contributes 75.

### Assessment score

`score = sum(category_weight x category_score)` capped to 0-100.

### Classification

| Score | Class |
|---|---|
| 0-24 | Low |
| 25-49 | Moderate |
| 50-74 | High |
| 75-100 | Critical |

## What is excluded

- `false_positive` findings (always, with documented reason)
- `remediated` findings (verification-backed)
- `accepted_risk` findings
- duplicate findings (deduplicated by `module|category|title|identifier` hash)

## What is deliberately NOT claimed

- Matching usernames across platforms are an **indicator**, never proof of
  the same individual; reuse findings are informational (max medium).
- A public profile is not automatically a vulnerability.
- An exposure indicator is not proof that an attack or compromise occurred
  (see MITRE mapping disclaimer).
- NXDOMAIN or source outages never produce "missing control" findings —
  only resolvable, actually-checked facts do.

## Versioning

Every RiskScore row stores `methodology_version`. Changing weights via the
admin Settings endpoint does NOT rewrite historical rows: past assessments
keep the explanation they were scored with. Future methodology changes bump
the version (v1.1, v2.0 ...) and are described here.

## Recomputation

Risk scores recompute automatically when findings change status/severity,
when new scans complete, and when administrators adjust weights. The full
breakdown (per-category weight, score, contribution, active counts) is stored
on each RiskScore row and exposed via `GET /api/v1/risk/summary`.
