"""Domain intelligence scanner.

The richest module: DNS (A/AAAA/MX/NS/TXT/CNAME/SOA), mail security posture
(SPF / DMARC / best-effort DKIM), RDAP registration data, certificate
transparency (crt.sh), live TLS certificate inspection and low-confidence
technology fingerprinting. Every source failure is contained in ``errors``;
the scan always returns a complete outcome and never invents data.

Only public, authoritative sources are queried: public DNS resolvers,
rdap.org, crt.sh and the target's own TLS endpoint. No logins, no credential
testing, no exploit attempts.
"""
from __future__ import annotations

import json
import re
import socket
import ssl
from datetime import datetime, timezone

import dns.resolver
from cryptography import x509
from cryptography.x509.oid import NameOID

from .base import BaseScanner, ScanContext, http_get, safe_client
from ..core.config import settings
from ..core.security import mask_email
from ..core.ssrf import SSRFBlocked

DNS_TIMEOUT_SECONDS = 5
DNS_LIFETIME_SECONDS = 5
DKIM_SELECTORS = ("default", "google", "selector1", "selector2", "k1")
CT_TIMEOUT_SECONDS = 20
CT_SUBDOMAIN_CAP = 300
CERT_CONNECT_TIMEOUT_SECONDS = 8
CERT_EXPIRY_WARN_DAYS = 30

_DEV_HOST_RE = re.compile(r"^(dev|stage|staging|test|uat|preprod|sandbox|beta)\.", re.IGNORECASE)
_ISSUER_O_RE = re.compile(r"O=([^,]+)")
_META_GENERATOR_RE = re.compile(
    r"<meta[^>]+name=[\"']generator[\"'][^>]*content=[\"']([^\"']+)[\"']", re.IGNORECASE
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

DNS_TYPES = ("A", "AAAA", "MX", "NS", "TXT", "CNAME", "SOA")


# --- DNS helpers (``_query`` is the monkeypatch target for offline tests) ----


def make_resolver() -> dns.resolver.Resolver:
    resolver = dns.resolver.Resolver(configure=True)
    resolver.timeout = DNS_TIMEOUT_SECONDS
    resolver.lifetime = DNS_LIFETIME_SECONDS
    return resolver


def _query(resolver, name: str, rdtype: str) -> list[str]:
    """Resolve *name* and return rdata texts; raises dnspython errors on failure."""
    answers = resolver.resolve(name, rdtype)
    return [rdata.to_text() for rdata in answers]


def _safe_query(resolver, name: str, rdtype: str, errors: list[str], label: str) -> list[str]:
    try:
        return _query(resolver, name, rdtype)
    except Exception as exc:
        errors.append(f"DNS {label} lookup for {name} failed: {type(exc).__name__}")
        return []


def _clean_txt(text: str) -> str:
    return text.replace('"', "").strip()


# --- remote sources (``fetch_json`` / ``live_certificate`` are test targets) --


def fetch_json(url: str, timeout: int, errors: list[str], label: str) -> dict | list | None:
    try:
        resp = http_get(url, timeout=timeout)
        if resp.status_code != 200:
            errors.append(f"{label}: source returned HTTP {resp.status_code}")
            return None
        return resp.json()
    except SSRFBlocked as exc:
        errors.append(f"{label}: blocked by outbound security policy ({exc})")
        return None
    except Exception as exc:
        errors.append(f"{label}: source unavailable ({type(exc).__name__}: {exc})")
        return None


def parse_rdap(data: dict | None) -> dict:
    """Extract registrar name and lifecycle events from an RDAP response."""
    if not isinstance(data, dict):
        return {}
    registrar = ""
    for entity in data.get("entities") or []:
        if "registrar" in (entity.get("roles") or []):
            vcard = entity.get("vcardArray") or []
            for field in (vcard[1] if len(vcard) > 1 else []):
                if field and field[0] == "fn":
                    registrar = str(field[3] or "")
                    break
        if registrar:
            break
    events: dict[str, str] = {}
    for ev in data.get("events") or []:
        action = str(ev.get("eventAction") or "")
        if action in ("registration", "expiration", "last changed"):
            events[action] = str(ev.get("eventDate") or "")
    return {"registrar": registrar, "events": events}


def rdap_public_emails(data: dict | None) -> list[str]:
    """Public registry contact emails (masked by the caller before storage)."""
    if not isinstance(data, dict):
        return []
    try:
        blob = json.dumps(data)
    except Exception:  # pragma: no cover
        return []
    return sorted({m.group(0).lower() for m in _EMAIL_RE.finditer(blob)})[:10]


def parse_ct(data: list | None, domain: str) -> dict:
    """Deduplicate crt.sh entries into subdomains + issuers (capped)."""
    subdomains: list[str] = []
    issuers: list[str] = []
    if isinstance(data, list):
        seen: set[str] = set()
        seen_issuers: set[str] = set()
        for entry in data:
            if not isinstance(entry, dict):
                continue
            names = str(entry.get("name_value") or entry.get("common_name") or "")
            for raw in names.split("\n"):
                name = raw.strip().lower().lstrip("*.").strip(".")
                if not name or name == domain or not name.endswith("." + domain):
                    continue
                if name not in seen:
                    seen.add(name)
                    subdomains.append(name)
            issuer_raw = str(entry.get("issuer_name") or "")
            match = _ISSUER_O_RE.search(issuer_raw)
            issuer = match.group(1).strip() if match else issuer_raw.strip()
            if issuer and issuer not in seen_issuers:
                seen_issuers.add(issuer)
                issuers.append(issuer)
    return {
        "subdomains": subdomains[:CT_SUBDOMAIN_CAP],
        "count": len(subdomains),
        "issuers": issuers[:20],
    }


def _cert_datetime(cert, which: str) -> datetime:
    value = getattr(cert, f"not_valid_{which}_utc", None)
    if value is None:  # older cryptography versions
        value = getattr(cert, f"not_valid_{which}").replace(tzinfo=timezone.utc)
    return value


def live_certificate(host: str) -> dict | None:
    """Fetch the served TLS certificate on :443 using public ssl/cryptography APIs."""
    try:
        context = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=CERT_CONNECT_TIMEOUT_SECONDS) as sock:
            with context.wrap_socket(sock, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True)
        if not der:
            return None
        pem = ssl.DER_cert_to_PEM_cert(der)
        cert = x509.load_pem_x509_certificate(pem.encode("ascii"))
        not_before = _cert_datetime(cert, "before")
        not_after = _cert_datetime(cert, "after")
        days_left = int((not_after - datetime.now(timezone.utc)).days)
        try:
            issuer = cert.issuer.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
        except Exception:  # pragma: no cover
            issuer = cert.issuer.rfc4514_string()
        try:
            subject = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
        except Exception:  # pragma: no cover
            subject = cert.subject.rfc4514_string()
        return {
            "issuer": issuer,
            "subject": subject,
            "not_before": not_before.isoformat(),
            "not_after": not_after.isoformat(),
            "days_left": days_left,
        }
    except Exception:
        return None


def fingerprint_technology(client, domain: str, errors: list[str]) -> list[dict]:
    """Low/medium confidence tech fingerprint from response headers + meta generator."""
    tech: list[dict] = []
    seen: set[str] = set()

    def add(name: str, source: str, confidence: str) -> None:
        label = name.strip()
        if label and label.lower() not in seen:
            seen.add(label.lower())
            tech.append({"name": label, "source": source, "confidence": confidence})

    try:
        resp = http_get(f"https://{domain}", client=client)
        if resp.status_code == 200:
            server = resp.headers.get("server", "")
            if server:
                add(server.split("/")[0], "server header", "low")
            for header in ("x-powered-by", "x-generator"):
                value = resp.headers.get(header, "")
                if value:
                    add(value.split(" (")[0].split("/")[0], f"{header} header", "medium")
            body = resp.content[:50_000].decode("utf-8", errors="replace")
            for match in _META_GENERATOR_RE.finditer(body):
                add(match.group(1), "meta generator", "medium")
    except SSRFBlocked as exc:
        errors.append(f"Technology fingerprint: blocked by outbound security policy ({exc})")
    except Exception as exc:
        errors.append(f"Technology fingerprint: source unavailable ({type(exc).__name__}: {exc})")
    return tech[:10]


class DomainScanner(BaseScanner):
    module = "domain"
    label = "Domain Intelligence"

    def run(self, ctx: ScanContext) -> dict:
        domain = ctx.target
        errors: list[str] = []
        ctx.progress(5)

        # --- DNS --------------------------------------------------------------
        resolver = make_resolver()
        dns_data: dict[str, list] = {rdtype: [] for rdtype in DNS_TYPES}
        for idx, rdtype in enumerate(DNS_TYPES):
            dns_data[rdtype] = _safe_query(resolver, domain, rdtype, errors, rdtype)
            ctx.progress(5 + 4 * (idx + 1))

        txt_entries = [_clean_txt(t) for t in dns_data["TXT"]]
        spf = next((t for t in txt_entries if t.lower().startswith("v=spf1")), "")
        dmarc_entries = [_clean_txt(t)
                         for t in _safe_query(resolver, f"_dmarc.{domain}", "TXT", errors, "DMARC")]
        dmarc = next((t for t in dmarc_entries if t.lower().startswith("v=dmarc1")), "")
        dkim: list[dict] = []
        # best-effort DKIM only when mail infrastructure exists, avoiding pointless timeouts
        if dns_data["MX"] or txt_entries or dns_data["A"]:
            for selector in DKIM_SELECTORS:
                records = _safe_query(resolver, f"{selector}._domainkey.{domain}", "TXT", errors,
                                      f"DKIM({selector})")
                if records:
                    dkim.append({"selector": selector,
                                 "record": _clean_txt(" ".join(records))[:300]})
        ctx.progress(45)

        # --- RDAP ----------------------------------------------------------------
        rdap_raw = fetch_json(f"https://rdap.org/domain/{domain}",
                              settings.scanner_timeout_seconds, errors, "RDAP")
        rdap = parse_rdap(rdap_raw)
        rdap["public_emails"] = [mask_email(e) for e in rdap_public_emails(rdap_raw)]
        ctx.progress(55)

        # --- certificate transparency ----------------------------------------------
        ct_raw = fetch_json(f"https://crt.sh/?q=%25.{domain}&output=json",
                            CT_TIMEOUT_SECONDS, errors, "Certificate Transparency (crt.sh)")
        ct = parse_ct(ct_raw, domain)
        ctx.progress(70)

        # --- live TLS certificate -----------------------------------------------------
        certificate = live_certificate(domain)
        if certificate is None:
            errors.append(f"TLS certificate: could not retrieve the served certificate for {domain}:443")

        # --- technology fingerprint ----------------------------------------------------
        with safe_client() as client:
            technology = fingerprint_technology(client, domain, errors)
        ctx.progress(85)

        # --- security checks --------------------------------------------------------------
        # A missing-SPF/DMARC conclusion is only defensible when the domain itself
        # resolves; NXDOMAIN or total DNS failure must NOT produce findings.
        domain_resolves = bool(dns_data["SOA"] or dns_data["A"] or dns_data["AAAA"] or dns_data["NS"])
        checks = self._security_checks(spf, dmarc, certificate, ct["subdomains"], dns_data["NS"],
                                       domain_resolves)
        findings = self._findings_from_checks(domain, checks, spf, dmarc, certificate,
                                              ct["subdomains"], dns_data["NS"], domain_resolves)

        assets = [{
            "asset_type": "domain", "identifier": domain, "display_name": domain,
            "meta": {"spf": bool(spf), "dmarc": bool(dmarc),
                     "registrar": rdap.get("registrar", ""), "ns_count": len(dns_data["NS"])},
        }]
        for host in ct["subdomains"]:
            assets.append({"asset_type": "subdomain", "identifier": host, "display_name": host,
                           "meta": {"discovered_by": "crt.sh"}})
        if certificate:
            assets.append({
                "asset_type": "certificate", "identifier": f"cert:{domain}",
                "display_name": f"TLS certificate ({domain})",
                "meta": {"issuer": certificate["issuer"], "subject": certificate["subject"],
                         "not_before": certificate["not_before"],
                         "not_after": certificate["not_after"],
                         "days_left": certificate["days_left"]},
            })

        relationships = [
            {"source_key": domain, "target_key": host, "relation_type": "has_subdomain",
             "confidence": "confirmed",
             "evidence_summary": "Hostname disclosed in certificate transparency logs (source: crt.sh)."}
            for host in ct["subdomains"]
        ]
        if certificate:
            relationships.append({
                "source_key": domain, "target_key": f"cert:{domain}",
                "relation_type": "uses_certificate", "confidence": "confirmed",
                "evidence_summary": "TLS handshake on port 443 served this certificate.",
            })

        results = {
            "dns": dns_data,
            "spf": spf,
            "dmarc": dmarc,
            "dkim": dkim,
            "rdap": rdap,
            "certificate": certificate or {},
            "ct": ct,
            "technology": technology,
            "security_checks": checks,
            "scope_note": "Only the queried domain was inspected; target validation happened upstream.",
        }
        summary = (
            f"Domain '{domain}': {len(dns_data['A'])} A, {len(dns_data['MX'])} MX, "
            f"{len(dns_data['NS'])} NS record(s); SPF {'published' if spf else 'missing'}; "
            f"DMARC {'published' if dmarc else 'missing'}; {ct['count']} CT subdomain(s); "
            + (f"certificate valid for {certificate['days_left']} more day(s)" if certificate
               else "certificate not retrieved")
            + f"; {len(findings)} finding(s); {len(errors)} source error(s)."
        )
        ctx.progress(100)
        return {
            "summary": summary,
            "results": results,
            "assets": assets,
            "relationships": relationships,
            "findings": findings,
            "errors": errors,
        }

    # --- check / finding construction -----------------------------------------

    def _security_checks(self, spf, dmarc, certificate, subdomains, ns_records,
                         domain_resolves: bool = True) -> list[dict]:
        dev_hosts = [h for h in subdomains if _DEV_HOST_RE.match(h)]
        spf_status = ("pass" if spf else "fail") if domain_resolves else "info"
        spf_detail = (
            f"SPF record: {spf}" if spf
            else ("No SPF record published; mail spoofing this domain is not restricted."
                  if domain_resolves
                  else "SPF status unknown: the domain did not resolve, so the check was skipped."))
        dmarc_status = ("pass" if dmarc else "fail") if domain_resolves else "info"
        dmarc_detail = (
            f"DMARC record: {dmarc[:200]}" if dmarc
            else ("No DMARC record published at _dmarc.<domain>."
                  if domain_resolves
                  else "DMARC status unknown: the domain did not resolve, so the check was skipped."))
        checks: list[dict] = [
            {"check": "spf", "severity": "medium", "status": spf_status, "detail": spf_detail},
            {"check": "dmarc", "severity": "medium", "status": dmarc_status, "detail": dmarc_detail},
        ]
        if certificate:
            days_left = certificate["days_left"]
            if days_left < 0:
                checks.append({"check": "certificate", "severity": "critical", "status": "fail",
                               "detail": f"Certificate expired {abs(days_left)} day(s) ago "
                                         f"(not_after {certificate['not_after']})."})
            elif days_left <= CERT_EXPIRY_WARN_DAYS:
                checks.append({"check": "certificate", "severity": "high", "status": "fail",
                               "detail": f"Certificate expires in {days_left} day(s) "
                                         f"(not_after {certificate['not_after']})."})
            else:
                checks.append({"check": "certificate", "severity": "info", "status": "pass",
                               "detail": f"Certificate valid; {days_left} day(s) remaining "
                                         f"(issuer {certificate['issuer']})."})
        else:
            checks.append({"check": "certificate", "severity": "info", "status": "info",
                           "detail": "TLS certificate could not be retrieved."})
        checks.append({
            "check": "ct_dev_hosts", "severity": "medium",
            "status": "fail" if dev_hosts else "pass",
            "detail": (f"{len(dev_hosts)} development/staging hostname(s) disclosed in CT logs: "
                       f"{', '.join(dev_hosts[:10])}") if dev_hosts
            else "No development or staging hostnames disclosed in CT logs.",
        })
        if ns_records:
            checks.append({
                "check": "nameservers", "severity": "low",
                "status": "fail" if len(ns_records) < 2 else "pass",
                "detail": f"{len(ns_records)} authoritative name server(s) found."
                          + (" Fewer than two NS reduces redundancy." if len(ns_records) < 2 else ""),
            })
        else:
            checks.append({"check": "nameservers", "severity": "info", "status": "info",
                           "detail": "NS records could not be retrieved; check skipped."})
        return checks

    def _findings_from_checks(self, domain, checks, spf, dmarc, certificate, subdomains,
                              ns_records, domain_resolves: bool = True) -> list[dict]:
        findings: list[dict] = []
        if not spf and domain_resolves:
            findings.append({
                "title": f"No SPF record published for {domain}",
                "description": (
                    f"DNS TXT lookup of {domain} found no record starting with v=spf1. Without SPF, "
                    "receivers have no framework to reject servers sending mail that spoofs this domain."
                ),
                "severity": "medium", "confidence": 100, "category": "infrastructure",
                "impact": "Attackers can send phishing email that appears to originate from the domain, damaging brand trust.",
                "evidence_summary": "No TXT record starting with 'v=spf1' on the assessed domain.",
                "source_url": f"https://dns.google/query?name={domain}&type=TXT",
                "remediation": ("Publish an SPF TXT record after reviewing every legitimate sending source, "
                                "e.g. 'v=spf1 include:_spf.provider.com -all', and keep it under the 10-DNS-lookup limit."),
                "evidence": [{"check": "spf", "domain": domain, "record_found": False}],
                "identifier": domain,
            })
        if not dmarc and domain_resolves:
            findings.append({
                "title": f"No DMARC policy published for {domain}",
                "description": (
                    f"DNS TXT lookup of _dmarc.{domain} returned no v=DMARC1 record. Receivers therefore "
                    "have no policy for handling unauthenticated mail claiming this domain."
                ),
                "severity": "medium", "confidence": 100, "category": "infrastructure",
                "impact": "Spoofed mail from the domain is more likely to reach inboxes, enabling phishing campaigns.",
                "evidence_summary": f"No DMARC record at _dmarc.{domain}.",
                "source_url": f"https://dns.google/query?name=_dmarc.{domain}&type=TXT",
                "remediation": ("Publish a DMARC record starting at p=none with rua reporting, verify alignment "
                                "with SPF/DKIM, then tighten to p=quarantine and finally p=reject."),
                "evidence": [{"check": "dmarc", "domain": domain, "record_found": False}],
                "identifier": domain,
            })
        if certificate:
            days_left = certificate["days_left"]
            if days_left < 0:
                findings.append({
                    "title": f"TLS certificate for {domain} has expired",
                    "description": (
                        f"The certificate served on {domain}:443 expired on {certificate['not_after']} "
                        f"({abs(days_left)} day(s) ago). Visitors receive browser warnings and traffic "
                        "can be intercepted."
                    ),
                    "severity": "critical", "confidence": 100, "category": "infrastructure",
                    "impact": "Expired certificates break user trust and enable interception or impersonation of the service.",
                    "evidence_summary": f"Certificate issuer {certificate['issuer']}; expired {abs(days_left)} day(s) ago.",
                    "source_url": f"https://{domain}",
                    "remediation": "Renew the TLS certificate immediately and automate renewal (e.g. ACME) with expiry monitoring.",
                    "evidence": [{"check": "certificate", "not_after": certificate["not_after"],
                                  "days_left": days_left}],
                    "identifier": domain,
                })
            elif days_left <= CERT_EXPIRY_WARN_DAYS:
                findings.append({
                    "title": f"TLS certificate for {domain} expires in {days_left} days",
                    "description": (
                        f"The certificate served on {domain}:443 expires on {certificate['not_after']} "
                        f"(in {days_left} day(s)). Renew it before expiry to avoid an outage."
                    ),
                    "severity": "high", "confidence": 95, "category": "infrastructure",
                    "impact": "Certificate expiry causes service disruption and browser trust warnings.",
                    "evidence_summary": f"Certificate issuer {certificate['issuer']}; {days_left} day(s) to expiry.",
                    "source_url": f"https://{domain}",
                    "remediation": "Renew the certificate and automate renewal with expiry monitoring and alerts.",
                    "evidence": [{"check": "certificate", "not_after": certificate["not_after"],
                                  "days_left": days_left}],
                    "identifier": domain,
                })
        dev_hosts = [h for h in subdomains if _DEV_HOST_RE.match(h)]
        if dev_hosts:
            findings.append({
                "title": f"Development or staging hostnames disclosed in certificate transparency logs ({len(dev_hosts)})",
                "description": (
                    f"Certificate transparency logs disclose {len(dev_hosts)} hostname(s) that look like "
                    f"development or staging environments: {', '.join(dev_hosts[:15])}. Non-production hosts "
                    "often have weaker hardening."
                ),
                "severity": "medium", "confidence": 80, "category": "infrastructure",
                "impact": "Disclosure of non-production hostnames narrows attacker reconnaissance; staging hosts frequently lack production controls.",
                "evidence_summary": f"CT-logged hostnames: {', '.join(dev_hosts[:10])}",
                "source_url": f"https://crt.sh/?q={domain}",
                "remediation": ("Protect internal hostnames with wildcard certificates, restrict staging access "
                                "with authentication, and keep non-production systems off public DNS where possible."),
                "evidence": [{"hostname": h, "source": "crt.sh"} for h in dev_hosts[:25]],
                "identifier": domain,
            })
        if ns_records and len(ns_records) < 2:
            findings.append({
                "title": f"Domain {domain} has fewer than two authoritative name servers",
                "description": (
                    f"DNS NS lookup returned {len(ns_records)} authoritative name server(s). Fewer than two "
                    "NS reduces DNS redundancy and resilience against outages."
                ),
                "severity": "low", "confidence": 90, "category": "infrastructure",
                "impact": "A single name server is a single point of failure for the domain's availability.",
                "evidence_summary": f"NS records: {', '.join(ns_records)}",
                "source_url": f"https://dns.google/query?name={domain}&type=NS",
                "remediation": "Publish at least two authoritative name servers in separate networks/providers.",
                "evidence": [{"check": "nameservers", "ns_records": ns_records}],
                "identifier": domain,
            })
        return findings

    def demo_run(self, ctx: ScanContext) -> dict | None:
        domain = ctx.target
        checks = [
            {"check": "spf", "severity": "medium", "status": "fail",
             "detail": "No SPF record published (sample data)."},
            {"check": "dmarc", "severity": "medium", "status": "fail",
             "detail": "No DMARC record (sample data)."},
            {"check": "certificate", "severity": "info", "status": "pass",
             "detail": "Sample certificate valid for 240 day(s)."},
            {"check": "ct_dev_hosts", "severity": "medium", "status": "fail",
             "detail": f"staging.{domain} disclosed in CT logs (sample data)."},
            {"check": "nameservers", "severity": "low", "status": "pass",
             "detail": "2 authoritative name servers (sample data)."},
        ]
        subdomains = [f"api.{domain}", f"staging.{domain}"]
        certificate = {"issuer": "Sample CA", "subject": domain,
                       "not_before": "2025-01-01T00:00:00+00:00",
                       "not_after": "2026-09-01T00:00:00+00:00", "days_left": 240}
        return {
            "summary": f"Sample scan of '{domain}': SPF missing, DMARC missing, {len(subdomains)} CT subdomain(s) (Sample Data).",
            "results": {
                "dns": {"A": ["203.0.113.10 (sample)"], "AAAA": [], "MX": ["10 mail.sample (sample)"],
                        "NS": ["ns1.sample (sample)", "ns2.sample (sample)"],
                        "TXT": [], "CNAME": [], "SOA": []},
                "spf": "", "dmarc": "", "dkim": [],
                "rdap": {"registrar": "Sample Registrar Inc.",
                         "events": {"registration": "2020-01-01T00:00:00Z"}},
                "certificate": certificate,
                "ct": {"subdomains": subdomains, "count": len(subdomains), "issuers": ["Sample CA"]},
                "technology": [{"name": "SampleEngine", "source": "server header", "confidence": "low"}],
                "security_checks": checks,
            },
            "assets": (
                [{"asset_type": "domain", "identifier": domain, "display_name": domain,
                  "meta": {"spf": False, "dmarc": False, "sample": True}}]
                + [{"asset_type": "subdomain", "identifier": h, "display_name": h,
                    "meta": {"discovered_by": "crt.sh (sample)"}} for h in subdomains]
                + [{"asset_type": "certificate", "identifier": f"cert:{domain}",
                    "display_name": f"TLS certificate ({domain}) (Sample Data)", "meta": certificate}]
            ),
            "relationships": (
                [{"source_key": domain, "target_key": h, "relation_type": "has_subdomain",
                  "confidence": "confirmed", "evidence_summary": "Sample CT observation."}
                 for h in subdomains]
                + [{"source_key": domain, "target_key": f"cert:{domain}",
                    "relation_type": "uses_certificate", "confidence": "confirmed",
                    "evidence_summary": "Sample TLS handshake observation."}]
            ),
            "findings": [
                {
                    "title": f"Missing DMARC policy on the assessed domain (Sample Data)",
                    "description": f"Sample data: no DMARC record published at _dmarc.{domain}.",
                    "severity": "medium", "confidence": 100, "category": "infrastructure",
                    "impact": "Sample impact text for demonstration.",
                    "evidence_summary": f"DNS TXT lookup of _dmarc.{domain} returned no record (sample data).",
                    "source_url": f"https://dns.google/query?name=_dmarc.{domain}",
                    "remediation": "Publish a DMARC record starting at p=none with reports, then tighten to p=reject.",
                    "evidence": [{"check": "dmarc", "sample": True}], "identifier": domain,
                },
                {
                    "title": "Staging hostname disclosed in certificate transparency logs (Sample Data)",
                    "description": f"Sample data: CT logs disclose staging.{domain}.",
                    "severity": "high", "confidence": 80, "category": "infrastructure",
                    "impact": "Sample impact text for demonstration.",
                    "evidence_summary": f"Sample CT entry for staging.{domain}.",
                    "source_url": f"https://crt.sh/?q={domain}",
                    "remediation": "Restrict staging access and keep non-production hosts off public DNS where possible.",
                    "evidence": [{"hostname": f"staging.{domain}", "sample": True}], "identifier": domain,
                },
            ],
            "errors": [],
        }
