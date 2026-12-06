"""Branded report generation (PDF via ReportLab, HTML via Jinja2, JSON for SIEM).

Design rules:
- Helvetica family only; plain ASCII (hyphens instead of bullets/dashes).
- No external images: the logo is drawn with reportlab graphics shapes.
- Demo-labelled findings trigger a visible "DEMONSTRATION DATA" notice on the
  cover and in every page header/footer.
- Never includes plaintext secrets: finding evidence already arrives masked.
"""
from __future__ import annotations

import html as html_module
from datetime import datetime, timezone

from jinja2 import Template
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.graphics.shapes import Drawing, Circle, String
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageTemplate,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PRODUCT_NAME = "TraceLens"
REPORT_TITLE = "TraceLens - Authorized OSINT & Digital Exposure Intelligence"
TAGLINE = "Discover. Correlate. Assess. Remediate."
METHODOLOGY_VERSION = "1.0"
DEMO_NOTICE = "DEMONSTRATION DATA - SAMPLE FINDINGS INCLUDED"
DISCLAIMER = (
    "Exposure indicators in this report are defensive OSINT observations. They are NOT "
    "proof that a compromise, attack or breach occurred. Verification is required before "
    "any action. Secrets and credentials are always masked and never tested."
)

BRAND_DARK = colors.HexColor("#0A1424")
BRAND_CYAN = colors.HexColor("#22D3EE")
BRAND_BLUE = colors.HexColor("#2563EB")
BRAND_TEXT = colors.HexColor("#111827")
BRAND_MUTED = colors.HexColor("#4B5563")
SEVERITY_COLORS = {
    "critical": colors.HexColor("#EF4444"),
    "high": colors.HexColor("#F97316"),
    "medium": colors.HexColor("#F59E0B"),
    "low": colors.HexColor("#22C55E"),
    "info": colors.HexColor("#64748B"),
}


def _esc(value) -> str:
    """Escape a value for ReportLab mini-HTML paragraphs (plain ASCII out)."""
    text = str(value if value is not None else "")
    replacements = {
        "&": "&amp;", "<": "&lt;", ">": "&gt;",
        "\u2013": "-", "\u2014": "-", "\u2018": "'", "\u2019": "'",
        "\u201c": '"', "\u201d": '"', "\u2022": "-", "\u00a0": " ",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def _short_id(full_id: str) -> str:
    return (full_id or "")[:8].upper()


def _fmt_date(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M UTC")
    return str(value)


def _risk_score(risk: dict) -> float:
    return float((risk or {}).get("score") or 0)


def _has_demo(findings) -> bool:
    return any(getattr(f, "is_demo", False) for f in findings)


def _counts(findings) -> dict:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    for f in findings:
        sev = getattr(f, "severity", "info")
        if sev in counts:
            counts[sev] += 1
    return counts


def _logo_drawing(width: float = 60, height: float = 60) -> Drawing:
    """Simple lens/rings logo drawn with shapes (no external images)."""
    d = Drawing(width, height)
    cx, cy = width / 2, height / 2
    d.add(Circle(cx, cy, width * 0.46, strokeColor=BRAND_BLUE, strokeWidth=2.2, fillColor=None))
    d.add(Circle(cx, cy, width * 0.30, strokeColor=BRAND_CYAN, strokeWidth=2.0, fillColor=None))
    d.add(Circle(cx, cy, width * 0.14, fillColor=BRAND_CYAN, strokeColor=None))
    d.add(String(cx, cy - width * 0.02, "TL", fontName="Helvetica-Bold",
                 fontSize=width * 0.16, fillColor=BRAND_DARK, textAnchor="middle"))
    return d


# --------------------------------------------------------------------------- PDF


def generate_pdf(assessment, findings, risk, scope, authorization, remediation_tasks, out_path) -> None:
    styles = getSampleStyleSheet()
    base = styles["Normal"]
    base.fontName = "Helvetica"
    base.fontSize = 9.5
    base.leading = 13
    base.textColor = BRAND_TEXT

    h1 = ParagraphStyle("H1", parent=base, fontName="Helvetica-Bold", fontSize=17,
                        leading=21, textColor=BRAND_DARK, spaceBefore=6, spaceAfter=6)
    h2 = ParagraphStyle("H2", parent=base, fontName="Helvetica-Bold", fontSize=13,
                        leading=17, textColor=BRAND_DARK, spaceBefore=12, spaceAfter=5)
    small = ParagraphStyle("Small", parent=base, fontSize=8, leading=11,
                           textColor=BRAND_MUTED)
    cell = ParagraphStyle("Cell", parent=base, fontSize=8, leading=10.5)
    cell_bold = ParagraphStyle("CellBold", parent=cell, fontName="Helvetica-Bold")

    story = []

    # --- cover --------------------------------------------------------------
    logo_table = Table([[_logo_drawing(70, 70)]], colWidths=[90])
    logo_table.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(Spacer(1, 8))
    story.append(logo_table)
    story.append(Spacer(1, 10))
    story.append(Paragraph(_esc(REPORT_TITLE), ParagraphStyle(
        "CoverTitle", parent=h1, fontSize=20, leading=25, alignment=TA_CENTER)))
    story.append(Paragraph(_esc(TAGLINE), ParagraphStyle(
        "Tagline", parent=base, fontSize=11, leading=15, alignment=TA_CENTER,
        textColor=BRAND_MUTED)))
    story.append(Spacer(1, 18))

    meta_rows = [
        ["Assessment", getattr(assessment, "name", "")],
        ["Client organization", getattr(assessment, "client_org", "") or "-"],
        ["Assessment type", getattr(assessment, "assessment_type", "")],
        ["Status", getattr(assessment, "status", "")],
        ["Generated at", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")],
        ["Findings included", str(len(findings))],
        ["Exposure score", f"{_risk_score(risk):.1f} / 100 ({(risk or {}).get('classification', 'Low')})"],
        ["Methodology", f"v{METHODOLOGY_VERSION}"],
    ]
    meta_table = Table([[Paragraph(_esc(k), cell_bold), Paragraph(_esc(v), cell)] for k, v in meta_rows],
                       colWidths=[45 * mm, 110 * mm])
    meta_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 14))

    if _has_demo(findings):
        demo_tbl = Table([[Paragraph(_esc(DEMO_NOTICE), ParagraphStyle(
            "Demo", parent=cell_bold, fontSize=11, leading=15, alignment=TA_CENTER,
            textColor=colors.white))]], colWidths=[155 * mm])
        demo_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#B45309")),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(demo_tbl)
        story.append(Spacer(1, 14))

    story.append(Paragraph(_esc(DISCLAIMER), small))
    story.append(Spacer(1, 6))

    # --- executive summary -----------------------------------------------------
    counts = _counts(findings)
    story.append(Paragraph("1. Executive Summary", h2))
    active = [f for f in findings if getattr(f, "status", "") not in ("false_positive", "remediated", "accepted_risk")]
    summary_text = (
        f"This report covers the authorized assessment '{getattr(assessment, 'name', '')}' for "
        f"{getattr(assessment, 'client_org', '') or 'the client'}. The scan collected "
        f"{len(findings)} finding(s) in total, of which {len(active)} remain active after triage. "
        f"Severity breakdown: {counts['critical']} critical, {counts['high']} high, "
        f"{counts['medium']} medium, {counts['low']} low, {counts['info']} info. "
        f"The overall weighted exposure score is {_risk_score(risk):.1f} out of 100 "
        f"({(risk or {}).get('classification', 'Low')}), computed with methodology v{METHODOLOGY_VERSION}. "
        "All indicators are exposure observations from public sources only; none of them proves a compromise."
    )
    story.append(Paragraph(_esc(summary_text), base))

    # --- technical findings ----------------------------------------------------
    story.append(Paragraph("2. Technical Findings", h2))
    if not findings:
        story.append(Paragraph("No findings were recorded for this assessment.", base))
    for idx, f in enumerate(findings, start=1):
        sev = getattr(f, "severity", "info")
        color = SEVERITY_COLORS.get(sev, colors.HexColor("#64748B"))
        head_style = ParagraphStyle(f"FH{idx}", parent=cell_bold, fontSize=9.5, leading=13)
        header = [
            Paragraph(f"{_short_id(getattr(f, 'id', ''))} - {_esc(f.title)}", head_style),
            Paragraph(f"<b>{_esc(sev.upper())}</b>",
                      ParagraphStyle(f"FS{idx}", parent=cell, textColor=color)),
        ]
        rows = [
            header,
            [Paragraph("<b>Confidence / Category</b>", cell),
             Paragraph(f"{getattr(f, 'confidence', 0)}% - {_esc(getattr(f, 'category', ''))} "
                       f"(module: {_esc(getattr(f, 'module', ''))}, status: {_esc(getattr(f, 'status', ''))})", cell)],
            [Paragraph("<b>Description</b>", cell),
             Paragraph(_esc(getattr(f, "description", ""))[:800], cell)],
            [Paragraph("<b>Evidence summary</b>", cell),
             Paragraph(_esc(getattr(f, "evidence_summary", ""))[:500] or "-", cell)],
            [Paragraph("<b>Source</b>", cell),
             Paragraph(_esc(getattr(f, "source_url", "")) or "-", cell)],
            [Paragraph("<b>Detected</b>", cell),
             Paragraph(_esc(_fmt_date(getattr(f, "detection_date", None))), cell)],
            [Paragraph("<b>Impact</b>", cell),
             Paragraph(_esc(getattr(f, "impact", ""))[:500] or "-", cell)],
            [Paragraph("<b>Remediation steps</b>", cell),
             Paragraph(_esc(getattr(f, "remediation_recommendation", ""))[:600] or "-", cell)],
        ]
        if getattr(f, "is_demo", False):
            rows.append([Paragraph("<b>Note</b>", cell),
                         Paragraph(_esc("Demonstration data - sample finding (is_demo=true)."), cell)])
        tbl = Table(rows, colWidths=[38 * mm, 117 * mm])
        tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2F7")),
            ("SPAN", (0, 0), (-1, 0)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(KeepTogether([tbl, Spacer(1, 8)]))

    # --- risk analysis -----------------------------------------------------------
    story.append(Paragraph("3. Risk Analysis", h2))
    score = _risk_score(risk)
    breakdown = (risk or {}).get("breakdown") or {}
    risk_rows = [[Paragraph("<b>Category</b>", cell_bold),
                  Paragraph("<b>Weight</b>", cell_bold),
                  Paragraph("<b>Category score</b>", cell_bold),
                  Paragraph("<b>Contribution</b>", cell_bold),
                  Paragraph("<b>Active findings</b>", cell_bold)]]
    for cat, info in breakdown.items():
        risk_rows.append([
            Paragraph(_esc(info.get("label", cat)), cell),
            Paragraph(f"{float(info.get('weight', 0)) * 100:.0f}%", cell),
            Paragraph(f"{info.get('category_score', 0):.1f}", cell),
            Paragraph(f"{info.get('weighted_contribution', 0):.1f} pts", cell),
            Paragraph(str(info.get("active_findings", 0)), cell),
        ])
    risk_tbl = Table(risk_rows, colWidths=[62 * mm, 20 * mm, 26 * mm, 26 * mm, 21 * mm])
    risk_tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2F7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(risk_tbl)
    story.append(Spacer(1, 6))
    explanation = (risk or {}).get("explanation") or [
        f"The weighted exposure score is {score:.1f} / 100 "
        f"({(risk or {}).get('classification', 'Low')}).",
    ]
    for line in explanation:
        story.append(Paragraph("- " + _esc(line), base))

    # --- remediation plan ----------------------------------------------------------
    story.append(Paragraph("4. Remediation Plan", h2))
    if not remediation_tasks:
        story.append(Paragraph("No remediation tasks have been created yet.", base))
    else:
        rem_rows = [[Paragraph("<b>Priority</b>", cell_bold),
                     Paragraph("<b>Finding</b>", cell_bold),
                     Paragraph("<b>Status</b>", cell_bold),
                     Paragraph("<b>Verification</b>", cell_bold),
                     Paragraph("<b>Due</b>", cell_bold),
                     Paragraph("<b>Notes</b>", cell_bold)]]
        for t in remediation_tasks:
            f = next((x for x in findings if getattr(x, "id", "") == getattr(t, "finding_id", "")), None)
            rem_rows.append([
                Paragraph(_esc(getattr(t, "priority", "")), cell),
                Paragraph(_esc(getattr(f, "title", "-") if f else "-")[:120], cell),
                Paragraph(_esc(getattr(t, "status", "")), cell),
                Paragraph(_esc(getattr(t, "verification_status", "")), cell),
                Paragraph(_esc(_fmt_date(getattr(t, "due_date", None))), cell),
                Paragraph(_esc(getattr(t, "notes", ""))[:250], cell),
            ])
        rem_tbl = Table(rem_rows, colWidths=[16 * mm, 55 * mm, 20 * mm, 22 * mm, 18 * mm, 24 * mm])
        rem_tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2F7")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(rem_tbl)

    # --- appendix ---------------------------------------------------------------------
    story.append(Paragraph("5. Appendix", h2))

    story.append(Paragraph("5.1 Authorized scope", ParagraphStyle("H3", parent=h2, fontSize=11, spaceBefore=8)))
    scope_targets = ", ".join(getattr(scope, "targets", None) or []) or "-"
    allowed_modules = ", ".join(getattr(scope, "allowed_modules", None) or []) or "-"
    excluded = ", ".join(getattr(scope, "excluded_targets", None) or []) or "none"
    scope_lines = [
        f"In-scope targets: {_esc(scope_targets)}",
        f"Allowed modules: {_esc(allowed_modules)}",
        f"Excluded targets: {_esc(excluded)}",
        f"Scope description: {_esc(getattr(scope, 'scope_description', '') or '-')}",
        f"Validity: {_esc(_fmt_date(getattr(scope, 'start_date', None)))} to "
        f"{_esc(_fmt_date(getattr(scope, 'expiration_date', None)))}",
    ]
    for line in scope_lines:
        story.append(Paragraph("- " + line, base))

    if authorization is not None:
        story.append(Paragraph("5.2 Authorization record", ParagraphStyle("H3b", parent=h2, fontSize=11, spaceBefore=8)))
        auth_lines = [
            f"Authorization type: {_esc(getattr(authorization, 'authorization_type', ''))}",
            f"Document reference: {_esc(getattr(authorization, 'document_ref', '') or '-')}",
            f"Confirmed by: {_esc(getattr(authorization, 'confirmed_by', '') or '-')} at "
            f"{_esc(_fmt_date(getattr(authorization, 'confirmed_at', None)))}",
            f"Expires: {_esc(_fmt_date(getattr(authorization, 'expires_at', None)))}",
        ]
        for line in auth_lines:
            story.append(Paragraph("- " + line, base))

    story.append(Paragraph("5.3 Methodology", ParagraphStyle("H3c", parent=h2, fontSize=11, spaceBefore=8)))
    story.append(Paragraph(
        "TraceLens methodology v1.0 uses passive, defense-oriented OSINT: public DNS records, "
        "certificate transparency logs, RDAP registration data, official platform APIs (GitHub, "
        "Reddit, HackerNews, GitLab), the Have I Been Pwned breach registry and public GitHub "
        "repository content. The exposure score is a weighted sum of category scores; each category "
        "score follows the highest active finding severity scaled by evidence confidence. No "
        "intrusive testing is performed: no logins, no credential testing, no exploit attempts.", base))
    story.append(Paragraph(
        "Limitations: results reflect only what public sources returned at scan time; sources may "
        "rate-limit, change or disappear. Absence of findings is not proof of absence of exposure. "
        "Username correlations require verification; identical usernames do not prove the same person. "
        "Exposure indicators are not proof of compromise.", base))
    story.append(Paragraph(_esc(DISCLAIMER), small))

    demo = _has_demo(findings)

    def _on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(BRAND_MUTED)
        canvas.drawString(15 * mm, A4[1] - 10 * mm, PRODUCT_NAME + " - Authorized OSINT & Digital Exposure Intelligence")
        canvas.drawRightString(A4[0] - 15 * mm, A4[1] - 10 * mm, f"Page {doc.page}")
        canvas.drawString(15 * mm, 10 * mm,
                          f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} - "
                          "Confidential - authorized use only")
        if demo:
            canvas.setFillColor(colors.HexColor("#B45309"))
            canvas.setFont("Helvetica-Bold", 7.5)
            canvas.drawCentredString(A4[0] / 2, 10 * mm, DEMO_NOTICE)
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title=REPORT_TITLE, author=PRODUCT_NAME,
    )
    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)


# --------------------------------------------------------------------------- HTML

_HTML_TEMPLATE = Template("""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{{ title }}</title>
<style>
  body { font-family: 'Segoe UI', Arial, Helvetica, sans-serif; background: #f3f5f9; color: #111827; margin: 0; }
  .page { max-width: 900px; margin: 24px auto; background: #ffffff; border: 1px solid #d8dee9; border-radius: 10px; padding: 40px 48px; }
  .cover { background: linear-gradient(160deg, #0a1424, #0d1b2e); color: #e6edf7; border-radius: 10px; padding: 36px 40px; margin-bottom: 28px; }
  .cover h1 { margin: 12px 0 4px; font-size: 26px; }
  .cover .tagline { color: #22d3ee; font-size: 14px; letter-spacing: 1px; }
  .cover table { margin-top: 20px; border-collapse: collapse; width: 100%; }
  .cover td { padding: 6px 10px; font-size: 13px; border-bottom: 1px solid #16283f; }
  .cover td.k { color: #8ca3c3; width: 220px; }
  .logo { width: 64px; height: 64px; border-radius: 50%; border: 3px solid #2563eb; display: flex; align-items: center; justify-content: center; position: relative; }
  .logo::before { content: ""; width: 36px; height: 36px; border: 3px solid #22d3ee; border-radius: 50%; position: absolute; }
  .logo::after { content: ""; width: 14px; height: 14px; background: #22d3ee; border-radius: 50%; position: absolute; }
  .demo-banner { background: #b45309; color: #fff; text-align: center; padding: 10px; border-radius: 6px; font-weight: 700; letter-spacing: 1px; margin: 18px 0; }
  h2 { border-bottom: 2px solid #e5e9f2; padding-bottom: 6px; margin-top: 34px; font-size: 19px; color: #0a1424; }
  h3 { color: #0a1424; margin-bottom: 6px; }
  table.data { border-collapse: collapse; width: 100%; margin: 10px 0; font-size: 13px; }
  table.data th { background: #eef2f7; text-align: left; padding: 7px 9px; border: 1px solid #d8dee9; }
  table.data td { border: 1px solid #d8dee9; padding: 7px 9px; vertical-align: top; }
  .finding { border: 1px solid #d8dee9; border-radius: 8px; margin: 14px 0; overflow: hidden; }
  .finding .head { padding: 10px 14px; background: #eef2f7; display: flex; justify-content: space-between; gap: 12px; }
  .finding .body { padding: 10px 14px; }
  .finding dl { display: grid; grid-template-columns: 160px 1fr; row-gap: 6px; font-size: 13px; margin: 0; }
  .finding dt { font-weight: 600; color: #4b5563; }
  .finding dd { margin: 0; }
  .badge { padding: 2px 10px; border-radius: 999px; font-size: 11px; font-weight: 700; text-transform: uppercase; color: #fff; }
  .sev-critical { background: #ef4444; } .sev-high { background: #f97316; }
  .sev-medium { background: #f59e0b; } .sev-low { background: #22c55e; } .sev-info { background: #64748b; }
  .muted { color: #4b5563; font-size: 12px; }
  ul { padding-left: 18px; } li { margin: 4px 0; font-size: 13.5px; }
  .disclaimer { font-size: 11.5px; color: #4b5563; border-top: 1px solid #d8dee9; margin-top: 30px; padding-top: 12px; }
</style>
</head>
<body>
<div class="page">
  <div class="cover">
    <div class="logo"></div>
    <h1>{{ title }}</h1>
    <div class="tagline">{{ tagline }}</div>
    <table>
      <tr><td class="k">Assessment</td><td>{{ assessment.name }}</td></tr>
      <tr><td class="k">Client organization</td><td>{{ assessment.client_org or '-' }}</td></tr>
      <tr><td class="k">Assessment type</td><td>{{ assessment.assessment_type }}</td></tr>
      <tr><td class="k">Status</td><td>{{ assessment.status }}</td></tr>
      <tr><td class="k">Generated at</td><td>{{ generated_at }}</td></tr>
      <tr><td class="k">Findings included</td><td>{{ finding_count }}</td></tr>
      <tr><td class="k">Exposure score</td><td>{{ '%.1f'|format(score) }} / 100 ({{ risk_classification }})</td></tr>
      <tr><td class="k">Methodology</td><td>v{{ methodology_version }}</td></tr>
    </table>
    {% if is_demo %}<div class="demo-banner">{{ demo_notice }}</div>{% endif %}
    <div class="muted" style="color:#8ca3c3;margin-top:14px">{{ disclaimer }}</div>
  </div>

  <h2>1. Executive Summary</h2>
  <p>{{ executive_summary }}</p>

  <h2>2. Technical Findings</h2>
  {% if not findings %}<p>No findings were recorded for this assessment.</p>{% endif %}
  {% for f in findings %}
  <div class="finding">
    <div class="head">
      <div><b>{{ f.short_id }}</b> - {{ f.title }}</div>
      <span class="badge sev-{{ f.severity }}">{{ f.severity }}</span>
    </div>
    <div class="body">
      <dl>
        <dt>Confidence / Category</dt><dd>{{ f.confidence }}% - {{ f.category }} (module: {{ f.module }}, status: {{ f.status }})</dd>
        <dt>Description</dt><dd>{{ f.description }}</dd>
        <dt>Evidence summary</dt><dd>{{ f.evidence_summary or '-' }}</dd>
        <dt>Source</dt><dd>{{ f.source_url or '-' }}</dd>
        <dt>Detected</dt><dd>{{ f.detection_date }}</dd>
        <dt>Impact</dt><dd>{{ f.impact or '-' }}</dd>
        <dt>Remediation steps</dt><dd>{{ f.remediation }}</dd>
        {% if f.is_demo %}<dt>Note</dt><dd>Demonstration data - sample finding (is_demo=true).</dd>{% endif %}
      </dl>
    </div>
  </div>
  {% endfor %}

  <h2>3. Risk Analysis</h2>
  <table class="data">
    <tr><th>Category</th><th>Weight</th><th>Category score</th><th>Contribution</th><th>Active findings</th></tr>
    {% for b in breakdown %}
    <tr><td>{{ b.label }}</td><td>{{ b.weight_pct }}%</td><td>{{ b.category_score }}</td><td>{{ b.contribution }} pts</td><td>{{ b.active }}</td></tr>
    {% endfor %}
  </table>
  <ul>{% for line in explanation %}<li>{{ line }}</li>{% endfor %}</ul>

  <h2>4. Remediation Plan</h2>
  {% if not tasks %}<p>No remediation tasks have been created yet.</p>{% else %}
  <table class="data">
    <tr><th>Priority</th><th>Finding</th><th>Status</th><th>Verification</th><th>Due</th><th>Notes</th></tr>
    {% for t in tasks %}
    <tr><td>{{ t.priority }}</td><td>{{ t.finding_title }}</td><td>{{ t.status }}</td><td>{{ t.verification_status }}</td><td>{{ t.due_date }}</td><td>{{ t.notes }}</td></tr>
    {% endfor %}
  </table>
  {% endif %}

  <h2>5. Appendix</h2>
  <h3>5.1 Authorized scope</h3>
  <ul>
    <li>In-scope targets: {{ scope.targets }}</li>
    <li>Allowed modules: {{ scope.allowed_modules }}</li>
    <li>Excluded targets: {{ scope.excluded }}</li>
    <li>Scope description: {{ scope.description }}</li>
    <li>Validity: {{ scope.start_date }} to {{ scope.expiration_date }}</li>
  </ul>
  {% if authorization %}
  <h3>5.2 Authorization record</h3>
  <ul>
    <li>Authorization type: {{ authorization.authorization_type }}</li>
    <li>Document reference: {{ authorization.document_ref }}</li>
    <li>Confirmed by: {{ authorization.confirmed_by }} at {{ authorization.confirmed_at }}</li>
    <li>Expires: {{ authorization.expires_at }}</li>
  </ul>
  {% endif %}
  <h3>5.3 Methodology</h3>
  <p>{{ methodology_text }}</p>
  <p>{{ limitations_text }}</p>
  <div class="disclaimer">{{ disclaimer }}</div>
</div>
</body>
</html>
""")


def generate_html(assessment, findings, risk, scope, authorization, remediation_tasks) -> str:
    counts = _counts(findings)
    active = [f for f in findings if getattr(f, "status", "") not in ("false_positive", "remediated", "accepted_risk")]
    executive_summary = (
        f"This report covers the authorized assessment '{getattr(assessment, 'name', '')}' for "
        f"{getattr(assessment, 'client_org', '') or 'the client'}. The scan collected "
        f"{len(findings)} finding(s) in total, of which {len(active)} remain active after triage. "
        f"Severity breakdown: {counts['critical']} critical, {counts['high']} high, "
        f"{counts['medium']} medium, {counts['low']} low, {counts['info']} info. "
        f"The overall weighted exposure score is {_risk_score(risk):.1f} out of 100 "
        f"({(risk or {}).get('classification', 'Low')}), computed with methodology v{METHODOLOGY_VERSION}. "
        "All indicators are exposure observations from public sources only; none of them proves a compromise."
    )
    breakdown_rows = []
    for cat, info in ((risk or {}).get("breakdown") or {}).items():
        breakdown_rows.append({
            "label": info.get("label", cat),
            "weight_pct": round(float(info.get("weight", 0)) * 100),
            "category_score": info.get("category_score", 0),
            "contribution": info.get("weighted_contribution", 0),
            "active": info.get("active_findings", 0),
        })

    def h(value) -> str:
        return html_module.escape(str(value if value is not None else ""))

    findings_view = []
    for f in findings:
        findings_view.append({
            "short_id": h(_short_id(getattr(f, "id", ""))),
            "title": h(f.title),
            "severity": h(getattr(f, "severity", "info")),
            "confidence": getattr(f, "confidence", 0),
            "category": h(getattr(f, "category", "")),
            "module": h(getattr(f, "module", "")),
            "status": h(getattr(f, "status", "")),
            "description": h(getattr(f, "description", ""))[:800],
            "evidence_summary": h(getattr(f, "evidence_summary", ""))[:500],
            "source_url": h(getattr(f, "source_url", "")),
            "detection_date": h(_fmt_date(getattr(f, "detection_date", None))),
            "impact": h(getattr(f, "impact", ""))[:500],
            "remediation": h(getattr(f, "remediation_recommendation", ""))[:600],
            "is_demo": bool(getattr(f, "is_demo", False)),
        })

    finding_by_id = {f.id: f for f in findings if getattr(f, "id", None)}
    tasks_view = []
    for t in remediation_tasks:
        f = finding_by_id.get(getattr(t, "finding_id", None))
        tasks_view.append({
            "priority": h(getattr(t, "priority", "")),
            "finding_title": h(getattr(f, "title", "-") if f else "-")[:120],
            "status": h(getattr(t, "status", "")),
            "verification_status": h(getattr(t, "verification_status", "")),
            "due_date": h(_fmt_date(getattr(t, "due_date", None))),
            "notes": h(getattr(t, "notes", ""))[:250],
        })

    auth_view = None
    if authorization is not None:
        auth_view = {
            "authorization_type": h(getattr(authorization, "authorization_type", "")),
            "document_ref": h(getattr(authorization, "document_ref", "") or "-"),
            "confirmed_by": h(getattr(authorization, "confirmed_by", "") or "-"),
            "confirmed_at": h(_fmt_date(getattr(authorization, "confirmed_at", None))),
            "expires_at": h(_fmt_date(getattr(authorization, "expires_at", None))),
        }

    return _HTML_TEMPLATE.render(
        title=REPORT_TITLE,
        tagline=TAGLINE,
        assessment={
            "name": h(getattr(assessment, "name", "")),
            "client_org": h(getattr(assessment, "client_org", "")),
            "assessment_type": h(getattr(assessment, "assessment_type", "")),
            "status": h(getattr(assessment, "status", "")),
        },
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        finding_count=len(findings),
        score=_risk_score(risk),
        risk_classification=h((risk or {}).get("classification", "Low")),
        methodology_version=METHODOLOGY_VERSION,
        is_demo=_has_demo(findings),
        demo_notice=DEMO_NOTICE,
        disclaimer=DISCLAIMER,
        executive_summary=executive_summary,
        findings=findings_view,
        breakdown=breakdown_rows,
        explanation=[h(line) for line in ((risk or {}).get("explanation") or [])],
        tasks=tasks_view,
        scope={
            "targets": h(", ".join(getattr(scope, "targets", None) or []) or "-"),
            "allowed_modules": h(", ".join(getattr(scope, "allowed_modules", None) or []) or "-"),
            "excluded": h(", ".join(getattr(scope, "excluded_targets", None) or []) or "none"),
            "description": h(getattr(scope, "scope_description", "") or "-"),
            "start_date": h(_fmt_date(getattr(scope, "start_date", None))),
            "expiration_date": h(_fmt_date(getattr(scope, "expiration_date", None))),
        },
        authorization=auth_view,
        methodology_text=(
            "TraceLens methodology v1.0 uses passive, defense-oriented OSINT: public DNS records, "
            "certificate transparency logs, RDAP registration data, official platform APIs (GitHub, "
            "Reddit, HackerNews, GitLab), the Have I Been Pwned breach registry and public GitHub "
            "repository content. The exposure score is a weighted sum of category scores; each category "
            "score follows the highest active finding severity scaled by evidence confidence. No "
            "intrusive testing is performed: no logins, no credential testing, no exploit attempts."
        ),
        limitations_text=(
            "Limitations: results reflect only what public sources returned at scan time; sources may "
            "rate-limit, change or disappear. Absence of findings is not proof of absence of exposure. "
            "Username correlations require verification; identical usernames do not prove the same person. "
            "Exposure indicators are not proof of compromise."
        ),
    )


# --------------------------------------------------------------------------- JSON


def generate_json(assessment, findings, risk, scope, authorization, remediation_tasks) -> dict:
    counts = _counts(findings)
    breakdown = []
    for cat, info in ((risk or {}).get("breakdown") or {}).items():
        breakdown.append({
            "category": cat,
            "label": info.get("label", cat),
            "weight": info.get("weight", 0),
            "category_score": info.get("category_score", 0),
            "weighted_contribution": info.get("weighted_contribution", 0),
            "active_findings": info.get("active_findings", 0),
            "top_titles": info.get("top_titles", []),
        })
    finding_by_id = {f.id: f for f in findings if getattr(f, "id", None)}
    return {
        "generator": PRODUCT_NAME,
        "report_format_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "methodology_version": METHODOLOGY_VERSION,
        "is_demo": _has_demo(findings),
        "assessment": {
            "id": getattr(assessment, "id", ""),
            "name": getattr(assessment, "name", ""),
            "client_org": getattr(assessment, "client_org", ""),
            "assessment_type": getattr(assessment, "assessment_type", ""),
            "status": getattr(assessment, "status", ""),
            "workspace_id": getattr(assessment, "workspace_id", ""),
            "risk_score": _risk_score(risk),
            "risk_classification": (risk or {}).get("classification", "Low"),
            "started_at": _iso(getattr(assessment, "started_at", None)),
            "completed_at": _iso(getattr(assessment, "completed_at", None)),
            "created_at": _iso(getattr(assessment, "created_at", None)),
        },
        "risk": {
            "score": _risk_score(risk),
            "classification": (risk or {}).get("classification", "Low"),
            "breakdown": breakdown,
            "explanation": (risk or {}).get("explanation", []),
        },
        "severity_counts": counts,
        "scope": {
            "targets": list(getattr(scope, "targets", None) or []),
            "allowed_modules": list(getattr(scope, "allowed_modules", None) or []),
            "excluded_targets": list(getattr(scope, "excluded_targets", None) or []),
            "scope_description": getattr(scope, "scope_description", ""),
            "start_date": _iso(getattr(scope, "start_date", None)),
            "expiration_date": _iso(getattr(scope, "expiration_date", None)),
        },
        "authorization": {
            "authorization_type": getattr(authorization, "authorization_type", "") if authorization else None,
            "document_ref": getattr(authorization, "document_ref", "") if authorization else None,
            "confirmed_at": _iso(getattr(authorization, "confirmed_at", None)) if authorization else None,
            "expires_at": _iso(getattr(authorization, "expires_at", None)) if authorization else None,
        },
        "remediation_tasks": [
            {
                "id": t.id,
                "finding_id": t.finding_id,
                "finding_title": getattr(finding_by_id.get(t.finding_id), "title", None),
                "priority": t.priority,
                "status": t.status,
                "verification_status": t.verification_status,
                "due_date": str(t.due_date) if t.due_date else None,
                "notes": t.notes,
            }
            for t in remediation_tasks
        ],
        "findings": [
            {
                "id": f.id,
                "title": f.title,
                "description": f.description,
                "severity": f.severity,
                "confidence": f.confidence,
                "category": f.category,
                "module": f.module,
                "status": f.status,
                "impact": f.impact,
                "evidence_summary": f.evidence_summary,
                "source_url": f.source_url,
                "detection_date": str(f.detection_date) if f.detection_date else None,
                "remediation_recommendation": f.remediation_recommendation,
                "dedup_key": f.dedup_key,
                "is_demo": bool(f.is_demo),
                "false_positive_reason": f.false_positive_reason,
                "resolved_at": _iso(f.resolved_at),
                "created_at": _iso(f.created_at),
            }
            for f in findings
        ],
        "disclaimer": DISCLAIMER,
    }


def _iso(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)
