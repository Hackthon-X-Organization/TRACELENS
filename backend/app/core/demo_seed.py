"""Demonstration workspace seeder.

Creates a clearly-labeled sample workspace so the platform can be explored
without running any real scan. Every demo record has ``is_demo=True`` and
every demo finding title carries the "(Sample Data)" marker so sample data
can never be mistaken for real scan results.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.audit import record_audit
from ..core.config import settings
from ..core.security import hash_password
from ..database.base import utcnow
from ..models import (
    Assessment,
    AssessmentScope,
    Asset,
    AssetRelationship,
    AuditLog,
    AuthorizationRecord,
    Evidence,
    Finding,
    MonitoringSchedule,
    Notification,
    Organization,
    RemediationTask,
    RiskScore,
    User,
    Workspace,
    WorkspaceMembership,
)
from ..risk_engine import compute_risk

logger = logging.getLogger("tracelens.demo")

DEMO_DOMAIN = "demo.tracelens.example"

DEMO_FINDINGS: list[dict] = [
    {
        "title": "Public API key exposed in repository configuration file (Sample Data)",
        "description": (
            "A configuration file in the public repository acme-corp/demo-project contains what appears to be a "
            "live API key. Pattern-based detection flagged a token-shaped string; the value has been masked and "
            "was never tested or used."
        ),
        "severity": "critical", "confidence": 92, "category": "repository",
        "impact": "Anyone reading the public repository could reuse the key against paid APIs, causing financial and data loss.",
        "evidence_summary": "File config/settings.json line 14 matched token pattern; value masked as AKIA****7Q.",
        "source_url": "https://github.com/acme-corp/demo-project/blob/main/config/settings.json",
        "remediation_recommendation": "Revoke the key at the provider, rotate to a new secret stored in a secret manager, purge the file from git history, and enable push protection.",
        "module": "repository",
    },
    {
        "title": "Email address appears in a breach record (Sample Data)",
        "description": (
            "The corporate contact email contact@demo.tracelens.example appears in one simulated breach record. "
            "No passwords are shown or stored by TraceLens; only public breach metadata categories are listed."
        ),
        "severity": "high", "confidence": 85, "category": "credential_exposure",
        "impact": "If passwords from the breach are reused elsewhere, accounts are vulnerable to credential stuffing.",
        "evidence_summary": "Sample breach 'ExampleBreach-2019' exposed data classes: email addresses, password hashes.",
        "source_url": "https://haveibeenpwned.com/ (integration requires an operator API key)",
        "remediation_recommendation": "Force a password reset for the affected mailbox, enable MFA, and adopt a password manager with unique passwords.",
        "module": "email",
    },
    {
        "title": "Staging hostname disclosed in certificate transparency logs (Sample Data)",
        "description": (
            "Certificate transparency logs disclose the hostname staging.demo.tracelens.example, which reveals "
            "the existence of a non-production environment."
        ),
        "severity": "high", "confidence": 80, "category": "infrastructure",
        "impact": "Non-production hosts often have weaker hardening; disclosure narrows attacker reconnaissance.",
        "evidence_summary": "crt.sh sample log entry shows a certificate issued for staging.demo.tracelens.example.",
        "source_url": "https://crt.sh/?q=demo.tracelens.example",
        "remediation_recommendation": "Protect internal hostnames with wildcard certificates, restrict staging access with authentication, and keep staging off public DNS where possible.",
        "module": "domain",
    },
    {
        "title": "Missing DMARC policy on the assessed domain (Sample Data)",
        "description": (
            "The domain demo.tracelens.example publishes no DMARC record, so receivers have no policy for handling "
            "spoofed mail claiming to originate from the domain."
        ),
        "severity": "medium", "confidence": 100, "category": "infrastructure",
        "impact": "Attackers can spoof the domain in phishing campaigns, damaging brand trust.",
        "evidence_summary": "DNS TXT lookup of _dmarc.demo.tracelens.example returned NXDOMAIN (sample data).",
        "source_url": "https://dns.google/query?name=_dmarc.demo.tracelens.example",
        "remediation_recommendation": "Publish a DMARC record starting at p=none with reports, then move to p=quarantine and finally p=reject.",
        "module": "domain",
    },
    {
        "title": "Username reuse across multiple public platforms (Sample Data)",
        "description": (
            "The identifier 'sample-user' appears on 3 public platforms. Identical usernames are NOT proof of the "
            "same person; the correlation is informational and requires verification."
        ),
        "severity": "medium", "confidence": 60, "category": "account_exposure",
        "impact": "Cross-platform username reuse makes account correlation and targeted social engineering easier.",
        "evidence_summary": "Sample profiles found on GitHub, HackerNews and GitLab (sample data).",
        "source_url": "https://github.com/sample-user",
        "remediation_recommendation": "Use distinct usernames per service, review public bios, and enable privacy options on personal accounts.",
        "module": "username",
    },
    {
        "title": "Public bio discloses employer and role (Sample Data)",
        "description": "A public profile biography discloses the employer and job title, increasing targeting accuracy for pretexting.",
        "severity": "low", "confidence": 70, "category": "public_information",
        "impact": "Public professional details support pretexting and targeted phishing.",
        "evidence_summary": "Sample profile bio string 'Security Engineer at Acme Corp'.",
        "source_url": "https://github.com/sample-user",
        "remediation_recommendation": "Trim employer/role details from public bios where they are not professionally required.",
        "module": "footprint",
    },
    {
        "title": "Public GitHub profile lists organization membership (Sample Data)",
        "description": "The public profile publicly lists membership of the assessed organization, linking the individual to the organization.",
        "severity": "info", "confidence": 90, "category": "public_information",
        "impact": "Informational: public association between an individual and the organization.",
        "evidence_summary": "GitHub public API sample data lists organization membership.",
        "source_url": "https://api.github.com/users/sample-user/orgs",
        "remediation_recommendation": "Set organization membership to private in GitHub profile settings if association should not be public.",
        "module": "footprint",
    },
]

DEMO_ASSETS: list[dict] = [
    {"asset_type": "organization", "identifier": "acme-corp", "display_name": "Acme Corp (Demo)"},
    {"asset_type": "domain", "identifier": DEMO_DOMAIN, "display_name": DEMO_DOMAIN,
     "meta": {"registrar": "Sample Registrar Inc.", "spf": False, "dmarc": False}},
    {"asset_type": "subdomain", "identifier": f"api.{DEMO_DOMAIN}", "display_name": f"api.{DEMO_DOMAIN}"},
    {"asset_type": "subdomain", "identifier": f"staging.{DEMO_DOMAIN}", "display_name": f"staging.{DEMO_DOMAIN}"},
    {"asset_type": "email", "identifier": f"contact@{DEMO_DOMAIN}", "display_name": f"contact@{DEMO_DOMAIN}"},
    {"asset_type": "username", "identifier": "sample-user", "display_name": "sample-user"},
    {"asset_type": "repository", "identifier": "acme-corp/demo-project", "display_name": "Acme Project"},
    {"asset_type": "certificate", "identifier": f"cert:{DEMO_DOMAIN}", "display_name": f"TLS certificate ({DEMO_DOMAIN})",
     "meta": {"issuer": "Sample CA", "not_after_days": 240}},
]


def seed_demo_workspace(db: Session, force: bool = False) -> dict:
    """Create the demo organization/workspace/assessment. Idempotent by workspace."""
    existing_ws = db.scalars(
        select(Workspace).where(Workspace.name == "Demo Client Workspace")
    ).first()
    if existing_ws and not force:
        return {"ok": True, "detail": "Demo workspace already present.", "credentials": demo_credentials()}

    # reuse the bootstrap/registration administrator when it exists; the demo
    # seed NEVER changes an existing user's password.
    admin = db.scalars(select(User).where(User.email == "admin@tracelens.local")).first()
    if admin is None:
        org = Organization(name="TraceLens Demo Org", slug="tracelens-demo")
        db.add(org)
        db.flush()
        admin = User(email="admin@tracelens.local", full_name="Alex Morgan (Demo Admin)",
                     password_hash=hash_password("Admin123!"), role="administrator", org_id=org.id)
        db.add(admin)
        db.flush()
        demo_org = org
    else:
        demo_org = admin.organization or Organization(name="TraceLens Demo Org", slug="tracelens-demo")
        if demo_org.id is None:
            db.add(demo_org)
            db.flush()

    users = {
        "admin": admin,
        "analyst": User(email="analyst@tracelens.local", full_name="Sam Rivera (Demo Analyst)",
                        password_hash=hash_password("Analyst123!"), role="security_analyst", org_id=demo_org.id),
        "viewer": User(email="viewer@tracelens.local", full_name="Jamie Chen (Demo Viewer)",
                       password_hash=hash_password("Viewer123!"), role="viewer", org_id=demo_org.id),
    }
    for u in (users["analyst"], users["viewer"]):
        if db.scalars(select(User.id).where(User.email == u.email)).first() is None:
            db.add(u)
    db.flush()
    users["analyst"] = db.scalars(select(User).where(User.email == "analyst@tracelens.local")).first()
    users["viewer"] = db.scalars(select(User).where(User.email == "viewer@tracelens.local")).first()

    ws = Workspace(name="Demo Client Workspace", client_name="Acme Corporation (Demo)",
                   description="Clearly-labeled demonstration data for exploring TraceLens.", org_id=demo_org.id)
    db.add(ws)
    db.flush()
    for u in users.values():
        if u is None:
            continue
        db.add(WorkspaceMembership(user_id=u.id, workspace_id=ws.id,
                                   role="administrator" if u.role == "administrator" else u.role))

    now = utcnow()
    assessment = Assessment(
        name="Acme Corp External Audit (Sample Demonstration)",
        client_org="Acme Corporation (Demo)",
        assessment_type="org_owned", status="completed",
        workspace_id=ws.id, owner_id=users["admin"].id,
        notes="Demonstration assessment containing clearly labeled sample data only.",
        started_at=now - timedelta(hours=6), completed_at=now - timedelta(hours=5, minutes=50),
        is_demo=True,
    )
    db.add(assessment)
    db.flush()

    auth = AuthorizationRecord(
        assessment_id=assessment.id,
        authorization_type="org_owned", document_ref="SAMPLE-AUTH-REF-001 (demonstration only)",
        notes="Demonstration authorization record. Sample data, not a real authorization.",
        confirmed_by="admin@tracelens.local", confirmed_at=now, expires_at=now + timedelta(days=90),
    )
    db.add(auth)
    db.flush()
    assessment.authorization_id = auth.id

    db.add(AssessmentScope(
        assessment_id=assessment.id,
        targets=[DEMO_DOMAIN, "sample-user", "acme-corp/demo-project"],
        allowed_modules=["username", "email", "domain", "repository", "footprint"],
        excluded_targets=[], scope_description="Demonstration scope for sample data (reserved .example domain).",
        start_date=now - timedelta(days=7), expiration_date=now + timedelta(days=83),
    ))

    # assets + relationships
    id_of: dict[str, str] = {}
    for a in DEMO_ASSETS:
        asset = Asset(assessment_id=assessment.id, workspace_id=ws.id, asset_type=a["asset_type"],
                      identifier=a["identifier"], display_name=a.get("display_name", a["identifier"]),
                      meta=a.get("meta", {}), first_seen=now - timedelta(hours=6), last_seen=now,
                      is_demo=True)
        db.add(asset)
        id_of[a["identifier"]] = ""
    db.flush()
    # resolve ids after flush
    all_assets = db.scalars(select(Asset).where(Asset.assessment_id == assessment.id)).all()
    id_of = {a.identifier: a.id for a in all_assets}

    rels = [
        ("acme-corp", DEMO_DOMAIN, "owns", "confirmed", "Scope authorization lists the domain (sample)."),
        (DEMO_DOMAIN, f"api.{DEMO_DOMAIN}", "has_subdomain", "confirmed", "DNS sample data (sample)."),
        (DEMO_DOMAIN, f"staging.{DEMO_DOMAIN}", "has_subdomain", "confirmed", "Certificate transparency sample (sample)."),
        ("acme-corp", f"contact@{DEMO_DOMAIN}", "uses_email", "inferred", "Domain WHOIS/RDAP sample data (sample)."),
        (f"contact@{DEMO_DOMAIN}", "sample-user", "linked_username", "inferred",
         "Username appears in public profile metadata; correlation requires verification (sample)."),
        ("sample-user", "acme-corp/demo-project", "owns_repository", "confirmed", "GitHub public API sample data (sample)."),
        (DEMO_DOMAIN, f"cert:{DEMO_DOMAIN}", "uses_certificate", "confirmed", "TLS handshake sample data (sample)."),
        ("acme-corp", "acme-corp/demo-project", "owns_repository", "confirmed", "GitHub public API sample data (sample)."),
    ]
    for src, tgt, rtype, conf, ev in rels:
        db.add(AssetRelationship(assessment_id=assessment.id, source_id=id_of[src], target_id=id_of[tgt],
                                 relation_type=rtype, confidence=conf, evidence_summary=ev))

    # findings + evidence
    created: list[Finding] = []
    for i, fd in enumerate(DEMO_FINDINGS):
        f = Finding(
            assessment_id=assessment.id, workspace_id=ws.id, title=fd["title"], description=fd["description"],
            severity=fd["severity"], confidence=fd["confidence"], category=fd["category"], impact=fd["impact"],
            evidence_summary=fd["evidence_summary"], source_url=fd["source_url"],
            detection_date=(now - timedelta(days=i % 7)).date(),
            status="new" if i < 3 else ("in_progress" if i < 5 else "confirmed"),
            remediation_recommendation=fd["remediation_recommendation"], module=fd["module"],
            is_demo=True,
        )
        db.add(f)
        created.append(f)
    db.flush()

    for f, fd in zip(created[:4], DEMO_FINDINGS[:4]):
        db.add(Evidence(finding_id=f.id, evidence_type="sample_observation",
                        content={"note": fd["evidence_summary"], "sample": True},
                        source_url=fd["source_url"], collected_at=now - timedelta(hours=6)))

    # remediation tasks
    db.add(RemediationTask(finding_id=created[0].id, assignee_id=users["admin"].id, priority="critical",
                           status="open", notes="Sample task: revoke and rotate the exposed key.",
                           due_date=(now + timedelta(days=2)).date()))
    db.add(RemediationTask(finding_id=created[1].id, assignee_id=users["analyst"].id, priority="high",
                           status="in_progress", notes="Sample task: reset mailbox password, enable MFA.",
                           due_date=(now + timedelta(days=4)).date()))
    db.add(RemediationTask(finding_id=created[2].id, assignee_id=users["admin"].id, priority="high",
                           status="resolved", notes="Sample task: staging host locked down.",
                           due_date=(now - timedelta(days=1)).date(),
                           verification_status="verified", verified_at=now - timedelta(hours=1),
                           before_snapshot={"summary": "staging hostname publicly disclosed (sample)"},
                           after_snapshot={"summary": "recheck shows staging host restricted (sample)"}))
    db.add(RemediationTask(finding_id=created[3].id, assignee_id=None, priority="medium",
                           status="open", notes="Sample task: publish DMARC record.", due_date=(now + timedelta(days=10)).date()))

    # risk score
    all_findings = db.scalars(select(Finding).where(Finding.assessment_id == assessment.id)).all()
    result = compute_risk(all_findings)
    db.add(RiskScore(assessment_id=assessment.id, score=result["score"], classification=result["classification"],
                     breakdown=result["breakdown"], explanation="\n".join(result["explanation"]),
                     methodology_version=result["methodology_version"], computed_at=now))
    assessment.risk_score = result["score"]
    assessment.risk_classification = result["classification"]

    db.add(MonitoringSchedule(assessment_id=assessment.id, interval="weekly", active=True,
                              next_run=now + timedelta(days=7), last_run_at=now - timedelta(hours=6)))

    db.add(Notification(workspace_id=ws.id, type="warning", title="2 new sample findings need triage",
                        message="Sample demonstration notification: the critical repository finding requires review."))
    db.add(Notification(workspace_id=ws.id, type="success", title="Sample remediation verified",
                        message="Sample notification: the staging hostname exposure was verified as resolved."))

    for entry in [
        ("assessment.create", "sample assessment created", assessment.id, DEMO_DOMAIN),
        ("scan.execute", "demo scan executed", assessment.id, DEMO_DOMAIN),
        ("report.generate", "sample report generated", assessment.id, DEMO_DOMAIN),
    ]:
        db.add(AuditLog(user_id=users["admin"].id, username="admin@tracelens.local", action=entry[0],
                        assessment_id=entry[2], target=entry[3], result="success",
                        meta={"sample": True, "note": entry[1]}, ip_address="127.0.0.1"))

    db.commit()
    logger.info("demo workspace seeded (assessment=%s)", assessment.id)
    return {"ok": True, "detail": "Demo workspace created.", "credentials": demo_credentials()}


def demo_credentials() -> dict:
    return {
        "administrator": {"email": "admin@tracelens.local",
                          "password": "(set by install.sh / registration)"},
        "security_analyst": {"email": "analyst@tracelens.local", "password": "Analyst123!"},
        "viewer": {"email": "viewer@tracelens.local", "password": "Viewer123!"},
    }
