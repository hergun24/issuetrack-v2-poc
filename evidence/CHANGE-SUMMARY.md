# CHANGE-SUMMARY.md — Slice 3: projects lifecycle, archive rules, dashboard (Issue #5)

**Issue:** #5 · **Branch:** `feature/slice-3-projects-lifecycle` (off `main` @ `eda9150`)
**Date:** 2026-12-27

## What this PR delivers

Full projects domain and the archive/read-only + dashboard-exclusion rules
(AC-3.1..AC-3.6, UAT-04): `GET/POST /api/workspaces/{wid}/projects`,
`GET/PATCH /api/workspaces/{wid}/projects/{pid}`, atomic activity events
(`PROJECT_CREATED`, `PROJECT_UPDATED`, `PROJECT_ARCHIVED`,
`PROJECT_UNARCHIVED`), plus the **minimal** issues/comments/dashboard subset
needed to prove AC-3.4 and AC-3.6 (`POST/PATCH/DELETE/GET /issues`,
`GET /issues/{iid}`, `POST/GET /issues/{iid}/comments`, `GET /dashboard` with
real `status_totals`, `priority_totals`, `overdue_count`,
`overdue_issue_ids`).

The Slice 2 GET stubs for `projects`, `issues`, `comments`, `dashboard` are
**replaced** with real implementations (unchanged auth/isolation dependency,
so AC-2.6/AC-2.2 isolation stays intact).

## New files

| File | Purpose |
|---|---|
| `app/store/projects.py` | Project data layer: `to_public` (`archived` bool), `create_project`, `list_for_workspace` (active + archived), `find_project` (workspace-scoped), `update_project` (fixed-column `UPDATE`, `workspace_id` never mutated). |
| `app/store/issues.py` | Minimal issue/comment data layer: `find_issue` (non-deleted, workspace-scoped), `create_issue`, `update_issue`, `list_for_workspace`, `create_comment`, `list_comments`, `count_comments`, `today_utc()`, and `dashboard_aggregates` (JOIN `projects`, excludes `p.archived = 1`, overdue = `due_date < today UTC` and status ∉ {RESOLVED,CLOSED}). |
| `tests/test_projects_slice3.py` | 29 tests covering AC-3.1..AC-3.6, the archived-project conflict matrix, activity event selection, and cross-workspace isolation. |
| `scripts/uat04_probe.py` | Reproducible live UAT-04 probe (spawns `uvicorn run:app` on an isolated DB, exercises the whole scenario, writes `evidence/uat-04-results.json`). |
| `evidence/uat-04-results.json` | Live UAT-04 transcript: 24/24 checks passed. |

## Modified files

- `app/db.py` — schema v3: `projects`, `issues`, `comments` tables + CHECK vocabularies (`archived IN (0,1)`, issue `type`/`status`/`priority` enums, `deleted IN (0,1)`) + indexes `idx_projects_ws`, `idx_issues_ws`, `idx_issues_project`, `idx_issues_assignee`, `idx_comments_issue`. Forward-only `CREATE TABLE IF NOT EXISTS` migration from v2/v1 (no data loss).
- `app/config.py` — `PROJECT_NAME_MIN/MAX` (1/200), `PROJECT_DESCRIPTION_MAX` (2000), `ISSUE_TITLE_MIN/MAX` (1/200), `ISSUE_DESCRIPTION_MAX` (5000), `COMMENT_BODY_MIN/MAX` (1/2000).
- `app/validation.py` — `validate_project_name`, `_optional_text` (whitespace-only → `null`), `parse_project_create` (ignores spoofed `workspace_id`/`id`/`archived`), `parse_project_patch` (subset of `name`/`description`/`archived`; boolean-only `archived`; never `workspace_id`), `validate_issue_title`, `validate_enum`, `validate_due_date` (strict `YYYY-MM-DD`), `validate_assignee_id`, `parse_issue_create` (contract defaults `BUG`/`OPEN`/`MEDIUM`), `parse_issue_patch`, `parse_comment_create`.
- `app/routers/workspace_resources.py` — replaced all stubs with real routes (projects list/create/get/patch; issues list/create/get/patch/delete; comments list/create; dashboard aggregates); kept `GET /activity` unchanged.

## Contract decisions worth calling out

1. **`workspace_id` is immutable by construction.** No store function takes a new `workspace_id`; `update_project` is a fixed-column `UPDATE ... SET name, description, archived, updated_at WHERE id = ? AND workspace_id = ?`. Payload `workspace_id` (create or PATCH) is never read, so spoofing is a no-op (AC-3.2, SEC-013).
2. **Archive protection is enforced inside the write transaction.** `_require_project_writable` resolves the project scoped to `{wid}`, returns `422` for a cross-workspace/unknown `project_id` (SEC-013), and `409 CONFLICT` for `archived = 1`. All four issue/comment mutations (create, patch, delete, comment) go through `_require_issue_writable` → project check, so the matrix is complete and no activity row is written on a rejected write (SEC-032).
3. **All project activity events are emitted only on a real state change.** Archiving an already-archived project (or unarchiving an active one) is an idempotent `200` with no duplicate event; a metadata-only PATCH that changes nothing also emits nothing.
4. **Dashboard aggregates are computed in one SQL pass scoped to non-archived projects.** `JOIN projects p ON p.id = i.project_id WHERE i.workspace_id = ? AND p.workspace_id = ? AND i.deleted = 0 AND p.archived = 0`; the overdue rule uses the UTC calendar date (`due_date < today UTC`, `status NOT IN ('RESOLVED','CLOSED')`), so today's due date is not overdue (NFR-010).
5. **Comments list keeps the Slice 2 200-empty-envelope behaviour for an unknown issue id.** This preserves the existing Slice 2 test `test_stub_routes_return_empty_envelopes_for_members` (GET `/issues/any/comments` → 200, `items: []`) without weakening it; the full issues/comments domain (deleted-issue `404` on comment read, filters, all 16 transitions, AC-4.x/AC-5.x deletion rules) ships in Slice 4.
6. **Minimal issue scope.** Only what AC-3.4/3.6 need: create (defaults per AC-4.1 contract), detail, PATCH (no transition graph — all statuses accepted, Slice 4 adds nothing to loosen), ADMIN-only soft delete, comment create/list. Filters (`?status=`, `?overdue=`), 16-transition matrix, `ISSUE_ASSIGNED`/`ISSUE_UNASSIGNED` coverage, and comment pagination depth stay out of scope per the issue.

## Out of scope (later slices)

- Slice 4 full issues domain: list filters, 16 transitions, deletion-rule specifics (AC-4.x), comment pagination depth, AC-2.8 (auto-unassign on member removal).
- Slice 5 comments/activity depth (AC-5.x beyond `COMMENT_ADDED`), Slice 6 dashboard criteria (AC-6.x), Slice 7 UI (AC-7.3).

---

# Appendix — CHANGE-SUMMARY.md — Slice 2 (Issue #3: workspaces & membership)

**Issue:** #3 · **Branch:** `feature/slice-2-workspaces-membership` (off `main` @ `67a3606`)
**Date:** 2026-12-26

## What this PR delivers

Workspace tenancy and role-based membership on top of the Slice 1 auth
foundation: `GET/POST /api/workspaces`, `GET/POST/PATCH/DELETE
/api/workspaces/{wid}/members`, atomic `ActivityEvent` logging
(`WORKSPACE_CREATED`, `MEMBER_ADDED`, `MEMBER_REMOVED`,
`MEMBER_ROLE_CHANGED`), last-ADMIN invariant, tenant isolation
(non-member → 404), and member-only read stubs for `.../projects`,
`.../issues`, `.../activity`, `.../dashboard`. AC-2.8 (auto-unassign on
removal) is out of scope per the issue.

## New files

| File | Purpose |
|---|---|
| `app/store/workspaces.py` | Workspace + membership data layer: `create_workspace`, `list_for_user`, `find_member`, `require_membership`, `require_admin`, `list_members`, `count_admins`, `add_member`, `update_member_role` (conditional last-ADMIN guard), `remove_member` (conditional last-ADMIN guard), `LastAdminError`. |
| `app/store/activity.py` | Append-only `ActivityEvent` store: closed 16-action vocabulary (`CANONICAL_ACTIONS`), `record()` (must be called in caller's tx), `to_public()`, `count_for_workspace()`, `list_for_workspace()` (newest-first, paginated). |
| `app/routers/workspaces.py` | All workspace/membership endpoints: `GET/POST /api/workspaces`, `GET/POST /{wid}/members`, `PATCH/DELETE /{wid}/members/{userId}`. Admin re-check inside `BEGIN IMMEDIATE` tx (no TOCTOU). |
| `app/routers/workspace_resources.py` | Member-only GET stubs: `/{wid}/projects`, `/{wid}/issues`, `/{wid}/issues/{iid}/comments`, `/{wid}/activity` (real paginated feed), `/{wid}/dashboard` (empty envelope). |
| `tests/test_workspaces.py` | 52 tests covering AC-2.1..2.7, AC-2.9, SEC-010..015, SEC-030..032, plus concurrency races and schema-invariant tests. |

## Modified files

- `app/db.py` — schema v2: `workspaces`, `workspace_members`, `activity_events` tables + indexes + FKs; `write_transaction()` context manager (`BEGIN IMMEDIATE`); `migrate()` now version-gated.
- `app/deps.py` — `require_workspace_member(wid)`, `require_workspace_admin(wid)`, `parse_page_params(request)`; `_resolve_workspace` 404 gate.
- `app/errors.py` — `forbidden_error()` (403), `conflict_error()` / `last_admin_conflict_error()` (409).
- `app/config.py` — `WORKSPACE_NAME_MIN/MAX`, `PAGE_DEFAULT`, `PAGE_SIZE_DEFAULT/MIN/MAX`.
- `app/validation.py` — `ROLE_VALUES`, `validate_role`, `validate_workspace_name`, `parse_workspace_create`, `parse_member_add`, `parse_member_role_patch`, `build_pagination_envelope`.
- `app/main.py` — registers `workspaces` + `workspace_resources` routers.

## Notable decisions

1. **In-transaction admin re-check** — every `write_transaction` calls `_require_admin_in_tx` so a concurrent demotion that lands between the dependency's read and the write lock cannot grant a stale ADMIN the write.
2. **Conditional SQL for last-ADMIN guard** — `UPDATE ... WHERE role='ADMIN' AND (SELECT COUNT(*) ... > 1)` and `DELETE ... WHERE role='MEMBER' OR (SELECT COUNT(*) ... > 1)` are the race-proof enforcement: under `BEGIN IMMEDIATE` the rowcount check is atomic.
3. **Activity events are append-only** — the store module exposes only `INSERT` and `SELECT`; there is no HTTP route that mutates or deletes them (SEC-031).
4. **`GET /{wid}/activity` is real, not a stub** — it returns a paginated newest-first feed of the 16 canonical action types; the other stubs (`projects`, `issues`, `issues/{iid}/comments`, `dashboard`) return empty/zero envelopes as the issue allows.
5. **`PATCH`/`POST`/`DELETE` on stub collections are not registered** — an unregistered verb on an existing path yields the standard `405 METHOD_NOT_ALLOWED` envelope; this is contract-correct (those verbs are out of Issue #3 scope).

## Out of scope (later slices)

- AC-2.8: auto-unassignment of issues on member removal (requires issues domain).
- AC-3.x (projects), AC-4.x (issues), AC-5.x (comments), AC-6.x (dashboard metrics) — stub routes exist but return empty/zero envelopes.
- Static UI (AC-7.3) — not in this slice.

---

## Appendix — Slice 1 (Issue #1): skeleton, SQLite, health, auth & profile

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
