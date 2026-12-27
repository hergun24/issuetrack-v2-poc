
"""UAT-04 live probe: project lifecycle, archive read-only, unarchive, dashboard.

Runs against a live `uvicorn run:app` server. Writes `evidence/uat-04-results.json`.
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import time

import httpx

DB = os.environ.get("UAT04_DB", "/tmp/uat04-issuetrack.db")
PORT = os.environ.get("UAT04_PORT", "8137")
BASE = f"http://127.0.0.1:{PORT}"
OUT = "evidence/uat-04-results.json"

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
        alice = auth(h, "alice.uat@example.com", "Alice")
        bob = auth(h, "bob.uat@example.com", "Bob")
        ws = h.post(f"{BASE}/api/workspaces", json={"name": "UAT-04 WS"},
                    headers=alice).json()
        wid = ws["id"]
        h.post(f"{BASE}/api/workspaces/{wid}/members",
               json={"email": "bob.uat@example.com", "role": "MEMBER"},
               headers=alice)
        ws2 = h.post(f"{BASE}/api/workspaces", json={"name": "Other WS"},
                     headers=alice).json()

        # Step 1: Bob creates P1 (with spoofed workspace_id) and a past-due issue
        p1 = h.post(f"{BASE}/api/workspaces/{wid}/projects",
                    json={"name": "P1", "description": "UAT project",
                          "workspace_id": ws2["id"]},
                    headers=bob)
        check("1a Bob POST /projects -> 201", p1.status_code == 201,
              p1.status_code)
        p1b = p1.json()
        pid = p1b["id"]
        check("1b workspace_id immutable (spoof ignored)",
              p1b["workspace_id"] == wid, p1b["workspace_id"])
        check("1c archived false on create", p1b["archived"] is False,
              p1b["archived"])

        yesterday = (datetime.datetime.now(datetime.timezone.utc).date()
                     - datetime.timedelta(days=1)).isoformat()
        issue = h.post(f"{BASE}/api/workspaces/{wid}/issues",
                       json={"project_id": pid, "title": "Past due issue",
                             "due_date": yesterday, "priority": "HIGH"},
                       headers=bob)
        check("1d Bob POST /issues -> 201", issue.status_code == 201,
              issue.status_code)
        iid = issue.json()["id"]

        # Step 2: Bob attempts to patch/archive P1
        attempt = h.patch(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                          json={"name": "Hijack"}, headers=bob)
        check("2a Bob PATCH project -> 403", attempt.status_code == 403,
              attempt.json())
        attempt2 = h.patch(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                           json={"archived": True}, headers=bob)
        check("2b Bob archive project -> 403", attempt2.status_code == 403,
              attempt2.json())

        # Step 3: Alice patches metadata, archives, reads, dashboard, conflicts
        edited = h.patch(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                         json={"name": "P1 (edited)",
                               "description": "Updated description"},
                         headers=alice)
        check("3a Alice PATCH metadata -> 200",
              edited.status_code == 200 and
              edited.json()["name"] == "P1 (edited)",
              edited.status_code)
        arch = h.patch(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                       json={"archived": True}, headers=alice)
        check("3b Alice archive -> 200 archived true",
              arch.status_code == 200 and arch.json()["archived"] is True,
              arch.status_code)
        listed = h.get(f"{BASE}/api/workspaces/{wid}/projects", headers=bob)
        check("3b GET projects still lists archived P1",
              listed.status_code == 200 and
              any(p["id"] == pid and p["archived"] is True
                  for p in listed.json()["items"]),
              listed.status_code)
        detail = h.get(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                       headers=bob)
        check("3c GET project detail -> 200 archived true",
              detail.status_code == 200 and
              detail.json()["archived"] is True, detail.status_code)
        issues = h.get(f"{BASE}/api/workspaces/{wid}/issues", headers=bob)
        check("3d GET issues -> 200 lists issue",
              issues.status_code == 200 and
              [i["id"] for i in issues.json()["items"]] == [iid],
              issues.status_code)
        idetail = h.get(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                        headers=bob)
        check("3e GET issue detail -> 200", idetail.status_code == 200,
              idetail.status_code)
        clist = h.get(f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments",
                      headers=bob)
        check("3f GET comments -> 200", clist.status_code == 200,
              clist.status_code)
        dash = h.get(f"{BASE}/api/workspaces/{wid}/dashboard", headers=bob)
        check("3g dashboard excludes archived project (overdue_count=0)",
              dash.status_code == 200 and
              dash.json()["overdue_count"] == 0 and
              dash.json()["overdue_issue_ids"] == [] and
              dash.json()["status_totals"]["OPEN"] == 0, dash.json())

        w1 = h.post(f"{BASE}/api/workspaces/{wid}/issues",
                    json={"project_id": pid, "title": "Blocked"}, headers=bob)
        check("3h issue create in archived project -> 409",
              w1.status_code == 409, w1.json())
        w2 = h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                     json={"title": "Blocked"}, headers=bob)
        check("3i issue patch in archived project -> 409",
              w2.status_code == 409, w2.json())
        w3 = h.delete(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                      headers=alice)
        check("3j issue delete in archived project -> 409",
              w3.status_code == 409, w3.json())
        w4 = h.post(f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments",
                    json={"body": "Blocked"}, headers=bob)
        check("3k comment create in archived project -> 409",
              w4.status_code == 409, w4.json())

        # Step 4: Bob unarchive -> 403, Alice unarchive -> 200, writes resume
        b_un = h.patch(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                       json={"archived": False}, headers=bob)
        check("4a Bob unarchive -> 403", b_un.status_code == 403,
              b_un.json())
        a_un = h.patch(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                       json={"archived": False}, headers=alice)
        check("4b Alice unarchive -> 200 archived false",
              a_un.status_code == 200 and a_un.json()["archived"] is False,
              a_un.status_code)
        upd = h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                      json={"title": "Updated after unarchive"}, headers=bob)
        check("4c issue patch after unarchive -> 200",
              upd.status_code == 200 and
              upd.json()["title"] == "Updated after unarchive",
              upd.status_code)
        dash2 = h.get(f"{BASE}/api/workspaces/{wid}/dashboard", headers=bob)
        check("4d dashboard includes project again (overdue_count=1)",
              dash2.status_code == 200 and
              dash2.json()["overdue_count"] == 1 and
              dash2.json()["overdue_issue_ids"] == [iid], dash2.json())

        actual = h.get(f"{BASE}/api/workspaces/{wid}/activity?page_size=100",
                       headers=alice).json()["items"]
        actions = [e["action"] for e in actual]
        expected_actions = {"PROJECT_CREATED", "PROJECT_UPDATED",
                            "PROJECT_ARCHIVED", "PROJECT_UNARCHIVED",
                            "ISSUE_CREATED", "ISSUE_UPDATED"}
        check("5a canonical project lifecycle activity events recorded",
              expected_actions <= set(actions), sorted(set(actions)))
finally:
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()

passed = sum(1 for r in results if r["pass"])
summary = {"uat": "UAT-04", "total": len(results), "passed": passed,
           "failed": len(results) - passed, "checks": results}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, indent=2)
print(f"\nUAT-04: {passed}/{len(results)} checks passed -> {OUT}")
sys.exit(0 if passed == len(results) else 1)
