# SECURITY-AUDIT-REPORT.md — Slice 5 (Issue #9: static browser UI, AC-7.3, UAT-08 closure)

**Date:** 2026-12-27 · **Scope:** `app/` + `static/` (`index.html`, `app.js`, `styles.css`) + `tests/test_static_ui.py` + `scripts/uat08_probe.py` · **Branch:** `feature/slice-5-static-ui`

## 1. Static analysis — bandit

```
$ bandit -r app/ -ll
Test results:
        No issues identified.
exit code: 0
```

No `#nosec` suppressions exist in the codebase. The static mount in
`app/main.py` serves only `static/` via Starlette `StaticFiles` and a single
`FileResponse` for `GET /`; no user-controlled path is interpolated into a
filesystem path.

## 2. Test-gate evidence for the Slice-5 security requirements

| ID | Requirement | Verified by |
|---|---|---|
| SEC-021 | XSS-safe rendering in browser: `textContent`/escaping only, no unsafe `innerHTML` with user-controlled strings | `tests/test_static_ui.py::test_app_js_uses_safe_dom_only` (static audit forbidding `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`/`eval(`), `::test_script_payload_is_stored_as_inert_text`; UAT-08 browser leg "XSS payload rendered as inert text" (a `<script>` title renders as text, `window.__xss` stays undefined, only one `<script>` element exists) |
| AC-7.1 / AC-7.2 | Error envelope only on 400/404/405/422/500; no stack traces or secrets | `tests/test_static_ui.py::test_unknown_paths_keep_json_error_envelope`; UAT-08 API legs (400/422/404/405/500) and browser leg "API error envelope mapped in UI" (no `Traceback` in the rendered error) |
| SEC-024 | No stack trace / SQL / secret leakage in error responses | UAT-08 500 leg: a route raising `RuntimeError("secret SQL: SELECT password_hash")` returns exactly `{"error":{"code":"INTERNAL_ERROR","message":"Internal server error"}}` |

## 3. Manual review findings (Slice 5)

1. **Safe DOM only (SEC-021).** `static/app.js` builds every node with
   `document.createElement` and assigns user-controlled strings via
   `textContent`; there is no HTML-string injection API anywhere in the file.
   The static audit test fails the build if any such API is introduced.
2. **Token handling.** The bearer token is stored in `localStorage` and sent
   only in the `Authorization` header to same-origin `/api/*` requests; the UI
   never renders the token into the DOM.
3. **Error mapping.** `formatApiError()` reads `error.code` / `error.message`
   from the JSON envelope and falls back to a generic message; it never
   displays raw response bodies or stack traces.
4. **Static mount scope.** Only `/` and `/static/*` are UI-facing; every other
   path (including unknown non-API paths) still returns the JSON error
   envelope, so JSON clients are unaffected.
5. **No new dependencies.** `requirements.txt` is unchanged; the UI is the
   plain static trio (no SPA toolchain, no CDN scripts).

---

# Appendix — SECURITY-AUDIT-REPORT.md — Slice 4 (Issue #7: full issues domain, AC-2.8, comments & dashboard parity)

**Date:** 2026-12-27 · **Scope:** `app/` (2173 LOC scanned; 2724 total) + `tests/test_issues_slice4.py` + `scripts/uat0{5,6,7}_probe.py` + `requirements.txt` · **Branch:** `feature/slice-4-issues-domain`

## 1. Static analysis — bandit

```
$ bandit -r app/ -ll
Test results:
        No issues identified.

Code scanned:
        Total lines of code: 2173
        Total lines skipped (#nosec): 0
        Total potential issues skipped due to specifically being disabled (e.g., #nosec BXXX): 0

Run metrics:
        Total issues (by severity):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
        Total issues (by confidence):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
Files skipped (0):
exit code: 0
```

No `#nosec` suppressions exist in the codebase. The Slice 4 issue-list filter SQL is built from module-level static constants (`_FILTER_WHERE`, `_LIST_SQL`, `_COUNT_SQL`) with `?` bindings only — no f-string or concatenated SQL — so no `B608` finding is raised. `app/store/issues.py` contains no string-built SQL.

## 2. Test-gate evidence for the Slice-4 security requirements

| ID | Requirement | Verified by (`tests/test_issues_slice4.py`) |
|---|---|---|
| SEC-011 | Membership verified per request; zero cross-workspace rows in issue list/dashboard/activity | `test_slice4_cross_workspace_isolation`, `test_ac63_dashboard_workspace_isolation` |
| SEC-012 | Client-supplied issue/comment IDs verified against workspace hierarchy (`404` on tampering) | `test_slice4_cross_workspace_isolation` (detail/patch/delete/comments on a cross-workspace issue id → `404`) |
| SEC-013 | Cross-workspace assignee rejected (`422`); `workspace_id`/`project_id`/`status`/`deleted` mass assignment prevented | `test_ac41_create_ignores_client_supplied_status_and_workspace`, `test_ac43_patch_ignores_immutable_fields`, `test_ac44_assignee_membership_validation_and_clearing` |
| SEC-014 | `MEMBER` cannot delete issues (`403`) | `test_ac45_delete_issue_admin_only_and_audited` |
| SEC-022 | Parameterized SQL only; bandit clean | bandit run above (0 issues) |
| SEC-030 | Activity records actor/action/target/workspace/UTC timestamp from the canonical vocabulary | `test_ac52_activity_feed_newest_first_and_all_sixteen_actions` |
| SEC-031 | Activity immutable across HTTP | `test_ac54_activity_has_no_mutation_verbs`; UAT-06 3a/3b/3c |
| SEC-032 | State change + activity event atomic; rejected writes leave no event | `test_ac28_member_removal_unassigns_workspace_issues_and_audits` (unassign + events in one tx), `test_ac49_patch_event_selection_matrix` |
| AC-7.2 | `403` / `404` / `409` / `422` envelopes | assertions on `response.json()["error"]["code"]` across `test_issues_slice4.py` |

## 3. Manual review findings (Slice 4)

1. **Filter SQL is a fixed constant with bound parameters (SEC-022).** `_FILTER_WHERE` expresses every optional filter as `? IS NULL OR <predicate>`; `_filter_params` supplies the values in a fixed order. No user input is ever interpolated into SQL text, and `list_filtered`/`count_filtered` share the same `WHERE` clause so the page and the total can never disagree.
2. **The overdue predicate is shared between the list filter and the dashboard (AC-6.4).** Both `_FILTER_WHERE` and `dashboard_aggregates` use `due_date IS NOT NULL AND due_date < today_utc() AND status NOT IN ('RESOLVED','CLOSED')` with `i.deleted = 0 AND p.archived = 0`, so `?overdue=true` and `dashboard.overdue_issue_ids` are identical by construction (proven by `test_ac64_*` and UAT-07 3a).
3. **Cross-workspace issue ids resolve to `404` on every issue/comment route.** `issues.find_issue(conn, wid, iid)` is workspace-scoped and `deleted = 0`; `list_issue_comments` now raises `404 NOT_FOUND` for an unknown/deleted/cross-workspace issue (closing the Slice 3 empty-envelope stub). `test_slice4_cross_workspace_isolation` exercises detail/patch/delete/comment-create/comment-list with a foreign issue id.
4. **Assignee validation is workspace-scoped (AC-4.4, SEC-013).** `_validate_assignee` looks up membership in `{wid}` only; an outsider or unknown user id becomes `422 VALIDATION_ERROR` before any `UPDATE`.
5. **Mass assignment is prevented by whitelisting.** `parse_issue_create` / `parse_issue_patch` read only contract fields; `update_issue` is a fixed-column `UPDATE ... SET title, description, type, status, priority, assignee_id, due_date, updated_at WHERE id = ? AND workspace_id = ? AND deleted = 0` — `workspace_id` and `project_id` are never in the SET list.
6. **Member removal unassign is workspace-scoped and atomic (AC-2.8).** `unassign_member_issues` selects and updates with `WHERE workspace_id = ? AND assignee_id = ? AND deleted = 0`; `delete_member` records `MEMBER_REMOVED` and one `MEMBER_ISSUES_UNASSIGNED` per returned id inside the same `write_transaction`, so a failure rolls back both the unassign and the events. Issues in other workspaces are untouched (`test_ac28_*`, UAT-05 6c).
7. **No activity event on rejected writes.** Every write path raises before `activity.record`; an empty PATCH returns early with no event (`test_ac49_patch_event_selection_matrix`).
8. **No sensitive data in issue/comment/dashboard responses.** Public shapes contain only contract fields (`id`, ids, text fields, enums, timestamps); no hashes, tokens, or internal counters leak.
9. **Validation order avoids existence leaks to non-members.** All Slice 4 routes depend on `require_workspace_member` / `require_workspace_admin`, so an outsider gets `404` before any parser runs (`test_slice4_cross_workspace_isolation` covers every issue/comment/filter/dashboard/activity route).
10. **Activity feed has no mutation surface.** No `POST`/`PUT`/`PATCH`/`DELETE` route is registered on `/activity` or `/activity/{id}`; the server answers `405`/`404` and the history is unchanged (UAT-06 3a/3b/3c).

---

# Appendix — SECURITY-AUDIT-REPORT.md — Slice 3 (Issue #5: projects lifecycle, archive rules, dashboard)

**Date:** 2026-12-27 · **Scope:** `app/` (2023 LOC) + `tests/test_projects_slice3.py` + `requirements.txt` · **Branch:** `feature/slice-3-projects-lifecycle`

## 1. Static analysis — bandit

```
$ bandit -r app/ -ll
Test results:
        No issues identified.

Code scanned:
        Total lines of code: 2023
        Total lines skipped (#nosec): 0
        Total potential issues skipped due to specifically being disabled (e.g., #nosec BXXX): 0

Run metrics:
        Total issues (by severity):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
        Total issues (by confidence):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
Files skipped (0):
exit code: 0
```

No `#nosec` suppressions exist in the codebase. During development bandit flagged two `B608` (possible SQL injection via string-based query construction) findings for an f-string `SELECT {column_list} FROM issues`; both were eliminated by inlining the fixed column list in `app/store/issues.py` / `app/store/projects.py`. All Slice 3 SQL uses `?` bound parameters and literal columns only.

## 2. Test-gate evidence for the Slice-3 security requirements

| ID | Requirement | Verified by (`tests/test_projects_slice3.py`) |
|---|---|---|
| SEC-011 | Membership verified per request; zero cross-workspace rows in projects/issues/dashboard | `test_cross_workspace_isolation_and_outsider_404` |
| SEC-012 | Client-supplied project/issue IDs verified against workspace hierarchy (`404` on tampering) | `test_ac33_cross_workspace_project_patch_is_404`, `test_cross_workspace_isolation_and_outsider_404` |
| SEC-013 | Cross-workspace `project_id`/assignee rejected (`422`); `workspace_id`/`archived` mass assignment prevented | `test_issue_create_rejects_invalid_assignee_and_project`, `test_ac32_spoofed_workspace_id_in_create_body_is_ignored`, `test_ac32_spoofed_workspace_id_in_patch_is_ignored` |
| SEC-014 | `MEMBER` cannot edit/archive/unarchive projects or delete issues (`403`) | `test_ac33_member_cannot_patch_project_name_or_description`, `test_ac33_member_cannot_archive_project`, `test_ac35_member_unarchive_is_403_and_admin_unarchive_restores_writes`, `test_issue_delete_is_admin_only_and_deleted_issue_is_404` |
| SEC-022 | Parameterized SQL only; bandit clean | bandit run above (0 issues) |
| SEC-030 | Activity records actor/action/target/workspace/UTC timestamp from the canonical vocabulary | `test_activity_covers_all_project_lifecycle_actions_and_vocabulary` |
| SEC-031 | Activity immutable across HTTP | no mutating route added on `/activity`; Slice 2 `test_activity_is_immutable_over_http` still green |
| SEC-032 | State change + activity event atomic; rejected writes leave no event | `test_ac34_conflict_write_leaves_no_activity_event` |
| AC-7.2 | `403` / `409` / `422` envelopes | assertions on `response.json()["error"]["code"]` in `test_ac33/34/35` |

## 3. Manual review findings (Slice 3)

1. **Spoofed `workspace_id` is a no-op (AC-3.2).** Neither `parse_project_create` nor `parse_project_patch` reads `workspace_id`/`id`; the route uses the URL `wid` exclusively and `update_project` never has `workspace_id` in its SET list. Proven by tests that inspect the DB row.
2. **Archive gate cannot be bypassed by route role.** `_require_project_writable` is called for all four write mutations regardless of caller role, so an ADMIN gets the same `409` for an archived project as a MEMBER (UAT-04 3h/3j). `DELETE /issues/{iid}` is ADMIN-only *and* archive-gated.
3. **Cross-workspace references are rejected before any SQL write.** A `project_id` belonging to another workspace is not visible to `projects.find_project(conn, wid, project_id)` and becomes `422` (SEC-013); a cross-workspace `project` detail/patch URL is `404` (SEC-012). A non-member `assignee_id` becomes `422`.
4. **No activity event on rejected writes.** Because every write path raises before `activity.record`, `test_ac34_conflict_write_leaves_no_activity_event` shows the event count is unchanged after four rejected mutations.
5. **Dashboard SQL is workspace-scoped on both sides of the JOIN.** `ON p.id = i.project_id AND i.workspace_id = ? AND p.workspace_id = ?` prevents a row from another workspace from ever entering the aggregates even if a data inconsistency existed.
6. **No sensitive data in dashboard/issue responses.** Issue/comment/project public shapes contain only contract fields (`id`, ids, text fields, enums, timestamps); no hashes, tokens, or internal counters leak.
7. **Validation order avoids existence leaks to non-members.** All Slice 3 routes depend on `require_workspace_member`, so an outsider gets `404` before any parser runs (`test_cross_workspace_isolation_and_outsider_404` covers every new route).
8. **`overdue_issue_ids` are workspace-scoped non-archived ids only.** No id from another workspace or an archived project can appear in the list (`test_ac36_*`).

---

# Appendix — SECURITY-AUDIT-REPORT.md — Slice 2 (Issue #3: workspaces & membership)

## 4. Dependency audit

`requirements.txt` is unchanged from the audit-clean Slice 1 pin set (fastapi 0.168.5 / starlette 1.11.2 / uvicorn 0.58.0 / pydantic 2.14.4 / httpx 0.28.1 / httpx2 2.18.2 / pytest 9.2.0 / flake8 7.5.0 / bandit 1.9.4) — no new runtime or test dependency was added in Slice 2. `pip-audit` is not installed in this container image; the Slice 1 audit (0 known vulnerabilities, see appendix §2) remains applicable because the pin set is identical.

## 5. Residual risk / accepted for POC

- Multi-process write contention is not exercised by the in-process concurrency tests (they use threads + separate SQLite connections against one file, which exercises SQLite's own locking). The invariant is enforced in SQL, so it holds for multi-process access against the same file; `busy_timeout=30_000` bounds contention. Documented in KNOWN-LIMITATIONS.md §4.
- The last-ADMIN conflict message ("Workspace must retain at least one ADMIN") is returned only to an already-authorized ADMIN caller, so it does not leak membership state to outsiders.
- No rate limiting on workspace/member mutation routes (only login is limited). Membership mutations require ADMIN authority and are not brute-forceable in the same sense; noted as a follow-up if the threat model expands.

---

# Appendix — SECURITY-AUDIT-REPORT.md — Slice 1 (Issue #1)

**Date:** 2026-12-26 · **Scope:** `app/` (638 LOC) + `tests/` + `requirements.txt` + repo config · **Branch:** `feature/slice-1-skeleton-auth-profile`

## 1. Static analysis — bandit

```
$ bandit -r app/ -ll
        Total lines of code: 638
        Total issues (by severity):
                Low: 0
                Medium: 0
                High: 0
        Total issues (by confidence):
                Low: 0
                Medium: 0
                High: 0
        Files skipped (0):
        No issues identified.
exit code: 0
```

No `#nosec` suppressions exist in the codebase (bandit counters: 0 skipped).

## 2. Dependency audit — pip-audit (SEC-026)

### 2.1 Initial pin set (BEFORE) — 16 known vulnerabilities

Initial draft pins: `fastapi==0.115.6`, `uvicorn==0.32.1`, `pydantic==2.10.4`, `httpx==0.28.1`, `pytest==8.3.4`, `flake8==7.1.1`, `bandit==1.8.2`.

```
$ cat old-reqs.txt          # the superseded draft pin set
fastapi==0.115.6
uvicorn==0.32.1
pydantic==2.10.4
httpx==0.28.1
pytest==8.3.4
flake8==7.1.1
bandit==1.8.2

$ python -m pip_audit -r old-reqs.txt   # BEFORE
Found 16 known vulnerabilities in 2 packages
Name      Version ID              Fix Versions
--------- ------- --------------- ------------
pytest    8.3.4   PYSEC-2026-1845 9.0.3
pytest    8.3.4   PYSEC-2026-1845 9.0.3
starlette 0.41.3  PYSEC-2026-1941 0.47.2
starlette 0.41.3  PYSEC-2026-1942 0.49.1
starlette 0.41.3  PYSEC-2026-161  1.0.1
starlette 0.41.3  PYSEC-2026-161  1.0.1
starlette 0.41.3  PYSEC-2026-2281 1.1.0
starlette 0.41.3  PYSEC-2026-2280 1.1.0
starlette 0.41.3  PYSEC-2026-249  1.3.1
starlette 0.41.3  PYSEC-2026-248  1.3.0
starlette 0.41.3  PYSEC-2026-249  1.3.1
starlette 0.41.3  PYSEC-2026-248  1.3.0
starlette 0.41.3  PYSEC-2026-1942 0.49.1
starlette 0.41.3  PYSEC-2026-1941 0.47.2
starlette 0.41.3  PYSEC-2026-2281 1.1.0
starlette 0.41.3  PYSEC-2026-2280 1.1.0
```

### 2.2 Remediation — pin upgrade

| Package | Before | After | Reason |
|---|---|---|---|
| fastapi | 0.115.6 | **0.168.5** | raises transitive starlette floor; audit-clean line |
| starlette (transitive) | 0.41.3 | **1.11.2** | fixes all 7 starlette PYSEC advisories |
| uvicorn | 0.32.1 | **0.58.0** | compatible with fastapi 0.168.5 line |
| pydantic | 2.10.4 | **2.14.4** | compatible runtime line |
| httpx | 0.28.1 | **0.28.1 (kept)** | retained; starlette 1.x deprecates httpx transport in favour of `httpx2` |
| httpx2 (added) | — | **2.18.2** | required by starlette 1.x TestClient; removes TestClient deprecation warning |
| pytest | 8.3.4 | **9.2.0** | fixes PYSEC-2026-1845 |
| flake8 | 7.1.1 | **7.5.0** | current tooling line |
| bandit | 1.8.2 | **1.9.4** | current tooling line |

### 2.3 Final pin set (AFTER) — clean

```
$ python -m pip_audit -r requirements.txt   # AFTER
No known vulnerabilities found
exit: 0
```

The upgraded stack was re-verified end-to-end: flake8 = 0; pytest 46/46 (0 warnings); bandit clean; live `uvicorn run:app` boot + `GET /api/health` 200 `{"status":"ok"}`; full UAT-01 curl flow.

## 3. Manual review findings

### 3.1 Password storage (SEC-001)
- `app/security.py` uses stdlib `hashlib.scrypt` (N=16384, R=8, P=1, dklen=32) with a fresh 16-byte `os.urandom` salt per password; encoded as `scrypt$N$r$p$salt_hex$dk_hex`.
- No plaintext/reversible password column exists (`app/db.py` schema v1: `users.password_hash` only).
- Work factors are env-tunable (`IT_SCRYPT_N/R/P`) for future hardening without code change.

### 3.2 Session tokens (SEC-003/SEC-004)
- Tokens are 256-bit `secrets.token_urlsafe`; **only the SHA-256 digest is stored** (`sessions.token_hash`), so DB theft cannot be replayed as bearer tokens.
- Lookup, logout, and auth all resolve by digest; tokens appear only in the `Authorization: Bearer` header — never in URLs, query strings, or logs.

### 3.3 Authentication failure semantics (SEC-002)
- Wrong password and unknown email produce **byte-identical** `401 {"error":{"code":"AUTHENTICATION_FAILED","message":"Invalid email or password"}}` bodies (asserted by test).
- An unknown email burns a dummy scrypt verification to equalize timing.
- Login is rate limited by a sliding window (default 10 attempts / 60 s) → `429 RATE_LIMITED`; the window expires (non-permanent lockout) — verified by `test_security.py::test_rate_limit_resets_after_window`.

### 3.4 Input validation (SEC-020) and error safety (SEC-024)
- `app/validation.py` enforces email format/length (3–254, trimmed + lowercased), password length (8–128, whitespace never trimmed), display_name (1–100 after trim); malformed JSON → `400 VALIDATION_ERROR`; semantic violations → `422 VALIDATION_ERROR` with per-field `details`.
- Bodies over 1 MiB are rejected (NFR-006).
- All error paths — 400/401/404/405/422/429 and unexpected `500` — emit the contract envelope; the 500 handler masks internals and logs only `type(exc).__name__` (no traceback, SQL, paths, tokens, or hashes). Proven by the forced-500 test.

### 3.5 SQL injection (SEC-022)
- Every query in `app/db.py` / `app/store/users.py` uses `?` bound parameters; no string-formatted SQL exists. bandit reports 0 issues.

### 3.6 CORS (SEC-025)
- `app/main.py` builds `CORSMiddleware` from the `IT_CORS_ORIGINS` allow-list (default `http://localhost:8000`, `http://127.0.0.1:8000`) with `allow_credentials=False`; no wildcard origin is possible.

### 3.7 Secrets handling (SEC-005)
- No hardcoded credentials: configuration comes from env vars (`IT_*`) with safe defaults; `.env.example` contains placeholders only; `.gitignore` excludes `.env` and runtime SQLite files. A repo-wide grep for `password\s*=\s*["']` / `secret` / API-key patterns finds no committed secrets.

### 3.8 Logging (SEC-033)
- The only log emission is the 500 handler's `logger.error("Unhandled exception: %s", type(exc).__name__)`; uvicorn access logs contain paths only. No password, bearer token, or secret key is logged anywhere.

## 4. Residual risk / accepted for POC

| Item | Assessment |
|---|---|
| In-process rate limiter (per worker) | Acceptable for single-process POC; must be shared (e.g. Redis) before multi-worker/multi-node deployment. Tracked in KNOWN-LIMITATIONS.md. |
| Sessions never expire | Token theft window is bounded only by logout; consider TTL + rotation in a hardening slice. Tracked in KNOWN-LIMITATIONS.md. |
| HTTP (no TLS) local runtime | Local/offline POC constraint (NFR-008); TLS is a deployment concern. |
