# CHANGE-SUMMARY.md — Slice 1: skeleton, SQLite, health, auth & profile

**Issue:** #1 · **Branch:** `feature/slice-1-skeleton-auth-profile` (off `main` @ `16d5661`)
**Date:** 2026-12-26

## What this PR delivers

Greenfield Slice 1 for IssueTrack Lite v2: a runnable FastAPI + SQLite
application implementing `GET /api/health`, the auth lifecycle
(`register` / `login` / `logout`), and own-profile read/update
(`GET` / `PATCH /api/me`), with the full automated + static-analysis +
live-boot gate suite and an evidence pack.

## New files

### Application (runtime)

| File | Purpose |
|---|---|
| `run.py` | Entrypoint: `app = create_app(os.environ.get("IT_DB_PATH", "data/issuetrack.db"))`; `uvicorn run:app` boots the app. |
| `app/__init__.py` | Package init. |
| `app/config.py` | All tunables from env (`IT_DB_PATH`, scrypt N/R/P, login rate limit, body cap, field limits); no hardcoded secrets. |
| `app/errors.py` | Standard error envelope `{"error": {code, message, [details]}}`; typed helpers for 400/401/404/405/422/429/500 (06-API-CONTRACT). |
| `app/db.py` | SQLite WAL + foreign keys; idempotent boot migration (schema v1: `users`, `sessions` + indexes); bound-param connection context. |
| `app/security.py` | stdlib scrypt hashing (N/R/P from config, 16-byte salt, unique per password); opaque 256-bit URL-safe session tokens; session tokens stored **SHA-256-hashed only**; safe verify guards. |
| `app/rate_limit.py` | In-process sliding-window limiter (default 10 attempts / 60 s) for login; `429 RATE_LIMITED`; non-permanent. |
| `app/validation.py` | Server-side validation: email (3–254, trimmed, lowercased, format-checked), password (8–128, whitespace **never** trimmed), display_name (1–100 after trim); JSON object enforcement; 1 MiB body cap. |
| `app/deps.py` | Request body parser with 400/422 envelope mapping; strict `Bearer X` extraction; `get_current_user()` → `401 UNAUTHENTICATED`. |
| `app/store/users.py` | Data layer: register (case-insensitive unique email), lookup by id/email, session create/lookup/delete; bound params only. |
| `app/main.py` | `create_app(db_path)` factory: schema init, CORS allow-list, global exception handlers (envelope for 400/401/404/405/422/429; generic 500 masking), routers. |
| `app/routers/health.py` | `GET /api/health` → `200 {"status":"ok"}` (public). |
| `app/routers/auth.py` | `POST /api/auth/register` (201 / 422 dup), `POST /api/auth/login` (200 / 401 generic / 429), `POST /api/auth/logout` (204, current token only). |
| `app/routers/me.py` | `GET /api/me`, `PATCH /api/me` (display_name only; mass-assignment of `id`/`email` ignored). |

### Tests (46 automated tests, 0 skip/xfail)

`tests/` — conftest (per-test isolated SQLite DB + global rate-limiter reset) and 9 test modules covering AC-1.1..1.4, AC-7.1/7.2 partials, NFR-003 boot, NFR-009 restart persistence, and SEC-001/002/003/004 (see TRACEABILITY-MATRIX.md).

### Deliverables

| File | Purpose |
|---|---|
| `requirements.txt` | Exact pins (SEC-026) — audit-clean, see SECURITY-AUDIT-REPORT.md. |
| `.env.example` | Safe placeholder template only (SEC-005). |
| `.gitignore` | Excludes caches, secrets, and runtime SQLite files (04 constraints). |
| `evidence/*.md` | This pack (7 files). |

## Modified files

- `.gitignore` — extended with cache/secret/SQLite exclusions required by 04-TECHNICAL-CONSTRAINTS.md.

## Notable decisions (short form)

1. **Password hashing: stdlib `scrypt`** (permitted by 04-TECHNICAL-CONSTRAINTS.md) → zero additional C-extension dependencies; adaptive N/R/P env-tunable.
2. **Session tokens: SHA-256 at rest, 256-bit URL-safe opaque values in flight** — DB breach does not allow session impersonation.
3. **Rate limiter is in-process** — acceptable for the POC scale; documented as a known limitation for multi-worker deployments (KNOWN-LIMITATIONS.md).
4. **Pin upgrade during audit**: initial pins (fastapi 0.115.6 / pytest 8.3.4) carried 16 known vulnerabilities in transitive `starlette 0.41.3` (capped by FastAPI's constraint) and `pytest`; the audit-clean set `fastapi 0.168.5` + `starlette 1.11.2` (pulled transitively) + `pytest 9.2.0` etc. was adopted and the full suite re-verified.

## Out of scope (later slices)

Workspaces, projects, issues, comments, activity, dashboard, static UI — not implemented in this PR.
