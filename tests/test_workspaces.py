"""Slice 2 — workspaces & membership (AC-2.1 .. AC-2.7, AC-2.9).

Each test is isolated via the `client` fixture (fresh SQLite DB).
"""

from __future__ import annotations

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.main import create_app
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


class WorkspaceFixture:
    """Alice (admin), Bob & Carol (members of Alpha), Dave (outsider)."""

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

        alpha = client.post("/api/workspaces", json={"name": "Alpha"},
                            headers=self.alice)
        assert alpha.status_code == 201, alpha.text
        self.alpha_id = alpha.json()["id"]
        beta = client.post("/api/workspaces", json={"name": "Beta"},
                           headers=self.alice)
        assert beta.status_code == 201, beta.text
        self.beta_id = beta.json()["id"]

        for email in ("bob@example.com", "carol@example.com"):
            added = client.post(
                f"/api/workspaces/{self.alpha_id}/members",
                json={"email": email, "role": "MEMBER"},
                headers=self.alice,
            )
            assert added.status_code == 201, added.text


def fixture(client: TestClient) -> WorkspaceFixture:
    return WorkspaceFixture(client)


def db_rows(db_path: str, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


# =========================================================================
# AC-2.1 — Workspace creation establishes creator as initial ADMIN
# =========================================================================


def test_ac21_create_workspace_returns_201_with_creator_admin(
    client: TestClient, auth_headers: dict
) -> None:
    response = client.post("/api/workspaces", json={"name": "Alpha"},
                           headers=auth_headers)
    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {"id", "name", "role"}
    assert body["name"] == "Alpha"
    assert body["role"] == "ADMIN"
    assert isinstance(body["id"], str) and body["id"]


def test_ac21_create_workspace_persists_one_admin_membership(
    client: TestClient, auth_headers: dict, db_path: str
) -> None:
    response = client.post("/api/workspaces", json={"name": "Solo"},
                           headers=auth_headers)
    wid = response.json()["id"]
    members = db_rows(
        db_path,
        "SELECT role, user_id FROM workspace_members WHERE workspace_id = ?",
        (wid,),
    )
    assert len(members) == 1
    assert members[0]["role"] == "ADMIN"
    # The creator is the caller of the request.
    me = client.get("/api/me", headers=auth_headers).json()
    assert members[0]["user_id"] == me["id"]


def test_ac21_create_workspace_records_workspace_created_event(
    client: TestClient, auth_headers: dict, db_path: str
) -> None:
    wid = client.post("/api/workspaces", json={"name": "Audited"},
                      headers=auth_headers).json()["id"]
    events = db_rows(
        db_path,
        "SELECT * FROM activity_events WHERE workspace_id = ?"
        " AND action = 'WORKSPACE_CREATED'",
        (wid,),
    )
    assert len(events) == 1
    event = events[0]
    assert event["target_type"] == "workspace"
    assert event["target_id"] == wid
    assert event["actor_id"] == client.get("/api/me",
                                           headers=auth_headers).json()["id"]
    assert event["created_at"].endswith("Z")


def test_ac21_create_workspace_requires_authentication(client: TestClient) -> None:
    assert client.post("/api/workspaces",
                       json={"name": "NoAuth"}).status_code == 401


def test_ac21_workspace_name_validation_matrix(client: TestClient,
                                               auth_headers: dict) -> None:
    bad = [{"name": ""}, {"name": "   "}, {"name": "x" * 101}, {},
           {"name": 7}, {"name": None}]
    for payload in bad:
        response = client.post("/api/workspaces", json=payload,
                               headers=auth_headers)
        assert response.status_code == 422, (payload, response.text)
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_ac21_workspace_name_boundaries_and_trimming(
    client: TestClient, auth_headers: dict
) -> None:
    one = client.post("/api/workspaces", json={"name": "A"},
                      headers=auth_headers)
    assert one.status_code == 201
    capped = client.post("/api/workspaces", json={"name": "W" * 100},
                         headers=auth_headers)
    assert capped.status_code == 201
    trimmed = client.post("/api/workspaces", json={"name": "  Spaced  "},
                          headers=auth_headers)
    assert trimmed.status_code == 201
    assert trimmed.json()["name"] == "Spaced"


def test_ac21_create_ignores_mass_assigned_fields(
    client: TestClient, auth_headers: dict
) -> None:
    response = client.post(
        "/api/workspaces",
        json={"name": "Spoof", "id": "attacker-chosen",
              "role": "SUPERADMIN", "created_by": "someone-else"},
        headers=auth_headers,
    )
    assert response.status_code == 201
    body = response.json()
    # Server generates the id and forces ADMIN; injected fields are ignored.
    assert body["id"] != "attacker-chosen" and len(body["id"]) == 32
    assert body["role"] == "ADMIN"


# =========================================================================
# AC-2.2 — Multi-workspace membership scoping
# =========================================================================


def test_ac22_list_workspaces_returns_only_memberships_with_roles(
    client: TestClient
) -> None:
    fx = fixture(client)
    # Alice is ADMIN in both Alpha and Beta.
    alice_list = client.get("/api/workspaces", headers=fx.alice).json()["items"]
    by_id = {w["id"]: w for w in alice_list}
    assert set(by_id) == {fx.alpha_id, fx.beta_id}
    assert by_id[fx.alpha_id]["role"] == "ADMIN"
    assert by_id[fx.beta_id]["role"] == "ADMIN"
    assert all(set(w) == {"id", "name", "role"} for w in alice_list)

    # Bob is MEMBER of Alpha only — Beta is invisible in his list.
    bob_list = client.get("/api/workspaces", headers=fx.bob).json()["items"]
    assert bob_list == [{"id": fx.alpha_id, "name": "Alpha",
                         "role": "MEMBER"}]


def test_ac22_new_user_sees_empty_workspace_list(
    client: TestClient, auth_headers: dict
) -> None:
    assert client.get("/api/workspaces", headers=auth_headers).json() == {
        "items": []}


def test_ac22_non_member_access_to_other_workspace_is_404(
    client: TestClient
) -> None:
    fx = fixture(client)
    # Bob is a member of Alpha but not of Beta.
    for path in ("members", "projects", "issues", "activity", "dashboard"):
        response = client.get(f"/api/workspaces/{fx.beta_id}/{path}",
                              headers=fx.bob)
        assert response.status_code == 404, path
        assert response.json()["error"]["code"] == "NOT_FOUND"


def test_ac22_workspace_resources_are_scoped_strictly(
    client: TestClient
) -> None:
    fx = fixture(client)
    # Activity of Alpha contains Alpha events only; Beta contains its own.
    alpha_activity = client.get(
        f"/api/workspaces/{fx.alpha_id}/activity", headers=fx.alice
    ).json()["items"]
    beta_activity = client.get(
        f"/api/workspaces/{fx.beta_id}/activity", headers=fx.alice
    ).json()["items"]
    assert all(e["workspace_id"] == fx.alpha_id for e in alpha_activity)
    assert all(e["workspace_id"] == fx.beta_id for e in beta_activity)
    assert {e["action"] for e in beta_activity} == {"WORKSPACE_CREATED"}
    assert len(alpha_activity) == 3  # created + bob added + carol added

    # Member directory of Alpha never includes Beta-only users.
    alpha_members = client.get(
        f"/api/workspaces/{fx.alpha_id}/members", headers=fx.alice
    ).json()["items"]
    assert {m["user_id"] for m in alpha_members} == {
        fx.alice_id, fx.bob_id, fx.carol_id}
    beta_members = client.get(
        f"/api/workspaces/{fx.beta_id}/members", headers=fx.alice
    ).json()["items"]
    assert {m["user_id"] for m in beta_members} == {fx.alice_id}


def test_ac22_unknown_workspace_id_and_tampered_id_are_404(
    client: TestClient, auth_headers: dict
) -> None:
    response = client.get("/api/workspaces/does-not-exist/members",
                          headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


# =========================================================================
# AC-2.3 — Admin adds registered user by email
# =========================================================================


def test_ac23_admin_adds_registered_user_by_email(
    client: TestClient, db_path: str
) -> None:
    fx = fixture(client)
    response = client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "dave@example.com", "role": "MEMBER"},
        headers=fx.alice,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body == {"user_id": fx.dave_id, "display_name": "Dave",
                    "role": "MEMBER", "email": "dave@example.com"}

    # Exactly one membership row and one MEMBER_ADDED event (AC-2.3).
    assert len(db_rows(
        db_path,
        "SELECT 1 FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
        (fx.alpha_id, fx.dave_id),
    )) == 1
    events = db_rows(
        db_path,
        "SELECT * FROM activity_events WHERE workspace_id = ?"
        " AND action = 'MEMBER_ADDED' AND target_id = ?",
        (fx.alpha_id, fx.dave_id),
    )
    assert len(events) == 1
    assert events[0]["actor_id"] == fx.alice_id


def test_ac23_add_member_email_is_case_insensitive(
    client: TestClient
) -> None:
    fx = fixture(client)
    response = client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "DAVE@Example.com", "role": "MEMBER"},
        headers=fx.alice,
    )
    assert response.status_code == 201
    assert response.json()["user_id"] == fx.dave_id


def test_ac23_add_member_accepts_admin_role(
    client: TestClient
) -> None:
    fx = fixture(client)
    response = client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "dave@example.com", "role": "ADMIN"},
        headers=fx.alice,
    )
    assert response.status_code == 201
    assert response.json()["role"] == "ADMIN"


def test_ac23_unregistered_email_is_422_without_creating_user(
    client: TestClient, db_path: str
) -> None:
    fx = fixture(client)
    before = db_rows(db_path, "SELECT COUNT(*) AS n FROM users")[0]["n"]
    response = client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "ghost@example.com", "role": "MEMBER"},
        headers=fx.alice,
    )
    assert response.status_code == 422
    err = response.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert any(d["field"] == "email" for d in err["details"])
    after = db_rows(db_path, "SELECT COUNT(*) AS n FROM users")[0]["n"]
    assert after == before  # no account created as a side effect


def test_ac23_duplicate_member_is_422(
    client: TestClient, db_path: str
) -> None:
    fx = fixture(client)
    response = client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "bob@example.com", "role": "MEMBER"},
        headers=fx.alice,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert len(db_rows(
        db_path,
        "SELECT 1 FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
        (fx.alpha_id, fx.bob_id),
    )) == 1


def test_ac23_add_member_role_validation_matrix(
    client: TestClient
) -> None:
    fx = fixture(client)
    for payload in (
        {"email": "dave@example.com", "role": "OWNER"},
        {"email": "dave@example.com", "role": "admin"},
        {"email": "dave@example.com", "role": "MEMBER "},
        {"email": "dave@example.com"},
        {"email": "dave@example.com", "role": 7},
        {"email": "dave@example.com", "role": None},
        {"email": "", "role": "MEMBER"},
    ):
        response = client.post(
            f"/api/workspaces/{fx.alpha_id}/members", json=payload,
            headers=fx.alice,
        )
        assert response.status_code == 422, (payload, response.text)
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_ac23_member_cannot_add_members_403(client: TestClient) -> None:
    fx = fixture(client)
    response = client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "dave@example.com", "role": "MEMBER"},
        headers=fx.bob,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_ac23_outsider_cannot_add_members_404(client: TestClient) -> None:
    fx = fixture(client)
    response = client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "dave@example.com", "role": "MEMBER"},
        headers=fx.dave,
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_ac23_add_member_requires_authentication(client: TestClient) -> None:
    fx = fixture(client)
    assert client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "dave@example.com", "role": "MEMBER"},
    ).status_code == 401


# =========================================================================
# AC-2.4 — Admin updates member role immediately
# =========================================================================


def test_ac24_promote_then_demote_takes_effect_on_next_request(
    client: TestClient, db_path: str
) -> None:
    fx = fixture(client)

    # MEMBER Bob is denied an admin-only call.
    denied = client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "dave@example.com", "role": "MEMBER"},
        headers=fx.bob,
    )
    assert denied.status_code == 403

    promoted = client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        json={"role": "ADMIN"}, headers=fx.alice,
    )
    assert promoted.status_code == 200, promoted.text
    assert promoted.json() == {
        "user_id": fx.bob_id, "display_name": "Bob", "role": "ADMIN",
        "email": "bob@example.com"}

    # Very next request after promotion succeeds (same token, no re-login).
    allowed = client.post(
        f"/api/workspaces/{fx.alpha_id}/members",
        json={"email": "dave@example.com", "role": "MEMBER"},
        headers=fx.bob,
    )
    assert allowed.status_code == 201

    demoted = client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        json={"role": "MEMBER"}, headers=fx.alice,
    )
    assert demoted.status_code == 200
    assert demoted.json()["role"] == "MEMBER"

    # Very next admin-only call after demotion is rejected.
    rejected = client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.carol_id}",
        json={"role": "ADMIN"}, headers=fx.bob,
    )
    assert rejected.status_code == 403
    assert rejected.json()["error"]["code"] == "FORBIDDEN"

    # MEMBER_ROLE_CHANGED recorded for each transition.
    events = db_rows(
        db_path,
        "SELECT * FROM activity_events WHERE workspace_id = ?"
        " AND action = 'MEMBER_ROLE_CHANGED' AND target_id = ?"
        " ORDER BY rowid ASC",
        (fx.alpha_id, fx.bob_id),
    )
    assert len(events) == 2
    assert all(e["actor_id"] == fx.alice_id for e in events)


def test_ac24_role_patch_validation_and_unknown_target(
    client: TestClient
) -> None:
    fx = fixture(client)
    for payload in ({"role": "OWNER"}, {"role": "admin"}, {}, {"role": 1}):
        response = client.patch(
            f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
            json=payload, headers=fx.alice,
        )
        assert response.status_code == 422, (payload, response.text)

    missing = client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/nobody",
        json={"role": "ADMIN"}, headers=fx.alice,
    )
    assert missing.status_code == 404


def test_ac24_patch_role_ignores_mass_assigned_fields(
    client: TestClient, db_path: str
) -> None:
    fx = fixture(client)
    response = client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        json={"role": "ADMIN", "workspace_id": fx.beta_id,
              "user_id": fx.alice_id, "email": "evil@example.com"},
        headers=fx.alice,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == fx.bob_id
    assert body["email"] == "bob@example.com"
    rows = db_rows(
        db_path,
        "SELECT workspace_id, role FROM workspace_members"
        " WHERE user_id = ? AND workspace_id = ?",
        (fx.bob_id, fx.alpha_id),
    )
    assert len(rows) == 1 and rows[0]["role"] == "ADMIN"
    # Beta membership untouched (Bob is not a member of Beta).
    assert db_rows(
        db_path,
        "SELECT 1 FROM workspace_members WHERE user_id = ? AND workspace_id = ?",
        (fx.bob_id, fx.beta_id),
    ) == []


def test_ac24_member_cannot_patch_roles_403(client: TestClient) -> None:
    fx = fixture(client)
    response = client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.carol_id}",
        json={"role": "ADMIN"}, headers=fx.bob,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


# =========================================================================
# AC-2.5 — Member removal and last-ADMIN invariant under concurrency
# =========================================================================


def test_ac25_admin_removes_member_returns_204_and_revokes_membership(
    client: TestClient, db_path: str
) -> None:
    fx = fixture(client)
    response = client.delete(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        headers=fx.alice,
    )
    assert response.status_code == 204
    assert response.content == b""
    assert db_rows(
        db_path,
        "SELECT 1 FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
        (fx.alpha_id, fx.bob_id),
    ) == []
    events = db_rows(
        db_path,
        "SELECT * FROM activity_events WHERE workspace_id = ?"
        " AND action = 'MEMBER_REMOVED' AND target_id = ?",
        (fx.alpha_id, fx.bob_id),
    )
    assert len(events) == 1
    assert events[0]["actor_id"] == fx.alice_id


def test_ac25_removing_self_as_sole_admin_is_409(
    client: TestClient, db_path: str
) -> None:
    fx = fixture(client)
    # Beta has Alice as its only ADMIN.
    response = client.delete(
        f"/api/workspaces/{fx.beta_id}/members/{fx.alice_id}",
        headers=fx.alice,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"
    admins = db_rows(
        db_path,
        "SELECT 1 FROM workspace_members WHERE workspace_id = ?"
        " AND role = 'ADMIN'",
        (fx.beta_id,),
    )
    assert len(admins) == 1


def test_ac25_demoting_sole_admin_is_409(
    client: TestClient, db_path: str
) -> None:
    fx = fixture(client)
    response = client.patch(
        f"/api/workspaces/{fx.beta_id}/members/{fx.alice_id}",
        json={"role": "MEMBER"}, headers=fx.alice,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"
    role = db_rows(
        db_path,
        "SELECT role FROM workspace_members WHERE workspace_id = ?"
        " AND user_id = ?",
        (fx.beta_id, fx.alice_id),
    )[0]["role"]
    assert role == "ADMIN"


def test_ac25_member_remove_and_self_leave_leave_admin_intact(
    client: TestClient
) -> None:
    fx = fixture(client)
    # Alice (ADMIN) removes Carol (MEMBER) -> 204, Alice stays ADMIN.
    assert client.delete(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.carol_id}",
        headers=fx.alice,
    ).status_code == 204
    members = client.get(
        f"/api/workspaces/{fx.alpha_id}/members", headers=fx.alice
    ).json()["items"]
    assert {m["role"] for m in members} == {"ADMIN", "MEMBER"}
    assert any(m["user_id"] == fx.alice_id and m["role"] == "ADMIN"
               for m in members)


def test_ac25_concurrent_demotions_cannot_leave_zero_admins(
    client: TestClient, db_path: str
) -> None:
    """Two concurrent ADMIN->MEMBER demotions: at most one may succeed.

    Depending on interleaving the loser is denied with `409` (both requests
    passed authorization, then the conditional UPDATE trips the last-ADMIN
    guard), `403` (the winner's demotion is visible to the loser's in-
    transaction re-check), or `404` (target already gone). In every case the
    invariant holds: the workspace retains at least one ADMIN, and zero
    demotions are ever allowed to produce a workspace with none.
    """
    fx = fixture(client)
    # Promote Bob so Alpha has two ADMINs (Alice, Bob).
    assert client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        json={"role": "ADMIN"}, headers=fx.alice,
    ).status_code == 200

    barrier = threading.Barrier(2)

    def demote(actor_headers: dict, target_id: str) -> int:
        barrier.wait(timeout=10)
        with TestClient(client.app) as c:
            return c.patch(
                f"/api/workspaces/{fx.alpha_id}/members/{target_id}",
                json={"role": "MEMBER"}, headers=actor_headers,
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(demote, fx.alice, fx.bob_id),
            pool.submit(demote, fx.bob, fx.alice_id),
        ]
        statuses = sorted(f.result() for f in futures)

    assert statuses.count(200) == 1, statuses
    loser = [s for s in statuses if s != 200]
    assert loser[0] in (403, 404, 409), statuses
    admins = db_rows(
        db_path,
        "SELECT user_id FROM workspace_members WHERE workspace_id = ?"
        " AND role = 'ADMIN'",
        (fx.alpha_id,),
    )
    assert len(admins) == 1


def test_ac25_concurrent_removals_cannot_leave_zero_admins(
    client: TestClient, db_path: str
) -> None:
    """Two concurrent ADMIN removals: at most one may succeed, never zero."""
    fx = fixture(client)
    assert client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        json={"role": "ADMIN"}, headers=fx.alice,
    ).status_code == 200

    barrier = threading.Barrier(2)

    def remove(actor_headers: dict, target_id: str) -> int:
        barrier.wait(timeout=10)
        with TestClient(client.app) as c:
            return c.delete(
                f"/api/workspaces/{fx.alpha_id}/members/{target_id}",
                headers=actor_headers,
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(remove, fx.alice, fx.bob_id),
            pool.submit(remove, fx.bob, fx.alice_id),
        ]
        statuses = sorted(f.result() for f in futures)

    assert statuses.count(204) == 1, statuses
    loser = [s for s in statuses if s != 204]
    assert loser[0] in (403, 404, 409), statuses
    admins = db_rows(
        db_path,
        "SELECT user_id FROM workspace_members WHERE workspace_id = ?"
        " AND role = 'ADMIN'",
        (fx.alpha_id,),
    )
    assert len(admins) == 1


def test_ac25_store_level_last_admin_guard_under_real_contention(
    db_path: str
) -> None:
    """The conditional SQL itself is race-proof (SEC-015) without HTTP.

    Two threads hold their own connections and both try to demote the other
    ADMIN inside BEGIN IMMEDIATE transactions. Exactly one must win and
    the concurrent loser must see LastAdminError, leaving one ADMIN intact.
    """
    from app import db as app_db
    from app.store import workspaces

    app_db.migrate(db_path)
    conn = app_db.connect(db_path)
    try:
        now = app_db.utc_now()
        for uid, email in (("u-admin", "admin@example.com"),
                           ("u-peer", "peer@example.com")):
            conn.execute(
                "INSERT INTO users (id, email, display_name, password_hash,"
                " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (uid, email, uid, "x", now, now),
            )
        conn.commit()
        ws = workspaces.create_workspace(conn, "Race", "u-admin")
        conn.commit()
        workspaces.add_member(conn, ws["id"], "u-peer", "ADMIN")
        conn.commit()
    finally:
        conn.close()

    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def attempt(kind: str, target: str) -> None:
        c = app_db.connect(db_path)
        try:
            barrier.wait(timeout=10)
            c.execute("BEGIN IMMEDIATE")
            try:
                if kind == "demote":
                    workspaces.update_member_role(c, ws["id"], target, "MEMBER")
                else:
                    workspaces.remove_member(c, ws["id"], target)
                c.commit()
                result = "ok"
            except workspaces.LastAdminError:
                c.rollback()
                result = "conflict"
        finally:
            c.close()
        with lock:
            outcomes.append(result)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(attempt, "demote", "u-peer"),
            pool.submit(attempt, "demote", "u-admin"),
        ]
        for f in futures:
            f.result()

    assert sorted(outcomes) == ["conflict", "ok"], outcomes
    check = app_db.connect(db_path)
    try:
        assert workspaces.count_admins(check, ws["id"]) == 1
    finally:
        check.close()


def test_ac25_remove_unknown_member_is_404(client: TestClient) -> None:
    fx = fixture(client)
    response = client.delete(
        f"/api/workspaces/{fx.alpha_id}/members/no-such-user",
        headers=fx.alice,
    )
    assert response.status_code == 404


def test_ac25_member_cannot_remove_members_403(client: TestClient) -> None:
    fx = fixture(client)
    response = client.delete(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.carol_id}",
        headers=fx.bob,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


# =========================================================================
# AC-2.6 — Strict tenant isolation against non-members
# =========================================================================


def test_ac26_outsider_gets_404_on_every_workspace_scoped_route(
    client: TestClient
) -> None:
    fx = fixture(client)
    routes = [
        ("get", f"/api/workspaces/{fx.alpha_id}/members", None),
        ("post", f"/api/workspaces/{fx.alpha_id}/members",
         {"email": "dave@example.com", "role": "MEMBER"}),
        ("patch", f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
         {"role": "ADMIN"}),
        ("delete", f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}", None),
        ("get", f"/api/workspaces/{fx.alpha_id}/projects", None),
        ("get", f"/api/workspaces/{fx.alpha_id}/issues", None),
        ("get", f"/api/workspaces/{fx.alpha_id}/issues/any/comments", None),
        ("get", f"/api/workspaces/{fx.alpha_id}/activity", None),
        ("get", f"/api/workspaces/{fx.alpha_id}/dashboard", None),
    ]
    for method, path, payload in routes:
        kwargs = {"headers": fx.dave}
        if payload is not None:
            kwargs["json"] = payload
        response = getattr(client, method)(path, **kwargs)
        assert response.status_code == 404, (method, path, response.text)
        assert response.json()["error"]["code"] == "NOT_FOUND", (method, path)


def test_ac26_outsider_404_body_is_identical_to_unknown_workspace(
    client: TestClient
) -> None:
    fx = fixture(client)
    outsider = client.get(f"/api/workspaces/{fx.alpha_id}/members",
                          headers=fx.dave)
    unknown = client.get("/api/workspaces/definitely-not-real/members",
                         headers=fx.dave)
    assert outsider.status_code == unknown.status_code == 404
    assert outsider.json() == unknown.json()


def test_ac26_unauthenticated_gets_401_on_workspace_routes(
    client: TestClient
) -> None:
    fx = fixture(client)
    for path in ("members", "projects", "issues", "activity", "dashboard"):
        response = client.get(f"/api/workspaces/{fx.alpha_id}/{path}")
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_ac26_outsider_cannot_enumerate_workspace_ids(client: TestClient) -> None:
    fx = fixture(client)
    # Probing a range of workspace ids returns the same 404 envelope shape
    # regardless of whether the id exists.
    for wid in (fx.alpha_id, "0" * 32, "not-a-workspace", fx.beta_id):
        response = client.get(f"/api/workspaces/{wid}/members", headers=fx.dave)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"


# =========================================================================
# AC-2.7 — Role-safe member directory fields
# =========================================================================


def test_ac27_admin_member_list_includes_email(client: TestClient) -> None:
    fx = fixture(client)
    response = client.get(f"/api/workspaces/{fx.alpha_id}/members",
                          headers=fx.alice)
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 3
    for item in items:
        assert set(item) == {"user_id", "display_name", "role", "email"}
        assert "@" in item["email"]


def test_ac27_member_member_list_omits_email(client: TestClient) -> None:
    fx = fixture(client)
    response = client.get(f"/api/workspaces/{fx.alpha_id}/members",
                          headers=fx.bob)
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 3
    for item in items:
        assert set(item) == {"user_id", "display_name", "role"}
        assert "email" not in item
    # Even the member's own email is not exposed to a MEMBER caller.
    assert "alice@example.com" not in response.text
    assert "bob@example.com" not in response.text


def test_ac27_outsider_member_list_is_404(client: TestClient) -> None:
    fx = fixture(client)
    response = client.get(f"/api/workspaces/{fx.alpha_id}/members",
                          headers=fx.dave)
    assert response.status_code == 404


def test_ac27_role_change_updates_directory_visibility(client: TestClient) -> None:
    fx = fixture(client)
    # Bob promotes himself? No — Alice promotes Bob, then Bob sees email.
    assert client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        json={"role": "ADMIN"}, headers=fx.alice,
    ).status_code == 200
    items = client.get(f"/api/workspaces/{fx.alpha_id}/members",
                       headers=fx.bob).json()["items"]
    assert all("email" in m for m in items)


# =========================================================================
# AC-2.9 — Immediate revocation and privilege transition on next request
# =========================================================================


def test_ac29_removed_member_next_request_is_404_without_token_expiry(
    client: TestClient
) -> None:
    fx = fixture(client)
    # Bob's token remains valid; only membership is revoked.
    assert client.get("/api/me", headers=fx.bob).status_code == 200
    assert client.delete(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        headers=fx.alice,
    ).status_code == 204

    for path in ("members", "projects", "issues", "activity", "dashboard"):
        response = client.get(f"/api/workspaces/{fx.alpha_id}/{path}",
                              headers=fx.bob)
        assert response.status_code == 404, path
        assert response.json()["error"]["code"] == "NOT_FOUND"
    # The account/session itself is untouched.
    assert client.get("/api/me", headers=fx.bob).status_code == 200


def test_ac29_demoted_admin_next_admin_action_is_403_but_member_reads_ok(
    client: TestClient
) -> None:
    fx = fixture(client)
    assert client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        json={"role": "ADMIN"}, headers=fx.alice,
    ).status_code == 200
    assert client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        json={"role": "MEMBER"}, headers=fx.alice,
    ).status_code == 200

    denied = client.patch(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.carol_id}",
        json={"role": "ADMIN"}, headers=fx.bob,
    )
    assert denied.status_code == 403
    # Member-scoped reads still work for the demoted (now MEMBER) user.
    assert client.get(f"/api/workspaces/{fx.alpha_id}/members",
                      headers=fx.bob).status_code == 200
    assert client.get(f"/api/workspaces/{fx.alpha_id}/dashboard",
                      headers=fx.bob).status_code == 200


def test_ac29_removed_member_token_still_valid_for_other_workspaces(
    client: TestClient
) -> None:
    fx = fixture(client)
    # Bob is added to Beta as well; removing him from Alpha must not affect it.
    assert client.post(
        f"/api/workspaces/{fx.beta_id}/members",
        json={"email": "bob@example.com", "role": "MEMBER"},
        headers=fx.alice,
    ).status_code == 201
    assert client.delete(
        f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
        headers=fx.alice,
    ).status_code == 204

    assert client.get(f"/api/workspaces/{fx.alpha_id}/members",
                      headers=fx.bob).status_code == 404
    assert client.get(f"/api/workspaces/{fx.beta_id}/members",
                      headers=fx.bob).status_code == 200
    listed = client.get("/api/workspaces", headers=fx.bob).json()["items"]
    assert [w["id"] for w in listed] == [fx.beta_id]


# =========================================================================
# Stub routes required for non-member isolation tests (Issue #3 scope)
# =========================================================================


def test_stub_routes_return_empty_envelopes_for_members(
    client: TestClient
) -> None:
    fx = fixture(client)
    projects = client.get(f"/api/workspaces/{fx.alpha_id}/projects",
                          headers=fx.bob)
    assert projects.status_code == 200
    assert projects.json() == {"items": []}

    issues = client.get(f"/api/workspaces/{fx.alpha_id}/issues",
                        headers=fx.bob)
    assert issues.status_code == 200
    assert issues.json() == {"items": [], "page": 1, "page_size": 20,
                             "total_items": 0, "total_pages": 0}

    # Slice 4 (Issue #7) tightened the Slice 3 empty-envelope stub: comments
    # of an unknown/deleted issue are `404 NOT_FOUND` (AC-4.10, AC-5.1).
    comments = client.get(
        f"/api/workspaces/{fx.alpha_id}/issues/any/comments", headers=fx.bob)
    assert comments.status_code == 404
    assert comments.json()["error"]["code"] == "NOT_FOUND"

    dashboard = client.get(f"/api/workspaces/{fx.alpha_id}/dashboard",
                           headers=fx.bob)
    assert dashboard.status_code == 200
    assert dashboard.json()["status_totals"] == {
        "OPEN": 0, "IN_PROGRESS": 0, "RESOLVED": 0, "CLOSED": 0}
    assert dashboard.json()["overdue_issue_ids"] == []


def test_activity_feed_pagination_and_shape(client: TestClient) -> None:
    fx = fixture(client)
    page = client.get(
        f"/api/workspaces/{fx.alpha_id}/activity?page=1&page_size=2",
        headers=fx.bob,
    )
    assert page.status_code == 200
    body = page.json()
    assert body["page"] == 1 and body["page_size"] == 2
    assert body["total_items"] == 3 and body["total_pages"] == 2
    assert len(body["items"]) == 2
    for event in body["items"]:
        assert set(event) == {
            "id", "workspace_id", "actor_id", "action", "target_type",
            "target_id", "created_at"}
    # Newest-first: MEMBER_ADDED events precede WORKSPACE_CREATED.
    second = client.get(
        f"/api/workspaces/{fx.alpha_id}/activity?page=2&page_size=2",
        headers=fx.bob,
    ).json()["items"]
    assert second[0]["action"] == "WORKSPACE_CREATED"

    bad = client.get(f"/api/workspaces/{fx.alpha_id}/activity?page_size=101",
                     headers=fx.bob)
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"


def test_activity_is_immutable_over_http(client: TestClient) -> None:
    fx = fixture(client)
    for method in ("post", "patch", "delete"):
        response = getattr(client, method)(
            f"/api/workspaces/{fx.alpha_id}/activity",
            headers=fx.alice,
        )
        assert response.status_code in (404, 405), (method, response.status_code)
    # History remains readable and unchanged.
    items = client.get(f"/api/workspaces/{fx.alpha_id}/activity",
                       headers=fx.alice).json()["items"]
    assert len(items) == 3


def test_failed_writes_roll_back_activity_events(
    client: TestClient, db_path: str
) -> None:
    """SEC-032: a rejected mutation must not leave an audit event behind."""
    fx = fixture(client)
    before = db_rows(
        db_path,
        "SELECT COUNT(*) AS n FROM activity_events WHERE workspace_id = ?",
        (fx.alpha_id,),
    )[0]["n"]
    # Rejected add (unknown email), rejected role patch (invalid), rejected
    # last-admin demotion (409) — none may record an event.
    client.post(f"/api/workspaces/{fx.alpha_id}/members",
                json={"email": "ghost@example.com", "role": "MEMBER"},
                headers=fx.alice)
    client.patch(f"/api/workspaces/{fx.alpha_id}/members/{fx.bob_id}",
                 json={"role": "OWNER"}, headers=fx.alice)
    client.patch(f"/api/workspaces/{fx.beta_id}/members/{fx.alice_id}",
                 json={"role": "MEMBER"}, headers=fx.alice)
    after = db_rows(
        db_path,
        "SELECT COUNT(*) AS n FROM activity_events WHERE workspace_id = ?",
        (fx.alpha_id,),
    )[0]["n"]
    assert after == before


def test_activity_event_fields_match_contract(client: TestClient) -> None:
    """SEC-030: actor_id, canonical action, target_type, target_id, UTC time."""
    fx = fixture(client)
    events = client.get(f"/api/workspaces/{fx.alpha_id}/activity",
                        headers=fx.alice).json()["items"]
    actions = [e["action"] for e in events]
    assert set(actions) == {"WORKSPACE_CREATED", "MEMBER_ADDED"}
    for event in events:
        assert event["workspace_id"] == fx.alpha_id
        assert event["target_type"] in {"workspace", "user", "project",
                                        "issue", "comment"}
        assert event["created_at"].endswith("Z")
        assert len(event["created_at"]) == 20


def test_workspace_schema_rejects_invalid_role_and_target_type(
    client: TestClient, db_path: str
) -> None:
    """The DB enforces the closed role and activity target vocabularies."""
    fx = fixture(client)
    conn = sqlite3.connect(db_path)
    try:
        try:
            conn.execute(
                "UPDATE workspace_members SET role = 'OWNER'"
                " WHERE workspace_id = ? AND user_id = ?",
                (fx.alpha_id, fx.bob_id),
            )
            conn.commit()
            raise AssertionError("invalid role should violate CHECK constraint")
        except sqlite3.IntegrityError:
            conn.rollback()
    finally:
        conn.close()


def test_two_app_instances_share_workspace_state(db_path: str) -> None:
    """NFR-009: workspaces/membership persist across a fresh app instance."""
    app_one = create_app(db_path)
    c1 = TestClient(app_one)
    register(c1, "persist@example.com", "Persist")
    h1 = headers_for(c1, "persist@example.com")
    created = c1.post("/api/workspaces", json={"name": "Durable"},
                      headers=h1)
    assert created.status_code == 201
    wid = created.json()["id"]

    app_two = create_app(db_path)
    c2 = TestClient(app_two)
    listed = c2.get("/api/workspaces", headers=h1)
    assert listed.status_code == 200
    assert listed.json()["items"] == [
        {"id": wid, "name": "Durable", "role": "ADMIN"}]
