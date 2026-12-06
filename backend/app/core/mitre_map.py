"""Optional defensive MITRE ATT&CK mapping for exposure findings.

An exposure indicator is contextual threat intelligence only: it does NOT
prove that an attack or a compromise occurred. Mappings are applied only
where a defensible relationship exists between the finding category and the
described technique.
"""
from __future__ import annotations

from typing import Any

DISCLAIMER = (
    "MITRE ATT&CK mappings are contextual defensive intelligence. The presence of an "
    "exposure indicator does not prove that an attack or compromise occurred."
)

# finding category -> techniques that could exploit such an exposure
MAPPING: dict[str, list[dict[str, str]]] = {
    "credential_exposure": [
        {
            "technique_id": "T1552",
            "technique_name": "Unsecured Credentials",
            "explanation": "Publicly exposed credentials or credential material could be collected by an adversary and used for unauthorized access.",
            "reference_url": "https://attack.mitre.org/techniques/T1552/",
        },
        {
            "technique_id": "T1078",
            "technique_name": "Valid Accounts",
            "explanation": "Exposed account identifiers or breach-exposed accounts may be abused as valid accounts if credentials are reused.",
            "reference_url": "https://attack.mitre.org/techniques/T1078/",
        },
    ],
    "repository": [
        {
            "technique_id": "T1552.001",
            "technique_name": "Unsecured Credentials: Credentials In Files",
            "explanation": "Hardcoded secrets or API keys in public repositories are credential material in files that adversaries can harvest.",
            "reference_url": "https://attack.mitre.org/techniques/T1552/001/",
        },
        {
            "technique_id": "T1593.003",
            "technique_name": "Search Open Websites/Domains: Code Repositories",
            "explanation": "Adversaries may search public code repositories for sensitive information about the target.",
            "reference_url": "https://attack.mitre.org/techniques/T1593/003/",
        },
    ],
    "infrastructure": [
        {
            "technique_id": "T1590",
            "technique_name": "Gather Victim Network Information",
            "explanation": "Public DNS, certificate and hostname data exposes network information that adversaries routinely gather during reconnaissance.",
            "reference_url": "https://attack.mitre.org/techniques/T1590/",
        },
        {
            "technique_id": "T1584",
            "technique_name": "Compromise Infrastructure",
            "explanation": "Weakly configured or expiring public infrastructure can be targeted for takeover (e.g. subdomain or DNS takeover).",
            "reference_url": "https://attack.mitre.org/techniques/T1584/",
        },
    ],
    "account_exposure": [
        {
            "technique_id": "T1589",
            "technique_name": "Gather Victim Identity Information",
            "explanation": "Cross-platform account exposure provides identity information adversaries can collect to enable social engineering.",
            "reference_url": "https://attack.mitre.org/techniques/T1589/",
        },
    ],
    "public_information": [
        {
            "technique_id": "T1593",
            "technique_name": "Search Open Websites/Domains",
            "explanation": "Public profiles and disclosures are searchable information adversaries may collect during reconnaissance.",
            "reference_url": "https://attack.mitre.org/techniques/T1593/",
        },
        {
            "technique_id": "T1592",
            "technique_name": "Gather Victim Host Information",
            "explanation": "Publicly disclosed technical details can help adversaries gather information about victim-hosted infrastructure.",
            "reference_url": "https://attack.mitre.org/techniques/T1592/",
        },
    ],
}


def map_findings(findings: list[Any]) -> list[dict[str, Any]]:
    """Map active findings to applicable ATT&CK techniques (deduplicated)."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for f in findings:
        if getattr(f, "status", None) in ("false_positive", "remediated"):
            continue
        for tech in MAPPING.get(getattr(f, "category", ""), []):
            key = f"{tech['technique_id']}|{f.id}"
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "technique_id": tech["technique_id"],
                    "technique_name": tech["technique_name"],
                    "explanation": tech["explanation"],
                    "reference_url": tech["reference_url"],
                    "finding_id": f.id,
                    "finding_title": getattr(f, "title", ""),
                    "finding_severity": getattr(f, "severity", "info"),
                }
            )
    return out
