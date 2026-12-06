# TraceLens — Authorized OSINT & Digital Exposure Intelligence Platform

**Discover. Correlate. Assess. Remediate.**

TraceLens is a defensive OSINT platform for personal digital-footprint audits,
authorized red-team reconnaissance, SOC investigations and corporate external
attack-surface assessments. It identifies publicly accessible information and
exposure indicators, correlates them across assets, scores risk with an
explainable weighted model, and drives remediation through verification-backed
rescans.

- **Authorized OSINT. Defensive intelligence. Actionable exposure management.**
- No exploitation, no credential testing, no surveillance features.
- Sample/demonstration data is always clearly labeled (`SAMPLE DATA`).

---

## Feature map

| Area | Highlights |
|---|---|
| Assessment workflow | Authorization + scope enforcement before every scan, scope JSON import, 4-step wizard |
| Username Intelligence | GitHub / Reddit / HackerNews / GitLab public profile checks, modular adapters, confidence scoring |
| Email Exposure | Have I Been Pwned integration (operator API key), masked emails, breach timeline, security checklist |
| Domain Intelligence | DNS (A/AAAA/MX/NS/TXT/CNAME/SOA), SPF/DMARC/DKIM, RDAP, certificate transparency, TLS expiry, tech fingerprints |
| Repository Exposure | GitHub secret-pattern detection (masked), config-file exposure, commit author emails, FP review workflow |
| Digital Footprint | Cross-platform exposure categorized into professional/contact/account/repository/infrastructure/general |
| Risk Engine | Explainable weighted 0-100 score (methodology v1.0), admin-configurable weights |
| Attack Surface Graph | React Flow relationship graph, confirmed vs inferred edges, severity glow, PNG export |
| Remediation Center | Assignment, priorities, due dates, verification-backed resolution, before/after snapshots |
| Monitoring | Daily/weekly/monthly schedules, new/resolved/unchanged diffs, notifications |
| Reporting | Branded PDF (ReportLab), HTML, JSON + SIEM-friendly export |
| Security | JWT auth, RBAC (4 roles), auto-session for local desktop use, tenant-isolated workspaces, bcrypt, Fernet-encrypted API keys, SSRF guard, rate limits, audit log |
| MITRE ATT&CK | Defensive contextual mapping with explicit disclaimer |

## Repository layout

```
tracelens/
├── backend/            FastAPI application (see backend/app/)
│   ├── app/api/v1/     versioned REST API
│   ├── app/scanners/   username / email / domain / repository / footprint
│   ├── app/risk_engine explainable weighted scoring
│   ├── app/services/   assessment, findings, remediation, monitoring, dashboard, graph
│   ├── app/reporting/  PDF / HTML / JSON generation
│   ├── app/core/       security, SSRF guard, scope validation, audit, config
│   ├── migrations/     Alembic migrations
│   └── tests/          offline pytest suite
├── frontend/           React 18 + TypeScript + Tailwind + Recharts + React Flow
├── docs/               INSTALL / API / MODULES / SECURITY / METHODOLOGY
├── deployment/         icons, Docker assets
├── scripts/            seed_demo.py, smoke_test.py
├── install.sh          Kali Linux / Debian installer (applications-menu entry)
├── uninstall.sh        clean removal
├── docker-compose.yml  production-style stack
└── .env.example        configuration reference
```

## Quick start (Kali Linux / Debian / Ubuntu)

```bash
unzip TraceLens-*.zip && cd tracelens
bash install.sh            # normal user  -> installs to ~/.tracelens
# sudo bash install.sh     # alternative  -> system-wide /opt/tracelens install
```

TraceLens then appears in your **Applications** menu. Launch it from the menu
or run `tracelens` - it starts the local server and opens TraceLens in its
**own application window** (Chromium/Chrome app mode when available, otherwise
a separate browser window; if a browser cannot be started the URL is printed).
The server listens on `http://127.0.0.1:8765`; if the port is busy the next
free one is used. There is **no login screen** - the app signs in to the local
service automatically and opens straight onto the dashboard. If the entry is
not listed yet, log out and back in once, or run
`update-desktop-database ~/.local/share/applications`.
Full details and troubleshooting: [docs/INSTALL.md](docs/INSTALL.md).

### Accounts

No login is required on the local machine: TraceLens opens directly as the
local administrator. Optional API keys (Have I Been Pwned, GitHub) are
configured inside the app under **Integrations**. A sample workspace whose
records are all marked `SAMPLE DATA` is ready to explore right after install.

## Development

```bash
# backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
TRACLENS_DEMO_MODE=true uvicorn app.main:app --reload --port 8765

# frontend
cd frontend
npm install
npm run dev          # vite dev server on :5173, proxies /api to :8765

# tests (offline, mocked sources)
cd backend && python -m pytest -q
```

## Docker

```bash
cp .env.example .env   # set TRACLENS_SECRET_KEY
docker compose up --build
# http://localhost:8765
```

## Security posture

Read [docs/SECURITY.md](docs/SECURITY.md) before deploying beyond localhost:
SSRF guard details, scope enforcement, secret handling, rate limits, audit
logging and production hardening checklist.

## Responsible use

TraceLens is authorized-use software. Run assessments only against assets you
own or have documented authorization to assess. Third-party assessments
require a documented authorization record reference. The platform blocks
private networks, loopback and cloud-metadata endpoints for every outbound
request, and never tests, validates or displays credentials.
