"""UAT-07 live probe: dashboard aggregates, UTC overdue boundary, parity.

Runs against a live `uvicorn run:app` server. Writes `evidence/uat-07-results.json`.
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import time

import httpx

DB = os.environ.get("UAT07_DB", "/tmp/uat07-issuetrack.db")
PORT = os.environ.get("UAT07_PORT", "8140")
BASE = f"http://127.0.0.1:{PORT}"
OUT = "evidence/uat-07-results.json"

if os.path.exists(DB):
    os.remove(DB)

env = dict(os.environ, IT_DB_PATH=DB, PORT=PORT)
server = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "run:app", "--host", "127.0.0.1",
     "--port", PORT, "--log-level", "warning"],
    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

results: list[dict] = []


def check(name: str, condition: bool, detail: object = "") -> None:
    results.append({"check": name, "pass": bool(condition),
                    "detail": detail})
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name} {detail}")


def utc_date(days: int = 0) -> str:
    return (datetime.datetime.now(datetime.timezone.utc).date()
            + datetime.timedelta(days=days)).isoformat()


def auth(h: httpx.Client, email: str, name: str) -> dict:
    h.post(f"{BASE}/api/auth/register",
           json={"email": email, "password": "Password123!",
                 "display_name": name})
    r = h.post(f"{BASE}/api/auth/login",
               json={"email": email, "password": "Password123!"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


try:
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            if httpx.get(f"{BASE}/api/health", timeout=1).status_code == 200:
                break
        except Exception:
            time.sleep(0.2)
    health = httpx.get(f"{BASE}/api/health").json()
    check("server boot /api/health", health == {"status": "ok"}, health)

    with httpx.Client(timeout=10) as h:
        alice = auth(h, "alice.uat07@example.com", "Alice")
        bob = auth(h, "bob.uat07@example.com", "Bob")
        charlie = auth(h, "charlie.uat07@example.com", "Charlie")

        wid_a = h.post(f"{BASE}/api/workspaces", json={"name": "UAT-07 A"},
                       headers=alice).json()["id"]
        wid_b = h.post(f"{BASE}/api/workspaces", json={"name": "UAT-07 B"},
                       headers=alice).json()["id"]
        for wid in (wid_a, wid_b):
            h.post(f"{BASE}/api/workspaces/{wid}/members",
                   json={"email": "bob.uat07@example.com", "role": "MEMBER"},
                   headers=alice)
        pid_a = h.post(f"{BASE}/api/workspaces/{wid_a}/projects",
                       json={"name": "PA"}, headers=alice).json()["id"]
        pid_b = h.post(f"{BASE}/api/workspaces/{wid_b}/projects",
                       json={"name": "PB"}, headers=alice).json()["id"]

        def issue(wid: str, pid: str, title: str, **kw: object) -> dict:
            payload = {"project_id": pid, "title": title}
            payload.update(kw)
            r = h.post(f"{BASE}/api/workspaces/{wid}/issues", json=payload,
                       headers=bob)
            assert r.status_code == 201, r.text
            return r.json()

        # Step 1: seed workspace A across statuses/priorities/due dates
        overdue_open = issue(wid_a, pid_a, "Overdue open", priority="HIGH",
                             due_date=utc_date(-1))
        overdue_progress = issue(wid_a, pid_a, "Overdue progress",
                                 priority="CRITICAL", due_date=utc_date(-5))
        h.patch(f"{BASE}/api/workspaces/{wid_a}/issues/"
                f"{overdue_progress['id']}", json={"status": "IN_PROGRESS"},
                headers=bob)
        issue(wid_a, pid_a, "Due today", priority="MEDIUM",
              due_date=utc_date(0))
        tomorrow = issue(wid_a, pid_a, "Due tomorrow", priority="LOW",
                         due_date=utc_date(1))
        h.patch(f"{BASE}/api/workspaces/{wid_a}/issues/{tomorrow['id']}",
                json={"status": "IN_PROGRESS"}, headers=bob)
        issue(wid_a, pid_a, "No due date")
        resolved = issue(wid_a, pid_a, "Resolved overdue", priority="HIGH",
                         due_date=utc_date(-3))
        h.patch(f"{BASE}/api/workspaces/{wid_a}/issues/{resolved['id']}",
                json={"status": "RESOLVED"}, headers=bob)
        closed = issue(wid_a, pid_a, "Closed overdue", priority="LOW",
                       due_date=utc_date(-3))
        h.patch(f"{BASE}/api/workspaces/{wid_a}/issues/{closed['id']}",
                json={"status": "CLOSED"}, headers=bob)
        deleted = issue(wid_a, pid_a, "Deleted overdue", priority="CRITICAL",
                        due_date=utc_date(-3))
        h.delete(f"{BASE}/api/workspaces/{wid_a}/issues/{deleted['id']}",
                 headers=alice)

        archived_pid = h.post(f"{BASE}/api/workspaces/{wid_a}/projects",
                              json={"name": "Archived"},
                              headers=alice).json()["id"]
        issue(wid_a, archived_pid, "Archived overdue", priority="CRITICAL",
              due_date=utc_date(-3))
        h.patch(f"{BASE}/api/workspaces/{wid_a}/projects/{archived_pid}",
                json={"archived": True}, headers=alice)

        # Step 2: dashboard aggregates (AC-6.1, AC-6.2)
        dash = h.get(f"{BASE}/api/workspaces/{wid_a}/dashboard",
                     headers=bob)
        check("2a dashboard -> 200", dash.status_code == 200,
              dash.status_code)
        body = dash.json()
        check("2b dashboard shape",
              set(body) == {"status_totals", "priority_totals",
                            "overdue_count", "overdue_issue_ids"}, body)
        check("2c status_totals exact",
              body["status_totals"] == {"OPEN": 3, "IN_PROGRESS": 2,
                                        "RESOLVED": 1, "CLOSED": 1},
              body["status_totals"])
        check("2d priority_totals exact",
              body["priority_totals"] == {"LOW": 2, "MEDIUM": 2, "HIGH": 2,
                                          "CRITICAL": 1},
              body["priority_totals"])
        check("2e overdue_count == 2 (yesterday + 5 days ago)",
              body["overdue_count"] == 2, body["overdue_count"])
        check("2f overdue_issue_ids exact",
              set(body["overdue_issue_ids"]) == {overdue_open["id"],
                                                 overdue_progress["id"]},
              body["overdue_issue_ids"])
        check("2g today/null/RESOLVED/CLOSED/deleted/archived excluded",
              len(body["overdue_issue_ids"]) == 2, body["overdue_issue_ids"])

        # Step 3: parity with ?overdue=true (AC-6.4)
        filtered = h.get(f"{BASE}/api/workspaces/{wid_a}/issues"
                         "?overdue=true&page_size=100", headers=bob).json()
        check("3a overdue filter matches dashboard ids",
              {i["id"] for i in filtered["items"]} ==
              set(body["overdue_issue_ids"]),
              [i["id"] for i in filtered["items"]])
        not_overdue = h.get(f"{BASE}/api/workspaces/{wid_a}/issues"
                            "?overdue=false&page_size=100",
                            headers=bob).json()
        all_issues = h.get(f"{BASE}/api/workspaces/{wid_a}/issues"
                           "?page_size=100", headers=bob).json()
        check("3b overdue true/false partition all issues",
              len(filtered["items"]) + len(not_overdue["items"]) ==
              len(all_issues["items"]) and
              {i["id"] for i in filtered["items"]}.isdisjoint(
                  {i["id"] for i in not_overdue["items"]}),
              (len(filtered["items"]), len(not_overdue["items"]),
               len(all_issues["items"])))

        # Step 4: workspace isolation (AC-6.3)
        issue(wid_b, pid_b, "B overdue", due_date=utc_date(-2))
        issue(wid_b, pid_b, "B open")
        dash_b = h.get(f"{BASE}/api/workspaces/{wid_b}/dashboard",
                       headers=bob).json()
        check("4a workspace B dashboard isolated",
              dash_b["status_totals"] == {"OPEN": 2, "IN_PROGRESS": 0,
                                          "RESOLVED": 0, "CLOSED": 0} and
              dash_b["overdue_count"] == 1 and
              len(dash_b["overdue_issue_ids"]) == 1, dash_b)
        dash_a2 = h.get(f"{BASE}/api/workspaces/{wid_a}/dashboard",
                        headers=bob).json()
        check("4b workspace A dashboard unchanged by B",
              dash_a2 == body, dash_a2)

        # Step 5: outsider 404 (AC-6.3 / AC-2.6)
        outsider = h.get(f"{BASE}/api/workspaces/{wid_a}/dashboard",
                         headers=charlie)
        check("5a outsider dashboard -> 404",
              outsider.status_code == 404 and
              outsider.json()["error"]["code"] == "NOT_FOUND",
              outsider.json())
finally:
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()

passed = sum(1 for r in results if r["pass"])
summary = {"uat": "UAT-07", "total": len(results), "passed": passed,
           "failed": len(results) - passed, "checks": results}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, indent=2)
print(f"\nUAT-07: {passed}/{len(results)} checks passed -> {OUT}")
sys.exit(0 if passed == len(results) else 1)
