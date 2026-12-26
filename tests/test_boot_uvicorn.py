"""Boot path: run.py ASGI object + real uvicorn subprocess (NFR-003).

Mirrors the acceptance gate `IT_DB_PATH=<tmp.db> uvicorn run:app` and proves
`GET /api/health` returns 200 {"status": "ok"} over real HTTP.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_run_module_exposes_app(tmp_path: Path) -> None:
    assert (REPO_ROOT / "run.py").exists()
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("IT_")},
        "IT_DB_PATH": str(tmp_path / "import.db"),
        "PYTHONPATH": str(REPO_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    # Starlette >= 1.x registers included routers lazily, so introspect the
    # version-stable OpenAPI schema instead of route attributes.
    result = subprocess.run(
        [sys.executable, "-c",
         "import json, run; "
         "print(json.dumps(sorted(run.app.openapi()['paths'])))"],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True,
        timeout=30, check=True,
    )
    paths = json.loads(result.stdout)
    for path in ("/api/health", "/api/auth/register", "/api/auth/login",
                 "/api/auth/logout", "/api/me"):
        assert path in paths


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_uvicorn_boot_health_200(tmp_path: Path) -> None:
    db_file = tmp_path / "boot.db"
    port = _free_port()
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("IT_")},
        "IT_DB_PATH": str(db_file),
        "PYTHONPATH": str(REPO_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "run:app",
         "--host", "127.0.0.1", "--port", str(port),
         "--log-level", "warning"],
        cwd=str(REPO_ROOT), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    try:
        deadline = time.monotonic() + 30
        last_error: Exception | None = None
        payload = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                out = process.stdout.read().decode() if process.stdout else ""
                pytest.fail(f"uvicorn exited early:\n{out[-2000:]}")
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/health", timeout=2
                ) as response:
                    assert response.status == 200
                    payload = json.loads(response.read().decode())
                    break
            except Exception as exc:  # noqa: BLE001 - retry until ready
                last_error = exc
                time.sleep(0.2)
        assert payload == {"status": "ok"}, last_error
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
