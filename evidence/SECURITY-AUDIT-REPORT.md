# SECURITY-AUDIT-REPORT.md — Slice 2 (Issue #3: workspaces & membership)

**Date:** 2026-12-26 · **Scope:** `app/` (1308 LOC) + `tests/test_workspaces.py` + `requirements.txt` · **Branch:** `feature/slice-2-workspaces-membership`

## 1. Static analysis — bandit

```
$ bandit -r app/ -ll
Test results:
        No issues identified.

Code scanned:
        Total lines of code: 1308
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

No `#nosec` suppressions exist in the codebase (bandit counters: 0 skipped). New modules `app/store/workspaces.py`, `app/store/activity.py`, `app/routers/workspaces.py`, `app/routers/workspace_resources.py` use parameterized (`?`) SQL only; no string-formatted SQL, no `eval`/`exec`, no shell calls.

## 2. Test-gate evidence for the Slice-2 security requirements

| ID | Requirement | Verified by |
|---|---|---|
| SEC-010 | Authenticated + membership-authorized on every workspace operation; non-member → 404 | `test_ac26_outsider_gets_404_on_every_workspace_scoped_route`, `test_ac26_outsider_404_body_is_identical_to_unknown_workspace`, `test_ac26_unauthenticated_gets_401_on_workspace_routes`, `test_ac26_outsider_cannot_enumerate_workspace_ids` |
| SEC-011 | Membership verified per request incl. list endpoints; no cross-workspace rows | `test_ac22_list_workspaces_returns_only_memberships_with_roles`, `test_ac22_workspace_resources_are_scoped_strictly` |
| SEC-012 | Client-supplied IDs verified against workspace hierarchy | `test_ac22_unknown_workspace_id_and_tampered_id_are_404`, `test_ac25_remove_unknown_member_is_404`, `test_ac24_role_patch_validation_and_unknown_target` |
| SEC-013 | No mass assignment of `workspace_id` / `role` | `test_ac21_create_ignores_mass_assigned_fields`, `test_ac24_patch_role_ignores_mass_assigned_fields` |
| SEC-014 | `MEMBER` cannot perform admin actions (`403`) | `test_ac23_member_cannot_add_members_403`, `test_ac24_member_cannot_patch_roles_403`, `test_ac29_demoted_admin_next_admin_action_is_403_but_member_reads_ok` |
| SEC-015 | Last-ADMIN invariant under sequential + concurrent attempts (`409`) | `test_ac25_removing_self_as_sole_admin_is_409`, `test_ac25_demoting_sole_admin_is_409`, `test_ac25_concurrent_demotions_cannot_leave_zero_admins`, `test_ac25_concurrent_removals_cannot_leave_zero_admins`, `test_ac25_store_level_last_admin_guard_under_real_contention` |
| SEC-030 | Activity records actor/action/target/workspace/UTC timestamp from canonical vocabulary | `test_activity_event_fields_match_contract`, `test_activity_feed_pagination_and_shape` |
| SEC-031 | Activity immutable across HTTP | `test_activity_is_immutable_over_http` |
| SEC-032 | State change + activity event commit atomically | `test_failed_writes_roll_back_activity_events` |
| AC-7.2 | 403/409 error envelopes | asserted throughout `test_ac23/24/25/26/29` |

## 3. Manual review findings (Slice 2)

1. **No existence leak (AC-2.6).** A non-member of an existing workspace and a caller of a random/unknown `wid` receive the same `404 NOT_FOUND` body (byte-identical, proven by test); member-list 404 and unknown-workspace 404 share the same `not_found_error()` helper. The `email`-unknown / duplicate-member `422` messages in `add_member` are only reachable by an authorized ADMIN, so they leak nothing to non-members.
2. **No privilege escalation via body fields.** `parse_workspace_create`, `parse_member_add`, and `parse_member_role_patch` read only `name` / `email` / `role`; extra keys (e.g. `workspace_id`, `user_id`, `actor_id`) are ignored. Creating a workspace forces the creator to `ADMIN`; no client can set another user's role or assign an actor.
3. **Admin authority is re-validated inside the write transaction.** `_require_admin_in_tx` closes the TOCTOU window where an actor is demoted between the dependency check and the write; `BEGIN IMMEDIATE` ensures the re-check and the mutation see the same serialized state.
4. **Last-ADMIN cannot be bypassed by idempotent no-op.** `update_member_role` returns early only when the *current* role already equals the requested role, so a sole ADMIN PATCHing `{role: "ADMIN"}` does not remove itself; any transition that would zero ADMINS hits the conditional `UPDATE`/`DELETE` and returns `409`.
5. **Inner join used for the directory / membership reads is scoped to `wid`.** `find_member(conn, wid, user_id)` requires both the workspace and the user, so a member ID from another workspace is a `404`, not a cross-tenant hit.
6. **Activity feed join is tenant-scoped.** `list_for_workspace(conn, wid, ...)` filters `WHERE workspace_id = ?`; the route is gated by `require_workspace_member`, so no cross-workspace events can be read.
7. **Pagination bounds enforced.** `page` ≥ 1 and `1 ≤ page_size ≤ 100` (default 20) validated in `parse_page_params`; out-of-range → `422 VALIDATION_ERROR` (prevents `page_size` abuse / unbounded scans).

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
