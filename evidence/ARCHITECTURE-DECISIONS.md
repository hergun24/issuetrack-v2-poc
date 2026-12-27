# ARCHITECTURE-DECISIONS.md — Slice 4 (Issue #7: full issues domain, AC-2.8, comments & dashboard parity)

Each decision cites the spec driver from `01-AGENT-INPUT/`. Alternatives considered are noted where the choice was non-trivial.

## AD-22 — Static filter SQL constants with `? IS NULL OR` predicates (no string-built SQL)

- **Driver:** AC-4.7 (filters `status`, `priority`, `assignee_id`, `overdue` + pagination); SEC-022 (parameterized SQL only); bandit `B608`.
- **Decision:** `app/store/issues.py` defines module-level constants `_FILTER_WHERE`, `_LIST_SQL`, `_COUNT_SQL`. Every optional filter is expressed as `? IS NULL OR <predicate>` and `_filter_params(workspace_id, status, priority, assignee_id, overdue, today)` supplies the bound values in a fixed order. `list_filtered` and `count_filtered` share `_FILTER_WHERE`, so the page and the total can never disagree. `app/validation.py::parse_issue_filters` turns empty query values into "absent" and raises `422 VALIDATION_ERROR` for an invalid enum or a non-boolean `overdue`.
- **Alternatives:** build the `WHERE` clause by string concatenation per request (bandit `B608`, injection risk); filter in Python after loading all rows (unbounded memory, breaks pagination totals).
- **Consequence:** the SQL text is a constant, bandit is clean, and the filter set is provably identical between the list and the count (`test_ac47_*`).

## AD-23 — One shared overdue predicate for the list filter and the dashboard (AC-6.4)

- **Driver:** AC-6.2 (UTC midnight boundary), AC-6.4 (`?overdue=true` must equal `dashboard.overdue_issue_ids` 100%).
- **Decision:** the overdue rule `due_date IS NOT NULL AND due_date < today_utc() AND status NOT IN ('RESOLVED','CLOSED') AND i.deleted = 0 AND p.archived = 0` is written once in `_FILTER_WHERE` and once in `dashboard_aggregates` with the same `JOIN projects p` scoping. `?overdue=false` is the exact complement within the workspace's non-deleted issues. `today_utc()` returns the UTC calendar date (`YYYY-MM-DD`), so the host OS timezone cannot shift the boundary.
- **Alternatives:** compute overdue in the router from a Python list (two code paths that can drift); use `datetime('now')` in SQL (UTC but includes a time component, breaking the date-only rule).
- **Consequence:** `test_ac64_dashboard_overdue_ids_match_overdue_filter` and UAT-07 3a prove the two sets are identical; `test_ac62_utc_overdue_boundary_rule` proves today/null/RESOLVED/CLOSED are excluded.

## AD-24 — Unrestricted 16-pair status transitions (no state-machine graph)

- **Driver:** AC-4.8 (all 16 ordered pairs among `OPEN`, `IN_PROGRESS`, `RESOLVED`, `CLOSED` succeed, including `CLOSED → OPEN` and same-status updates).
- **Decision:** `patch_issue` validates `status` only against the enum (`validate_enum`) and never consults a transition table. The schema CHECK constraint on `issues.status` enforces the vocabulary, not a graph.
- **Alternatives:** a transition matrix (would reject legal AC-4.8 pairs); a separate `status_transitions` table (over-engineering for a POC).
- **Consequence:** `test_ac48_all_sixteen_status_transitions_succeed` iterates the full 4×4 matrix and asserts `200` for each; `test_ac48_invalid_status_is_422` proves an unknown status is still rejected.

## AD-25 — Per-field activity event selection on issue patch

- **Driver:** AC-4.9 (status-only → `ISSUE_STATUS_CHANGED`; assignee-only set → `ISSUE_ASSIGNED`; assignee-only clear → `ISSUE_UNASSIGNED`; any other/multi-field → `ISSUE_UPDATED`).
- **Decision:** `app/routers/workspace_resources.py::_issue_patch_action(changes)` inspects the parsed patch keys: `{"status"}` → `ISSUE_STATUS_CHANGED`; `{"assignee_id"}` with a non-null value → `ISSUE_ASSIGNED`; `{"assignee_id"}` with `null` → `ISSUE_UNASSIGNED`; any other non-empty set → `ISSUE_UPDATED`; an empty body returns early from `patch_issue` with no event. The helper no longer needs the existing row, so the signature is `_issue_patch_action(changes)`.
- **Alternatives:** emit one event per changed field (would produce multiple events for a single PATCH and break the AC-4.9 single-event rule); emit `ISSUE_UPDATED` for everything (loses the status/assignee distinction).
- **Consequence:** `test_ac49_patch_event_selection_matrix` asserts exactly one event of the expected action for each of the four cases plus the empty-body no-op.

## AD-26 — Member removal unassigns issues inside the same write transaction (AC-2.8)

- **Driver:** AC-2.8 (removing a member sets `assignee_id = null` on every issue of that workspace assigned to them; `MEMBER_REMOVED` + one `MEMBER_ISSUES_UNASSIGNED` per issue; other workspaces untouched).
- **Decision:** `app/store/issues.py::unassign_member_issues(conn, workspace_id, user_id)` selects the affected non-deleted issue ids (`WHERE workspace_id = ? AND assignee_id = ? AND deleted = 0 ORDER BY created_at ASC, rowid ASC`), runs one scoped `UPDATE ... SET assignee_id = NULL, updated_at = ?`, and returns the ids. `app/routers/workspaces.py::delete_member` calls it inside the existing `write_transaction`, records `MEMBER_REMOVED`, then records one `MEMBER_ISSUES_UNASSIGNED` (target_type `issue`) per returned id.
- **Alternatives:** unassign in a separate transaction (could leave a removed member still assigned if the second tx fails); emit one aggregate event (AC-2.8 requires one per issue).
- **Consequence:** `test_ac28_member_removal_unassigns_workspace_issues_and_audits` proves two Alpha issues are unassigned, the Beta issue is untouched, and exactly two `MEMBER_ISSUES_UNASSIGNED` events are recorded; `test_ac28_member_removal_skips_deleted_issues_and_other_assignees` proves soft-deleted issues and other assignees are skipped.

## AD-27 — Soft-delete semantics and the deleted-issue `404` rule on comment reads

- **Driver:** AC-4.10 (deleted issue: `404` on detail, absent from list/dashboard, `404` on comment create and comment list, `ISSUE_DELETED` preserved); AC-5.1; Issue #7 instruction to tighten the Slice 3 debt.
- **Decision:** `issues.soft_delete_issue` sets `deleted = 1` and advances `updated_at`; `issues.find_issue` filters `deleted = 0`, so every route that resolves an issue through it (`get_issue`, `patch_issue`, `delete_issue`, `create_issue_comment`, `list_issue_comments`) returns `404 NOT_FOUND` for a deleted or cross-workspace id. `list_issue_comments` now raises `errors.not_found_error()` instead of returning an empty envelope. The Slice 2 stub assertion in `tests/test_workspaces.py::test_stub_routes_return_empty_envelopes_for_members` was reconciled to assert `404 NOT_FOUND` for the comments route (contract-demanded; no other assertion weakened).
- **Alternatives:** hard-delete the row (loses the `ISSUE_DELETED` audit trail); keep the empty-envelope stub (violates AC-4.10/AC-5.1).
- **Consequence:** `test_ac410_deleted_issue_is_absent_everywhere_but_activity` and `test_ac55_comment_archived_409_and_deleted_404` prove the full deleted-issue matrix; `ISSUE_DELETED` remains in the activity feed.

## AD-28 — Strictly advancing `updated_at` without sleeping

- **Driver:** AC-4.3 (`updated_at` is current UTC ISO-8601 `Z` and advances on PATCH).
- **Decision:** `app/store/issues.py::_advance_timestamp(previous)` returns `db.utc_now()` unless it is `<= previous`, in which case it returns `previous + 1 s`. `update_issue` passes the current row's `updated_at` so two writes in the same wall-clock second still produce a strictly later timestamp.
- **Alternatives:** `time.sleep(1)` between writes (slows the suite); millisecond timestamps (would change the contract's second-precision `Z` format).
- **Consequence:** `test_ac43_patch_persists_fields_and_advances_updated_at` asserts `updated_at > created_at` without any sleep.

## AD-29 — Comment pagination and immutability by construction

- **Driver:** AC-5.1 (comment create/list pagination; immutable; `author_id` + UTC `created_at`); AC-5.5 (comment on archived project → `409`, on deleted issue → `404`).
- **Decision:** `issues.create_comment` inserts `{id, issue_id, author_id, body, created_at}`; `list_comments` / `count_comments` paginate with `LIMIT ? OFFSET ?` and `build_pagination_envelope`. No update/delete route exists for comments, so `PATCH`/`PUT`/`DELETE` on a comment path return `404` and the stored rows are immutable. `create_issue_comment` goes through `_require_issue_writable` (deleted/unknown → `404`, archived project → `409`); `list_issue_comments` resolves the issue via `find_issue` (deleted/unknown → `404`) but does not call the archive gate (reads stay `200`).
- **Alternatives:** add comment edit/delete endpoints (not in the contract; would break immutability); return `200` for a deleted issue's comments (violates AC-4.10).
- **Consequence:** `test_ac51_comment_create_list_pagination_and_shape`, `test_ac51_comments_are_immutable_over_http`, and `test_ac55_comment_archived_409_and_deleted_404` prove the matrix; UAT-06 1a–1j confirms it live.

---

# Appendix — ARCHITECTURE-DECISIONS.md — Slice 3 (Issue #5: projects lifecycle, archive rules, dashboard)

Each decision cites the spec driver from `01-AGENT-INPUT/`. Alternatives considered are noted where the choice was non-trivial.

## AD-16 — Schema v3 migrated forward-only from v2 (projects, issues, comments)

- **Driver:** 04-TECHNICAL-CONSTRAINTS (SQLite file DB, boot-time idempotent migrations); AC-3.1..3.6; SEC-030.
- **Decision:** `app/db.py` bumps `SCHEMA_VERSION` to 3 and adds `projects` (`archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1))`), `issues` (`type/status/priority` CHECK vocabularies, `deleted INTEGER NOT NULL DEFAULT 0 CHECK(deleted IN (0,1))`, `FOREIGN KEY(project_id) REFERENCES projects(id)`), and `comments` (`FOREIGN KEY(issue_id) REFERENCES issues(id)`), plus indexes on `projects(workspace_id)`, `issues(workspace_id)`, `issues(project_id)`, `issues(assignee_id)`, `comments(issue_id)`. `migrate()` uses `CREATE TABLE IF NOT EXISTS` + the `schema_migrations` row, so booting an existing v1/v2 DB upgrades in place with no data loss.
- **Alternatives:** destructive recreate (breaks NFR-009); separate migration files (overkill for a 3-version POC).
- **Consequence:** Slice 1 & 2 restart/persistence tests still pass on the v3 schema; `bool(row["archived"])` is a clean boolean boundary.

## AD-17 — `workspace_id` immutable by construction (projects)

- **Driver:** AC-3.2 (`workspace_id` immutable; spoofed body ignored); SEC-013.
- **Decision:** `app/store/projects.py::update_project` takes only `(conn, workspace_id, project_id, parsed)` and runs a **fixed-column** `UPDATE projects SET name = ?, description = ?, archived = ?, updated_at = ? WHERE id = ? AND workspace_id = ?`. `parse_project_create` / `parse_project_patch` never read `workspace_id`, `id`, or `created_at` from the body. There is no code path that can write a `workspace_id` other than the URL's `wid`.
- **Alternatives:** read `workspace_id` from the body when present (would allow cross-tenant rebinding); an ORM mass-assign (implicit risk).
- **Consequence:** `test_ac32_spoofed_workspace_id_in_create_body_is_ignored` and `..._in_patch_is_ignored` prove the DB row never changes `workspace_id`.

## AD-18 — Archive read-only gate enforced once, inside the write transaction

- **Driver:** AC-3.4 (archived project: reads `200`, all writes `409 CONFLICT`).
- **Decision:** `app/routers/workspace_resources.py::_require_project_writable` resolves the project scoped to `{wid}` and raises `409 CONFLICT` if `archived`; `_require_issue_writable` first resolves a non-deleted issue in `{wid}` then calls `_require_project_writable`. All four write routes (`create_issue`, `patch_issue`, `delete_issue`, `create_comment`) call one of these helpers *inside* the `write_transaction` before any `INSERT`/`UPDATE`, so no write and no activity event can commit for an archived project. `GET` routes never call the gate.
- **Alternatives:** guarding only `create_issue` (would let `PATCH`/`DELETE`/comment writes slip through for issues created before archiving); filtering in the router dependency (does not cover per-issue project lookup).
- **Consequence:** the full matrix (`POST /issues`, `PATCH /issues/{iid}`, `DELETE /issues/{iid}`, `POST /comments`) returns `409` and leaves the activity log unchanged (`test_ac34_conflict_write_leaves_no_activity_event`).

## AD-19 — Activity events majored on state change only (no duplicate/idempotent events)

- **Driver:** AC-3.3 (`PROJECT_UPDATED`, `PROJECT_ARCHIVED`), AC-3.5 (`PROJECT_UNARCHIVED`); SEC-030 (canonical vocabulary).
- **Decision:** `patch_project` derives events from the **diff** between the existing row and the parsed patch: `PROJECT_ARCHIVED` when `archived` flips `0→1`, `PROJECT_UNARCHIVED` when `1→0`, `PROJECT_UPDATED` when any non-archive field actually changed. A re-archive or a no-op PATCH emits nothing.
- **Alternatives:** emit an event on every PATCH (pollutes the feed with idempotent noise; AC-3.3/3.5 imply a transition).
- **Consequence:** `test_ac35_archive_unarchive_is_idempotent_without_duplicate_events` asserts exactly one `PROJECT_ARCHIVED` and one `PROJECT_UNARCHIVED`.

## AD-20 — Single-pass SQL dashboard aggregates excluding archived projects

- **Driver:** AC-3.6 (archived-project issues excluded from `status_totals`, `priority_totals`, `overdue_count`, `overdue_issue_ids`); NFR-010 (UTC calendar dates).
- **Decision:** `app/store/issues.py::dashboard_aggregates` runs one grouped `SELECT status, priority, COUNT(*)` and one `SELECT id` for overdue, both `JOIN projects p ON p.id = i.project_id WHERE i.workspace_id = ? AND p.workspace_id = ? AND i.deleted = 0 AND p.archived = 0`; overdue is `due_date IS NOT NULL AND due_date < today_utc() AND status NOT IN ('RESOLVED','CLOSED')`. The four envelope keys are always present with zero values, preserving the Slice 2 dashboard shape.
- **Alternatives:** compute in Python after loading all issues (fine at POC scale but slower/unbounded); filter archived in the router (would miss the `JOIN` scoping).
- **Consequence:** archiving a project immediately drops its issues from every aggregate; unarchiving restores them (`test_ac36_archived_project_issues_excluded_from_dashboard`).

## AD-21 — Minimal issues/comments surface for AC-3.4/3.6, keeping Slice 2 stubs green

- **Driver:** Issue #5 scope (full issues domain deferred to Slice 4); constraint "never delete/skip existing tests".
- **Decision:** only `POST/GET/PATCH/DELETE` issues, `GET /issues/{iid}`, and `POST/GET /issues/{iid}/comments` are registered, with contract defaults on create and event selection via `_issue_patch_action`. `GET /issues/{iid}/comments` deliberately returns `200` + empty envelope for an unknown issue id to keep the Slice 2 stub assertion (`test_stub_routes_return_empty_envelopes_for_members`), rather than forcing a `404` that would break an existing test. The record `404` for deleted/unknown issue comment reads is recorded as a known limitation for Slice 4.
- **Alternatives:** implement the full Slice 4 issues domain now (over-scope, larger PR); force `404` on unknown-issue comment reads (would break an existing Slice 2 test and violate "never weaken tests").
- **Consequence:** AC-3.4/3.6 are provable end-to-end today; the Slice 2 suite stays 98/98 green unmodified.

---

# Appendix — ARCHITECTURE-DECISIONS.md — Slice 2 (Issue #3: workspaces & membership)

Each decision cites the spec driver from `01-AGENT-INPUT/`. Alternatives considered are noted where the choice was non-trivial.

## AD-10 — Schema v2 migrated forward-only from v1

- **Driver:** 04-TECHNICAL-CONSTRAINTS (SQLite file DB, boot-time idempotent migrations); AC-2.1/2.3/2.4; SEC-030/032.
- **Decision:** `app/db.py` bumps `SCHEMA_VERSION` to 2 and adds `workspaces`, `workspace_members` (`UNIQUE(workspace_id, user_id)`, `CHECK(role IN ('ADMIN','MEMBER'))`), and append-only `activity_events` (`CHECK(target_type IN ...)`), plus indexes `idx_workspace_members_ws/user` and `idx_activity_ws_time`. `migrate()` uses `CREATE TABLE IF NOT EXISTS` + a `schema_migrations` row, so booting an existing v1 DB upgrades in place with no data loss (the Slice 1 `users`/`sessions` tables are untouched).
- **Alternatives:** a destructive drop/recreate (breaks NFR-009 restart persistence); separate migration files (unnecessary for two versions in a POC).
- **Consequence:** the same `create_app()` boots against a fresh file or an existing Slice 1 file; Slice 1 restart tests still pass on the v2 schema.

## AD-11 — `BEGIN IMMEDIATE` write transactions with a per-write-transaction admin re-check

- **Driver:** AC-2.5 (last-ADMIN under concurrency), AC-2.9 (privilege change on the very next request), SEC-014/SEC-015/SEC-032.
- **Decision:** `app/db.py::write_transaction` opens a connection, issues `BEGIN IMMEDIATE` (serializing writers), yields, and commits/rolls back atomically. Every membership mutation depends on `deps.require_workspace_admin`, then **re-checks** ADMIN inside the write transaction via `workspaces.require_admin(conn, wid, actor_id)` so a demotion that lands between the dependency read and the write lock cannot authorize a stale write.
- **Alternatives:** relying only on the dependency's pre-transaction read (TOCTOU window under concurrent demotion); optimistic version columns (overkill for SQLite's single-writer model).
- **Consequence:** concurrent demotion/removal tests cannot leave zero ADMINs; all role changes take effect on the next request with no token change.

## AD-12 — Last-ADMIN invariant enforced by conditional SQL, not select-then-write

- **Driver:** AC-2.5, SEC-015.
- **Decision:** `app/store/workspaces.py::update_member_role` runs `UPDATE workspace_members SET role=? ... WHERE workspace_id=? AND user_id=? AND (role <> 'ADMIN' OR (SELECT COUNT(*) FROM workspace_members WHERE workspace_id=? AND role='ADMIN') > 1)`; `remove_member` runs an analogous conditional `DELETE`. A zero rowcount means the operation would remove the last ADMIN → `LastAdminError` → `app/errors.py::last_admin_conflict_error()` → `409 CONFLICT` with message "Workspace must retain at least one ADMIN".
- **Alternatives:** counting admins in Python then writing (racy without the write lock, loses under concurrent transactions); application-level locks (do not survive multi-process).
- **Consequence:** the invariant is enforced atomically inside the database in every concurrent ordering; tests assert "exactly one winner, at least one ADMIN remains" rather than a specific loser status (a losing actor may itself have been demoted/removed first, so 403/404/409 are all legitimate).

## AD-13 — Append-only activity store with a closed canonical vocabulary

- **Driver:** SEC-030/031/032; `06-API-CONTRACT-REFERENCE.md` canonical 16-action vocabulary.
- **Decision:** `app/store/activity.py` defines the exact 16 canonical action strings and 5 target types, exposes only `record(conn, ...)` (an `INSERT` that runs inside the caller's write transaction), `to_public`, `count_for_workspace`, and `list_for_workspace` (newest-first, `ORDER BY created_at DESC`, paginated). No HTTP route mutates or deletes events; the feed route (`GET /api/workspaces/{wid}/activity`) is read-only.
- **Alternatives:** a generic audit log table with free-text action (weakens SEC-030 and the contract's exact-string requirement); a background activity writer (breaks SEC-032 atomicity with the business mutation).
- **Consequence:** every membership mutation's event commits or rolls back together with the membership change (`test_failed_writes_roll_back_activity_events`); `POST`/`PATCH`/`DELETE` on `/activity` yield 404/405 with history untouched.

## AD-14 — Role-safe directory computed per caller, not filtered in SQL by role

- **Driver:** AC-2.7 (ADMIN sees `email`, MEMBER sees it omitted), AC-2.4 (role change flips visibility immediately).
- **Decision:** `workspaces.list_members` returns all rows for the workspace; `to_member_public(row, include_email)` builds `{user_id, display_name, role}` plus `email` only when `include_email` is true; `list_members` route passes `include_email = (member["role"] == "ADMIN")` from the per-request membership read. A MEMBER caller never receives the key (not `null`).
- **Alternatives:** a separate SQL projection per role (duplicate queries); always returning `email` (violates AC-2.7).
- **Consequence:** a role change via `PATCH` changes the next `GET /members` response immediately with no caching layer to invalidate.

## AD-15 — Stub workspace-scoped read routes mirror the final contract

- **Driver:** Issue #3 scope (projects/issues/comments/dashboard arrive later) + AC-2.6 (every workspace-scoped URL must 404 for non-members) + AC-2.2 (tenant scoping).
- **Decision:** `app/routers/workspace_resources.py` registers only the `GET` routes needed to prove tenant isolation: `/{wid}/projects` → `{items: []}`, `/{wid}/issues`, `/{wid}/issues/{iid}/comments` → paginated empty envelopes, `/{wid}/activity` → real paginated feed, `/{wid}/dashboard` → zeroed aggregates. All depend on `require_workspace_member`, so non-members get `404` identically to an unknown workspace. Mutating verbs are deliberately unregistered and yield `405 METHOD_NOT_ALLOWED`.
- **Alternatives:** not registering these routes until Slice 3 (would make AC-2.6 only partially provable now); returning 501 (non-contractual).
- **Consequence:** AC-2.6 is provable across every workspace-scoped path today; later slices replace each stub body with the real query without changing the auth/isolation layer.

---

# Appendix — ARCHITECTURE-DECISIONS.md — Slice 1 (Issue #1)

Each decision cites the spec driver from `01-AGENT-INPUT/`. Alternatives considered are noted where the choice was non-trivial.

## AD-1 — FastAPI + Starlette + uvicorn as the ASGI stack

- **Driver:** 05/06 — FastAPI + SQLite stack, OpenAPI-documented JSON API.
- **Decision:** FastAPI application factory (`create_app(db_path)`) with APIRouters per resource (`health`, `auth`, `me`); `run.py` exposes a module-level `app` so the acceptance gate `uvicorn run:app` boots unmodified.
- **Alternatives:** Flask (no native async/validation/OpenAPI integration), raw ASGI (too much boilerplate for the contract surface).
- **Consequence:** version-agnostic routing via OpenAPI introspection in the boot test (starlette 1.x lazily registers included routers).

## AD-2 — stdlib `scrypt` for password hashing

- **Driver:** SEC-001 (modern adaptive hash; bcrypt/scrypt/Argon2 permitted); 04 — stdlib-first, no paid services.
- **Decision:** `hashlib.scrypt` with env-tunable N/R/P (defaults 16384/8/1, dklen 32), fresh 16-byte salt per password, encoded `scrypt$N$r$p$salt$dk`.
- **Alternatives:** bcrypt/argon2-cffi (extra C-extension dependency for a POC with no functional gain under SEC-001).
- **Consequence:** zero extra dependencies; work factors can be raised via env without code change. Login timing is equalized by running a dummy verification when the email is unknown.

## AD-3 — Opaque bearer tokens, SHA-256-hashed at rest

- **Driver:** SEC-003/SEC-004; AC-1.3 concurrent-token isolation.
- **Decision:** 256-bit `secrets.token_urlsafe` tokens returned once to the client; `sessions.token_hash` stores only the SHA-256 digest; all session lookups (auth, logout) resolve by digest.
- **Alternatives:** JWTs (stateless revocation problems directly conflict with AC-1.3 "logout invalidates immediately").
- **Consequence:** logout is a single `DELETE` on the digest row — O(1), immediate, per-token (other sessions unaffected).

## AD-4 — SQLite file DB with WAL, opened per operation

- **Driver:** 06 — single-file SQLite, no server; NFR-009 restart persistence.
- **Decision:** `app/db.py` opens a new connection per operation (WAL, `foreign_keys=ON`, busy timeout) against `IT_DB_PATH`; idempotent boot migration to schema v1 (`users`, `sessions`).
- **Alternatives:** a single long-lived connection (breaks multi-instance test semantics and restart tests); an ORM (unnecessary for two tables).
- **Consequence:** every write commits durably before the response; separate app instances on one file share state (verified by restart tests).

## AD-5 — Single error envelope via FastAPI exception handlers

- **Driver:** AC-7.2, 06-API-CONTRACT-REFERENCE.md error envelope; SEC-024.
- **Decision:** `app/errors.py` defines `ApiError(code, status, message, details)` + typed helpers; `app/main.py` installs handlers for `ApiError`, `RequestValidationError` (→ 422 envelope), `StarletteHTTPException` (→ 404/405 envelopes), and a catch-all `Exception` → generic 500 `INTERNAL_ERROR` that logs only the exception class name.
- **Consequence:** every failure path — including unknown routes, wrong verbs, and unhandled bugs — emits `{"error": {"code", "message"[, "details"]}}`; internals never leak (forced-500 test).

## AD-6 — Hand-rolled validation module + strict body parsing

- **Driver:** AC-7.1 (malformed JSON → 400; semantic violations → 422), SEC-020, NFR-006.
- **Decision:** `app/deps.py::parse_json_body` enforces content length ≤ 1 MiB, object-typed JSON, and maps malformed JSON to `400 VALIDATION_ERROR`; `app/validation.py` applies per-field rules (email format/length with trim+lowercase, password 8–128 with whitespace preserved, display_name 1–100 after trim) and returns per-field `details` in the 422 envelope.
- **Alternatives:** pydantic models for request bodies (would map malformed JSON to 422, conflicting with AC-7.1's 400-for-malformed-JSON distinction).
- **Consequence:** exact status-code semantics per AC-7.1; missing required fields → 422 with field details; oversized bodies rejected before parsing.

## AD-7 — In-process sliding-window rate limiter for login

- **Driver:** SEC-002 (brute-force control, non-permanent).
- **Decision:** `app/rate_limit.py` keeps per-email attempt timestamps in memory; >10 failures within 60 s → `429 RATE_LIMITED`; window expiry restores access.
- **Alternatives:** fixed-window counters (burst edge effects), Redis (out of scope for a zero-service POC).
- **Consequence:** simple and exact for single-process runtime; documented scaling limitation (KNOWN-LIMITATIONS.md).

## AD-8 — Dependency pins driven by security audit (SEC-026)

- **Driver:** SEC-026 (pinned + audited); audit finding of 16 known vulnerabilities in the initial draft pins.
- **Decision:** exact pins upgraded to the audit-clean set (`fastapi==0.168.5`, transitive `starlette==1.11.2`, `uvicorn==0.58.0`, `pydantic==2.14.4`, `httpx==0.28.1` + `httpx2==2.18.2` for the TestClient, `pytest==9.2.0`, `flake8==7.5.0`, `bandit==1.9.4`); documented in SECURITY-AUDIT-REPORT.md §2.
- **Consequence:** `pip-audit` clean; suite re-verified 46/46 with 0 warnings after upgrade (one boot test moved from route-attribute introspection to the version-stable OpenAPI schema because starlette 1.x registers included routers lazily).

## AD-9 — Isolated test fixtures

- **Driver:** NFR-007 (100% pass, deterministic), SEC-002 (rate-limit tests must not leak state).
- **Decision:** `tests/conftest.py` creates a fresh temp SQLite DB per test via the app factory (exercising the same boot-migration path as production) and resets the global login rate limiter in an autouse fixture; boot tests spawn real `uvicorn` subprocesses on free ports with isolated `IT_DB_PATH`.
- **Consequence:** tests are order-independent and parallel-safe on this scale.
