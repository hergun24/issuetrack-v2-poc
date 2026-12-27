# CHANGE-SUMMARY.md — Slice 5: static browser UI, AC-7.3, UAT-08 closure (Issue #9)

**Issue:** #9 · **Branch:** `feature/slice-5-static-ui` (off `main` @ `ee70216`)
**Date:** 2026-12-27

## What this PR delivers

The final MVP surface — the lightweight browser UI mandated by
`04-TECHNICAL-CONSTRAINTS.md` and AC-7.3, plus UAT-08 closure:

- **AC-7.3** — `static/index.html` (semantic shell, accessible `<label for>`
  on every control, unique ids, `data-testid` hooks), `static/styles.css`
  (`:focus-visible` outline, `@media` breakpoints, `overflow-wrap: anywhere`,
  status/priority rendered as text), `static/app.js` (bearer-token REST client,
  safe DOM only — `textContent`/`createElement`, no `innerHTML`; loading /
  empty / success / error states; maps `{"error":{code,message}}` without
  leaking stack traces).
- **Primary workflows** — login (register if needed, persist token), workspace
  selection, project creation, issue create/update (status + priority as
  text), comment add/list — all keyboard-operable (Tab/Shift+Tab/Enter/Space)
  at 375px and 1280px with no horizontal overflow.
- **Backend wiring** — `app/main.py` mounts `static/` at `/static` and serves
  `GET /` → `static/index.html`; `/api/*` routes are unchanged and unknown
  non-API paths still return the JSON `404 NOT_FOUND` envelope.
- **UAT-08** — `scripts/uat08_probe.py` runs the API legs (health 200; 400 /
  422 / 404 / 405 / 500 envelope-only, including a throwaway app that raises
  to prove the generic 500 handler masks internals) and Playwright Chromium
  browser legs at 1280×720 and 375px (keyboard-only full flow, focus ring,
  XSS payload inert, no horizontal overflow) → `evidence/uat-08-results.json`.

## New files

| File | Purpose |
|---|---|
| `static/index.html` | Semantic HTML shell with accessible labels and `data-testid` hooks for the primary workflows. |
| `static/styles.css` | Responsive layout (375px/1280px), visible focus indicators, text status/priority, no horizontal overflow. |
| `static/app.js` | Safe-DOM REST client (bearer token) implementing login, workspace, project, issue, and comment flows with loading/empty/success/error states. |
| `tests/test_static_ui.py` | 11 tests: static route + bundle, API reachability, unknown-path JSON envelope, accessible labels/unique ids, flow hooks, focus ring + responsive CSS, safe-DOM audit, expected API paths, end-to-end primary journey, inert script payload. |
| `scripts/uat08_probe.py` | Reproducible live UAT-08 probe (spawns `uvicorn run:app` on port 8141, isolated DB, Playwright browser legs, writes `evidence/uat-08-results.json`). |
| `evidence/uat-08-results.json` | UAT-08 probe output (39/39 checks passed). |

## Modified files

| File | Change |
|---|---|
| `app/main.py` | Added `STATIC_DIR`, `app.mount("/static", StaticFiles(...))`, and `GET /` → `FileResponse(index.html)`; `/api/*` and unknown-path handlers unchanged. |
| `evidence/TRACEABILITY-MATRIX.md` | AC-7.3 marked **DONE**; UAT-08 marked **PASS**; Slice 4 content moved to appendix. |
| `evidence/KNOWN-LIMITATIONS.md` | Slice 4 UI deferral reconciled **CLOSED**; Slice 5 trade-offs recorded. |
| `evidence/TEST-EXECUTION-REPORT.md` | Slice 5 gate results (170 passed, flake8, bandit, UAT-08 probe). |
| `evidence/SECURITY-AUDIT-REPORT.md` | SEC-021 safe-DOM audit and Slice 5 bandit/flake8 evidence. |

## Regression

- `python -B -m pytest -q` → **170 passed** (159 Slice 1–4 baseline + 11 new), 0 failed, 0 skipped/xfail.
- `flake8 --select=E9,F63,F7,F82 app tests scripts run.py` → 0.
- `bandit -r app/ -ll` → no issues identified.
- `scripts/uat08_probe.py` → 39/39 checks passed.

---

# Appendix — CHANGE-SUMMARY.md — Slice 4: full issues domain, AC-2.8, comments & dashboard parity (Issue #7)

**Issue:** #7 · **Branch:** `feature/slice-4-issues-domain` (off `main` @ `09db5db`)
**Date:** 2026-12-27

## What this PR delivers

The full issues domain and the remaining AC-2.8 / AC-5.x / AC-6.x parity
(AC-2.8, AC-4.1..AC-4.10, AC-5.1..AC-5.5, AC-6.1..AC-6.4; UAT-03 AC-2.8 path,
UAT-05, UAT-06, UAT-07):

- **AC-2.8** — `DELETE /api/workspaces/{wid}/members/{userId}` now sets
  `assignee_id = null` on every non-deleted issue of `{wid}` assigned to the
  removed member (other workspaces untouched) and records `MEMBER_REMOVED`
  plus one `MEMBER_ISSUES_UNASSIGNED` per unassigned issue in the same
  transaction.
- **AC-4.x** — issue list filters (`status`, `priority`, `assignee_id`,
  `overdue=true|false`) with pagination (AC-4.7); all 16 status transitions
  legal (AC-4.8); per-field activity event selection (AC-4.9); soft-delete
  semantics with `404` on detail/comment create/comment list and absence from
  list/dashboard while `ISSUE_DELETED` stays in activity (AC-4.10); strict
  `updated_at` advance (AC-4.3); assignee membership validation (AC-4.4);
  ADMIN-only delete (AC-4.5); date-only `due_date` (AC-4.6).
- **AC-5.x** — comment pagination + immutability (AC-5.1); complete 16-action
  activity feed (AC-5.2, AC-5.5); immutable feed over HTTP (AC-5.3);
  workspace-scoped newest-first paginated feed with outsider `404` (AC-5.4);
  comment on archived project `409` / deleted issue `404` (AC-5.5).
- **AC-6.x** — exact `status_totals` / `priority_totals` (AC-6.1), UTC
  midnight overdue boundary (AC-6.2), workspace isolation (AC-6.3), and
  `?overdue=true` ↔ `dashboard.overdue_issue_ids` parity (AC-6.4).
- **Slice 3 debt tightened** — `GET /{wid}/issues/{iid}/comments` for an
  unknown/deleted/cross-workspace issue now returns `404 NOT_FOUND` (was a
  `200` empty-envelope stub).

## New files

| File | Purpose |
|---|---|
| `tests/test_issues_slice4.py` | 32 tests covering AC-2.8, AC-4.1..AC-4.10, AC-5.1..AC-5.5, AC-6.1..AC-6.4, cross-workspace isolation, and schema CHECK constraints. |
| `scripts/uat05_probe.py` | Reproducible live UAT-05 probe (spawns `uvicorn run:app` on port 8138, isolated DB, writes `evidence/uat-05-results.json`). |
| `scripts/uat06_probe.py` | Reproducible live UAT-06 probe (port 8139, isolated DB, writes `evidence/uat-06-results.json`). |
| `scripts/uat07_probe.py` | Reproducible live UAT-07 probe (port 8140, isolated DB, writes `evidence/uat-07-results.json`). |
| `evidence/uat-05-results.json` | Live UAT-05 transcript: 31/31 checks passed. |
| `evidence/uat-06-results.json` | Live UAT-06 transcript: 35/35 checks passed. |
| `evidence/uat-07-results.json` | Live UAT-07 transcript: 13/13 checks passed. |

## Modified files

- `app/store/issues.py` — full Slice 4 data layer: static filter SQL constants (`_FILTER_WHERE`, `_LIST_SQL`, `_COUNT_SQL`), `_filter_params`, `list_filtered`, `count_filtered`, `find_issue` (non-deleted, workspace-scoped), `create_issue`, `update_issue` (fixed-column `UPDATE`, `_advance_timestamp`), `soft_delete_issue`, `unassign_member_issues` (AC-2.8), `create_comment`, `list_comments`, `count_comments`, `dashboard_aggregates` (shared overdue predicate), `today_utc`, `to_public`, `to_comment_public`. Removed the unused `list_for_workspace`.
- `app/validation.py` — added `parse_issue_filters(query_params)` (empty → absent; invalid enum/bool → `422`; `overdue` true/false case-insensitive) and the `typing.Any` import.
- `app/routers/workspace_resources.py` — `list_issues` uses `parse_issue_filters` + `list_filtered`/`count_filtered`; `delete_issue` uses `issues.soft_delete_issue`; `list_issue_comments` raises `404 NOT_FOUND` for unknown/deleted/cross-workspace issues; `_issue_patch_action(changes)` simplified (no `issue` arg); empty-patch early return added; docstrings updated to Slice 4 AC references.
- `app/routers/workspaces.py` — `delete_member` calls `issues.unassign_member_issues` and records one `MEMBER_ISSUES_UNASSIGNED` per issue (AC-2.8); imports `issues`.
- `tests/test_workspaces.py` — `test_stub_routes_return_empty_envelopes_for_members` reconciled: comments of an unknown issue now assert `404 NOT_FOUND` (was `200` empty envelope).

## Contract decisions worth calling out

1. **Filter SQL is a fixed constant with bound parameters.** `_FILTER_WHERE` expresses every optional filter as `? IS NULL OR <predicate>`; no user input is interpolated into SQL text (SEC-022, bandit clean). `list_filtered` and `count_filtered` share the same `WHERE` clause so the page and the total can never disagree.
2. **The overdue predicate is shared between the list filter and the dashboard.** Both use `due_date IS NOT NULL AND due_date < today_utc() AND status NOT IN ('RESOLVED','CLOSED')` with `i.deleted = 0 AND p.archived = 0`, so `?overdue=true` and `dashboard.overdue_issue_ids` are identical by construction (AC-6.4).
3. **All 16 status transitions are legal.** `patch_issue` validates `status` only against the enum; there is no transition graph (AC-4.8).
4. **Event selection is per-field.** `_issue_patch_action(changes)` returns `ISSUE_STATUS_CHANGED` for a status-only patch, `ISSUE_ASSIGNED` / `ISSUE_UNASSIGNED` for an assignee-only set/clear, `ISSUE_UPDATED` for any other change, and `None` for an empty body (AC-4.9).
5. **Member removal unassigns inside the same write transaction.** `unassign_member_issues` is workspace-scoped and skips soft-deleted issues; `MEMBER_REMOVED` + one `MEMBER_ISSUES_UNASSIGNED` per issue are recorded atomically (AC-2.8).
6. **Deleted issues are absent everywhere but activity.** `find_issue` filters `deleted = 0`, so detail/patch/delete/comment-create/comment-list all return `404`; list and dashboard exclude the issue; `ISSUE_DELETED` remains in the feed (AC-4.10).
7. **`updated_at` strictly advances without sleeping.** `_advance_timestamp` bumps by one second when two writes land in the same wall-clock second (AC-4.3).
8. **Comments are immutable by construction.** No update/delete route exists; `PATCH`/`PUT`/`DELETE` on a comment path return `404` (AC-5.1).

## Out of scope (later slices)

- Static browser UI (AC-7.3, UAT-08) — explicitly out of scope for Issue #7.
- Performance NFR beyond existing latency habits.

---

# Appendix — CHANGE-SUMMARY.md — Slice 3: projects lifecycle, archive rules, dashboard (Issue #5)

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
