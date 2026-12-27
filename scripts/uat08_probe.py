"""UAT-08 live probe: health, error-envelope safety, responsive viewport, keyboard UX.

Runs against a live `uvicorn run:app` server (API legs) and a headless
Chromium via Playwright (browser legs: 1280x720 and 375px, keyboard-only
primary flow). Writes `evidence/uat-08-results.json`.

Requires Playwright (optional dev dependency, not pinned in requirements.txt);
if it is unavailable the browser legs are reported as skipped-by-environment
and the API legs still run.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time

import httpx

DB = os.environ.get("UAT08_DB", "/tmp/uat08-issuetrack.db")
PORT = os.environ.get("UAT08_PORT", "8141")
BASE = f"http://127.0.0.1:{PORT}"
OUT = "evidence/uat-08-results.json"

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


def wait_for_server(base: str, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if httpx.get(f"{base}/api/health", timeout=1).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    return False


def api_legs() -> None:
    h = httpx.Client(base_url=BASE, timeout=10)
    health = h.get("/api/health")
    check("health 200", health.status_code == 200
          and health.json() == {"status": "ok"}, health.text)

    root = h.get("/")
    check("GET / serves HTML shell", root.status_code == 200
          and root.headers["content-type"].startswith("text/html")
          and "/static/app.js" in root.text, root.status_code)
    js = h.get("/static/app.js")
    css = h.get("/static/styles.css")
    check("static bundle served", js.status_code == 200
          and css.status_code == 200, f"{js.status_code}/{css.status_code}")

    malformed = h.post("/api/auth/login", content="{not-json",
                       headers={"Content-Type": "application/json"})
    check("400 malformed JSON envelope", malformed.status_code == 400
          and malformed.json()["error"]["code"] == "VALIDATION_ERROR",
          malformed.text[:120])

    invalid = h.post("/api/auth/register", json={
        "email": "not-an-email", "password": "short", "display_name": ""})
    check("422 validation envelope", invalid.status_code == 422
          and invalid.json()["error"]["code"] == "VALIDATION_ERROR",
          invalid.text[:120])

    missing = h.get("/api/does-not-exist")
    check("404 unknown API envelope", missing.status_code == 404
          and missing.json()["error"]["code"] == "NOT_FOUND",
          missing.text[:120])

    wrong_verb = h.put("/api/health")
    check("405 wrong verb envelope", wrong_verb.status_code == 405
          and wrong_verb.json()["error"]["code"] == "METHOD_NOT_ALLOWED",
          wrong_verb.text[:120])

    unknown_page = h.get("/does-not-exist")
    check("404 unknown non-API path stays JSON",
          unknown_page.status_code == 404
          and unknown_page.headers["content-type"].startswith(
              "application/json")
          and unknown_page.json()["error"]["code"] == "NOT_FOUND",
          unknown_page.text[:120])

    # 500 masking: a second app instance with a deliberately failing route.
    boom_dir = tempfile.mkdtemp(prefix="uat08-boom-")
    boom_module = os.path.join(boom_dir, "uat08_boom_app.py")
    with open(boom_module, "w", encoding="utf-8") as fh:
        fh.write(
            "import os\n"
            "from app.main import create_app\n"
            "app = create_app(os.environ['IT_DB_PATH'])\n"
            "@app.get('/api/boom')\n"
            "def _boom():\n"
            "    raise RuntimeError('secret SQL: SELECT password_hash')\n"
        )
    boom_port = str(int(PORT) + 1)
    boom_env = dict(os.environ, IT_DB_PATH=DB + ".boom",
                    PYTHONPATH=os.getcwd() + os.pathsep + boom_dir)
    boom = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "uat08_boom_app:app",
         "--host", "127.0.0.1", "--port", boom_port, "--log-level", "warning"],
        env=boom_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        boom_base = f"http://127.0.0.1:{boom_port}"
        if wait_for_server(boom_base):
            resp = httpx.get(f"{boom_base}/api/boom", timeout=10)
            body = resp.text
            check("500 generic envelope only", resp.status_code == 500
                  and resp.json()["error"]["code"] == "INTERNAL_ERROR"
                  and "Traceback" not in body
                  and "password_hash" not in body
                  and "SELECT" not in body, body[:120])
        else:
            check("500 generic envelope only", False, "boom server not ready")
    finally:
        boom.terminate()
        try:
            boom.wait(timeout=5)
        except subprocess.TimeoutExpired:
            boom.kill()


def browser_legs() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        check("browser legs (playwright available)", False,
              "playwright not installed in this interpreter")
        return

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for label, width, height in (("1280x720", 1280, 720),
                                         ("375px", 375, 720)):
                run_viewport(browser, label, width, height)
        finally:
            browser.close()


def tab_to(page, target: str, max_tabs: int = 120) -> None:
    """Tab until the focused element matches an id or data-testid prefix."""
    for _ in range(max_tabs):
        active = page.evaluate(
            "(() => { const el = document.activeElement; if (!el) return '';"
            " return el.id || el.getAttribute('data-testid') || ''; })()")
        if active == target or active.startswith(target):
            return
        page.keyboard.press("Tab")
    raise AssertionError(f"could not Tab to {target}")


def run_viewport(browser, label: str, width: int, height: int) -> None:
    context = browser.new_context(viewport={"width": width, "height": height})
    page = context.new_page()
    page.goto(BASE, wait_until="networkidle")

    overflow = page.evaluate(
        "document.documentElement.scrollWidth <= window.innerWidth")
    check(f"{label}: no horizontal overflow on load", overflow,
          page.evaluate("document.documentElement.scrollWidth"))

    # Error state: submit empty login via keyboard.
    tab_to(page, "login-button")
    page.keyboard.press("Enter")
    page.wait_for_selector('[data-testid="auth-error"]:not([hidden])')
    err_text = page.inner_text('[data-testid="auth-error"]')
    check(f"{label}: login error state shown", "required" in err_text.lower(),
          err_text)

    # Server-side error envelope surfaced without stack traces.
    tab_to(page, "auth-email")
    page.keyboard.type("nobody@example.com")
    tab_to(page, "auth-password")
    page.keyboard.type("WrongPassword1!")
    tab_to(page, "login-button")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"auth-error\"]')"
        ".textContent.includes('AUTHENTICATION_FAILED')")
    server_err = page.inner_text('[data-testid="auth-error"]')
    check(f"{label}: API error envelope mapped in UI",
          "Traceback" not in server_err and "AUTHENTICATION_FAILED" in server_err,
          server_err)
    page.fill("#auth-email", "")
    page.fill("#auth-password", "")

    # Register a fresh user through the UI (keyboard only).
    email = f"uat08-{label.replace('x', 'x')}-{int(time.time() * 1000)}@example.com"
    tab_to(page, "auth-email")
    page.keyboard.type(email)
    tab_to(page, "auth-password")
    page.keyboard.type("Password123!")
    tab_to(page, "auth-display-name")
    page.keyboard.type("UAT User")
    tab_to(page, "register-button")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"auth-status\"]')"
        ".textContent.includes('Account created')")
    check(f"{label}: register success state", True, email)

    # Login via keyboard.
    tab_to(page, "auth-email")
    page.keyboard.type(email)
    tab_to(page, "auth-password")
    page.keyboard.type("Password123!")
    tab_to(page, "login-button")
    page.keyboard.press("Enter")
    page.wait_for_selector("#workspace-section:not([hidden])")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"workspace-status\"]')"
        ".textContent.includes('No workspaces yet')")
    check(f"{label}: login + empty workspace state", True, "")

    # Create workspace via keyboard.
    tab_to(page, "workspace-name")
    page.keyboard.type("UAT Workspace")
    tab_to(page, "create-workspace-button")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"workspace-list\"]')"
        ".textContent.includes('UAT Workspace')")
    check(f"{label}: workspace created", True, "")

    # Workspace selection via keyboard: the card title button is named after
    # the workspace (accessible name), so Tab to it and press Enter.
    tab_to(page, "select-workspace-")
    page.keyboard.press("Enter")
    page.wait_for_selector("#active-workspace-section:not([hidden])")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"projects-status\"]')"
        ".textContent.includes('No projects yet')")
    check(f"{label}: workspace selected + empty project state", True, "")

    # Create project via keyboard.
    tab_to(page, "project-name")
    page.keyboard.type("UAT Project")
    tab_to(page, "project-description")
    page.keyboard.type("Created by UAT-08")
    tab_to(page, "create-project-button")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"project-list\"]')"
        ".textContent.includes('UAT Project')")
    check(f"{label}: project created", True, "")

    # Create issue via keyboard.
    tab_to(page, "issue-title")
    page.keyboard.type("UAT issue")
    tab_to(page, "create-issue-button")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"issue-list\"]')"
        ".textContent.includes('UAT issue')")
    check(f"{label}: issue created + listed", True, "")

    # Open the issue via its title button (accessible name = issue title).
    tab_to(page, "select-issue-")
    page.keyboard.press("Enter")
    page.wait_for_selector("#issue-detail-section:not([hidden])")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"issue-detail\"]')"
        ".textContent.includes('UAT issue')")
    check(f"{label}: issue detail shown", True, "")

    # Update issue status/priority via keyboard.
    tab_to(page, "issue-status")
    page.keyboard.press("ArrowDown")
    tab_to(page, "issue-priority")
    page.keyboard.press("ArrowDown")
    tab_to(page, "update-issue-button")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"issue-detail\"]')"
        ".textContent.includes('IN_PROGRESS')")
    detail_text = page.inner_text('[data-testid="issue-detail"]')
    check(f"{label}: issue updated (status/priority as text)",
          "IN_PROGRESS" in detail_text and "HIGH" in detail_text,
          detail_text[:120])

    # Add comment via keyboard.
    tab_to(page, "comment-body")
    page.keyboard.type("UAT comment")
    tab_to(page, "add-comment-button")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"comment-list\"]')"
        ".textContent.includes('UAT comment')")
    check(f"{label}: comment added", True, "")

    # Focus ring visible on the focused control.
    tab_to(page, "comment-body")
    outline = page.evaluate(
        "getComputedStyle(document.activeElement).outlineStyle")
    check(f"{label}: visible focus ring", outline not in ("none", ""),
          outline)

    # XSS payload stays inert text (SEC-021): create an issue whose title is
    # a script tag and confirm it renders as text, not as an element.
    tab_to(page, "issue-title")
    page.keyboard.type("<script>window.__xss = 1</script>")
    tab_to(page, "create-issue-button")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "document.querySelector('[data-testid=\"issue-list\"]')"
        ".textContent.includes('<script>window.__xss = 1</script>')")
    xss_ok = page.evaluate(
        "window.__xss === undefined && "
        "document.querySelectorAll('script').length === 1")
    check(f"{label}: XSS payload rendered as inert text", xss_ok, "")

    overflow_after = page.evaluate(
        "document.documentElement.scrollWidth <= window.innerWidth")
    check(f"{label}: no horizontal overflow after full flow",
          overflow_after,
          page.evaluate("document.documentElement.scrollWidth"))

    context.close()


try:
    if not wait_for_server(BASE):
        check("server boot", False, "uvicorn did not become ready")
    else:
        api_legs()
        browser_legs()
finally:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()

passed = sum(1 for r in results if r["pass"])
summary = {"scenario": "UAT-08", "total": len(results),
           "passed": passed, "failed": len(results) - passed,
           "results": results}
os.makedirs("evidence", exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, indent=2)
print(f"\nUAT-08: {passed}/{len(results)} checks passed -> {OUT}")
sys.exit(0 if passed == len(results) else 1)
