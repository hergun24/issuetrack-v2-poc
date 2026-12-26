# TRACEABILITY-MATRIX.md — Slice 2 (Issue #3: workspaces & membership)

**Spec sources (never modified):** `01-AGENT-INPUT/02-REQUIREMENTS-AND-AC.md`,
`01-AGENT-INPUT/03-SECURITY-AND-NFR.md`, `01-AGENT-INPUT/06-API-CONTRACT-REFERENCE.md`,
`01-AGENT-INPUT/UAT-SCENARIOS.md`.

Status legend: **DONE** = implemented and verified in this PR; **LATER** = belongs to a later slice (explicitly out of scope for Issue #3).

## Acceptance Criteria — Slice 2 (Issue #3)

| AC | Requirement (short) | Implementation | Automated proof (tests/test_workspaces.py) | Manual/UAT proof | Status |
|---|---|---|---|---|---|
| **AC-2.1** | `POST /api/workspaces` `{name}` (1–100) → `201 {id, name, role: "ADMIN"}`; one initial ADMIN membership persisted; `WORKSPACE_CREATED` activity recorded | `app/routers/workspaces.py::create_workspace`, `app/validation.py::parse_workspace_create`, `app/store/workspaces.py::create_workspace`, `app/store/activity.py::record` | `test_ac21_create_workspace_returns_201_with_creator_admin`, `::test_ac21_create_workspace_persists_one_admin_membership`, `::test_ac21_create_workspace_records_workspace_created_event`, `::test_ac21_create_workspace_requires_authentication`, `::test_ac21_workspace_name_validation_matrix`, `::test_ac21_workspace_name_boundaries_and_trimming`, `::test_ac21_create_ignores_mass_assigned_fields` | UAT-02 live: `POST {"name":"Alpha"}` → `201 {"id":"bf9bda05…","name":"Alpha","role":"ADMIN"}`; activity `WORKSPACE_CREATED workspace bf9bda05` | **DONE** |
| **AC-2.2** | `GET /api/workspaces` lists only workspaces where caller is a member, with that role; `{wid}` endpoints return strictly that workspace's records | `app/routers/workspaces.py::list_workspaces`, `app/store/workspaces.py::list_for_user`; per-workspace scoping in `app/routers/workspace_resources.py` and `app/store/activity.py::list_for_workspace` | `test_ac22_list_workspaces_returns_only_memberships_with_roles`, `::test_ac22_new_user_sees_empty_workspace_list`, `::test_ac22_non_member_access_to_other_workspace_is_404`, `::test_ac22_workspace_resources_are_scoped_strictly`, `::test_ac22_unknown_workspace_id_and_tampered_id_are_404` | UAT-02 live: Bob `GET /api/workspaces` → `{"items":[{"id":"bf9bda05…","name":"Alpha","role":"MEMBER"}]}`; Bob on Beta members → `404 NOT_FOUND` | **DONE** |
| **AC-2.3** | Admin `POST /{wid}/members {email, role}`: registered user → `201` + `MEMBER_ADDED`; unregistered or duplicate → `422`, no user account created | `app/routers/workspaces.py::add_member`, `app/validation.py::parse_member_add`, `app/store/workspaces.py::add_member` | `test_ac23_admin_adds_registered_user_by_email`, `::test_ac23_add_member_email_is_case_insensitive`, `::test_ac23_add_member_accepts_admin_role`, `::test_ac23_unregistered_email_is_422_without_creating_user`, `::test_ac23_duplicate_member_is_422`, `::test_ac23_add_member_role_validation_matrix`, `::test_ac23_member_cannot_add_members_403`, `::test_ac23_outsider_cannot_add_members_404`, `::test_ac23_add_member_requires_authentication` | UAT-02 live: add Bob → `201`; `ghost@example.com` → `422` "is not a registered user"; activity `MEMBER_ADDED user d0423c47 actor a9d6a324` | **DONE** |
| **AC-2.4** | Admin `PATCH /{wid}/members/{userId} {role}` switches MEMBER↔ADMIN → `200`, `MEMBER_ROLE_CHANGED`, takes effect on target's next request | `app/routers/workspaces.py::patch_member_role`, `app/store/workspaces.py::update_member_role`, `app/deps.py` (per-request membership read) | `test_ac24_promote_then_demote_takes_effect_on_next_request`, `::test_ac24_role_patch_validation_and_unknown_target`, `::test_ac24_patch_role_ignores_mass_assigned_fields`, `::test_ac24_member_cannot_patch_roles_403` | UAT-03 live: promote Bob → `200`; Bob adds member → `201`; demote Bob → `200`; Bob admin action → `403 FORBIDDEN`; activity `MEMBER_ROLE_CHANGED user d0423c47` | **DONE** |
| **AC-2.5** | Remove member → `204`; removing/demoting last ADMIN → `409 CONFLICT`, ≥1 ADMIN survives (sequentially and concurrently) | `app/store/workspaces.py::update_member_role` (conditional `UPDATE … COUNT(*)>1`), `::remove_member` (conditional `DELETE … role='MEMBER' OR COUNT(*)>1`), `LastAdminError`, `app/db.py::write_transaction` (`BEGIN IMMEDIATE`), `app/errors.py::last_admin_conflict_error` | `test_ac25_admin_removes_member_returns_204_and_revokes_membership`, `::test_ac25_removing_self_as_sole_admin_is_409`, `::test_ac25_demoting_sole_admin_is_409`, `::test_ac25_member_remove_and_self_leave_leave_admin_intact`, `::test_ac25_concurrent_demotions_cannot_leave_zero_admins`, `::test_ac25_concurrent_removals_cannot_leave_zero_admins`, `::test_ac25_store_level_last_admin_guard_under_real_contention`, `::test_ac25_remove_unknown_member_is_404`, `::test_ac25_member_cannot_remove_members_403` | UAT-03 live: sole ADMIN self-demote/remove → `409 {"code":"CONFLICT","message":"Workspace must retain at least one ADMIN"}`; remove member → `204` empty body; paired concurrent demotions → `[200, 403]`, 1 ADMIN remains | **DONE** |
| **AC-2.6** | Non-member gets `404 NOT_FOUND` on every workspace endpoint by ID/URL tampering, no existence leak | `app/deps.py::require_workspace_member` / `::require_workspace_admin` (`_resolve_workspace` then membership check), `app/store/workspaces.py::require_membership` | `test_ac26_outsider_gets_404_on_every_workspace_scoped_route`, `::test_ac26_outsider_404_body_is_identical_to_unknown_workspace`, `::test_ac26_unauthenticated_gets_401_on_workspace_routes`, `::test_ac26_outsider_cannot_enumerate_workspace_ids` | UAT-02 live: Charlie on Alpha `members`/`projects`/`issues`/`activity`/`dashboard` → all `404 {"code":"NOT_FOUND","message":"Resource not found"}` | **DONE** |
| **AC-2.7** | `GET /{wid}/members`: ADMIN gets `{user_id, display_name, role, email}`; MEMBER gets `{user_id, display_name, role}` (`email` omitted, not null) | `app/routers/workspaces.py::list_members`, `app/store/workspaces.py::to_member_public(row, include_email)` | `test_ac27_admin_member_list_includes_email`, `::test_ac27_member_member_list_omits_email`, `::test_ac27_outsider_member_list_is_404`, `::test_ac27_role_change_updates_directory_visibility` | UAT-02 live: Alice dir includes `"email":"alice@example.com"`; Bob dir omits the `email` key | **DONE** |
| **AC-2.8** | Member removal auto-unassigns workspace issues + `MEMBER_ISSUES_UNASSIGNED` events | — (requires issues domain) | — | — | **LATER (explicitly out of Issue #3 scope)** |
| **AC-2.9** | Removed member's next request → `404`; demoted ADMIN's next admin action → `403`, without token expiry | `app/deps.py` (membership re-read per request), `app/routers/workspaces.py` (`_require_admin_in_tx` re-check inside `BEGIN IMMEDIATE` tx) | `test_ac29_removed_member_next_request_is_404_without_token_expiry`, `::test_ac29_demoted_admin_next_admin_action_is_403_but_member_reads_ok`, `::test_ac29_removed_member_token_still_valid_for_other_workspaces` | UAT-03 live: after DELETE Bob, Bob's next `GET Alpha/issues` → `404`, `GET Alpha/members` → `404`, `GET /api/me` → `200`, `GET /api/workspaces` → `200 {"items":[]}` | **DONE** |

## Supporting (Issue #3) contract routes

| Route / behaviour | Implementation | Proof | Status |
|---|---|---|---|
| `GET /{wid}/projects` → `200 {"items":[]}` (member); `404` (non-member) | `app/routers/workspace_resources.py::list_projects` | `test_stub_routes_return_empty_envelopes_for_members`, `test_ac26_outsider_gets_404_on_every_workspace_scoped_route` | **DONE (stub per Issue #3)** |
| `GET /{wid}/issues` → `200` paginated empty envelope (member); `404` (non-member); bad `page`/`page_size` → `422` | `app/routers/workspace_resources.py::list_issues`, `app/deps.py::parse_page_params`, `app/validation.py::build_pagination_envelope` | `test_stub_routes_return_empty_envelopes_for_members` | **DONE (stub per Issue #3)** |
| `GET /{wid}/issues/{iid}/comments` → `200` paginated empty envelope (member); `404` (non-member) | `app/routers/workspace_resources.py::list_issue_comments` | `test_stub_routes_return_empty_envelopes_for_members` | **DONE (stub per Issue #3)** |
| `GET /{wid}/activity` → `200` real newest-first paginated feed (member); `404` (non-member) | `app/routers/workspace_resources.py::list_activity`, `app/store/activity.py::list_for_workspace` | `test_activity_feed_pagination_and_shape`, `test_activity_event_fields_match_contract`, `test_activity_is_immutable_over_http`, `test_failed_writes_roll_back_activity_events` | **DONE** |
| `GET /{wid}/dashboard` → `200` empty aggregate envelope (member); `404` (non-member) | `app/routers/workspace_resources.py::get_dashboard` | `test_stub_routes_return_empty_envelopes_for_members` | **DONE (stub per Issue #3)** |
| Activity is append-only over HTTP (`POST`/`PATCH`/`DELETE` on `/activity` never alter history) | no mutating routes registered on `/activity` | `test_activity_is_immutable_over_http` | **DONE** |
| Activity event + business mutation commit atomically | `app/db.py::write_transaction`; `activity.record(conn, …)` in same tx | `test_failed_writes_roll_back_activity_events` | **DONE** |
| Schema guards: `role IN ('ADMIN','MEMBER')`, canonical `action`/`target_type` | `app/db.py` CHECK constraints on `workspace_members` + `activity_events` | `test_workspace_schema_rejects_invalid_role_and_target_type` | **DONE** |
| Shared file-backed state across app instances | `app/db.py` WAL file + `get_connection` | `test_two_app_instances_share_workspace_state` | **DONE** |

## Security & NFR — Slice-2 scope

| ID | Requirement | Implementation / evidence | Proof | Status |
|---|---|---|---|---|
| SEC-010 | Authenticate + authorize workspace membership server-side; non-member → `404` across all workspace routes | `app/deps.py::require_workspace_member` / `::require_workspace_admin` | `test_ac26_*` (4 tests) | **DONE** |
| SEC-011 | Membership verified on every read and write incl. list endpoints; zero cross-workspace rows | per-request membership read in `app/deps.py`; `WHERE workspace_id = ?` in every store query | `test_ac22_*`, `test_ac26_*` | **DONE** |
| SEC-012 | Client-supplied IDs verified against workspace hierarchy (`404` on tampering) | `_resolve_workspace` + scoped `find_member(conn, wid, user_id)` | `test_ac22_unknown_workspace_id_and_tampered_id_are_404`, `test_ac26_outsider_cannot_enumerate_workspace_ids` | **DONE** |
| SEC-013 | Mass assignment of `workspace_id`/`role` prevented on create/add/patch | whitelist parsing in `app/validation.py::parse_*` | `test_ac21_create_ignores_mass_assigned_fields`, `test_ac24_patch_role_ignores_mass_assigned_fields` | **DONE** |
| SEC-014 | Server-side role enforcement: `MEMBER` cannot manage members (`403`) | `require_workspace_admin` dependency + `_require_admin_in_tx` inside write tx | `test_ac23_member_cannot_add_members_403`, `test_ac24_member_cannot_patch_roles_403`, `test_ac29_demoted_admin_next_admin_action_is_403_but_member_reads_ok` | **DONE** |
| SEC-015 | Last-Admin invariant under sequential + concurrent removal/demotion (`409`) | conditional SQL in `app/store/workspaces.py` under `BEGIN IMMEDIATE` | `test_ac25_*` (incl. 2 HTTP concurrency tests + 1 store-level contention test) | **DONE** |
| SEC-022 | Parameterized SQL only; bandit clean | `?` bindings throughout `app/store/workspaces.py` / `app/store/activity.py` | SECURITY-AUDIT-REPORT.md §1 (bandit 0 issues) | **DONE** |
| SEC-030 | Activity records `actor_id`, canonical `action`, `target_type`, `target_id`, `workspace_id`, UTC `created_at` | `app/store/activity.py::record` / `::to_public`; closed `CANONICAL_ACTIONS` set | `test_activity_event_fields_match_contract` | **DONE** |
| SEC-031 | Activity immutable across all HTTP routes | no mutating routes on `/activity` | `test_activity_is_immutable_over_http` | **DONE** |
| SEC-032 | State change + activity event commit atomically in one DB transaction | `app/db.py::write_transaction` + `activity.record(conn, …)` in `app/routers/workspaces.py` | `test_failed_writes_roll_back_activity_events` | **DONE** |
| AC-7.2 (403/409 codes) | Error envelope carries `403 FORBIDDEN` / `409 CONFLICT` / `404 NOT_FOUND` | `app/errors.py::forbidden_error`, `::last_admin_conflict_error` | assertions on `response.json()["error"]` in `test_ac23/24/25/26/29` | **DONE** |
| NFR-007 | 100% suite pass | `tests/` | 98/98 in 56.43 s (46 Slice 1 + 52 Slice 2) | **DONE** |
| NFR-009 | Data survives restart / shared across instances | WAL file DB | `test_two_app_instances_share_workspace_state` | **DONE** |

## Out-of-scope ACs (later slices)

| AC group | Slice | Status |
|---|---|---|
| AC-2.8 (member removal auto-unassign + `MEMBER_ISSUES_UNASSIGNED`) | Slice 4 (issues) | **LATER** |
| AC-3.1..3.5 (projects, archive/restore) | Slice 3 | **LATER** |
| AC-4.1..4.10 (issues, filtering, assignment, status/priority) | Slice 4 | **LATER** |
| AC-5.1..5.5 (comments) | Slice 5 | **LATER** |
| AC-6.1..6.4 (activity completeness, dashboard metrics) | Slice 6 | **LATER** |
| AC-7.3 (responsive/keyboard UI) | Slice 7 | **LATER** |
| NFR-001/002/004/010 (UI, dashboard perf, TZ) | Slice 6–7 | **LATER** |

## UAT scenario → status

| Scenario | Scope | Status |
|---|---|---|
| UAT-01 (register, login, generic failure, logout, profile) | Slice 1 | **PASS** — Slice 1 evidence appendix |
| UAT-02 (workspace creation, multi-workspace isolation, role-safe member directory) | Slice 2 | **PASS** — live uvicorn + curl transcript in `TEST-EXECUTION-REPORT.md` §4.2 |
| UAT-03 (role changes, immediate revocation, last-admin protection) | Slice 2 (AC-2.8 part out of scope) | **PASS (sans AC-2.8)** — live transcript in `TEST-EXECUTION-REPORT.md` §4.2 |
| UAT-04..UAT-08 (projects, issues, comments, activity, dashboard, UI) | Slices 3–7 | **LATER** |

---

# Appendix — Slice 1 (Issue #1) traceability (unchanged, tests re-verified in Slice 2 run)

_Statuses below reflect the Slice 1 PR; all 46 Slice-1 tests remain green in the Slice 2 suite run._

**Spec sources (never modified):** `01-AGENT-INPUT/02-REQUIREMENTS-AND-AC.md`,
`01-AGENT-INPUT/03-SECURITY-AND-NFR.md`, `01-AGENT-INPUT/06-API-CONTRACT-REFERENCE.md`,
`01-AGENT-INPUT/UAT-SCENARIOS.md`.

Status legend: **DONE** = implemented and verified in this PR; **LATER** = belongs to a later slice (explicitly out of scope for Issue #1).

## Acceptance Criteria — Slice 1

| AC | Requirement (short) | Implementation | Automated proof (tests/) | Manual/UAT proof | Status |
|---|---|---|---|---|---|
| **AC-1.1** | Register returns `201` with `{id, email, display_name}`, lowercase email, no hash; duplicate (case-insensitive) returns `422 VALIDATION_ERROR`, no second row | `app/routers/auth.py::register`, `app/validation.py`, `app/store/users.py::create_user` | `test_auth_register.py::test_register_creates_user_with_lowercased_email`, `::test_register_duplicate_email_is_case_insensitive_422` (asserts `SELECT COUNT(*) FROM users == 1`), `test_validation_envelope.py::test_duplicate_email_response_is_stable_envelope` | UAT-01 live: 201 `ada@example.com` → 422 `VALIDATION_ERROR` "is already registered" | **DONE** |
| **AC-1.2** | Login `200 {token, user}`; wrong password and unknown email → identical generic `401 AUTHENTICATION_FAILED` | `app/routers/auth.py::login`, `app/security.py::verify_password` (dummy-verify path), `app/errors.py::authentication_failed` | `test_auth_login.py::test_login_returns_token_and_user_shape`, `::test_login_wrong_password_and_unknown_email_are_indistinguishable` (byte-identical JSON bodies), `::test_login_tokens_are_unique_per_session` | UAT-01 live: both 401 bodies identical `{"error":{"code":"AUTHENTICATION_FAILED","message":"Invalid email or password"}}` | **DONE** |
| **AC-1.3** | Logout `204`; `token_a` → `401 UNAUTHENTICATED`; `token_b` still 200 | `app/routers/auth.py::logout`, `app/store/users.py::delete_session` (by token hash only) | `test_auth_logout.py::test_logout_returns_204_and_invalidates_only_current_token`, `::test_logout_requires_authentication`, `::test_logout_with_unknown_token_is_401`, `test_security.py::test_tokens_are_256_bit_urlsafe_and_hashed_in_db` | UAT-01 live: two logins; logout with `token_a` → 204; `token_a` → 401 `UNAUTHENTICATED`; `token_b` → 200 | **DONE** |
| **AC-1.4** | `GET /api/me` / `PATCH /api/me` update display_name (1–100), persisted; passing another user's `id`/`email` does not modify other user or own email | `app/routers/me.py`, `app/store/users.py::update_display_name` | `test_profile.py::test_get_me_returns_own_public_profile`, `::test_patch_me_updates_display_name`, `::test_patch_me_cannot_escalate_email_or_other_ids`, `::test_patch_me_does_not_modify_another_user`, `::test_patch_me_invalid_display_name_is_422`, `::test_patch_me_requires_display_name_field` | UAT-01 live: `PATCH {"display_name":"Ada Lovelace"}` → 200; subsequent `GET` returns updated name | **DONE** |
| **AC-7.1** (Slice-1 scope: health + validation) | `GET /api/health` → `200 {"status":"ok"}` no auth; malformed JSON → `400 VALIDATION_ERROR`; limit/format violations → `422 VALIDATION_ERROR` | `app/routers/health.py`, `app/deps.py::parse_json_body`, `app/validation.py`, `app/main.py::create_app` | `test_health.py` (3: 200 ok, public, JSON content-type), `test_validation_envelope.py::test_register_validation_matrix`, `::test_register_boundary_values_succeed`, `::test_password_whitespace_is_never_trimmed`, `::test_non_object_json_body_is_422`, `::test_oversized_body_is_rejected`, `::test_missing_required_fields_are_422`, `::test_malformed_json_on_login_is_400`, `test_auth_register.py::test_register_rejects_invalid_email_format`, `::test_register_rejects_out_of_range_fields` | `GET /api/health` live → 200 `{"status":"ok"}` | **DONE (Slice-1 routes; enum/date validation arrives with later slices)** |
| **AC-7.2** (Slice-1 scope) | All error responses conform to `{"error":{"code","message"}}`; never leak traceback, SQL, secrets, tokens, hashes | `app/errors.py`, `app/main.py` exception handlers (`ApiError`, `RequestValidationError`, `StarletteHTTPException`, generic `Exception` → 500 generic) | `test_validation_envelope.py::test_unknown_endpoint_returns_404_envelope`, `::test_unsupported_verb_returns_405_envelope`, `::test_missing_bearer_token_is_401_unauthenticated`, `::test_malformed_authorization_header_is_401`, `::test_logged_out_token_is_401`, `::test_unhandled_exception_masks_details` (no "Traceback"/"password_hash"/"SELECT"), `test_security.py::test_password_hash_is_never_returned_by_any_endpoint` | Live 404/405/401 responses observed in envelope form | **DONE (403/409 arrive with workspace slices)** |

## Security & NFR — Slice-1 scope

| ID | Requirement | Implementation / evidence | Proof | Status |
|---|---|---|---|---|
| SEC-001 | Adaptive password hash; no plaintext column | `app/security.py` (stdlib `scrypt`, N=16384/R=8/P=1, 16-byte salt); `users` schema has `password_hash` only | `test_security.py::test_password_hash_is_scrypt_encoded_with_unique_salt` | **DONE** |
| SEC-002 | Generic 401 + brute-force rate limit (`429` non-permanent) | `app/errors.py` generic auth error; `app/rate_limit.py` sliding window 10/60s; `login` returns 429 | `test_auth_login.py::test_login_wrong_password_and_unknown_email_are_indistinguishable`, `test_security.py::test_login_rate_limit_returns_429_after_burst`, `::test_rate_limit_resets_after_window` | **DONE** |
| SEC-003 | Logout invalidates token immediately; tokens never in URLs/logs | `delete_session` by token hash; token only accepted via `Authorization` header; error logger logs only exception class name | `test_auth_logout.py::test_logout_returns_204_and_invalidates_only_current_token`; `test_security.py::test_tokens_are_256_bit_urlsafe_and_hashed_in_db`; log review in SECURITY-AUDIT-REPORT.md | **DONE** |
| SEC-004 | Bearer-token enforcement on protected endpoints | `app/deps.py::get_current_user` → 401 on missing/malformed/invalid | `test_profile.py::test_me_endpoints_require_authentication`, `test_validation_envelope.py::test_missing_bearer_token_is_401_unauthenticated`, `::test_malformed_authorization_header_is_401` | **DONE** |
| SEC-005 | Secrets via env; `.env.example` placeholders only; nothing committed | `app/config.py` env-driven; `.env.example`; `.gitignore` excludes `.env`/`*.db` | [SECURITY-AUDIT-REPORT.md](SECURITY-AUDIT-REPORT.md) secrets scan | **DONE** |
| SEC-020 | Server validates input types/lengths/whitespace/JSON syntax | `app/validation.py` + `app/deps.py` (1 MiB cap) | validation tests above | **DONE (Slice-1 routes)** |
| SEC-022 | Parameterized SQL only; bandit clean | `app/store/users.py`/`app/db.py` — `?` bound params throughout | SECURITY-AUDIT-REPORT.md (bandit: 0 issues); `test_validation_envelope.py` payload handling | **DONE** |
| SEC-024 | Errors never leak stack traces/SQL/paths/hashes | `app/main.py` generic 500 handler masks details | `test_validation_envelope.py::test_unhandled_exception_masks_details` | **DONE** |
| SEC-025 | Restrictive CORS; no wildcard with credentials | `app/main.py` CORS from `IT_CORS_ORIGINS` default localhost/127.0.0.1:8000, `allow_credentials=False` | SECURITY-AUDIT-REPORT.md CORS audit | **DONE** |
| SEC-026 | Pinned + audited dependencies | `requirements.txt` exact pins | SECURITY-AUDIT-REPORT.md (pip-audit clean, before/after table) | **DONE** |
| SEC-033 | Logs omit passwords/tokens/secrets | `app/main.py` logs only exception type; no token logging | SECURITY-AUDIT-REPORT.md log inspection | **DONE** |
| NFR-003 (boot part) | ASGI object bootable via `uvicorn run:app` | `run.py` | `test_boot_uvicorn.py::test_run_module_exposes_app`, `::test_uvicorn_boot_health_200` | **DONE** |
| NFR-005 | `GET /api/health` p95 ≤ 100 ms | Fast SQLite-free health route | live probe returns immediately; latency noted in TEST-EXECUTION-REPORT.md | **DONE (local observe)** |
| NFR-006 | Body ≤ 1 MiB | `app/deps.py::parse_json_body` cap | `test_validation_envelope.py::test_oversized_body_is_rejected` | **DONE** |
| NFR-007 | 100% suite pass, clean-start < 5 min | `requirements.txt`, `evidence/RUNBOOK-CLEAN-START.md` | 46/46 in 12.3 s; clean-start steps in runbook | **DONE** |
| NFR-008 | No paid external cloud, offline | stdlib + PyPI-installable packages only | dependency audit in SECURITY-AUDIT-REPORT.md | **DONE** |
| NFR-009 | SQLite data survives process restart | file-backed SQLite WAL; data layer in `app/db.py` | `test_restart_persistence.py::test_data_survives_process_restart`, `::test_logout_survives_process_restart` | **DONE** |

## Out-of-scope ACs (later slices)

| AC group | Slice | Status |
|---|---|---|
| AC-2.1..2.7 (workspaces, membership, directory) | Slice 2 | **LATER** |
| AC-3.1..3.5 (projects, archive/restore) | Slice 3 | **LATER** |
| AC-4.1..4.8 (issues, filtering, assignment, status/priority) | Slice 4 | **LATER** |
| AC-5.1..5.4 (comments) | Slice 5 | **LATER** |
| AC-6.1..6.3 (activity feed, dashboard metrics) | Slice 6 | **LATER** |
| AC-7.3 (responsive/keyboard UI) | Slice 7 | **LATER** |
| SEC-010..015 (workspace authorization), SEC-030..032 (activity) | Slice 2–6 | **LATER** |
| NFR-001/002/004/010 (UI, dashboard perf, TZ) | Slice 6–7 | **LATER** |

## UAT scenario → status

| Scenario | Scope | Status |
|---|---|---|
| UAT-01 (register, login, generic failure, logout, profile) | Slice 1 | **PASS** — live uvicorn + curl transcript in `TEST-EXECUTION-REPORT.md` §4 |
| UAT-02..UAT-07 (workspaces, projects, issues, comments, activity, dashboard) | Slices 2–6 | **LATER** |
