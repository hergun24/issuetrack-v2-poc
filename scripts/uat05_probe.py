"""UAT-05 live probe: issue CRUD, defaults, assignee validation, 16 transitions.

Runs against a live `uvicorn run:app` server. Writes `evidence/uat-05-results.json`.
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import time

import httpx

DB = os.environ.get("UAT05_DB", "/tmp/uat05-issuetrack.db")
PORT = os.environ.get("UAT05_PORT", "8138")
BASE = f"http://127.0.0.1:{PORT}"
OUT = "evidence/uat-05-results.json"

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


def auth(h: httpx.Client, email: str, name: str) -> dict:
    h.post(f"{BASE}/api/auth/register",
           json={"email": email, "password": "Password123!",
                 "display_name": name})
    r = h.post(f"{BASE}/api/auth/login",
               json={"email": email, "password": "Password123!"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def utc_date(days: int = 0) -> str:
    return (datetime.datetime.now(datetime.timezone.utc).date()
            + datetime.timedelta(days=days)).isoformat()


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
        alice = auth(h, "alice.uat05@example.com", "Alice")
        bob = auth(h, "bob.uat05@example.com", "Bob")
        charlie = auth(h, "charlie.uat05@example.com", "Charlie")
        bob_id = h.get(f"{BASE}/api/me", headers=bob).json()["id"]
        charlie_id = h.get(f"{BASE}/api/me", headers=charlie).json()["id"]

        ws = h.post(f"{BASE}/api/workspaces", json={"name": "UAT-05 WS"},
                    headers=alice).json()
        wid = ws["id"]
        h.post(f"{BASE}/api/workspaces/{wid}/members",
               json={"email": "bob.uat05@example.com", "role": "MEMBER"},
               headers=alice)
        pid = h.post(f"{BASE}/api/workspaces/{wid}/projects",
                     json={"name": "P1"}, headers=alice).json()["id"]

        # Step 1: defaults
        created = h.post(f"{BASE}/api/workspaces/{wid}/issues",
                         json={"project_id": pid, "title": "Fix login timeout"},
                         headers=bob)
        check("1a Bob POST /issues -> 201", created.status_code == 201,
              created.status_code)
        issue = created.json()
        iid = issue["id"]
        check("1b defaults BUG/OPEN/MEDIUM/null/null",
              issue["type"] == "BUG" and issue["status"] == "OPEN" and
              issue["priority"] == "MEDIUM" and
              issue["assignee_id"] is None and issue["due_date"] is None,
              {k: issue[k] for k in ("type", "status", "priority",
                                     "assignee_id", "due_date")})

        # Step 2: updates, due dates, assignee validation
        upd = h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                      json={"description": "Repro steps",
                            "priority": "HIGH"}, headers=bob)
        check("2a PATCH description/priority -> 200",
              upd.status_code == 200 and
              upd.json()["description"] == "Repro steps" and
              upd.json()["priority"] == "HIGH", upd.status_code)
        for label, value in (("past", utc_date(-1)), ("today", utc_date(0)),
                             ("future", utc_date(3)), ("null", None)):
            r = h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                        json={"due_date": value}, headers=bob)
            check(f"2b due_date {label} -> 200",
                  r.status_code == 200 and r.json()["due_date"] == value,
                  r.status_code)
        bad = h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                      json={"due_date": "2026-13-40"}, headers=bob)
        check("2c malformed due_date -> 422", bad.status_code == 422,
              bad.json())
        outsider = h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                           json={"assignee_id": charlie_id}, headers=bob)
        check("2d outside-workspace assignee -> 422",
              outsider.status_code == 422, outsider.json())
        assigned = h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                           json={"assignee_id": bob_id}, headers=bob)
        check("2e assign Bob -> 200", assigned.status_code == 200 and
              assigned.json()["assignee_id"] == bob_id, assigned.status_code)
        cleared = h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                          json={"assignee_id": None}, headers=bob)
        check("2f clear assignee -> 200 null",
              cleared.status_code == 200 and
              cleared.json()["assignee_id"] is None, cleared.status_code)

        # Step 3: all 16 status transitions
        statuses = ("OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED")
        transitions_ok = True
        for source in statuses:
            for target in statuses:
                h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                        json={"status": source}, headers=bob)
                r = h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                            json={"status": target}, headers=bob)
                if r.status_code != 200 or r.json()["status"] != target:
                    transitions_ok = False
        check("3a all 16 status transitions -> 200", transitions_ok)

        # Step 4: filters + pagination
        h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                json={"status": "OPEN", "priority": "HIGH",
                      "assignee_id": bob_id, "due_date": utc_date(-1)},
                headers=bob)
        second = h.post(f"{BASE}/api/workspaces/{wid}/issues",
                        json={"project_id": pid, "title": "Second",
                              "priority": "LOW"}, headers=bob).json()
        h.patch(f"{BASE}/api/workspaces/{wid}/issues/{second['id']}",
                json={"status": "IN_PROGRESS"}, headers=bob)

        def ids(query: str) -> list[str]:
            r = h.get(f"{BASE}/api/workspaces/{wid}/issues{query}",
                      headers=bob)
            return [i["id"] for i in r.json()["items"]]

        check("4a filter status=OPEN", ids("?status=OPEN") == [iid],
              ids("?status=OPEN"))
        check("4b filter priority=LOW",
              ids("?priority=LOW") == [second["id"]], ids("?priority=LOW"))
        check("4c filter assignee_id",
              ids(f"?assignee_id={bob_id}") == [iid],
              ids(f"?assignee_id={bob_id}"))
        check("4d filter overdue=true", ids("?overdue=true") == [iid],
              ids("?overdue=true"))
        page = h.get(f"{BASE}/api/workspaces/{wid}/issues?page=1&page_size=1",
                     headers=bob).json()
        check("4e pagination envelope",
              page["page"] == 1 and page["page_size"] == 1 and
              page["total_items"] == 2 and page["total_pages"] == 2 and
              len(page["items"]) == 1, page)

        # Step 5: deletion
        denied = h.delete(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                          headers=bob)
        check("5a Bob DELETE issue -> 403", denied.status_code == 403,
              denied.json())
        deleted = h.delete(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                           headers=alice)
        check("5b Alice DELETE issue -> 204", deleted.status_code == 204,
              deleted.status_code)
        detail = h.get(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                       headers=bob)
        check("5c deleted issue detail -> 404", detail.status_code == 404,
              detail.status_code)
        listed = h.get(f"{BASE}/api/workspaces/{wid}/issues", headers=bob)
        check("5d deleted issue absent from list",
              listed.status_code == 200 and
              [i["id"] for i in listed.json()["items"]] == [second["id"]],
              listed.status_code)
        dash = h.get(f"{BASE}/api/workspaces/{wid}/dashboard", headers=bob)
        check("5e deleted issue absent from dashboard",
              dash.status_code == 200 and
              dash.json()["overdue_count"] == 0 and
              dash.json()["status_totals"]["OPEN"] == 0, dash.json())
        comment = h.post(f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments",
                         json={"body": "Too late"}, headers=bob)
        check("5f comment on deleted issue -> 404",
              comment.status_code == 404, comment.json())
        events = h.get(f"{BASE}/api/workspaces/{wid}/activity?page_size=100",
                       headers=alice).json()["items"]
        actions = [e["action"] for e in events]
        check("5g ISSUE_DELETED preserved in activity",
              "ISSUE_DELETED" in actions, sorted(set(actions)))
        check("5h ISSUE_ASSIGNED/UNASSIGNED/STATUS_CHANGED/UPDATED present",
              {"ISSUE_ASSIGNED", "ISSUE_UNASSIGNED", "ISSUE_STATUS_CHANGED",
               "ISSUE_UPDATED"} <= set(actions), sorted(set(actions)))

        # Step 6: AC-2.8 member removal auto-unassign (UAT-03 path)
        beta = h.post(f"{BASE}/api/workspaces", json={"name": "UAT-05 Beta"},
                      headers=alice).json()
        beta_id = beta["id"]
        h.post(f"{BASE}/api/workspaces/{beta_id}/members",
               json={"email": "bob.uat05@example.com", "role": "MEMBER"},
               headers=alice)
        beta_pid = h.post(f"{BASE}/api/workspaces/{beta_id}/projects",
                          json={"name": "P2"}, headers=alice).json()["id"]
        beta_issue = h.post(f"{BASE}/api/workspaces/{beta_id}/issues",
                            json={"project_id": beta_pid, "title": "Beta",
                                  "assignee_id": bob_id},
                            headers=alice).json()
        alpha_issue = h.post(f"{BASE}/api/workspaces/{wid}/issues",
                             json={"project_id": pid, "title": "Alpha",
                                   "assignee_id": bob_id},
                             headers=alice).json()
        removed = h.delete(f"{BASE}/api/workspaces/{wid}/members/{bob_id}",
                           headers=alice)
        check("6a Alice DELETE member -> 204", removed.status_code == 204,
              removed.status_code)
        alpha_detail = h.get(
            f"{BASE}/api/workspaces/{wid}/issues/{alpha_issue['id']}",
            headers=alice).json()
        check("6b Alpha issue unassigned",
              alpha_detail["assignee_id"] is None,
              alpha_detail["assignee_id"])
        beta_detail = h.get(
            f"{BASE}/api/workspaces/{beta_id}/issues/{beta_issue['id']}",
            headers=alice).json()
        check("6c Beta issue assignment untouched",
              beta_detail["assignee_id"] == bob_id,
              beta_detail["assignee_id"])
        events = h.get(f"{BASE}/api/workspaces/{wid}/activity?page_size=100",
                       headers=alice).json()["items"]
        unassigned = [e for e in events
                      if e["action"] == "MEMBER_ISSUES_UNASSIGNED"]
        check("6d MEMBER_REMOVED + MEMBER_ISSUES_UNASSIGNED recorded",
              "MEMBER_REMOVED" in [e["action"] for e in events] and
              [e["target_id"] for e in unassigned] == [alpha_issue["id"]],
              [e["target_id"] for e in unassigned])
        revoked = h.get(f"{BASE}/api/workspaces/{wid}/issues", headers=bob)
        check("6e removed member next request -> 404",
              revoked.status_code == 404, revoked.status_code)
finally:
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()

passed = sum(1 for r in results if r["pass"])
summary = {"uat": "UAT-05", "total": len(results), "passed": passed,
           "failed": len(results) - passed, "checks": results}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, indent=2)
print(f"\nUAT-05: {passed}/{len(results)} checks passed -> {OUT}")
sys.exit(0 if passed == len(results) else 1)
