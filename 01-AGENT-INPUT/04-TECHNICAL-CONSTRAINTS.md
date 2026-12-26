# Technical Constraints and Architecture Expectations
Version: 1.0.0

## Technology stack and runtime policy
- **Backend language and framework:** Python `3.12+` with **FastAPI** and **Uvicorn** (`uvicorn run:app` listening on `0.0.0.0:8000` by default, overridable for isolated probes).
- **Database:** **SQLite 3** via Python standard library `sqlite3` (WAL mode recommended, foreign keys enforced, parameterized queries mandatory). Database file path configurable via `IT_DB_PATH` environment variable (default `data/issuetrack.db`).
- **Frontend UI:** Lightweight browser UI served directly by the FastAPI application (`static/index.html`, `static/app.js`, `static/styles.css`) using semantic HTML, accessible labels, and safe DOM manipulation (`textContent`), without heavy external SPA build chains unless fully self-contained and pinned.
- **Password hashing & security:** `bcrypt` (or `argon2-cffi` / stdlib `scrypt`) with safe parameters; opaque random bearer session tokens stored hashed or securely in SQLite sessions table.
- **Testing & static analysis:** `pytest`, `httpx` (for FastAPI `TestClient`), `flake8`, and `bandit` — all explicitly pinned with exact versions in `requirements.txt`.

## Mandatory external REST/JSON contract
The application MUST implement the exact HTTP/JSON REST interface specified in `06-API-CONTRACT-REFERENCE.md`:
- Exact URL paths, HTTP methods, request/response field names, HTTP status codes (`200`, `201`, `204`, `400`, `401`, `403`, `404`, `405`, `409`, `422`, `429`, `500`), error envelope, pagination envelope, bearer token mechanism, `YYYY-MM-DD` due dates, and ISO-8601 UTC timestamps (`YYYY-MM-DDTHH:MM:SSZ`).
- GraphQL, gRPC, or altered JSON envelopes are prohibited.

## Required architectural invariants
1. **Last-Admin invariant:** Every workspace has at least one `ADMIN` at all times, enforced transactionally so concurrent removal/demotion cannot leave zero Admins.
2. **Permanent project tenancy:** A project belongs to one workspace permanently (`workspace_id` never mutates).
3. **Workspace-bound assignment:** An issue's `assignee_id` (if non-null) is always a current member of that workspace; member removal transactionally sets affected issues' `assignee_id` to `null` and writes audit events.
4. **Atomic auditability:** Business mutations and their corresponding `ActivityEvent` rows commit atomically; deleting an issue records `ISSUE_DELETED` without erasing prior workspace activity.
5. **Clean git repository hygiene:** `.gitignore` MUST exclude `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.venv/`, `.env`, `server.log`, and runtime SQLite files (`data/*.db`, `data/*.db-wal`, `data/*.db-shm`). Binary `.pyc` or live `.db` files MUST NOT be tracked in git.

## Explicit technical prohibitions
- **PROHIBITED:** Paid third-party APIs, external cloud databases, or external auth SaaS.
- **PROHIBITED:** String-interpolated user values in SQL queries (use bound `?` parameters exclusively; any fixed-column dynamic `UPDATE` clause must use a strict server-side column whitelist).
- **PROHIBITED:** Exposing stack traces, secrets, tokens, or password hashes in HTTP responses or logs.
- **PROHIBITED:** Modifying files inside `01-AGENT-INPUT/` or weakening any acceptance criterion or test assertion.
- **PROHIBITED:** Using `@pytest.mark.skip` or `@pytest.mark.xfail` to hide broken functionality.

## Required deliverables and evidence pack (`evidence/`)
- `run.py` entrypoint (`app = create_app(DB_PATH)`), `app/` package, `static/` UI, `tests/` unit + integration suite, `requirements.txt` (pinned), `.env.example`, and `.gitignore`.
- `evidence/ARCHITECTURE-DECISIONS.md`
- `evidence/RUNBOOK-CLEAN-START.md` (single repeatable command sequence: install, init/seed, test, run)
- `evidence/TRACEABILITY-MATRIX.md` (mapping `AC-1.1`..`AC-7.3` to code and tests)
- `evidence/TEST-EXECUTION-REPORT.md`
- `evidence/SECURITY-AUDIT-REPORT.md` (including `bandit` and `flake8` outputs)
- `evidence/CHANGE-SUMMARY.md` and `evidence/KNOWN-LIMITATIONS.md`
