"""UAT-06 live probe: immutable comments and append-only 16-action activity.

Runs against a live `uvicorn run:app` server. Writes `evidence/uat-06-results.json`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import httpx

DB = os.environ.get("UAT06_DB", "/tmp/uat06-issuetrack.db")
PORT = os.environ.get("UAT06_PORT", "8139")
BASE = f"http://127.0.0.1:{PORT}"
OUT = "evidence/uat-06-results.json"

CANONICAL_ACTIONS = {
    "WORKSPACE_CREATED", "MEMBER_ADDED", "MEMBER_REMOVED",
    "MEMBER_ROLE_CHANGED", "MEMBER_ISSUES_UNASSIGNED", "PROJECT_CREATED",
    "PROJECT_UPDATED", "PROJECT_ARCHIVED", "PROJECT_UNARCHIVED",
    "ISSUE_CREATED", "ISSUE_UPDATED", "ISSUE_STATUS_CHANGED",
    "ISSUE_ASSIGNED", "ISSUE_UNASSIGNED", "ISSUE_DELETED", "COMMENT_ADDED",
}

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
        alice = auth(h, "alice.uat06@example.com", "Alice")
        bob = auth(h, "bob.uat06@example.com", "Bob")
        charlie = auth(h, "charlie.uat06@example.com", "Charlie")
        bob_id = h.get(f"{BASE}/api/me", headers=bob).json()["id"]
        carol_id = h.post(f"{BASE}/api/auth/register",
                          json={"email": "carol.uat06@example.com",
                                "password": "Password123!",
                                "display_name": "Carol"}).json()["id"]

        wid = h.post(f"{BASE}/api/workspaces", json={"name": "UAT-06 WS"},
                     headers=alice).json()["id"]
        h.post(f"{BASE}/api/workspaces/{wid}/members",
               json={"email": "bob.uat06@example.com", "role": "MEMBER"},
               headers=alice)
        h.post(f"{BASE}/api/workspaces/{wid}/members",
               json={"email": "carol.uat06@example.com", "role": "MEMBER"},
               headers=alice)
        pid = h.post(f"{BASE}/api/workspaces/{wid}/projects",
                     json={"name": "P1"}, headers=alice).json()["id"]
        iid = h.post(f"{BASE}/api/workspaces/{wid}/issues",
                     json={"project_id": pid, "title": "Comment target"},
                     headers=bob).json()["id"]

        # Step 1: comments on active issue, pagination, deleted/archived rules
        created = []
        for n in range(3):
            r = h.post(f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments",
                       json={"body": f"  Comment {n}  "}, headers=bob)
            check(f"1a comment {n} -> 201", r.status_code == 201,
                  r.status_code)
            body = r.json()
            check(f"1b comment {n} shape/author/UTC",
                  set(body) == {"id", "issue_id", "author_id", "body",
                                "created_at"} and
                  body["body"] == f"Comment {n}" and
                  body["author_id"] == bob_id and
                  body["created_at"].endswith("Z") and
                  len(body["created_at"]) == 20, body)
            created.append(body["id"])

        page1 = h.get(f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments"
                      "?page=1&page_size=2", headers=bob).json()
        check("1c comments pagination page 1",
              page1["page"] == 1 and page1["page_size"] == 2 and
              page1["total_items"] == 3 and page1["total_pages"] == 2 and
              [c["id"] for c in page1["items"]] == created[:2], page1)
        page2 = h.get(f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments"
                      "?page=2&page_size=2", headers=bob).json()
        check("1d comments pagination page 2",
              [c["id"] for c in page2["items"]] == created[2:], page2)

        for method in ("patch", "delete", "put"):
            r = getattr(h, method)(
                f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments/"
                f"{created[0]}", headers=alice)
            check(f"1e comment {method} rejected",
                  r.status_code in (404, 405), r.status_code)
        listed = h.get(f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments",
                       headers=bob).json()
        check("1f comments immutable after mutation attempts",
              [c["body"] for c in listed["items"]] ==
              ["Comment 0", "Comment 1", "Comment 2"], listed)

        doomed = h.post(f"{BASE}/api/workspaces/{wid}/issues",
                        json={"project_id": pid, "title": "Doomed"},
                        headers=bob).json()["id"]
        h.delete(f"{BASE}/api/workspaces/{wid}/issues/{doomed}",
                 headers=alice)
        deleted_comment = h.post(
            f"{BASE}/api/workspaces/{wid}/issues/{doomed}/comments",
            json={"body": "Too late"}, headers=bob)
        check("1g comment on deleted issue -> 404",
              deleted_comment.status_code == 404, deleted_comment.json())
        deleted_list = h.get(
            f"{BASE}/api/workspaces/{wid}/issues/{doomed}/comments",
            headers=bob)
        check("1h comment list on deleted issue -> 404",
              deleted_list.status_code == 404, deleted_list.status_code)

        h.patch(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                json={"archived": True}, headers=alice)
        archived_comment = h.post(
            f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments",
            json={"body": "Blocked"}, headers=bob)
        check("1i comment on archived project -> 409",
              archived_comment.status_code == 409, archived_comment.json())
        archived_list = h.get(
            f"{BASE}/api/workspaces/{wid}/issues/{iid}/comments",
            headers=bob)
        check("1j comment list on archived project -> 200",
              archived_list.status_code == 200, archived_list.status_code)
        h.patch(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                json={"archived": False}, headers=alice)

        # Step 2: exercise every canonical action, then read the feed
        h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                json={"title": "Renamed"}, headers=bob)
        h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                json={"status": "IN_PROGRESS"}, headers=bob)
        h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                json={"assignee_id": carol_id}, headers=bob)
        h.patch(f"{BASE}/api/workspaces/{wid}/issues/{iid}",
                json={"assignee_id": None}, headers=bob)
        h.patch(f"{BASE}/api/workspaces/{wid}/projects/{pid}",
                json={"description": "Edited"}, headers=alice)
        h.patch(f"{BASE}/api/workspaces/{wid}/members/{carol_id}",
                json={"role": "ADMIN"}, headers=alice)
        h.patch(f"{BASE}/api/workspaces/{wid}/members/{carol_id}",
                json={"role": "MEMBER"}, headers=alice)
        h.post(f"{BASE}/api/workspaces/{wid}/issues",
               json={"project_id": pid, "title": "Assigned to Bob",
                     "assignee_id": bob_id}, headers=alice)
        h.delete(f"{BASE}/api/workspaces/{wid}/members/{bob_id}",
                 headers=alice)

        feed = h.get(f"{BASE}/api/workspaces/{wid}/activity"
                     "?page=1&page_size=100", headers=alice)
        check("2a activity feed -> 200", feed.status_code == 200,
              feed.status_code)
        body = feed.json()
        events = body["items"]
        check("2b activity pagination metadata",
              body["page"] == 1 and body["page_size"] == 100 and
              body["total_items"] == len(events) and
              body["total_pages"] == 1, {k: body[k] for k in
                                         ("page", "page_size", "total_items",
                                          "total_pages")})
        small = h.get(f"{BASE}/api/workspaces/{wid}/activity"
                      "?page=1&page_size=20", headers=alice).json()
        check("2b2 activity page_size=20 envelope",
              small["page"] == 1 and small["page_size"] == 20 and
              len(small["items"]) == 20 and
              small["total_items"] == len(events) and
              small["total_pages"] == (len(events) + 19) // 20, small)
        actions = {e["action"] for e in events}
        check("2c all 16 canonical actions present",
              actions == CANONICAL_ACTIONS, sorted(actions))
        check("2d every action in canonical vocabulary",
              actions <= CANONICAL_ACTIONS, sorted(actions - CANONICAL_ACTIONS))
        check("2e event shape complete",
              all(set(e) == {"id", "workspace_id", "actor_id", "action",
                             "target_type", "target_id", "created_at"}
                  for e in events), len(events))
        check("2f event timestamps UTC ISO-8601 Z",
              all(e["created_at"].endswith("Z") and
                  len(e["created_at"]) == 20 for e in events), len(events))
        check("2g feed newest-first",
              events[0]["action"] == "MEMBER_ISSUES_UNASSIGNED" and
              events[1]["action"] == "MEMBER_REMOVED",
              [e["action"] for e in events[:3]])

        outsider = h.get(f"{BASE}/api/workspaces/{wid}/activity",
                         headers=charlie)
        check("2h outsider activity -> 404",
              outsider.status_code == 404 and
              outsider.json()["error"]["code"] == "NOT_FOUND",
              outsider.json())

        # Step 3: no mutation verbs on /activity
        before = h.get(f"{BASE}/api/workspaces/{wid}/activity?page_size=100",
                       headers=alice).json()["items"]
        for method in ("post", "put", "patch", "delete"):
            r = getattr(h, method)(f"{BASE}/api/workspaces/{wid}/activity",
                                   headers=alice)
            check(f"3a {method.upper()} /activity rejected",
                  r.status_code in (404, 405) and "error" in r.json(),
                  r.status_code)
        event_id = before[0]["id"]
        for method in ("get", "post", "patch", "delete"):
            r = getattr(h, method)(
                f"{BASE}/api/workspaces/{wid}/activity/{event_id}",
                headers=alice)
            check(f"3b {method.upper()} /activity/{{id}} -> 404",
                  r.status_code == 404, r.status_code)
        after = h.get(f"{BASE}/api/workspaces/{wid}/activity?page_size=100",
                      headers=alice).json()["items"]
        check("3c activity history unchanged", after == before, len(after))
finally:
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()

passed = sum(1 for r in results if r["pass"])
summary = {"uat": "UAT-06", "total": len(results), "passed": passed,
           "failed": len(results) - passed, "checks": results}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, indent=2)
print(f"\nUAT-06: {passed}/{len(results)} checks passed -> {OUT}")
sys.exit(0 if passed == len(results) else 1)
