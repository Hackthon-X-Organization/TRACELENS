# TraceLens Frontend Design Spec

Visual reference: `/home/z/my-project/upload/TraceLens Cybersecurity Dashboard.png` (READ THIS IMAGE FIRST).
The UI must match this reference closely: professional dark SOC platform, NOT a neon terminal.

## Design tokens (Tailwind extend)

- `bg-base`     #030B18  (page background, deep navy)
- `bg-panel`    #0A1424  (cards; subtle vertical gradient to #0C1830)
- `bg-panel2`   #0D1B2E  (nested surfaces / table rows)
- `border`      #16283F  (1px card borders, slight blue tint); hover #1E3A5C
- `accent`      #22D3EE  (cyan)  `accent2` #2563EB (electric blue)  `teal` #14B8A6
- gradient for primary buttons/active nav: `from-[#2563EB] to-[#22D3EE]` (subtle, low contrast)
- text: primary #E6EDF7, secondary #8CA3C3, muted #5A7195
- severity: critical #EF4444, high #F97316, medium #F59E0B, low #22C55E, info #64748B
- success #22C55E, warning #F59E0B, danger #EF4444
- font: Inter, fallback system-ui (no external font CDN); mono for numbers: ui-monospace
- cards: rounded-xl, border 1px, soft shadow `0 8px 30px rgba(0,0,0,.35)`
- tables: header row text-secondary uppercase text-xs tracking-wide, row hover bg-white/[0.03]
- badges: pill, severity colored at 15% opacity bg + solid colored text + 1px colored border
- page background may include a faint dotted world-map pattern (CSS radial-gradient dots, opacity ~0.04)
- subtle transitions 150-200ms; focus rings cyan

## Shell (DashboardLayout)

- Left sidebar fixed 240px, bg #050D1C, logo row: TraceLens icon (lens/target SVG, cyan-teal) + "TraceLens" wordmark
- Nav groups with the EXACT 15 items and lucide icons:
  Overview(LayoutDashboard), New Assessment(Crosshair/Target), Username Intelligence(UserSearch),
  Email Exposure(MailWarning), Domain Intelligence(Globe), Repository Exposure(Github/Code2),
  Digital Footprint(Fingerprint), Attack Surface Graph(Network/Share2), Risk Findings(AlertTriangle),
  Remediation Center(Wrench/ShieldCheck), Monitoring(Radar/Activity), Reports(FileText),
  Audit Logs(ScrollText), Integrations(Plug/Blocks), Settings(Settings/SlidersHorizontal)
- Active item: gradient pill + left cyan accent bar; collapsible on < lg screens (hamburger)
- Sidebar footer: avatar circle (initials), user full name, role caption
- Topbar: page title + subtitle; right side: workspace selector, notification bell w/ count, theme stays dark
- Routes: /overview /assessments/new /username /email /domain /repository /footprint /graph /findings /remediation /monitoring /reports /audit /integrations /settings (no /login or /register - desktop app, see below)
- Auth: no login screen; on boot the UI calls POST /auth/auto-session (loopback-only) and stores the JWT in localStorage; axios interceptor transparently renews the session on a 401 and replays the request
- React Query NOT required; simple axios + useState/useEffect + small hooks are fine

## Pages (match reference image)

1. **Overview** — hero row: "Welcome back, {first name}!" + "Here's your security exposure overview." + "Last 30 days" select.
   4 stat cards: Total Assessments (blue clipboard icon), Critical Findings (red triangle icon), High Risk (orange !), Exposure Score (shield, value "68 / 100"); each with small delta caption.
   Row 2: Risk Distribution donut (Recharts PieChart, center label "68 Score", legend Critical/High/Medium/Low with %), Recent Activity card (icon dot + title + relative time).
   Row 3: Top Exposure Categories (horizontal bars: Credentials/Infrastructure/Repositories/Accounts with %), Risk Trend (Last 30 Days) Recharts AreaChart with cyan line + glow, y 0-100, ends with last-score pill.
   Data: GET /dashboard/overview. Empty state friendly.

2. **New Assessment** — 4-step stepper header: Define Scope -> Select Modules -> Scanning -> Review Results (numbered circles, checkmarks when done, pulsing ring on active).
   Step 1 form: name, client/org, assessment type radio (Personal self-audit / Organization-owned / Authorized third-party — third-party requires Document ref field), workspace select, scope targets (tags input, Enter to add), module checkboxes (5 modules with descriptions), excluded targets, scope description, start/expiration dates, notes, authorization checkbox + document_ref + authorization notes, optional "Load authorization JSON" file input parsing the scope JSON example from the README.
   Step 2: module selection summary + "Launch assessment" (POST /assessments). Step 3: progress panel like reference: Assessment Details card (Name/Client/Scope/Started + Running badge), Current Module card (icon + name + description + waveform line), circular progress % (svg ring), Elapsed Time / Findings Found / Assets Scanned stats row (poll GET /assessments/{id}/status every 2s), "View Live Log" opens modal listing job summaries.
   Step 4: results review: findings table + risk score card + per-module summary cards + buttons "Open Remediation Center".
   Also below: "Recent assessments" list (GET /assessments) with status badges and risk scores.

3. **Username Intelligence** — input + assessment select (required dropdown of assessments, default latest), Run check -> poll job -> results grid of platform cards: platform icon, username, Profile URL (link), status badge (Confirmed public profile / Possible match / Not found / Unavailable / Verification required), confidence bar, bio snippet, "Last checked" + source attribution. Callout card: "Identical usernames do not prove the same person."

4. **Email Exposure** — email input (masked display of results), run -> breach timeline table: Breach Name, Breach Date, Exposed Data Classes (chips), Source; severity + confidence; if integration unconfigured show amber "HIBP API key required — configure in Integrations" panel. Right column: Account Security Checklist (password reset, MFA, password manager) static recommendations. NEVER render password fields.

5. **Domain Intelligence** — domain input + run -> sections: DNS Records table (Type/Name/Value), Email Security (SPF/DMARC/DKIM status chips), Registration (RDAP: registrar, dates), Certificate card (issuer, expiry days + progress), Subdomains list w/ source, Technology fingerprints chips, Security Checks list (each with severity badge + recommendation). Poll job while running.

6. **Repository Exposure** — target `owner/repo` input + run -> repo summary card (stars, language, visibility) + detections table: File path, Category, Line ref, Confidence, Masked snippet (never full secret), Source URL link, Actions (Create remediation task). FP review: "Mark as false positive" button opens reason modal (PATCH /findings).

7. **Digital Footprint** — identifier input (username or domain) + run -> categorized exposure panels: Professional / Contact / Account / Repository / Infrastructure / General — each listing items with evidence links and confidence. Cross-platform reuse indicator banner.

8. **Attack Surface Graph** — reference panel 3. ReactFlow graph: custom node component = circle with type icon + glow ring colored by severity, label + type caption below. Edges: solid cyan for confirmed, dashed for inferred. Right "Node Details" panel (asset label, type, High Risk badge, key facts from meta, Risk Score x/100, View Details button -> findings filtered). Top-right: Export (html-to-image png), Graph/Table toggle (table = asset list), search box filters nodes. Legend card: Organization blue, Domain cyan, Repository purple, Email green, Subdomain teal. Zoom/fit controls.

9. **Risk Findings** — filter bar (severity multi-select chips, status select, category select, search) + table: Finding, Severity badge, Category, Confidence, Status select (inline PATCH), Detected date, Actions (View detail drawer/modal with description/impact/evidence/source/remediation; MITRE mapping list from /mitre/map). Counts row on top.

10. **Remediation Center** — reference panel 4. Tabs: Open (n) / In Progress (n) / Resolved (n) / Accepted Risk (n) — counts from findings statuses; table: Finding, Severity, Status, Assigned To, Due Date, Actions(View). Right card "Generate Report" + "Generate PDF" button (POST /reports/generate + download). Assign modal: assignee select (GET /users), priority, due date, notes -> POST /remediation. Verify button (POST /remediation/{id}/verify) -> green toast "Remediation Verified! The exposure has been confirmed as resolved." exactly like reference. Toast system: simple context-based stack.

11. **Monitoring** — schedule cards list (assessment, interval select, active toggle, next/last run) + "New schedule" modal. History table: Previous date, Current date, New findings, Resolved, Unchanged, Risk movement (arrow + delta, green/red). GET /monitoring/history.

12. **Reports** — Generate card (assessment select, format radio PDF/HTML/JSON, title) + reports table (title, format badge, assessment, generated at, Download button GET /reports/{id}/download).

13. **Audit Logs** — admin/auditor only (show 403 panel otherwise). Filter by action + user; table: Time, User, Action (mono chip), Assessment, Target, Result badge, IP. Pagination.

14. **Integrations** — cards grid: HIBP, GitHub, Certificate Transparency (crt.sh), RDAP, DNS, MITRE ATT&CK, SIEM Export. Each: icon, description, status dot (configured/healthy/error), fields (api key password input w/ save -> PUT), Enable toggle, Health check button -> latency + status, docs link.

15. **Settings** — profile (name, change password), Risk Weights editor (5 sliders summing to 100%, save -> PUT, methodology v1.0 notice), Workspaces manager (list + create), Danger zone: reseed demo data button.

**No login (desktop mode)**: boot shows a spinner while POST /auth/auto-session silently signs in to the local server; on success the Overview page renders directly. If the local service is unreachable, a centered card on navy bg with logo explains that the background service is not running and offers a Retry button.

## Quality bar
- TypeScript strict, no `any` leaks in page code (types/ folder mirrors API contract)
- Loading skeletons/spinners; error banners with retry; empty states with icon + helper text
- Responsive: sidebar collapses, cards stack, tables scroll horizontally
- All files in frontend/src per project structure; pages in src/pages, shared widgets in src/components, api client in src/services/api.ts, types in src/types, AuthContext in src/context
