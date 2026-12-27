"""Slice 4 - Issue #7: full issues domain, AC-2.8, comments & dashboard parity.

Covers AC-2.8 (member removal auto-unassign), AC-4.1..AC-4.10 (issues domain),
AC-5.1..AC-5.5 (comments & activity depth) and AC-6.1..AC-6.4 (dashboard and
overdue parity) end to end over HTTP.
"""

from __future__ import annotations

import datetime
import sqlite3

from fastapi.testclient import TestClient

from tests.conftest import login

CANONICAL_ACTIONS = {
    "WORKSPACE_CREATED", "MEMBER_ADDED", "MEMBER_REMOVED",
    "MEMBER_ROLE_CHANGED", "MEMBER_ISSUES_UNASSIGNED", "PROJECT_CREATED",
    "PROJECT_UPDATED", "PROJECT_ARCHIVED", "PROJECT_UNARCHIVED",
    "ISSUE_CREATED", "ISSUE_UPDATED", "ISSUE_STATUS_CHANGED",
    "ISSUE_ASSIGNED", "ISSUE_UNASSIGNED", "ISSUE_DELETED", "COMMENT_ADDED",
}

STATUSES = ("OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED")
PRIORITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


# --- helpers --------------------------------------------------------------


def register(client: TestClient, email: str, display_name: str) -> str:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Password123!",
              "display_name": display_name},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def headers_for(client: TestClient, email: str) -> dict:
    return {"Authorization": f"Bearer {login(client, email, 'Password123!')}"}


def db_rows(db_path: str, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def utc_date(days: int = 0) -> str:
    return (datetime.datetime.now(datetime.timezone.utc).date()
            + datetime.timedelta(days=days)).isoformat()


class IssueFixture:
    """Alice (ADMIN), Bob (MEMBER), Carol (MEMBER), Dave (outsider).

    Alpha has project P1; Beta has project P2. Bob is a member of both
    workspaces so AC-2.8 can prove cross-workspace assignment isolation.
    """

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.alice_id = register(client, "alice@example.com", "Alice")
        self.bob_id = register(client, "bob@example.com", "Bob")
        self.carol_id = register(client, "carol@example.com", "Carol")
        self.dave_id = register(client, "dave@example.com", "Dave")
        self.alice = headers_for(client, "alice@example.com")
        self.bob = headers_for(client, "bob@example.com")
        self.carol = headers_for(client, "carol@example.com")
        self.dave = headers_for(client, "dave@example.com")

        self.alpha_id = self._workspace("Alpha")
        self.beta_id = self._workspace("Beta")
        for wid in (self.alpha_id, self.beta_id):
            for email in ("bob@example.com", "carol@example.com"):
                added = client.post(
                    f"/api/workspaces/{wid}/members",
                    json={"email": email, "role": "MEMBER"},
                    headers=self.alice)
                assert added.status_code == 201, added.text

        self.project_id = self._project(self.alpha_id, "P1")
        self.beta_project_id = self._project(self.beta_id, "P2")

    def _workspace(self, name: str) -> str:
        response = self.client.post("/api/workspaces", json={"name": name},
                                    headers=self.alice)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def _project(self, wid: str, name: str) -> str:
        response = self.client.post(
            f"/api/workspaces/{wid}/projects", json={"name": name},
            headers=self.alice)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def create_issue(self, headers: dict, wid: str | None = None,
                     project_id: str | None = None, **overrides: object
                     ) -> dict:
        payload = {
            "project_id": project_id or self.project_id,
            "title": "Issue title",
        }
        payload.update(overrides)
        response = self.client.post(
            f"/api/workspaces/{wid or self.alpha_id}/issues", json=payload,
            headers=headers)
        assert response.status_code == 201, response.text
        return response.json()

    def patch_issue(self, iid: str, body: dict, headers: dict | None = None,
                    wid: str | None = None) -> dict:
        response = self.client.patch(
            f"/api/workspaces/{wid or self.alpha_id}/issues/{iid}",
            json=body, headers=headers or self.bob)
        assert response.status_code == 200, response.text
        return response.json()

    def list_issues(self, query: str = "", headers: dict | None = None,
                    wid: str | None = None) -> dict:
        response = self.client.get(
            f"/api/workspaces/{wid or self.alpha_id}/issues{query}",
            headers=headers or self.bob)
        assert response.status_code == 200, response.text
        return response.json()

    def events(self, wid: str | None = None) -> list[dict]:
        response = self.client.get(
            f"/api/workspaces/{wid or self.alpha_id}/activity?page_size=100",
            headers=self.alice)
        assert response.status_code == 200, response.text
        return response.json()["items"]

    def actions(self, wid: str | None = None) -> list[str]:
        return [e["action"] for e in self.events(wid)]

    def archive(self, wid: str | None = None,
                project_id: str | None = None) -> None:
        response = self.client.patch(
            f"/api/workspaces/{wid or self.alpha_id}/projects/"
            f"{project_id or self.project_id}",
            json={"archived": True}, headers=self.alice)
        assert response.status_code == 200, response.text


def fx(client: TestClient) -> IssueFixture:
    return IssueFixture(client)


# =========================================================================
# AC-2.8 - member removal auto-unassigns workspace issues and audits
# =========================================================================


def test_ac28_member_removal_unassigns_workspace_issues_and_audits(
    client: TestClient
) -> None:
    f = fx(client)
    alpha_one = f.create_issue(f.bob, assignee_id=f.bob_id, title="A1")
    alpha_two = f.create_issue(f.bob, assignee_id=f.bob_id, title="A2")
    beta_one = f.create_issue(f.bob, wid=f.beta_id,
                              project_id=f.beta_project_id,
                              assignee_id=f.bob_id, title="B1")

    removed = client.delete(
        f"/api/workspaces/{f.alpha_id}/members/{f.bob_id}",
        headers=f.alice)
    assert removed.status_code == 204, removed.text
    assert removed.content == b""

    for issue in (alpha_one, alpha_two):
        detail = client.get(
            f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
            headers=f.alice)
        assert detail.status_code == 200
        assert detail.json()["assignee_id"] is None

    beta_detail = client.get(
        f"/api/workspaces/{f.beta_id}/issues/{beta_one['id']}",
        headers=f.alice)
    assert beta_detail.status_code == 200
    assert beta_detail.json()["assignee_id"] == f.bob_id

    events = f.events()
    assert "MEMBER_REMOVED" in [e["action"] for e in events]
    unassigned = [e for e in events
                  if e["action"] == "MEMBER_ISSUES_UNASSIGNED"]
    assert len(unassigned) == 2
    assert {e["target_id"] for e in unassigned} == {
        alpha_one["id"], alpha_two["id"]}
    assert all(e["target_type"] == "issue" for e in unassigned)
    assert all(e["workspace_id"] == f.alpha_id for e in unassigned)
    assert all(e["actor_id"] == f.alice_id for e in unassigned)

    # Removed member's next workspace-scoped request -> 404 (AC-2.9).
    denied = client.get(f"/api/workspaces/{f.alpha_id}/issues",
                        headers=f.bob)
    assert denied.status_code == 404
    assert denied.json()["error"]["code"] == "NOT_FOUND"


def test_ac28_member_removal_skips_deleted_issues_and_other_assignees(
    client: TestClient
) -> None:
    f = fx(client)
    deleted = f.create_issue(f.bob, assignee_id=f.bob_id, title="Deleted")
    kept = f.create_issue(f.bob, assignee_id=f.bob_id, title="Kept")
    carol_issue = f.create_issue(f.bob, assignee_id=f.carol_id,
                                 title="Carol's")
    assert client.delete(
        f"/api/workspaces/{f.alpha_id}/issues/{deleted['id']}",
        headers=f.alice).status_code == 204

    assert client.delete(
        f"/api/workspaces/{f.alpha_id}/members/{f.bob_id}",
        headers=f.alice).status_code == 204

    unassigned = [e for e in f.events()
                  if e["action"] == "MEMBER_ISSUES_UNASSIGNED"]
    assert [e["target_id"] for e in unassigned] == [kept["id"]]
    carol_detail = client.get(
        f"/api/workspaces/{f.alpha_id}/issues/{carol_issue['id']}",
        headers=f.alice).json()
    assert carol_detail["assignee_id"] == f.carol_id


def test_ac28_member_removal_without_assigned_issues_emits_only_removed(
    client: TestClient
) -> None:
    f = fx(client)
    assert client.delete(
        f"/api/workspaces/{f.alpha_id}/members/{f.bob_id}",
        headers=f.alice).status_code == 204
    actions = f.actions()
    assert "MEMBER_REMOVED" in actions
    assert "MEMBER_ISSUES_UNASSIGNED" not in actions


# =========================================================================
# AC-4.1 - issue creation with contract defaults
# =========================================================================


def test_ac41_create_issue_defaults_and_created_event(
    client: TestClient
) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="  Fix login timeout  ")
    assert issue["title"] == "Fix login timeout"
    assert issue["type"] == "BUG"
    assert issue["status"] == "OPEN"
    assert issue["priority"] == "MEDIUM"
    assert issue["assignee_id"] is None
    assert issue["due_date"] is None
    assert issue["description"] is None
    assert issue["workspace_id"] == f.alpha_id
    assert issue["project_id"] == f.project_id
    assert issue["created_at"].endswith("Z")
    assert issue["updated_at"].endswith("Z")
    assert set(issue) == {
        "id", "workspace_id", "project_id", "title", "description", "type",
        "status", "priority", "assignee_id", "due_date", "created_at",
        "updated_at"}

    events = [e for e in f.events() if e["action"] == "ISSUE_CREATED"]
    assert len(events) == 1
    assert events[0]["target_type"] == "issue"
    assert events[0]["target_id"] == issue["id"]
    assert events[0]["actor_id"] == f.bob_id


def test_ac41_create_ignores_client_supplied_status_and_workspace(
    client: TestClient
) -> None:
    f = fx(client)
    issue = f.create_issue(
        f.bob, title="Spoofed", status="CLOSED", workspace_id=f.beta_id,
        id="forced-id", deleted=True)
    assert issue["status"] == "OPEN"
    assert issue["workspace_id"] == f.alpha_id
    assert issue["id"] != "forced-id"


# =========================================================================
# AC-4.2 - workspace-scoped non-deleted issue listing
# =========================================================================


def test_ac42_list_excludes_deleted_and_other_workspace_issues(
    client: TestClient
) -> None:
    f = fx(client)
    kept = f.create_issue(f.bob, title="Kept")
    deleted = f.create_issue(f.bob, title="Deleted")
    beta_issue = f.create_issue(f.bob, wid=f.beta_id,
                                project_id=f.beta_project_id, title="Beta")
    assert client.delete(
        f"/api/workspaces/{f.alpha_id}/issues/{deleted['id']}",
        headers=f.alice).status_code == 204

    alpha_list = f.list_issues()
    assert [i["id"] for i in alpha_list["items"]] == [kept["id"]]
    assert alpha_list["total_items"] == 1

    beta_list = f.list_issues(wid=f.beta_id)
    assert [i["id"] for i in beta_list["items"]] == [beta_issue["id"]]


# =========================================================================
# AC-4.3 - field updates persist and advance timestamp
# =========================================================================


def test_ac43_patch_persists_fields_and_advances_updated_at(
    client: TestClient
) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Original")
    updated = f.patch_issue(issue["id"], {
        "title": "Renamed",
        "description": "  New description  ",
        "type": "TASK",
        "priority": "HIGH",
    })
    assert updated["title"] == "Renamed"
    assert updated["description"] == "New description"
    assert updated["type"] == "TASK"
    assert updated["priority"] == "HIGH"
    assert updated["updated_at"].endswith("Z")
    assert updated["updated_at"] > issue["updated_at"]
    assert updated["created_at"] == issue["created_at"]

    detail = client.get(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
        headers=f.bob).json()
    assert detail["title"] == "Renamed"
    assert detail["priority"] == "HIGH"
    assert "ISSUE_UPDATED" in f.actions()


def test_ac43_patch_ignores_immutable_fields(client: TestClient) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Immutable check")
    updated = f.patch_issue(issue["id"], {
        "title": "Still mutable",
        "workspace_id": f.beta_id,
        "project_id": f.beta_project_id,
        "id": "forced-id",
        "deleted": True,
    })
    assert updated["id"] == issue["id"]
    assert updated["workspace_id"] == f.alpha_id
    assert updated["project_id"] == f.project_id


# =========================================================================
# AC-4.4 - assignee workspace membership validation and clearing
# =========================================================================


def test_ac44_assignee_membership_validation_and_clearing(
    client: TestClient
) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Assignable")

    outsider = client.patch(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
        json={"assignee_id": f.dave_id}, headers=f.bob)
    assert outsider.status_code == 422
    assert outsider.json()["error"]["code"] == "VALIDATION_ERROR"

    unknown = client.patch(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
        json={"assignee_id": "no-such-user"}, headers=f.bob)
    assert unknown.status_code == 422

    assigned = f.patch_issue(issue["id"], {"assignee_id": f.carol_id})
    assert assigned["assignee_id"] == f.carol_id

    cleared = f.patch_issue(issue["id"], {"assignee_id": None})
    assert cleared["assignee_id"] is None

    actions = f.actions()
    assert "ISSUE_ASSIGNED" in actions
    assert "ISSUE_UNASSIGNED" in actions


# =========================================================================
# AC-4.5 - admin-only issue deletion
# =========================================================================


def test_ac45_delete_issue_admin_only_and_audited(client: TestClient) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Delete me")

    denied = client.delete(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
        headers=f.bob)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "FORBIDDEN"

    deleted = client.delete(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
        headers=f.alice)
    assert deleted.status_code == 204
    assert deleted.content == b""

    events = [e for e in f.events() if e["action"] == "ISSUE_DELETED"]
    assert len(events) == 1
    assert events[0]["target_type"] == "issue"
    assert events[0]["target_id"] == issue["id"]
    assert events[0]["actor_id"] == f.alice_id


# =========================================================================
# AC-4.6 - date-only due date semantics
# =========================================================================


def test_ac46_due_date_matrix_and_malformed_rejection(
    client: TestClient
) -> None:
    f = fx(client)
    for value in (None, utc_date(-2), utc_date(0), utc_date(3)):
        issue = f.create_issue(f.bob, title=f"Due {value}", due_date=value)
        assert issue["due_date"] == value
        patched = f.patch_issue(issue["id"], {"due_date": value})
        assert patched["due_date"] == value

    for bad in ("2026-13-40", "2026-02-30", "2026-01-01T00:00:00Z",
                "01/02/2026", " 2026-01-01", "2026-1-1", 20260101):
        response = client.post(
            f"/api/workspaces/{f.alpha_id}/issues",
            json={"project_id": f.project_id, "title": "Bad date",
                  "due_date": bad},
            headers=f.bob)
        assert response.status_code == 422, (bad, response.text)
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    issue = f.create_issue(f.bob, title="Clear due date",
                           due_date=utc_date(-1))
    cleared = f.patch_issue(issue["id"], {"due_date": None})
    assert cleared["due_date"] is None


def test_ac46_null_due_date_never_overdue(client: TestClient) -> None:
    f = fx(client)
    f.create_issue(f.bob, title="No due date", due_date=None)
    dashboard = client.get(f"/api/workspaces/{f.alpha_id}/dashboard",
                           headers=f.bob).json()
    assert dashboard["overdue_count"] == 0
    assert dashboard["overdue_issue_ids"] == []


# =========================================================================
# AC-4.7 - issue list filters and pagination envelope
# =========================================================================


def test_ac47_filters_status_priority_assignee_and_overdue(
    client: TestClient
) -> None:
    f = fx(client)
    open_high = f.create_issue(f.bob, title="Open high", priority="HIGH",
                               assignee_id=f.bob_id,
                               due_date=utc_date(-1))
    in_progress_low = f.create_issue(f.bob, title="In progress low",
                                     priority="LOW",
                                     assignee_id=f.carol_id,
                                     due_date=utc_date(2))
    resolved_high = f.create_issue(f.bob, title="Resolved high",
                                   priority="HIGH", assignee_id=f.bob_id,
                                   due_date=utc_date(-3))
    f.patch_issue(resolved_high["id"], {"status": "RESOLVED"})
    closed_low = f.create_issue(f.bob, title="Closed low", priority="LOW",
                                due_date=utc_date(-3))
    f.patch_issue(closed_low["id"], {"status": "CLOSED"})
    f.patch_issue(in_progress_low["id"], {"status": "IN_PROGRESS"})

    def ids(query: str) -> list[str]:
        return [i["id"] for i in f.list_issues(query)["items"]]

    assert ids("?status=OPEN") == [open_high["id"]]
    assert ids("?status=IN_PROGRESS") == [in_progress_low["id"]]
    assert ids("?status=RESOLVED") == [resolved_high["id"]]
    assert ids("?status=CLOSED") == [closed_low["id"]]
    assert ids("?priority=HIGH") == [open_high["id"], resolved_high["id"]]
    assert ids("?priority=LOW") == [in_progress_low["id"], closed_low["id"]]
    assert ids(f"?assignee_id={f.bob_id}") == [
        open_high["id"], resolved_high["id"]]
    assert ids(f"?assignee_id={f.carol_id}") == [in_progress_low["id"]]
    assert ids("?overdue=true") == [open_high["id"]]
    assert ids("?overdue=false") == [
        in_progress_low["id"], resolved_high["id"], closed_low["id"]]
    assert ids("?status=OPEN&priority=HIGH&overdue=true") == [
        open_high["id"]]
    assert ids("?status=OPEN&priority=LOW") == []

    # Empty filter values are treated as absent.
    assert len(ids("?status=&priority=&assignee_id=&overdue=")) == 4


def test_ac47_filter_validation_errors(client: TestClient) -> None:
    f = fx(client)
    for query in ("?status=DONE", "?priority=URGENT", "?overdue=maybe",
                  "?overdue=1", "?page=0", "?page_size=101"):
        response = client.get(
            f"/api/workspaces/{f.alpha_id}/issues{query}", headers=f.bob)
        assert response.status_code == 422, (query, response.text)
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_ac47_pagination_envelope_no_overlap(client: TestClient) -> None:
    f = fx(client)
    created = [f.create_issue(f.bob, title=f"Issue {n}")["id"]
               for n in range(5)]

    first = f.list_issues("?page=1&page_size=2")
    second = f.list_issues("?page=2&page_size=2")
    third = f.list_issues("?page=3&page_size=2")
    assert first["page"] == 1 and first["page_size"] == 2
    assert first["total_items"] == 5 and first["total_pages"] == 3
    assert len(first["items"]) == 2
    assert len(second["items"]) == 2
    assert len(third["items"]) == 1

    seen = [i["id"] for page in (first, second, third)
            for i in page["items"]]
    assert seen == created
    assert len(set(seen)) == 5

    beyond = f.list_issues("?page=4&page_size=2")
    assert beyond["items"] == []
    assert beyond["total_items"] == 5
    assert beyond["total_pages"] == 3


# =========================================================================
# AC-4.8 - unrestricted 16-pair status transitions
# =========================================================================


def test_ac48_all_sixteen_status_transitions_succeed(
    client: TestClient
) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Transition target")
    for source in STATUSES:
        for target in STATUSES:
            f.patch_issue(issue["id"], {"status": source})
            response = client.patch(
                f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
                json={"status": target}, headers=f.bob)
            assert response.status_code == 200, (source, target,
                                                 response.text)
            assert response.json()["status"] == target
    detail = client.get(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
        headers=f.bob).json()
    assert detail["status"] == "CLOSED"


def test_ac48_invalid_status_is_422(client: TestClient) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Invalid status")
    response = client.patch(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
        json={"status": "DONE"}, headers=f.bob)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


# =========================================================================
# AC-4.9 - canonical activity event selection on issue patch
# =========================================================================


def test_ac49_patch_event_selection_matrix(client: TestClient) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Event selection")

    def last_action() -> str:
        return f.events()[0]["action"]

    f.patch_issue(issue["id"], {"status": "IN_PROGRESS"})
    assert last_action() == "ISSUE_STATUS_CHANGED"

    f.patch_issue(issue["id"], {"assignee_id": f.carol_id})
    assert last_action() == "ISSUE_ASSIGNED"

    f.patch_issue(issue["id"], {"assignee_id": None})
    assert last_action() == "ISSUE_UNASSIGNED"

    f.patch_issue(issue["id"], {"title": "Renamed"})
    assert last_action() == "ISSUE_UPDATED"

    f.patch_issue(issue["id"], {"priority": "HIGH"})
    assert last_action() == "ISSUE_UPDATED"

    f.patch_issue(issue["id"], {"status": "RESOLVED", "priority": "LOW"})
    assert last_action() == "ISSUE_UPDATED"

    f.patch_issue(issue["id"], {"assignee_id": f.bob_id,
                                "title": "Multi field"})
    assert last_action() == "ISSUE_UPDATED"

    before = len(f.events())
    f.patch_issue(issue["id"], {})
    assert len(f.events()) == before


# =========================================================================
# AC-4.10 - deleted issues behave as absent across endpoints
# =========================================================================


def test_ac410_deleted_issue_is_absent_everywhere_but_activity(
    client: TestClient
) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Doomed", due_date=utc_date(-2))
    assert client.post(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments",
        json={"body": "Before delete"}, headers=f.bob).status_code == 201
    assert client.delete(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
        headers=f.alice).status_code == 204

    detail = client.get(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}", headers=f.bob)
    assert detail.status_code == 404
    assert detail.json()["error"]["code"] == "NOT_FOUND"

    assert f.list_issues()["items"] == []
    assert f.list_issues("?overdue=true")["items"] == []

    dashboard = client.get(f"/api/workspaces/{f.alpha_id}/dashboard",
                           headers=f.bob).json()
    assert dashboard["overdue_count"] == 0
    assert dashboard["overdue_issue_ids"] == []
    assert dashboard["status_totals"]["OPEN"] == 0

    comment_create = client.post(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments",
        json={"body": "After delete"}, headers=f.bob)
    assert comment_create.status_code == 404
    assert comment_create.json()["error"]["code"] == "NOT_FOUND"

    comment_list = client.get(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments",
        headers=f.bob)
    assert comment_list.status_code == 404
    assert comment_list.json()["error"]["code"] == "NOT_FOUND"

    patch = client.patch(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}",
        json={"title": "Resurrect"}, headers=f.bob)
    assert patch.status_code == 404

    assert "ISSUE_DELETED" in f.actions()


# =========================================================================
# AC-5.1 / AC-5.5 - immutable comments, pagination, archived/deleted rules
# =========================================================================


def test_ac51_comment_create_list_pagination_and_shape(
    client: TestClient
) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Comment target")
    created = []
    for n in range(3):
        response = client.post(
            f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments",
            json={"body": f"  Comment {n}  "}, headers=f.bob)
        assert response.status_code == 201, response.text
        body = response.json()
        assert set(body) == {"id", "issue_id", "author_id", "body",
                             "created_at"}
        assert body["body"] == f"Comment {n}"
        assert body["issue_id"] == issue["id"]
        assert body["author_id"] == f.bob_id
        assert body["created_at"].endswith("Z")
        assert len(body["created_at"]) == 20
        created.append(body["id"])

    page1 = client.get(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments"
        "?page=1&page_size=2", headers=f.bob)
    assert page1.status_code == 200
    body1 = page1.json()
    assert body1["page"] == 1 and body1["page_size"] == 2
    assert body1["total_items"] == 3 and body1["total_pages"] == 2
    assert [c["id"] for c in body1["items"]] == created[:2]

    page2 = client.get(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments"
        "?page=2&page_size=2", headers=f.bob).json()
    assert [c["id"] for c in page2["items"]] == created[2:]

    actions = f.actions()
    assert actions.count("COMMENT_ADDED") == 3


def test_ac51_comments_are_immutable_over_http(client: TestClient) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Immutable comments")
    comment = client.post(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments",
        json={"body": "Original"}, headers=f.bob).json()
    base = (f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments")
    for method in ("patch", "delete", "put"):
        response = getattr(client, method)(
            f"{base}/{comment['id']}", headers=f.alice)
        assert response.status_code in (404, 405), (method,
                                                    response.status_code)
    listed = client.get(base, headers=f.bob).json()
    assert [c["body"] for c in listed["items"]] == ["Original"]


def test_ac55_comment_archived_409_and_deleted_404(
    client: TestClient
) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Comment rules")
    for bad in ("", "   ", "x" * 2001):
        response = client.post(
            f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments",
            json={"body": bad}, headers=f.bob)
        assert response.status_code == 422, (len(bad), response.text)

    missing = client.post(
        f"/api/workspaces/{f.alpha_id}/issues/unknown/comments",
        json={"body": "Hi"}, headers=f.bob)
    assert missing.status_code == 404

    doomed = f.create_issue(f.bob, title="Deleted comment target")
    assert client.delete(
        f"/api/workspaces/{f.alpha_id}/issues/{doomed['id']}",
        headers=f.alice).status_code == 204
    deleted = client.post(
        f"/api/workspaces/{f.alpha_id}/issues/{doomed['id']}/comments",
        json={"body": "Too late"}, headers=f.bob)
    assert deleted.status_code == 404
    assert deleted.json()["error"]["code"] == "NOT_FOUND"

    f.archive()
    archived = client.post(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments",
        json={"body": "Blocked"}, headers=f.bob)
    assert archived.status_code == 409
    assert archived.json()["error"]["code"] == "CONFLICT"
    # Reads stay 200 for archived projects (AC-3.4).
    assert client.get(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments",
        headers=f.bob).status_code == 200


# =========================================================================
# AC-5.2 / AC-5.3 / AC-5.4 / AC-5.5 - activity depth
# =========================================================================


def test_ac52_activity_feed_newest_first_and_all_sixteen_actions(
    client: TestClient
) -> None:
    f = fx(client)
    # Exercise every canonical action across the full lifecycle.
    issue = f.create_issue(f.bob, title="Lifecycle", assignee_id=f.bob_id)
    f.patch_issue(issue["id"], {"title": "Lifecycle renamed"})
    f.patch_issue(issue["id"], {"status": "IN_PROGRESS"})
    f.patch_issue(issue["id"], {"assignee_id": f.carol_id})
    f.patch_issue(issue["id"], {"assignee_id": None})
    client.post(
        f"/api/workspaces/{f.alpha_id}/issues/{issue['id']}/comments",
        json={"body": "Note"}, headers=f.bob)
    client.patch(
        f"/api/workspaces/{f.alpha_id}/projects/{f.project_id}",
        json={"description": "Edited"}, headers=f.alice)
    f.archive()
    client.patch(
        f"/api/workspaces/{f.alpha_id}/projects/{f.project_id}",
        json={"archived": False}, headers=f.alice)
    client.patch(
        f"/api/workspaces/{f.alpha_id}/members/{f.carol_id}",
        json={"role": "ADMIN"}, headers=f.alice)
    client.patch(
        f"/api/workspaces/{f.alpha_id}/members/{f.carol_id}",
        json={"role": "MEMBER"}, headers=f.alice)
    doomed = f.create_issue(f.bob, title="Doomed", assignee_id=f.bob_id)
    client.delete(f"/api/workspaces/{f.alpha_id}/issues/{doomed['id']}",
                  headers=f.alice)
    f.create_issue(f.bob, title="Assigned to Bob", assignee_id=f.bob_id)
    client.delete(f"/api/workspaces/{f.alpha_id}/members/{f.bob_id}",
                  headers=f.alice)

    events = f.events()
    actions = {e["action"] for e in events}
    assert actions == CANONICAL_ACTIONS
    assert actions <= CANONICAL_ACTIONS

    for event in events:
        assert set(event) == {
            "id", "workspace_id", "actor_id", "action", "target_type",
            "target_id", "created_at"}
        assert event["workspace_id"] == f.alpha_id
        assert event["target_type"] in {
            "workspace", "user", "project", "issue", "comment"}
        assert event["created_at"].endswith("Z")
        assert len(event["created_at"]) == 20

    # Newest-first ordering: the last recorded event is first in the feed.
    assert events[0]["action"] == "MEMBER_ISSUES_UNASSIGNED"
    assert events[1]["action"] == "MEMBER_REMOVED"


def test_ac53_outsider_gets_404_on_activity(client: TestClient) -> None:
    f = fx(client)
    response = client.get(f"/api/workspaces/{f.alpha_id}/activity",
                          headers=f.dave)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_ac54_activity_has_no_mutation_verbs(client: TestClient) -> None:
    f = fx(client)
    before = f.events()
    for method in ("post", "put", "patch", "delete"):
        response = getattr(client, method)(
            f"/api/workspaces/{f.alpha_id}/activity", headers=f.alice)
        assert response.status_code in (404, 405), (method,
                                                    response.status_code)
        assert "error" in response.json()
    event_id = before[0]["id"]
    for method in ("get", "post", "patch", "delete"):
        response = getattr(client, method)(
            f"/api/workspaces/{f.alpha_id}/activity/{event_id}",
            headers=f.alice)
        assert response.status_code == 404, (method, response.status_code)
    assert f.events() == before


def test_ac54_activity_feed_pagination_metadata(client: TestClient) -> None:
    f = fx(client)
    for n in range(4):
        f.create_issue(f.bob, title=f"Paged {n}")
    page = client.get(
        f"/api/workspaces/{f.alpha_id}/activity?page=1&page_size=3",
        headers=f.bob)
    assert page.status_code == 200
    body = page.json()
    assert body["page"] == 1 and body["page_size"] == 3
    assert len(body["items"]) == 3
    assert body["total_items"] >= 4
    assert body["total_pages"] == (body["total_items"] + 2) // 3


# =========================================================================
# AC-6.1 .. AC-6.4 - dashboard and overdue parity
# =========================================================================


def test_ac61_dashboard_totals_exclude_deleted_and_archived(
    client: TestClient
) -> None:
    f = fx(client)
    f.create_issue(f.bob, title="Open low", priority="LOW")
    f.create_issue(f.bob, title="Open high", priority="HIGH")
    in_progress = f.create_issue(f.bob, title="In progress",
                                 priority="CRITICAL")
    f.patch_issue(in_progress["id"], {"status": "IN_PROGRESS"})
    resolved = f.create_issue(f.bob, title="Resolved", priority="MEDIUM")
    f.patch_issue(resolved["id"], {"status": "RESOLVED"})
    closed = f.create_issue(f.bob, title="Closed", priority="LOW")
    f.patch_issue(closed["id"], {"status": "CLOSED"})
    deleted = f.create_issue(f.bob, title="Deleted", priority="CRITICAL")
    client.delete(f"/api/workspaces/{f.alpha_id}/issues/{deleted['id']}",
                  headers=f.alice)

    archived_project = client.post(
        f"/api/workspaces/{f.alpha_id}/projects", json={"name": "Archived"},
        headers=f.alice).json()["id"]
    f.create_issue(f.bob, project_id=archived_project, title="Archived issue",
                   priority="CRITICAL")
    client.patch(
        f"/api/workspaces/{f.alpha_id}/projects/{archived_project}",
        json={"archived": True}, headers=f.alice)

    dashboard = client.get(f"/api/workspaces/{f.alpha_id}/dashboard",
                           headers=f.bob).json()
    assert dashboard["status_totals"] == {
        "OPEN": 2, "IN_PROGRESS": 1, "RESOLVED": 1, "CLOSED": 1}
    assert dashboard["priority_totals"] == {
        "LOW": 2, "MEDIUM": 1, "HIGH": 1, "CRITICAL": 1}


def test_ac62_utc_overdue_boundary_rule(client: TestClient) -> None:
    f = fx(client)
    yesterday = f.create_issue(f.bob, title="Yesterday",
                               due_date=utc_date(-1))
    f.create_issue(f.bob, title="Today", due_date=utc_date(0))
    f.create_issue(f.bob, title="Tomorrow", due_date=utc_date(1))
    f.create_issue(f.bob, title="No due", due_date=None)
    resolved = f.create_issue(f.bob, title="Resolved past",
                              due_date=utc_date(-2))
    f.patch_issue(resolved["id"], {"status": "RESOLVED"})
    closed = f.create_issue(f.bob, title="Closed past",
                            due_date=utc_date(-2))
    f.patch_issue(closed["id"], {"status": "CLOSED"})
    in_progress = f.create_issue(f.bob, title="In progress past",
                                 due_date=utc_date(-5))
    f.patch_issue(in_progress["id"], {"status": "IN_PROGRESS"})

    dashboard = client.get(f"/api/workspaces/{f.alpha_id}/dashboard",
                           headers=f.bob).json()
    assert dashboard["overdue_count"] == 2
    assert dashboard["overdue_issue_ids"] == [yesterday["id"],
                                              in_progress["id"]]


def test_ac63_dashboard_workspace_isolation(client: TestClient) -> None:
    f = fx(client)
    for n in range(5):
        f.create_issue(f.bob, title=f"Alpha {n}", due_date=utc_date(-1))
    for n in range(2):
        f.create_issue(f.bob, wid=f.beta_id, project_id=f.beta_project_id,
                       title=f"Beta {n}", due_date=utc_date(-1))

    alpha = client.get(f"/api/workspaces/{f.alpha_id}/dashboard",
                       headers=f.bob).json()
    beta = client.get(f"/api/workspaces/{f.beta_id}/dashboard",
                      headers=f.bob).json()
    assert alpha["status_totals"]["OPEN"] == 5
    assert alpha["overdue_count"] == 5
    assert beta["status_totals"]["OPEN"] == 2
    assert beta["overdue_count"] == 2
    assert set(alpha["overdue_issue_ids"]).isdisjoint(
        beta["overdue_issue_ids"])


def test_ac64_dashboard_overdue_ids_match_overdue_filter(
    client: TestClient
) -> None:
    f = fx(client)
    overdue_open = f.create_issue(f.bob, title="Overdue open",
                                  due_date=utc_date(-1))
    overdue_progress = f.create_issue(f.bob, title="Overdue progress",
                                      due_date=utc_date(-4))
    f.patch_issue(overdue_progress["id"], {"status": "IN_PROGRESS"})
    f.create_issue(f.bob, title="Today", due_date=utc_date(0))
    f.create_issue(f.bob, title="Future", due_date=utc_date(2))
    f.create_issue(f.bob, title="No due")
    resolved = f.create_issue(f.bob, title="Resolved overdue",
                              due_date=utc_date(-3))
    f.patch_issue(resolved["id"], {"status": "RESOLVED"})
    closed = f.create_issue(f.bob, title="Closed overdue",
                            due_date=utc_date(-3))
    f.patch_issue(closed["id"], {"status": "CLOSED"})
    deleted = f.create_issue(f.bob, title="Deleted overdue",
                             due_date=utc_date(-3))
    client.delete(f"/api/workspaces/{f.alpha_id}/issues/{deleted['id']}",
                  headers=f.alice)

    archived_project = client.post(
        f"/api/workspaces/{f.alpha_id}/projects", json={"name": "Archived"},
        headers=f.alice).json()["id"]
    f.create_issue(f.bob, project_id=archived_project,
                   title="Archived overdue", due_date=utc_date(-3))
    client.patch(
        f"/api/workspaces/{f.alpha_id}/projects/{archived_project}",
        json={"archived": True}, headers=f.alice)

    dashboard = client.get(f"/api/workspaces/{f.alpha_id}/dashboard",
                           headers=f.bob).json()
    filtered = f.list_issues("?overdue=true&page_size=100")
    assert set(dashboard["overdue_issue_ids"]) == {
        i["id"] for i in filtered["items"]}
    assert set(dashboard["overdue_issue_ids"]) == {
        overdue_open["id"], overdue_progress["id"]}
    assert dashboard["overdue_count"] == len(filtered["items"])

    # overdue=true and overdue=false partition the workspace's issues.
    not_overdue = f.list_issues("?overdue=false&page_size=100")
    all_issues = f.list_issues("?page_size=100")
    assert {i["id"] for i in filtered["items"]}.isdisjoint(
        {i["id"] for i in not_overdue["items"]})
    assert len(filtered["items"]) + len(not_overdue["items"]) == \
        len(all_issues["items"])


# =========================================================================
# Cross-workspace isolation for the new issue/comment/filter surface
# =========================================================================


def test_slice4_cross_workspace_isolation(client: TestClient) -> None:
    f = fx(client)
    alpha_issue = f.create_issue(f.bob, title="Alpha issue")
    beta_issue = f.create_issue(f.bob, wid=f.beta_id,
                                project_id=f.beta_project_id,
                                title="Beta issue")

    # Cross-workspace issue id resolves to 404 on every issue route.
    for method, path, body in (
        ("get", f"/api/workspaces/{f.beta_id}/issues/{alpha_issue['id']}",
         None),
        ("patch", f"/api/workspaces/{f.beta_id}/issues/{alpha_issue['id']}",
         {"title": "Hijack"}),
        ("delete", f"/api/workspaces/{f.beta_id}/issues/{alpha_issue['id']}",
         None),
        ("get",
         f"/api/workspaces/{f.beta_id}/issues/{alpha_issue['id']}/comments",
         None),
        ("post",
         f"/api/workspaces/{f.beta_id}/issues/{alpha_issue['id']}/comments",
         {"body": "Hijack"}),
    ):
        kwargs = {"headers": f.alice}
        if body is not None:
            kwargs["json"] = body
        response = getattr(client, method)(path, **kwargs)
        assert response.status_code == 404, (method, path, response.text)

    # Outsider gets 404 on every issue/comment/filter route.
    for path in (
        f"/api/workspaces/{f.alpha_id}/issues",
        f"/api/workspaces/{f.alpha_id}/issues?status=OPEN",
        f"/api/workspaces/{f.alpha_id}/issues/{alpha_issue['id']}",
        f"/api/workspaces/{f.alpha_id}/issues/{alpha_issue['id']}/comments",
        f"/api/workspaces/{f.alpha_id}/dashboard",
        f"/api/workspaces/{f.alpha_id}/activity",
    ):
        response = client.get(path, headers=f.dave)
        assert response.status_code == 404, (path, response.text)

    # Beta list never leaks Alpha issues.
    beta_list = f.list_issues(wid=f.beta_id)
    assert [i["id"] for i in beta_list["items"]] == [beta_issue["id"]]


def test_slice4_issue_schema_check_rejects_invalid_enums(
    client: TestClient, db_path: str
) -> None:
    f = fx(client)
    issue = f.create_issue(f.bob, title="Schema check")
    conn = sqlite3.connect(db_path)
    try:
        for column, value in (("status", "DONE"), ("priority", "URGENT"),
                              ("type", "EPIC"), ("deleted", 2)):
            try:
                conn.execute(
                    f"UPDATE issues SET {column} = ? WHERE id = ?",
                    (value, issue["id"]))
                conn.commit()
                raise AssertionError(f"expected CHECK violation for {column}")
            except sqlite3.IntegrityError:
                conn.rollback()
    finally:
        conn.close()
    rows = db_rows(db_path, "SELECT status, priority, type, deleted"
                            " FROM issues WHERE id = ?", (issue["id"],))
    assert rows[0]["status"] == "OPEN"
    assert rows[0]["priority"] == "MEDIUM"
    assert rows[0]["type"] == "BUG"
    assert rows[0]["deleted"] == 0
