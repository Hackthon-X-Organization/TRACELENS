"""Email exposure scanner (Have I Been Pwned v3).

Checks the public breach registry for the assessed address. TraceLens NEVER
fetches, displays or stores passwords: only public breach metadata (name,
date, data classes) is reported, and the email address is masked everywhere
in scan output. Without a configured HIBP API key the scan is not an error -
it returns the static account-security checklist and no findings.
"""
from __future__ import annotations

from .base import BaseScanner, ScanContext, safe_client
from ..core.config import settings
from ..core.security import mask_email
from ..integrations.hibp import fetch_breaches

ACCOUNT_CHECKLIST = {
    "title": "Account security checklist (no breach data required)",
    "items": [
        "Reset the password for this mailbox and for every account that reuses it.",
        "Enable multi-factor authentication (MFA) on the mailbox and on all critical accounts.",
        "Use a reputable password manager and never reuse passwords across services.",
        "Review active sessions and revoke unfamiliar devices or application access.",
        "Register for breach notifications so new incidents affecting the address are reported.",
        "Warn colleagues about credential-stuffing phishing that references real breach names.",
    ],
}


class EmailScanner(BaseScanner):
    module = "email"
    label = "Email Exposure"

    def run(self, ctx: ScanContext) -> dict:
        email = ctx.target
        masked = mask_email(email)
        errors: list[str] = []
        assets = [{
            "asset_type": "email",
            "identifier": masked,
            "display_name": masked,
            "meta": {"checked": True},
        }]

        api_key = (ctx.integration_config or {}).get("hibp", {}).get("api_key", "")
        if not api_key:
            api_key = settings.hibp_api_key

        if not api_key:
            ctx.progress(100)
            return {
                "summary": (
                    "HIBP integration is not configured - no breach data was fetched. "
                    f"Configure a Have I Been Pwned API key under Integrations to enable breach "
                    f"checks for {masked}. The static account security checklist is provided "
                    "instead and no findings were invented."
                ),
                "results": {
                    "configured": False,
                    "masked_email": masked,
                    "recommendation": ACCOUNT_CHECKLIST,
                },
                "assets": assets,
                "relationships": [],
                "findings": [],
                "errors": [],
            }

        ctx.progress(20)
        breaches: list[dict] = []
        with safe_client() as client:
            try:
                breaches = fetch_breaches(email, api_key, client=client)
            except Exception as exc:
                errors.append(
                    f"Have I Been Pwned: source unavailable ({type(exc).__name__}: {exc}); "
                    "no breach data was fetched"
                )
        ctx.progress(80)

        timeline = sorted(
            [{"date": b.get("date") or "", "title": b.get("title") or ""} for b in breaches],
            key=lambda t: t["date"],
        )
        results = {
            "configured": True,
            "masked_email": masked,
            "breaches": breaches,
            "breach_count": len(breaches),
            "timeline": timeline,
        }
        if not errors:
            summary = (
                f"{masked} was checked against the public breach registry: "
                f"{len(breaches)} breach record(s) found. Passwords are never displayed "
                "or stored by TraceLens."
                if breaches
                else f"{masked} was checked against the public breach registry: no breach records found."
            )
        else:
            summary = (
                f"{masked} breach check could not be completed ({len(errors)} source error(s)); "
                "no breach data was fetched and no findings were invented."
            )

        findings: list[dict] = []
        if breaches:
            includes_passwords = any(
                "passwords" in [dc.lower() for dc in (b.get("data_classes") or [])]
                for b in breaches
            )
            severity = "high" if includes_passwords else "medium"
            breach_names = ", ".join((b.get("title") or b.get("name") or "?") for b in breaches[:8])
            findings.append({
                "title": f"Email address appears in {len(breaches)} breach record(s)",
                "description": (
                    f"The assessed email address ({masked}) appears in {len(breaches)} public "
                    f"breach record(s): {breach_names}. TraceLens never displays or stores "
                    "passwords - only public breach metadata (breach name, date and exposed "
                    "data classes) is reported. Exposure in a breach does not prove any "
                    "account was compromised; it indicates the address appeared in leaked data."
                ),
                "severity": severity,
                "confidence": 90,
                "category": "credential_exposure",
                "impact": (
                    "If passwords exposed in those breaches were reused on other services, "
                    "the accounts are vulnerable to credential stuffing and account takeover."
                ),
                "evidence_summary": (
                    f"{len(breaches)} breach record(s) for {masked}; exposed data classes include: "
                    + "; ".join(
                        f"{(b.get('title') or '?')}: {', '.join(b.get('data_classes') or []) or 'unlisted'}"
                        for b in breaches[:5]
                    )
                ),
                "source_url": "https://haveibeenpwned.com/",
                "remediation": (
                    "Force a password reset for the affected mailbox, enable multi-factor "
                    "authentication, and adopt a password manager with unique passwords per service."
                ),
                "evidence": [
                    {
                        "masked_email": masked,
                        "breach": b.get("title") or b.get("name"),
                        "date": b.get("date"),
                        "data_classes": b.get("data_classes") or [],
                        "source": b.get("source"),
                    }
                    for b in breaches
                ],
                "identifier": masked,
            })

        return {
            "summary": summary,
            "results": results,
            "assets": assets,
            "relationships": [],
            "findings": findings,
            "errors": errors,
        }

    def demo_run(self, ctx: ScanContext) -> dict | None:
        masked = mask_email(ctx.target)
        breach = {
            "name": "ExampleBreach-2019",
            "title": "ExampleBreach-2019 (Sample Data)",
            "date": "2019-07-16",
            "description": "Simulated breach record for demonstration purposes only.",
            "data_classes": ["Email addresses", "Passwords", "Usernames"],
            "source": "sample data",
        }
        return {
            "summary": (f"Sample scan: {masked} appears in 1 simulated breach record "
                        "(Sample Data). Passwords are never displayed or stored by TraceLens."),
            "results": {
                "configured": True,
                "masked_email": masked,
                "breaches": [breach],
                "breach_count": 1,
                "timeline": [{"date": breach["date"], "title": breach["title"]}],
            },
            "assets": [{"asset_type": "email", "identifier": masked,
                        "display_name": masked, "meta": {"sample": True}}],
            "relationships": [],
            "findings": [{
                "title": f"Email address appears in {1} breach record(s) (Sample Data)",
                "description": (
                    f"Sample data: {masked} appears in one simulated breach record. TraceLens "
                    "never displays or stores passwords; only public breach metadata is listed."
                ),
                "severity": "high",
                "confidence": 90,
                "category": "credential_exposure",
                "impact": "Sample impact text for demonstration.",
                "evidence_summary": "Sample breach 'ExampleBreach-2019' exposed data classes: email addresses, passwords.",
                "source_url": "https://haveibeenpwned.com/",
                "remediation": "Reset the mailbox password and enable multi-factor authentication.",
                "evidence": [{"masked_email": masked, "breach": breach["title"],
                              "date": breach["date"], "data_classes": breach["data_classes"],
                              "sample": True}],
                "identifier": masked,
            }],
            "errors": [],
        }
