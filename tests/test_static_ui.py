"""Static browser UI tests (AC-7.3, NFR-001..003, SEC-021, UAT-08).

Covers the static asset mount (`GET /`, `/static/*`), the JSON-envelope
guarantee for unknown paths, the accessibility/responsiveness markers in the
HTML/CSS, the safe-DOM contract in `app.js`, and the full API journey the UI
drives (login -> workspace -> project -> issue -> update -> comment).
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = REPO_ROOT / "static"


class _HtmlAudit(HTMLParser):
    """Collect ids, label targets, form controls, and test hooks."""

    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.label_for: set[str] = set()
        self.controls: list[str] = []
        self.testids: set[str] = set()
        self.scripts: list[str] = []
        self.stylesheets: list[str] = []
        self.has_viewport = False
        self.lang = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]
                        ) -> None:
        data = dict(attrs)
        if tag == "html":
            self.lang = data.get("lang")
        if tag == "meta" and data.get("name") == "viewport":
            self.has_viewport = True
        if "id" in data and data["id"]:
            self.ids.append(data["id"])
        if tag == "label" and data.get("for"):
            self.label_for.add(data["for"])
        if tag in ("input", "select", "textarea"):
            self.controls.append(data.get("id") or "")
        if data.get("data-testid"):
            self.testids.add(data["data-testid"])
        if tag == "script" and data.get("src"):
            self.scripts.append(data["src"])
        if tag == "link" and data.get("rel") == "stylesheet":
            self.stylesheets.append(data.get("href") or "")


def _audit_index() -> _HtmlAudit:
    audit = _HtmlAudit()
    audit.feed((STATIC_DIR / "index.html").read_text(encoding="utf-8"))
    return audit


# --- Static mount ---------------------------------------------------------


def test_get_root_serves_html_shell(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    assert "<!DOCTYPE html>" in body
    assert "/static/app.js" in body
    assert "/static/styles.css" in body


def test_static_bundle_assets_are_served(client: TestClient) -> None:
    js = client.get("/static/app.js")
    assert js.status_code == 200
    assert "javascript" in js.headers["content-type"]
    css = client.get("/static/styles.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]


def test_api_routes_remain_reachable(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}


def test_unknown_paths_keep_json_error_envelope(client: TestClient) -> None:
    for path in ("/api/does-not-exist", "/does-not-exist",
                 "/static/missing.js"):
        response = client.get(path)
        assert response.status_code == 404, path
        assert response.headers["content-type"].startswith("application/json")
        assert response.json()["error"]["code"] == "NOT_FOUND"

    wrong_verb = client.put("/api/health")
    assert wrong_verb.status_code == 405
    assert wrong_verb.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


# --- HTML accessibility / responsiveness markers --------------------------


def test_index_has_accessible_labels_and_unique_ids() -> None:
    audit = _audit_index()
    assert audit.lang == "en"
    assert audit.has_viewport
    assert len(audit.ids) == len(set(audit.ids)), "duplicate element ids"
    unlabeled = [c for c in audit.controls if c not in audit.label_for]
    assert unlabeled == [], f"controls without a label: {unlabeled}"


def test_index_references_bundle_and_primary_flow_hooks() -> None:
    audit = _audit_index()
    assert "/static/app.js" in audit.scripts
    assert "/static/styles.css" in audit.stylesheets
    required = {
        "auth-form", "login-button", "register-button", "logout-button",
        "workspace-form", "project-form", "issue-form", "issue-update-form",
        "comment-form", "issue-list", "comment-list",
    }
    assert required.issubset(audit.testids)


def test_styles_have_focus_ring_and_responsive_breakpoints() -> None:
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")
    assert ":focus-visible" in css
    assert "outline:" in css
    assert "@media" in css
    assert "overflow-wrap" in css
    assert css.count("{") == css.count("}")


# --- Safe DOM contract (SEC-021) ------------------------------------------


def test_app_js_uses_safe_dom_only() -> None:
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    forbidden = ("innerHTML", "outerHTML", "insertAdjacentHTML",
                 "document.write", "eval(")
    for token in forbidden:
        assert token not in js, f"unsafe DOM API used: {token}"
    assert "textContent" in js
    assert "createElement" in js


def test_app_js_calls_expected_api_paths() -> None:
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    for path in ("/api/auth/login", "/api/auth/register", "/api/auth/logout",
                 "/api/me", "/api/workspaces"):
        assert path in js, path
    assert re.search(r"/issues\?page_size=", js)
    assert "/comments" in js


# --- Primary API journey the UI drives ------------------------------------


def test_primary_ui_journey_end_to_end(client: TestClient) -> None:
    register = client.post("/api/auth/register", json={
        "email": "ui@example.com", "password": "Password123!",
        "display_name": "UI User"})
    assert register.status_code == 201
    login = client.post("/api/auth/login", json={
        "email": "ui@example.com", "password": "Password123!"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['token']}"}

    workspace = client.post("/api/workspaces", json={"name": "UI Workspace"},
                            headers=headers)
    assert workspace.status_code == 201
    wid = workspace.json()["id"]

    project = client.post(f"/api/workspaces/{wid}/projects",
                          json={"name": "UI Project"}, headers=headers)
    assert project.status_code == 201
    pid = project.json()["id"]

    issue = client.post(f"/api/workspaces/{wid}/issues", json={
        "project_id": pid, "title": "UI issue"}, headers=headers)
    assert issue.status_code == 201
    iid = issue.json()["id"]
    assert issue.json()["status"] == "OPEN"

    updated = client.patch(f"/api/workspaces/{wid}/issues/{iid}",
                           json={"status": "IN_PROGRESS",
                                 "priority": "HIGH"}, headers=headers)
    assert updated.status_code == 200
    assert updated.json()["status"] == "IN_PROGRESS"
    assert updated.json()["priority"] == "HIGH"

    comment = client.post(f"/api/workspaces/{wid}/issues/{iid}/comments",
                          json={"body": "First comment"}, headers=headers)
    assert comment.status_code == 201
    comments = client.get(f"/api/workspaces/{wid}/issues/{iid}/comments",
                          headers=headers)
    assert comments.status_code == 200
    assert comments.json()["items"][0]["body"] == "First comment"


def test_script_payload_is_stored_as_inert_text(client: TestClient) -> None:
    register = client.post("/api/auth/register", json={
        "email": "xss@example.com", "password": "Password123!",
        "display_name": "XSS"})
    assert register.status_code == 201
    login = client.post("/api/auth/login", json={
        "email": "xss@example.com", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {login.json()['token']}"}
    wid = client.post("/api/workspaces", json={"name": "XSS WS"},
                      headers=headers).json()["id"]
    pid = client.post(f"/api/workspaces/{wid}/projects",
                      json={"name": "XSS Project"},
                      headers=headers).json()["id"]
    payload = "<script>alert('xss')</script>"
    issue = client.post(f"/api/workspaces/{wid}/issues", json={
        "project_id": pid, "title": payload}, headers=headers)
    assert issue.status_code == 201
    assert issue.json()["title"] == payload
    assert issue.headers["content-type"].startswith("application/json")
