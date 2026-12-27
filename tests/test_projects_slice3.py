"""Slice 3 - Issue #5: projects lifecycle, archive rules, dashboard (AC-3.1..AC-3.6).

Covers UAT-04 end to end plus the full archived-project conflict matrix
(AC-3.4): reads stay `200`, every write/delete mutation -> `409 CONFLICT`.
"""

from __future__ import annotations

import datetime
import sqlite3

from fastapi.testclient import TestClient

from tests.conftest import login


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


class ProjectFixture:
    """Alice (ADMIN of Alpha), Bob (MEMBER of Alpha), beta (ADMIN of Beta)."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.alice_id = register(client, "alice@example.com", "Alice")
        self.bob_id = register(client, "bob@example.com", "Bob")
        self.carol_id = register(client, "carol@example.com", "Carol")
        self.alice = headers_for(client, "alice@example.com")
        self.bob = headers_for(client, "bob@example.com")
        self.carol = headers_for(client, "carol@example.com")

        alpha = client.post("/api/workspaces", json={"name": "Alpha"},
                            headers=self.alice)
        assert alpha.status_code == 201, alpha.text
        self.alpha_id = alpha.json()["id"]
        beta = client.post("/api/workspaces", json={"name": "Beta"},
                           headers=self.alice)
        assert beta.status_code == 201, beta.text
        self.beta_id = beta.json()["id"]

        added = client.post(
            f"/api/workspaces/{self.alpha_id}/members",
            json={"email": "bob@example.com", "role": "MEMBER"},
            headers=self.alice,
        )
        assert added.status_code == 201, added.text

        project = client.post(
            f"/api/workspaces/{self.alpha_id}/projects",
            json={"name": "P1", "description": "Initial"},
            headers=self.alice,
        )
        assert project.status_code == 201, project.text
        self.project = project.json()
        self.project_id = self.project["id"]

    # Convenience wrappers ------------------------------------------------

    def create_issue(self, headers: dict, **overrides: object) -> dict:
        payload = {"project_id": self.project_id, "title": "Issue title"}
        payload.update(overrides)
        response = self.client.post(
            f"/api/workspaces/{self.alpha_id}/issues", json=payload,
            headers=headers)
        assert response.status_code == 201, response.text
        return response.json()

    def archive_project(self) -> dict:
        response = self.client.patch(
            f"/api/workspaces/{self.alpha_id}/projects/{self.project_id}",
            json={"archived": True}, headers=self.alice)
        assert response.status_code == 200, response.text
        return response.json()

    def unarchive_project(self) -> dict:
        response = self.client.patch(
            f"/api/workspaces/{self.alpha_id}/projects/{self.project_id}",
            json={"archived": False}, headers=self.alice)
        assert response.status_code == 200, response.text
        return response.json()

    def actions(self) -> list[str]:
        response = self.client.get(
            f"/api/workspaces/{self.alpha_id}/activity?page_size=100",
            headers=self.alice)
        assert response.status_code == 200, response.text
        return [e["action"] for e in response.json()["items"]]


def fx(client: TestClient) -> ProjectFixture:
    return ProjectFixture(client)


def past_date(days: int = 1) -> str:
    return (datetime.datetime.now(datetime.timezone.utc).date()
            - datetime.timedelta(days=days)).isoformat()


# =========================================================================
# AC-3.1 - list/detail includes active AND archived with correct flag
# =========================================================================


def test_ac31_create_project_returns_contract_shape(
    client: TestClient
) -> None:
    fx_ = fx(client)
    project = fx_.project
    assert set(project) == {
        "id", "workspace_id", "name", "description", "archived",
        "created_at", "updated_at"}
    assert project["workspace_id"] == fx_.alpha_id
    assert project["name"] == "P1"
    assert project["description"] == "Initial"
    assert project["archived"] is False
    assert project["created_at"].endswith("Z")


def test_ac31_list_and_detail_include_archived_projects(
    client: TestClient
) -> None:
    fx_ = fx(client)
    archived = client.post(
        f"/api/workspaces/{fx_.alpha_id}/projects",
        json={"name": "P2"}, headers=fx_.bob)
    assert archived.status_code == 201
    p2_id = archived.json()["id"]
    patched = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/projects/{p2_id}",
        json={"archived": True}, headers=fx_.alice)
    assert patched.status_code == 200

    listed = client.get(f"/api/workspaces/{fx_.alpha_id}/projects",
                        headers=fx_.bob)
    assert listed.status_code == 200
    items = {p["id"]: p for p in listed.json()["items"]}
    assert set(items) == {fx_.project_id, p2_id}
    assert items[fx_.project_id]["archived"] is False
    assert items[p2_id]["archived"] is True

    detail_active = client.get(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        headers=fx_.bob)
    assert detail_active.status_code == 200
    assert detail_active.json()["archived"] is False

    detail_archived = client.get(
        f"/api/workspaces/{fx_.alpha_id}/projects/{p2_id}", headers=fx_.bob)
    assert detail_archived.status_code == 200
    assert detail_archived.json()["archived"] is True
    assert detail_archived.json()["name"] == "P2"


def test_ac31_whitespace_description_normalizes_to_null(
    client: TestClient
) -> None:
    fx_ = fx(client)
    response = client.post(
        f"/api/workspaces/{fx_.alpha_id}/projects",
        json={"name": "  Spaced  ", "description": "   "},
        headers=fx_.bob)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "Spaced"
    assert body["description"] is None


# =========================================================================
# AC-3.2 - member creates; workspace_id immutable; archived false
# =========================================================================


def test_ac32_member_creates_project_bound_to_url_workspace(
    client: TestClient, db_path: str
) -> None:
    fx_ = fx(client)
    response = client.post(
        f"/api/workspaces/{fx_.alpha_id}/projects",
        json={"name": "Member Project", "description": "by bob"},
        headers=fx_.bob)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["workspace_id"] == fx_.alpha_id
    assert body["archived"] is False

    rows = db_rows(db_path, "SELECT workspace_id FROM projects WHERE id = ?",
                   (body["id"],))
    assert len(rows) == 1
    assert rows[0]["workspace_id"] == fx_.alpha_id


def test_ac32_spoofed_workspace_id_in_create_body_is_ignored(
    client: TestClient, db_path: str
) -> None:
    fx_ = fx(client)
    response = client.post(
        f"/api/workspaces/{fx_.alpha_id}/projects",
        json={"name": "Bound", "workspace_id": fx_.beta_id,
              "archived": True, "id": "attacker-supplied"},
        headers=fx_.bob)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["workspace_id"] == fx_.alpha_id
    assert body["archived"] is False
    assert body["id"] != "attacker-supplied"
    row = db_rows(db_path,
                  "SELECT workspace_id, archived FROM projects WHERE id = ?",
                  (body["id"],))[0]
    assert row["workspace_id"] == fx_.alpha_id
    assert row["archived"] == 0


def test_ac32_spoofed_workspace_id_in_patch_is_ignored(
    client: TestClient, db_path: str
) -> None:
    fx_ = fx(client)
    response = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        json={"name": "Renamed", "workspace_id": fx_.beta_id},
        headers=fx_.alice)
    assert response.status_code == 200, response.text
    assert response.json()["workspace_id"] == fx_.alpha_id
    row = db_rows(db_path, "SELECT workspace_id FROM projects WHERE id = ?",
                  (fx_.project_id,))[0]
    assert row["workspace_id"] == fx_.alpha_id
    # The project is not visible under the other workspace's URL.
    leaked = client.get(
        f"/api/workspaces/{fx_.beta_id}/projects/{fx_.project_id}",
        headers=fx_.alice)
    assert leaked.status_code == 404


def test_ac32_create_emits_project_created_activity(client: TestClient) -> None:
    fx_ = fx(client)
    actions = fx_.actions()
    assert "PROJECT_CREATED" in actions
    events = client.get(f"/api/workspaces/{fx_.alpha_id}/activity",
                        headers=fx_.alice).json()["items"]
    created = [e for e in events if e["action"] == "PROJECT_CREATED"]
    assert len(created) == 1
    assert created[0]["target_type"] == "project"
    assert created[0]["target_id"] == fx_.project_id
    assert created[0]["actor_id"] == fx_.alice_id


def test_ac32_project_name_validation(client: TestClient) -> None:
    fx_ = fx(client)
    blank = client.post(f"/api/workspaces/{fx_.alpha_id}/projects",
                        json={"name": "   "}, headers=fx_.bob)
    assert blank.status_code == 422
    assert blank.json()["error"]["code"] == "VALIDATION_ERROR"
    too_long = client.post(f"/api/workspaces/{fx_.alpha_id}/projects",
                           json={"name": "x" * 201}, headers=fx_.bob)
    assert too_long.status_code == 422


# =========================================================================
# AC-3.3 - only ADMIN may PATCH name/description/archive
# =========================================================================


def test_ac33_member_cannot_patch_project_name_or_description(
    client: TestClient
) -> None:
    fx_ = fx(client)
    for payload in ({"name": "Hijacked"}, {"description": "Hijacked"},
                    {"name": "Hijacked", "description": "Hijacked"}):
        response = client.patch(
            f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
            json=payload, headers=fx_.bob)
        assert response.status_code == 403, response.text
        assert response.json()["error"]["code"] == "FORBIDDEN"
    unchanged = client.get(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        headers=fx_.alice).json()
    assert unchanged["name"] == "P1"


def test_ac33_member_cannot_archive_project(client: TestClient) -> None:
    fx_ = fx(client)
    response = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        json={"archived": True}, headers=fx_.bob)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    detail = client.get(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        headers=fx_.alice).json()
    assert detail["archived"] is False


def test_ac33_admin_patch_emits_project_updated_and_archived(
    client: TestClient
) -> None:
    fx_ = fx(client)
    updated = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        json={"name": "P1 Renamed", "description": "Updated"},
        headers=fx_.alice)
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["name"] == "P1 Renamed"
    assert body["description"] == "Updated"
    assert body["archived"] is False

    archived = fx_.archive_project()
    assert archived["archived"] is True

    actions = fx_.actions()
    assert "PROJECT_UPDATED" in actions
    assert "PROJECT_ARCHIVED" in actions
    events = client.get(f"/api/workspaces/{fx_.alpha_id}/activity",
                        headers=fx_.alice).json()["items"]
    archived_events = [e for e in events if e["action"] == "PROJECT_ARCHIVED"]
    assert len(archived_events) == 1
    assert archived_events[0]["target_type"] == "project"
    assert archived_events[0]["target_id"] == fx_.project_id


def test_ac33_patch_non_existent_project_is_404(client: TestClient) -> None:
    fx_ = fx(client)
    response = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/projects/unknown",
        json={"name": "Nope"}, headers=fx_.alice)
    assert response.status_code == 404


def test_ac33_patch_archived_must_be_boolean(client: TestClient) -> None:
    fx_ = fx(client)
    for bad in ("true", 1, "yes"):
        response = client.patch(
            f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
            json={"archived": bad}, headers=fx_.alice)
        assert response.status_code == 422, response.text


def test_ac33_cross_workspace_project_patch_is_404(
    client: TestClient
) -> None:
    fx_ = fx(client)
    response = client.patch(
        f"/api/workspaces/{fx_.beta_id}/projects/{fx_.project_id}",
        json={"name": "Cross"}, headers=fx_.alice)
    assert response.status_code == 404


# =========================================================================
# AC-3.4 - archived project: reads 200, all writes -> 409 CONFLICT
# =========================================================================


def test_ac34_archived_project_reads_return_200(client: TestClient) -> None:
    fx_ = fx(client)
    issue = fx_.create_issue(fx_.bob, title="Before archive",
                             description="D")
    comment = client.post(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}/comments",
        json={"body": "Comment before archive"}, headers=fx_.bob)
    assert comment.status_code == 201
    fx_.archive_project()

    project = client.get(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        headers=fx_.bob)
    assert project.status_code == 200
    assert project.json()["archived"] is True

    projects = client.get(f"/api/workspaces/{fx_.alpha_id}/projects",
                          headers=fx_.bob)
    assert projects.status_code == 200
    assert any(p["id"] == fx_.project_id
               for p in projects.json()["items"])

    issues = client.get(f"/api/workspaces/{fx_.alpha_id}/issues",
                        headers=fx_.bob)
    assert issues.status_code == 200
    assert [i["id"] for i in issues.json()["items"]] == [issue["id"]]

    detail = client.get(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}",
        headers=fx_.bob)
    assert detail.status_code == 200
    assert detail.json()["id"] == issue["id"]

    comments = client.get(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}/comments",
        headers=fx_.bob)
    assert comments.status_code == 200
    assert len(comments.json()["items"]) == 1
    assert comments.json()["items"][0]["body"] == "Comment before archive"


def test_ac34_all_issue_and_comment_writes_conflict_when_archived(
    client: TestClient
) -> None:
    fx_ = fx(client)
    issue = fx_.create_issue(fx_.bob, title="Writable before archive")
    fx_.archive_project()

    wid = fx_.alpha_id
    pid = fx_.project_id
    iid = issue["id"]

    create_issue = client.post(
        f"/api/workspaces/{wid}/issues",
        json={"project_id": pid, "title": "New issue"}, headers=fx_.bob)
    assert create_issue.status_code == 409, create_issue.text
    assert create_issue.json()["error"]["code"] == "CONFLICT"

    patch_issue = client.patch(
        f"/api/workspaces/{wid}/issues/{iid}",
        json={"title": "Changed"}, headers=fx_.bob)
    assert patch_issue.status_code == 409, patch_issue.text
    assert patch_issue.json()["error"]["code"] == "CONFLICT"

    delete_issue = client.delete(
        f"/api/workspaces/{wid}/issues/{iid}", headers=fx_.alice)
    assert delete_issue.status_code == 409, delete_issue.text
    assert delete_issue.json()["error"]["code"] == "CONFLICT"

    create_comment = client.post(
        f"/api/workspaces/{wid}/issues/{iid}/comments",
        json={"body": "Blocked comment"}, headers=fx_.bob)
    assert create_comment.status_code == 409, create_comment.text
    assert create_comment.json()["error"]["code"] == "CONFLICT"

    # Admin cannot bypass the archive rule either.
    admin_create = client.post(
        f"/api/workspaces/{wid}/issues",
        json={"project_id": pid, "title": "Admin issue"}, headers=fx_.alice)
    assert admin_create.status_code == 409


def test_ac34_conflict_write_leaves_no_activity_event(
    client: TestClient, db_path: str
) -> None:
    fx_ = fx(client)
    issue = fx_.create_issue(fx_.bob, title="Audit target")
    fx_.archive_project()
    before = db_rows(
        db_path,
        "SELECT COUNT(*) AS n FROM activity_events WHERE workspace_id = ?",
        (fx_.alpha_id,))[0]["n"]

    client.post(f"/api/workspaces/{fx_.alpha_id}/issues",
                json={"project_id": fx_.project_id, "title": "Blocked"},
                headers=fx_.bob)
    client.patch(f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}",
                 json={"title": "Blocked"}, headers=fx_.bob)
    client.post(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}/comments",
        json={"body": "Blocked"}, headers=fx_.bob)
    client.delete(f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}",
                  headers=fx_.alice)

    after = db_rows(
        db_path,
        "SELECT COUNT(*) AS n FROM activity_events WHERE workspace_id = ?",
        (fx_.alpha_id,))[0]["n"]
    assert after == before


def test_ac34_issue_in_active_project_still_writable(
    client: TestClient
) -> None:
    fx_ = fx(client)
    other = client.post(
        f"/api/workspaces/{fx_.alpha_id}/projects",
        json={"name": "Active P2"}, headers=fx_.alice).json()["id"]
    fx_.archive_project()

    response = client.post(
        f"/api/workspaces/{fx_.alpha_id}/issues",
        json={"project_id": other, "title": "In active project"},
        headers=fx_.bob)
    assert response.status_code == 201, response.text


# =========================================================================
# AC-3.5 - only ADMIN may unarchive; writes resume
# =========================================================================


def test_ac35_member_unarchive_is_403_and_admin_unarchive_restores_writes(
    client: TestClient
) -> None:
    fx_ = fx(client)
    issue = fx_.create_issue(fx_.bob, title="Issue to unarchive")
    fx_.archive_project()

    blocked = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        json={"archived": False}, headers=fx_.bob)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "FORBIDDEN"
    still_archived = client.get(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        headers=fx_.alice).json()
    assert still_archived["archived"] is True

    unarchived = fx_.unarchive_project()
    assert unarchived["archived"] is False
    assert "PROJECT_UNARCHIVED" in fx_.actions()

    patched = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}",
        json={"title": "Back to writable"}, headers=fx_.bob)
    assert patched.status_code == 200, patched.text
    assert patched.json()["title"] == "Back to writable"

    comment = client.post(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}/comments",
        json={"body": "Writable again"}, headers=fx_.bob)
    assert comment.status_code == 201, comment.text

    new_issue = client.post(
        f"/api/workspaces/{fx_.alpha_id}/issues",
        json={"project_id": fx_.project_id, "title": "New in unarchived"},
        headers=fx_.bob)
    assert new_issue.status_code == 201, new_issue.text


def test_ac35_archive_unarchive_is_idempotent_without_duplicate_events(
    client: TestClient
) -> None:
    fx_ = fx(client)
    fx_.archive_project()
    second_archive = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        json={"archived": True}, headers=fx_.alice)
    assert second_archive.status_code == 200
    assert second_archive.json()["archived"] is True

    unarchive_first = fx_.unarchive_project()
    assert unarchive_first["archived"] is False
    second_unarchive = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        json={"archived": False}, headers=fx_.alice)
    assert second_unarchive.status_code == 200

    actions = fx_.actions()
    assert actions.count("PROJECT_ARCHIVED") == 1
    assert actions.count("PROJECT_UNARCHIVED") == 1


# =========================================================================
# AC-3.6 - archived project issues excluded from dashboard aggregates
# =========================================================================


def test_ac36_archived_project_issues_excluded_from_dashboard(
    client: TestClient
) -> None:
    fx_ = fx(client)
    active_project = client.post(
        f"/api/workspaces/{fx_.alpha_id}/projects",
        json={"name": "Active"}, headers=fx_.alice).json()["id"]

    active_issue = fx_.create_issue(
        fx_.bob, project_id=active_project, title="Active overdue",
        priority="HIGH", due_date=past_date(5))
    archived_issue = fx_.create_issue(
        fx_.bob, project_id=fx_.project_id, title="Archived overdue",
        priority="CRITICAL", due_date=past_date(3))

    before = client.get(f"/api/workspaces/{fx_.alpha_id}/dashboard",
                        headers=fx_.bob)
    assert before.status_code == 200
    data_before = before.json()
    assert data_before["overdue_count"] == 2
    assert set(data_before["overdue_issue_ids"]) == {
        active_issue["id"], archived_issue["id"]}
    assert data_before["priority_totals"]["HIGH"] == 1
    assert data_before["priority_totals"]["CRITICAL"] == 1

    fx_.archive_project()

    after = client.get(f"/api/workspaces/{fx_.alpha_id}/dashboard",
                       headers=fx_.bob)
    assert after.status_code == 200
    data_after = after.json()
    assert data_after["status_totals"] == {
        "OPEN": 1, "IN_PROGRESS": 0, "RESOLVED": 0, "CLOSED": 0}
    assert data_after["priority_totals"] == {
        "LOW": 0, "MEDIUM": 0, "HIGH": 1, "CRITICAL": 0}
    assert data_after["overdue_count"] == 1
    assert data_after["overdue_issue_ids"] == [active_issue["id"]]

    fx_.unarchive_project()
    resumed = client.get(f"/api/workspaces/{fx_.alpha_id}/dashboard",
                         headers=fx_.bob).json()
    assert resumed["overdue_count"] == 2


def test_ac36_dashboard_shape_and_empty_workspace(client: TestClient) -> None:
    fx_ = fx(client)
    empty_ws = client.post("/api/workspaces", json={"name": "Empty"},
                           headers=fx_.carol).json()["id"]
    response = client.get(f"/api/workspaces/{empty_ws}/dashboard",
                          headers=fx_.carol)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status_totals", "priority_totals", "overdue_count",
                         "overdue_issue_ids"}
    assert body["status_totals"] == {
        "OPEN": 0, "IN_PROGRESS": 0, "RESOLVED": 0, "CLOSED": 0}
    assert body["priority_totals"] == {
        "LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    assert body["overdue_count"] == 0
    assert body["overdue_issue_ids"] == []


def test_ac36_overdue_rule_excludes_future_today_and_resolved(
    client: TestClient
) -> None:
    fx_ = fx(client)
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    future = (datetime.datetime.now(datetime.timezone.utc).date()
              + datetime.timedelta(days=3)).isoformat()

    overdue = fx_.create_issue(fx_.bob, title="Overdue",
                               due_date=past_date(2))
    today_issue = fx_.create_issue(fx_.bob, title="Due today",
                                   due_date=today)
    future_issue = fx_.create_issue(fx_.bob, title="Due future",
                                    due_date=future)
    no_due = fx_.create_issue(fx_.bob, title="No due date")
    resolved = fx_.create_issue(fx_.bob, title="Resolved overdue",
                                due_date=past_date(4))
    resolved_patch = client.patch(
        f"/api/workspaces/{fx_.alpha_id}/issues/{resolved['id']}",
        json={"status": "RESOLVED"}, headers=fx_.bob)
    assert resolved_patch.status_code == 200
    closed = fx_.create_issue(fx_.bob, title="Closed overdue",
                              due_date=past_date(4))
    client.patch(f"/api/workspaces/{fx_.alpha_id}/issues/{closed['id']}",
                 json={"status": "CLOSED"}, headers=fx_.bob)

    dashboard = client.get(f"/api/workspaces/{fx_.alpha_id}/dashboard",
                           headers=fx_.bob).json()
    assert dashboard["overdue_count"] == 1
    assert dashboard["overdue_issue_ids"] == [overdue["id"]]
    for not_overdue in (today_issue, future_issue, no_due, resolved, closed):
        assert not_overdue["id"] not in dashboard["overdue_issue_ids"]


# =========================================================================
# Minimal issue/comment subset + isolation
# =========================================================================


def test_issue_defaults_and_comment_roundtrip(client: TestClient) -> None:
    fx_ = fx(client)
    issue = fx_.create_issue(fx_.bob, title="  Defaults  ")
    assert issue["title"] == "Defaults"
    assert issue["type"] == "BUG"
    assert issue["status"] == "OPEN"
    assert issue["priority"] == "MEDIUM"
    assert issue["assignee_id"] is None
    assert issue["due_date"] is None
    assert issue["project_id"] == fx_.project_id
    assert issue["workspace_id"] == fx_.alpha_id

    comment = client.post(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}/comments",
        json={"body": "  First comment  "}, headers=fx_.bob)
    assert comment.status_code == 201, comment.text
    body = comment.json()
    assert body["body"] == "First comment"
    assert body["issue_id"] == issue["id"]
    assert body["author_id"] == fx_.bob_id
    assert body["created_at"].endswith("Z")

    listed = client.get(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}/comments",
        headers=fx_.bob)
    assert listed.status_code == 200
    assert [c["id"] for c in listed.json()["items"]] == [body["id"]]
    assert listed.json()["total_items"] == 1


def test_issue_create_rejects_invalid_assignee_and_project(
    client: TestClient
) -> None:
    fx_ = fx(client)
    outsider = client.post(
        f"/api/workspaces/{fx_.alpha_id}/issues",
        json={"project_id": fx_.project_id, "title": "Assign outsider",
              "assignee_id": fx_.carol_id},
        headers=fx_.bob)
    assert outsider.status_code == 422
    assert outsider.json()["error"]["code"] == "VALIDATION_ERROR"

    cross = client.post(
        f"/api/workspaces/{fx_.beta_id}/issues",
        json={"project_id": fx_.project_id, "title": "Cross project"},
        headers=fx_.alice)
    assert cross.status_code == 422, cross.text

    bad_date = client.post(
        f"/api/workspaces/{fx_.alpha_id}/issues",
        json={"project_id": fx_.project_id, "title": "Bad date",
              "due_date": "2026-13-40"},
        headers=fx_.bob)
    assert bad_date.status_code == 422


def test_issue_delete_is_admin_only_and_deleted_issue_is_404(
    client: TestClient
) -> None:
    fx_ = fx(client)
    issue = fx_.create_issue(fx_.bob, title="To delete")

    denied = client.delete(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}",
        headers=fx_.bob)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "FORBIDDEN"

    deleted = client.delete(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}",
        headers=fx_.alice)
    assert deleted.status_code == 204
    assert deleted.content == b""

    missing = client.get(
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}",
        headers=fx_.bob)
    assert missing.status_code == 404

    listed = client.get(f"/api/workspaces/{fx_.alpha_id}/issues",
                        headers=fx_.bob).json()
    assert listed["items"] == []
    assert "ISSUE_DELETED" in fx_.actions()


def test_cross_workspace_isolation_and_outsider_404(client: TestClient) -> None:
    fx_ = fx(client)
    issue = fx_.create_issue(fx_.bob, title="Alpha only")

    for path in (
        f"/api/workspaces/{fx_.alpha_id}/projects",
        f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
        f"/api/workspaces/{fx_.alpha_id}/issues",
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}",
        f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}/comments",
        f"/api/workspaces/{fx_.alpha_id}/dashboard",
    ):
        response = client.get(path, headers=fx_.carol)
        assert response.status_code == 404, path

    # Beta (same admin, different workspace) sees none of Alpha's rows.
    beta_projects = client.get(f"/api/workspaces/{fx_.beta_id}/projects",
                               headers=fx_.alice)
    assert beta_projects.json()["items"] == []
    beta_issues = client.get(f"/api/workspaces/{fx_.beta_id}/issues",
                             headers=fx_.alice)
    assert beta_issues.json()["items"] == []
    beta_dashboard = client.get(f"/api/workspaces/{fx_.beta_id}/dashboard",
                                headers=fx_.alice).json()
    assert beta_dashboard["overdue_count"] == 0


def test_activity_covers_all_project_lifecycle_actions_and_vocabulary(
    client: TestClient
) -> None:
    fx_ = fx(client)
    client.patch(f"/api/workspaces/{fx_.alpha_id}/projects/{fx_.project_id}",
                 json={"description": "Edited"}, headers=fx_.alice)
    fx_.archive_project()
    fx_.unarchive_project()
    issue = fx_.create_issue(fx_.bob, title="Comment target")
    client.post(f"/api/workspaces/{fx_.alpha_id}/issues/{issue['id']}/comments",
                json={"body": "Hi"}, headers=fx_.bob)

    actions = set(fx_.actions())
    canonical = {
        "WORKSPACE_CREATED", "MEMBER_ADDED", "MEMBER_REMOVED",
        "MEMBER_ROLE_CHANGED", "MEMBER_ISSUES_UNASSIGNED", "PROJECT_CREATED",
        "PROJECT_UPDATED", "PROJECT_ARCHIVED", "PROJECT_UNARCHIVED",
        "ISSUE_CREATED", "ISSUE_UPDATED", "ISSUE_STATUS_CHANGED",
        "ISSUE_ASSIGNED", "ISSUE_UNASSIGNED", "ISSUE_DELETED",
        "COMMENT_ADDED",
    }
    assert actions <= canonical
    for expected in ("PROJECT_CREATED", "PROJECT_UPDATED",
                     "PROJECT_ARCHIVED", "PROJECT_UNARCHIVED",
                     "ISSUE_CREATED", "COMMENT_ADDED"):
        assert expected in actions, expected


def test_project_schema_check_rejects_invalid_archived_value(
    client: TestClient, db_path: str
) -> None:
    fx_ = fx(client)
    conn = sqlite3.connect(db_path)
    try:
        try:
            conn.execute("UPDATE projects SET archived = 2 WHERE id = ?",
                         (fx_.project_id,))
            conn.commit()
            raise AssertionError("expected CHECK constraint violation")
        except sqlite3.IntegrityError:
            conn.rollback()
    finally:
        conn.close()
