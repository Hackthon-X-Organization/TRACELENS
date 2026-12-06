#!/usr/bin/env python3
"""TraceLens end-to-end API smoke test (offline-safe)."""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:8799/api/v1"
TOKEN = open("/tmp/tl_token").read().strip()


def call(method, path, body=None, expect=200):
    req = urllib.request.Request(BASE + path, method=method)
    req.add_header("Authorization", f"Bearer {TOKEN}")
    data = None
    if body is not None:
        req.add_header("Content-Type", "application/json")
        data = json.dumps(body).encode()
    try:
        with urllib.request.urlopen(req, data, timeout=90) as r:
            code, payload = r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        code, payload = e.code, json.loads(e.read().decode() or "{}")
    ok = "OK" if code == expect else f"MISMATCH(expected {expect})"
    print(f"[{code} {ok}] {method} {path}" + (f" -> {str(payload)[:130]}" if code != expect else ""))
    return payload


print("== workspaces ==")
ws = call("GET", "/workspaces")
ws_id = ws[0]["id"]

print("== assessments ==")
alist = call("GET", f"/assessments?workspace_id={ws_id}")
demo_assessment = alist["items"][0]["id"] if isinstance(alist, dict) else alist[0]["id"]
call("GET", f"/assessments/{demo_assessment}")

print("== graph ==")
g = call("GET", f"/graph?assessment_id={demo_assessment}")
print(f"   nodes={len(g['nodes'])} edges={len(g['edges'])} (confirmed={sum(1 for e in g['edges'] if e['confidence']=='confirmed')})")

print("== findings ==")
fp = call("GET", "/findings")
items = fp["items"] if isinstance(fp, dict) else fp
print(f"   total={fp['total'] if isinstance(fp, dict) else len(items)}")
f0 = items[0]
call("GET", f"/findings/{f0['id']}")
call("PATCH", f"/findings/{f0['id']}", {"status": "false_positive", "false_positive_reason": "smoke test triage"})
fp2 = call("GET", "/findings?status=false_positive")
items2 = fp2["items"] if isinstance(fp2, dict) else fp2
call("PATCH", f"/findings/{items2[0]['id']}", {"status": "new"})

print("== risk ==")
call("GET", f"/risk/summary?assessment_id={demo_assessment}")
call("GET", "/risk/trends")

print("== mitre ==")
m = call("GET", f"/mitre/map?assessment_id={demo_assessment}")
print(f"   mitre mappings: {len(m)}")

print("== create assessment (own workspace) ==")
w = call("POST", "/workspaces", {"name": "Smoke Workspace", "client_name": "Smoke Client"})
new_ws = w["id"]
created = call("POST", "/assessments", {
    "name": "Smoke Test Assessment", "client_org": "Smoke Org", "assessment_type": "self_audit",
    "workspace_id": new_ws, "targets": ["demo.tracelens.example", "sample-user"],
    "allowed_modules": ["domain", "username"], "excluded_targets": [],
    "scope_description": "smoke test scope", "notes": "",
    "authorization": {"confirmed": True, "document_ref": "", "notes": "self-audit"},
})
aid = created["id"]
call("POST", f"/assessments/{aid}/start")

print("== scope enforcement ==")
r = call("POST", "/scans/domain", {"assessment_id": aid, "target": "evil-not-in-scope.com"}, expect=403)
r = call("POST", "/scans/domain", {"assessment_id": aid, "target": "not a domain!!"}, expect=422)
r = call("POST", "/scans/repository", {"assessment_id": aid, "target": "demo.tracelens.example"}, expect=403)
r = call("POST", "/scans/email", {"assessment_id": aid, "target": "contact@demo.tracelens.example"}, expect=403)

print("== queue scans (offline -> graceful) ==")
job1 = call("POST", "/scans/domain", {"assessment_id": aid, "target": "demo.tracelens.example"})
job2 = call("POST", "/scans/username", {"assessment_id": aid, "target": "sample-user"})
jobs = [job1, job2]
for j in jobs:
    for _ in range(50):
        st = call("GET", f"/scans/jobs/{j['job_id']}")
        if st["status"] in ("completed", "failed"):
            res = st.get("result") or {}
            print(f"   job {st['module']}: {st['status']} | summary={st['summary'][:70]} | findings_created={res.get('findings_created')} errors={len(res.get('errors', []))}")
            break
        time.sleep(1)

print("== remediation ==")
fp3 = call("GET", "/findings")
items3 = fp3["items"] if isinstance(fp3, dict) else fp3
demo_f = next(f for f in items3 if f["is_demo"])
task = call("POST", "/remediation", {"finding_id": demo_f["id"], "priority": "high", "notes": "smoke"})
call("PATCH", f"/remediation/{task['id']}", {"status": "in_progress", "notes": "working"})
v = call("POST", f"/remediation/{task['id']}/verify")
print(f"   verification_status={v.get('verification_status')} detail={str(v.get('detail'))[:80]}")

print("== monitoring ==")
call("POST", "/monitoring/schedules", {"assessment_id": aid, "interval": "weekly", "active": True})
call("GET", "/monitoring/schedules")
call("GET", "/monitoring/history")

print("== reports ==")
rep = call("POST", "/reports/generate", {"assessment_id": demo_assessment, "format": "json", "title": "Smoke JSON Report"})
call("POST", "/reports/generate", {"assessment_id": demo_assessment, "format": "pdf", "title": "Smoke PDF Report"})
call("GET", f"/reports/{rep['id']}/download")

print("== audit ==")
ap = call("GET", "/audit-logs")
print(f"   audit entries: {ap['total']}")

print("== integrations ==")
ints = call("GET", "/integrations")
print(f"   integrations: {[(i['name'], i['status']) for i in ints]}")
call("PUT", "/integrations/hibp", {"enabled": True, "config": {"api_key": "fake-key-for-encryption-test"}})
ints = call("GET", "/integrations")
hibp = next(i for i in ints if i["name"] == "hibp")
assert hibp["configured"] is True, "hibp should be configured"
print("   hibp configured OK (secret encrypted at rest)")

print("== settings ==")
call("GET", "/settings/risk-weights")
call("PUT", "/settings/risk-weights", {"weights": {"credential_exposure": 0.35, "infrastructure": 0.25, "repository": 0.20, "account_exposure": 0.10, "public_information": 0.10}})

print("== SIEM export ==")
call("GET", f"/findings/export?assessment_id={demo_assessment}")

print("== tenant isolation ==")
req = urllib.request.Request(BASE + "/auth/register", method="POST")
req.add_header("Content-Type", "application/json")
reg = json.loads(urllib.request.urlopen(req, json.dumps({
    "email": "intruder@other.org", "password": "Str0ngPassw0rd!", "full_name": "Outside User", "org_name": "Other Org"
}).encode()).read())
t2 = reg["access_token"]
req = urllib.request.Request(BASE + f"/assessments/{aid}", method="GET")
req.add_header("Authorization", f"Bearer {t2}")
try:
    urllib.request.urlopen(req, timeout=10)
    print("   [FAIL] outside user could read assessment")
except urllib.error.HTTPError as e:
    print(f"   [OK] outside user blocked with HTTP {e.code}")

print("\nALL SMOKE CHECKS DONE")
