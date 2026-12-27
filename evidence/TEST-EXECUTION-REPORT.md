# TEST-EXECUTION-REPORT.md — Slice 3 (Issue #5: projects lifecycle, archive rules, dashboard)

**Date:** 2026-12-27 · **Python:** 3.12.16 · **OS:** Linux (container)
**Branch:** `feature/slice-3-projects-lifecycle` (off `main` @ `eda9150`)
**Installed stack:** fastapi 0.168.5 · starlette 1.11.2 · uvicorn 0.58.0 · pydantic 2.14.4 · httpx 0.28.1 · httpx2 2.18.2 · pytest 9.2.0 · flake8 7.5.0 · bandit 1.9.4

## Gate commands and results

| # | Command (verbatim) | Expected | Observed | Status |
|---|---|---|---|---|
| 1 | `flake8 . --count --select=E9,F63,F7,F82` | `0` (exit 0) | `0`, exit code 0 | PASS |
| 2 | `python -B -m pytest -q` / `python -B -m pytest -v` | 100% pass, 0 skipped/xfail | `127 passed in 89.81s` — 46 Slice-1 + 52 Slice-2 + 29 Slice-3, 0 failed, 0 skipped, 0 xfail | PASS |
| 3 | `bandit -r app/ -ll` | no unverified Medium/High | `No issues identified.` — Low/Medium/High = 0/0/0; 0 `#nosec`; 2023 LOC | PASS |
| 4 | `python -B scripts/uat04_probe.py` (spawns real `uvicorn run:app` on port 8137 with isolated `IT_DB_PATH`) | UAT-04 all checks pass | `UAT-04: 24/24 checks passed` → `evidence/uat-04-results.json` | PASS |
| 5 | Regression: Slice 1 + Slice 2 suites unmodified | all 98 still pass | 98/98 pass inside the 127-test run | PASS |

No `pytest.mark.skip` / `pytest.mark.xfail` / `pytest.skip` / `pytest.xfail` exists in `tests/` (grep returned 0 matches).

## 1. flake8 evidence

```
$ flake8 . --count --select=E9,F63,F7,F82
0
exit code: 0
```

## 2. pytest evidence

```
$ python -B -m pytest -v
...
tests/test_projects_slice3.py::test_project_schema_check_rejects_invalid_archived_value PASSED [100%]

======================== 127 passed in 89.81s (0:01:29) ========================
# PASSED lines: 127 · Slice 1: 46 · Slice 2: 52 · Slice 3: 29
# SKIPPED/XFAIL mentions: 0
```

Slice-3 file detail (`python -B -m pytest tests/test_projects_slice3.py -v` → `29 passed in 26.38s`):

```
tests/test_projects_slice3.py::test_ac31_create_project_returns_contract_shape PASSED
tests/test_projects_slice3.py::test_ac31_list_and_detail_include_archived_projects PASSED
tests/test_projects_slice3.py::test_ac31_whitespace_description_normalizes_to_null PASSED
tests/test_projects_slice3.py::test_ac32_member_creates_project_bound_to_url_workspace PASSED
tests/test_projects_slice3.py::test_ac32_spoofed_workspace_id_in_create_body_is_ignored PASSED
tests/test_projects_slice3.py::test_ac32_spoofed_workspace_id_in_patch_is_ignored PASSED
tests/test_projects_slice3.py::test_ac32_create_emits_project_created_activity PASSED
tests/test_projects_slice3.py::test_ac32_project_name_validation PASSED
tests/test_projects_slice3.py::test_ac33_member_cannot_patch_project_name_or_description PASSED
tests/test_projects_slice3.py::test_ac33_member_cannot_archive_project PASSED
tests/test_projects_slice3.py::test_ac33_admin_patch_emits_project_updated_and_archived PASSED
tests/test_projects_slice3.py::test_ac33_patch_non_existent_project_is_404 PASSED
tests/test_projects_slice3.py::test_ac33_patch_archived_must_be_boolean PASSED
tests/test_projects_slice3.py::test_ac33_cross_workspace_project_patch_is_404 PASSED
tests/test_projects_slice3.py::test_ac34_archived_project_reads_return_200 PASSED
tests/test_projects_slice3.py::test_ac34_all_issue_and_comment_writes_conflict_when_archived PASSED
tests/test_projects_slice3.py::test_ac34_conflict_write_leaves_no_activity_event PASSED
tests/test_projects_slice3.py::test_ac34_issue_in_active_project_still_writable PASSED
tests/test_projects_slice3.py::test_ac35_member_unarchive_is_403_and_admin_unarchive_restores_writes PASSED
tests/test_projects_slice3.py::test_ac35_archive_unarchive_is_idempotent_without_duplicate_events PASSED
tests/test_projects_slice3.py::test_ac36_archived_project_issues_excluded_from_dashboard PASSED
tests/test_projects_slice3.py::test_ac36_dashboard_shape_and_empty_workspace PASSED
tests/test_projects_slice3.py::test_ac36_overdue_rule_excludes_future_today_and_resolved PASSED
tests/test_projects_slice3.py::test_issue_defaults_and_comment_roundtrip PASSED
tests/test_projects_slice3.py::test_issue_create_rejects_invalid_assignee_and_project PASSED
tests/test_projects_slice3.py::test_issue_delete_is_admin_only_and_deleted_issue_is_404 PASSED
tests/test_projects_slice3.py::test_cross_workspace_isolation_and_outsider_404 PASSED
tests/test_projects_slice3.py::test_activity_covers_all_project_lifecycle_actions_and_vocabulary PASSED
tests/test_projects_slice3.py::test_project_schema_check_rejects_invalid_archived_value PASSED
============================= 29 passed in 26.38s ==============================
```

## 3. bandit evidence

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

Two `B608` findings surfaced during development (f-string `SELECT {column_list} FROM issues` in `app/store/issues.py`) and were removed by inlining the fixed column list; the final run is clean.

## 4. Live boot + UAT-04 transcript (`python -B scripts/uat04_probe.py`, real `uvicorn run:app`)

```
[PASS] server boot /api/health {'status': 'ok'}
[PASS] 1a Bob POST /projects -> 201 201
[PASS] 1b workspace_id immutable (spoof ignored) fa7da8ff417c4aa39f8ea3f193ad459e
[PASS] 1c archived false on create False
[PASS] 1d Bob POST /issues -> 201 201
[PASS] 2a Bob PATCH project -> 403 {'error': {'code': 'FORBIDDEN', 'message': 'Insufficient workspace role'}}
[PASS] 2b Bob archive project -> 403 {'error': {'code': 'FORBIDDEN', 'message': 'Insufficient workspace role'}}
[PASS] 3a Alice PATCH metadata -> 200 200
[PASS] 3b Alice archive -> 200 archived true 200
[PASS] 3c GET projects still lists archived P1 200
[PASS] 3d GET project detail -> 200 archived true 200
[PASS] 3e GET issues -> 200 lists issue 200
[PASS] 3f GET issue detail -> 200 200
[PASS] 3g GET comments -> 200 200
[PASS] 3h dashboard excludes archived project (overdue_count=0) {'status_totals': {'OPEN': 0, ...}, 'priority_totals': {...}, 'overdue_count': 0, 'overdue_issue_ids': []}
[PASS] 3i issue create in archived project -> 409 {'error': {'code': 'CONFLICT', 'message': 'Project is archived; all writes are rejected'}}
[PASS] 3j issue patch in archived project -> 409 {'error': {'code': 'CONFLICT', ...}}
[PASS] 3k issue delete in archived project -> 409 {'error': {'code': 'CONFLICT', ...}}
[PASS] 3l comment create in archived project -> 409 {'error': {'code': 'CONFLICT', ...}}
[PASS] 4a Bob unarchive -> 403 {'error': {'code': 'FORBIDDEN', 'message': 'Insufficient workspace role'}}
[PASS] 4b Alice unarchive -> 200 archived false 200
[PASS] 4c issue patch after unarchive -> 200 200
[PASS] 4d dashboard includes project again (overdue_count=1) {'status_totals': {'OPEN': 1, ...}, 'priority_totals': {'HIGH': 1, ...}, 'overdue_count': 1, 'overdue_issue_ids': ['...']}
[PASS] 5a canonical project lifecycle activity events recorded ['ISSUE_CREATED', 'ISSUE_UPDATED', 'MEMBER_ADDED', 'PROJECT_ARCHIVED', 'PROJECT_CREATED', 'PROJECT_UNARCHIVED', 'PROJECT_UPDATED', 'WORKSPACE_CREATED']

UAT-04: 24/24 checks passed -> evidence/uat-04-results.json
```

Full machine-readable transcript: [uat-04-results.json](uat-04-results.json). The probe is re-runnable (`python -B scripts/uat04_probe.py`) and tears its own server down.

## 5. Per-AC / per-requirement automated proof (Slice 3)

| AC / ID | Proven by (`tests/test_projects_slice3.py`) |
|---|---|
| AC-3.1 | `test_ac31_create_project_returns_contract_shape`, `test_ac31_list_and_detail_include_archived_projects`, `test_ac31_whitespace_description_normalizes_to_null` |
| AC-3.2 | `test_ac32_member_creates_project_bound_to_url_workspace`, `test_ac32_spoofed_workspace_id_in_create_body_is_ignored`, `test_ac32_spoofed_workspace_id_in_patch_is_ignored`, `test_ac32_create_emits_project_created_activity`, `test_ac32_project_name_validation` |
| AC-3.3 | `test_ac33_member_cannot_patch_project_name_or_description`, `test_ac33_member_cannot_archive_project`, `test_ac33_admin_patch_emits_project_updated_and_archived`, `test_ac33_patch_non_existent_project_is_404`, `test_ac33_patch_archived_must_be_boolean`, `test_ac33_cross_workspace_project_patch_is_404` |
| AC-3.4 | `test_ac34_archived_project_reads_return_200`, `test_ac34_all_issue_and_comment_writes_conflict_when_archived`, `test_ac34_conflict_write_leaves_no_activity_event`, `test_ac34_issue_in_active_project_still_writable` |
| AC-3.5 | `test_ac35_member_unarchive_is_403_and_admin_unarchive_restores_writes`, `test_ac35_archive_unarchive_is_idempotent_without_duplicate_events` |
| AC-3.6 | `test_ac36_archived_project_issues_excluded_from_dashboard`, `test_ac36_dashboard_shape_and_empty_workspace`, `test_ac36_overdue_rule_excludes_future_today_and_resolved` |
| SEC-011/012/013/014/032 | `test_cross_workspace_isolation_and_outsider_404`, `test_issue_create_rejects_invalid_assignee_and_project`, `test_ac32_spoofed_workspace_id_*`, `test_ac33_member_cannot_*`, `test_ac34_conflict_write_leaves_no_activity_event` |
| Canonical vocabulary | `test_activity_covers_all_project_lifecycle_actions_and_vocabulary` |
| Schema guards | `test_project_schema_check_rejects_invalid_archived_value` |

## 6. Slice 1 + Slice 2 regression note

All 98 pre-existing tests ran unmodified inside the 127-test run and passed **98/98**. No test was deleted, skipped, or weakened. The only behavioural reconciliation was keeping `GET /{wid}/issues/{iid}/comments` returning `200` with an empty envelope for an unknown issue id (the Slice 2 stub assertion in `test_stub_routes_return_empty_envelopes_for_members`); the record `404` rule for deleted/unknown issue comment reads lands with the full comments domain in Slice 4, and this deferral is recorded in `KNOWN-LIMITATIONS.md`.

---

# Appendix — TEST-EXECUTION-REPORT.md — Slice 2 (Issue #3: workspaces & membership)

**Date:** 2026-12-26 · **Python:** 3.12.11 · **OS:** Linux (container)
**Branch:** `feature/slice-2-workspaces-membership` (off `main` @ `67a3606`)
**Installed stack:** fastapi 0.168.5 · starlette 1.11.2 · uvicorn 0.58.0 · pydantic 2.14.4 · httpx 0.28.1 · httpx2 2.18.2 · pytest 9.2.0 · flake8 7.5.0 · bandit 1.9.4

## Gate commands and results (final-stack run)

| # | Command (verbatim) | Expected | Observed | Status |
|---|---|---|---|---|
| 1 | `flake8 . --count --select=E9,F63,F7,F82` | `0` (exit 0) | `0`, exit code 0 | PASS |
| 2 | `python -B -m pytest -q` / `python -B -m pytest -v` | 100% pass, 0 skipped/xfail | `98 passed in 56.43s` — 46 Slice-1 regression + 52 Slice-2, 0 failed, 0 skipped, 0 xfail | PASS |
| 3 | `bandit -r app/ -ll` | no unverified Medium/High | `No issues identified.` — Low/Medium/High = 0/0/0; 0 `#nosec`; 1308 LOC | PASS |
| 4 | `IT_DB_PATH=/tmp/it-uat2/uat.db python -B -m uvicorn run:app --host 0.0.0.0 --port 42998` then `GET /api/health` | `200` `{"status":"ok"}` | `HTTP/1.1 200 OK` + `{"status":"ok"}` (transcript below) | PASS |
| 5 | Regression: Slice 1 suite (`test_auth_login/logout/register`, `test_boot_uvicorn`, `test_health`, `test_profile`, `test_restart_persistence`, `test_security`, `test_security.py`, `test_validation_envelope`) | all 46 still pass | 46/46 pass within 98-test run | PASS |

No `pytest.mark.skip` / `pytest.mark.xfail` / `pytest.skip` / `pytest.xfail` exists in `tests/`.

## 1. flake8 evidence

```
$ flake8 . --count --select=E9,F63,F7,F82
0
exit code: 0
```

## 2. pytest evidence

```
$ python -B -m pytest -v
...
tests/test_workspaces.py::test_two_app_instances_share_workspace_state PASSED [100%]

============================= 98 passed in 56.43s ==============================
# PASSED lines: 98 · non-test_workspaces PASSED lines: 46 · test_workspaces PASSED lines: 52
# SKIPPED/XFAIL mentions: 0
```

Slice-2 file detail (`python -B -m pytest tests/test_workspaces.py -v` → `52 passed in 46.17s`):

```
tests/test_workspaces.py::test_ac21_create_workspace_returns_201_with_creator_admin PASSED
tests/test_workspaces.py::test_ac21_create_workspace_persists_one_admin_membership PASSED
tests/test_workspaces.py::test_ac21_create_workspace_records_workspace_created_event PASSED
tests/test_workspaces.py::test_ac21_create_workspace_requires_authentication PASSED
tests/test_workspaces.py::test_ac21_workspace_name_validation_matrix PASSED
tests/test_workspaces.py::test_ac21_workspace_name_boundaries_and_trimming PASSED
tests/test_workspaces.py::test_ac21_create_ignores_mass_assigned_fields PASSED
tests/test_workspaces.py::test_ac22_list_workspaces_returns_only_memberships_with_roles PASSED
tests/test_workspaces.py::test_ac22_new_user_sees_empty_workspace_list PASSED
tests/test_workspaces.py::test_ac22_non_member_access_to_other_workspace_is_404 PASSED
tests/test_workspaces.py::test_ac22_workspace_resources_are_scoped_strictly PASSED
tests/test_workspaces.py::test_ac22_unknown_workspace_id_and_tampered_id_are_404 PASSED
tests/test_workspaces.py::test_ac23_admin_adds_registered_user_by_email PASSED
tests/test_workspaces.py::test_ac23_add_member_email_is_case_insensitive PASSED
tests/test_workspaces.py::test_ac23_add_member_accepts_admin_role PASSED
tests/test_workspaces.py::test_ac23_unregistered_email_is_422_without_creating_user PASSED
tests/test_workspaces.py::test_ac23_duplicate_member_is_422 PASSED
tests/test_workspaces.py::test_ac23_add_member_role_validation_matrix PASSED
tests/test_workspaces.py::test_ac23_member_cannot_add_members_403 PASSED
tests/test_workspaces.py::test_ac23_outsider_cannot_add_members_404 PASSED
tests/test_workspaces.py::test_ac23_add_member_requires_authentication PASSED
tests/test_workspaces.py::test_ac24_promote_then_demote_takes_effect_on_next_request PASSED
tests/test_workspaces.py::test_ac24_role_patch_validation_and_unknown_target PASSED
tests/test_workspaces.py::test_ac24_patch_role_ignores_mass_assigned_fields PASSED
tests/test_workspaces.py::test_ac24_member_cannot_patch_roles_403 PASSED
tests/test_workspaces.py::test_ac25_admin_removes_member_returns_204_and_revokes_membership PASSED
tests/test_workspaces.py::test_ac25_removing_self_as_sole_admin_is_409 PASSED
tests/test_workspaces.py::test_ac25_demoting_sole_admin_is_409 PASSED
tests/test_workspaces.py::test_ac25_member_remove_and_self_leave_leave_admin_intact PASSED
tests/test_workspaces.py::test_ac25_concurrent_demotions_cannot_leave_zero_admins PASSED
tests/test_workspaces.py::test_ac25_concurrent_removals_cannot_leave_zero_admins PASSED
tests/test_workspaces.py::test_ac25_store_level_last_admin_guard_under_real_contention PASSED
tests/test_workspaces.py::test_ac25_remove_unknown_member_is_404 PASSED
tests/test_workspaces.py::test_ac25_member_cannot_remove_members_403 PASSED
tests/test_workspaces.py::test_ac26_outsider_gets_404_on_every_workspace_scoped_route PASSED
tests/test_workspaces.py::test_ac26_outsider_404_body_is_identical_to_unknown_workspace PASSED
tests/test_workspaces.py::test_ac26_unauthenticated_gets_401_on_workspace_routes PASSED
tests/test_workspaces.py::test_ac26_outsider_cannot_enumerate_workspace_ids PASSED
tests/test_workspaces.py::test_ac27_admin_member_list_includes_email PASSED
tests/test_workspaces.py::test_ac27_member_member_list_omits_email PASSED
tests/test_workspaces.py::test_ac27_outsider_member_list_is_404 PASSED
tests/test_workspaces.py::test_ac27_role_change_updates_directory_visibility PASSED
tests/test_workspaces.py::test_ac29_removed_member_next_request_is_404_without_token_expiry PASSED
tests/test_workspaces.py::test_ac29_demoted_admin_next_admin_action_is_403_but_member_reads_ok PASSED
tests/test_workspaces.py::test_ac29_removed_member_token_still_valid_for_other_workspaces PASSED
tests/test_workspaces.py::test_stub_routes_return_empty_envelopes_for_members PASSED
tests/test_workspaces.py::test_activity_feed_pagination_and_shape PASSED
tests/test_workspaces.py::test_activity_is_immutable_over_http PASSED
tests/test_workspaces.py::test_failed_writes_roll_back_activity_events PASSED
tests/test_workspaces.py::test_activity_event_fields_match_contract PASSED
tests/test_workspaces.py::test_workspace_schema_rejects_invalid_role_and_target_type PASSED
tests/test_workspaces.py::test_two_app_instances_share_workspace_state PASSED
============================= 52 passed in 46.17s ==============================
```

## 3. bandit evidence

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

## 4. Live boot + UAT transcripts (real uvicorn, curl over HTTP on port 42998, `IT_DB_PATH=/tmp/it-uat2/uat.db`)

### 4.1 Boot probe

```
$ curl -i http://127.0.0.1:42998/api/health
HTTP/1.1 200 OK
server: uvicorn
content-type: application/json
{"status":"ok"}
```

### 4.2 UAT-02 (workspaces, isolation, role-safe directory) + UAT-03 (role changes, revocation, last-admin; AC-2.8 out of scope)

```
=== UAT-02 step 1: Alice creates Alpha and Beta
201 Alpha -> {"id": "bf9bda0501314b2285508c27b9a85fed", "name": "Alpha", "role": "ADMIN"}
201 Beta  -> {"id": "76eaf1c340524c7383a482ca1892834c", "name": "Beta", "role": "ADMIN"}

=== UAT-02 step 2: add Bob as MEMBER; add ghost@example.com
201 add bob   -> {"user_id": "d0423c47670749f791532c7adf11a23f", "display_name": "Bob", "role": "MEMBER", "email": "bob@example.com"}
422 add ghost -> {"error": {"code": "VALIDATION_ERROR", "message": "Request validation failed", "details": [{"field": "email", "reason": "is not a registered user"}]}}

=== UAT-02 step 3: member directory as ADMIN vs MEMBER
200 ADMIN dir  -> {"items": [{"user_id": "a9d6…", "display_name": "Alice", "role": "ADMIN", "email": "alice@example.com"},
                             {"user_id": "d042…", "display_name": "Bob", "role": "MEMBER", "email": "bob@example.com"}]}
200 MEMBER dir -> {"items": [{"user_id": "a9d6…", "display_name": "Alice", "role": "ADMIN"},
                             {"user_id": "d042…", "display_name": "Bob", "role": "MEMBER"}]}   # email key omitted

=== UAT-02 step 4: scoping and outsider 404
200 bob list         -> {"items": [{"id": "bf9b…", "name": "Alpha", "role": "MEMBER"}]}
404 bob on Beta      -> {'code': 'NOT_FOUND', 'message': 'Resource not found'}
404 charlie Alpha/members   -> {'code': 'NOT_FOUND', 'message': 'Resource not found'}
404 charlie Alpha/projects  -> {'code': 'NOT_FOUND', 'message': 'Resource not found'}
404 charlie Alpha/issues    -> {'code': 'NOT_FOUND', 'message': 'Resource not found'}
404 charlie Alpha/activity  -> {'code': 'NOT_FOUND', 'message': 'Resource not found'}
404 charlie Alpha/dashboard -> {'code': 'NOT_FOUND', 'message': 'Resource not found'}

=== UAT-03 step 2: promote Bob, admin action, demote, admin action
200 promote bob   -> {"user_id": "d042…", "display_name": "Bob", "role": "ADMIN", "email": "bob@example.com"}
201 bob(ADMIN) adds ghost2 as MEMBER -> {"user_id": "0e5f…", "display_name": "Ghost2", "role": "MEMBER", "email": "ghost2@example.com"}
200 demote bob    -> {"user_id": "d042…", "display_name": "Bob", "role": "MEMBER", "email": "bob@example.com"}
403 bob(MEMBER) admin action -> {"error": {"code": "FORBIDDEN", "message": "Insufficient workspace role"}}

=== UAT-03 step 3: Alice sole ADMIN attempts self demote/remove on Beta
409 self demote -> {"error": {"code": "CONFLICT", "message": "Workspace must retain at least one ADMIN"}}
409 self remove -> {"error": {"code": "CONFLICT", "message": "Workspace must retain at least one ADMIN"}}

=== UAT-03 step 4: remove Bob from Alpha -> 204; Bob next requests
DELETE Bob from Alpha          -> 204 body=None
Bob next GET Alpha/issues      -> 404 {"error": {"code": "NOT_FOUND", "message": "Resource not found"}}
Bob next GET Alpha/members     -> 404 {"error": {"code": "NOT_FOUND", "message": "Resource not found"}}
Bob GET /api/me still valid    -> 200 display_name=Bob
Bob GET /api/workspaces        -> 200 {"items": []}

=== Paired concurrent self/peer demotion on Beta (two threads, simultaneous PATCH)
concurrent demotions on Beta statuses: [200, 403]
Beta admins after race: ['d0423c47670749f791532c7adf11a23f']  (one ADMIN remains intact)

=== Activity feed for Alpha (newest-first)
200 total_items: 6
  MEMBER_REMOVED      user 0e5ff4da actor a9d6a324 2026-12-26T18:54:15Z
  MEMBER_ROLE_CHANGED user d0423c47 actor a9d6a324 2026-12-26T18:54:15Z
  MEMBER_ADDED        user 0e5ff4da actor d0423c47 2026-12-26T18:54:15Z
  MEMBER_ROLE_CHANGED user d0423c47 actor a9d6a324 2026-12-26T18:54:15Z
  MEMBER_ADDED        user d0423c47 actor a9d6a324 2026-12-26T18:54:14Z
  WORKSPACE_CREATED   workspace bf9bda05 actor a9d6a324 2026-12-26T18:54:13Z

=== Stub routes as member
200 Alpha/projects  -> {"items": []}
200 Alpha/issues    -> {"items": [], "page": 1, "page_size": 20, "total_items": 0, "total_pages": 0}
200 Alpha/activity  -> paginated feed (above)
200 Alpha/dashboard -> {"status_totals": {"OPEN": 0, "IN_PROGRESS": 0, "RESOLVED": 0, "CLOSED": 0},
                        "priority_totals": {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0},
                        "overdue_count": 0, "overdue_issue_ids": []}
```

### 4.3 Additional contract probes (from the same live run)

- `GET /api/workspaces/{wid}/activity` after removal: `MEMBER_REMOVED` is visible, newest-first; `POST`/`PATCH`/`DELETE` on `/activity` → `404`/`405` without altering history (see `test_activity_is_immutable_over_http`).
- `GET /api/workspaces/{wid}/issues?page_size=101` → `422 VALIDATION_ERROR` ("must be between 1 and 100").
- `PUT /api/workspaces/{wid}/members` → `405 METHOD_NOT_ALLOWED` envelope.
- Unknown `wid` → `404 NOT_FOUND` identical to non-member body.

## 5. Per-AC automated proof (Slice 2)

| AC | Proven by (tests/test_workspaces.py) |
|---|---|
| AC-2.1 | `test_ac21_create_workspace_returns_201_with_creator_admin`, `test_ac21_create_workspace_persists_one_admin_membership`, `test_ac21_create_workspace_records_workspace_created_event`, `test_ac21_workspace_name_validation_matrix`, `test_ac21_workspace_name_boundaries_and_trimming`, `test_ac21_create_ignores_mass_assigned_fields` |
| AC-2.2 | `test_ac22_list_workspaces_returns_only_memberships_with_roles`, `test_ac22_new_user_sees_empty_workspace_list`, `test_ac22_non_member_access_to_other_workspace_is_404`, `test_ac22_workspace_resources_are_scoped_strictly`, `test_ac22_unknown_workspace_id_and_tampered_id_are_404` |
| AC-2.3 | `test_ac23_admin_adds_registered_user_by_email`, `test_ac23_add_member_email_is_case_insensitive`, `test_ac23_add_member_accepts_admin_role`, `test_ac23_unregistered_email_is_422_without_creating_user`, `test_ac23_duplicate_member_is_422`, `test_ac23_add_member_role_validation_matrix`, `test_ac23_member_cannot_add_members_403`, `test_ac23_outsider_cannot_add_members_404`, `test_ac23_add_member_requires_authentication` |
| AC-2.4 | `test_ac24_promote_then_demote_takes_effect_on_next_request`, `test_ac24_role_patch_validation_and_unknown_target`, `test_ac24_patch_role_ignores_mass_assigned_fields`, `test_ac24_member_cannot_patch_roles_403` |
| AC-2.5 | `test_ac25_admin_removes_member_returns_204_and_revokes_membership`, `test_ac25_removing_self_as_sole_admin_is_409`, `test_ac25_demoting_sole_admin_is_409`, `test_ac25_member_remove_and_self_leave_leave_admin_intact`, `test_ac25_concurrent_demotions_cannot_leave_zero_admins`, `test_ac25_concurrent_removals_cannot_leave_zero_admins`, `test_ac25_store_level_last_admin_guard_under_real_contention`, `test_ac25_remove_unknown_member_is_404`, `test_ac25_member_cannot_remove_members_403` |
| AC-2.6 | `test_ac26_outsider_gets_404_on_every_workspace_scoped_route`, `test_ac26_outsider_404_body_is_identical_to_unknown_workspace`, `test_ac26_unauthenticated_gets_401_on_workspace_routes`, `test_ac26_outsider_cannot_enumerate_workspace_ids` |
| AC-2.7 | `test_ac27_admin_member_list_includes_email`, `test_ac27_member_member_list_omits_email`, `test_ac27_outsider_member_list_is_404`, `test_ac27_role_change_updates_directory_visibility` |
| AC-2.8 | **out of scope** (explicitly excluded from Issue #3 — issues domain arrives in Slice 4) |
| AC-2.9 | `test_ac29_removed_member_next_request_is_404_without_token_expiry`, `test_ac29_demoted_admin_next_admin_action_is_403_but_member_reads_ok`, `test_ac29_removed_member_token_still_valid_for_other_workspaces` |
| Stubs / activity / schema | `test_stub_routes_return_empty_envelopes_for_members`, `test_activity_feed_pagination_and_shape`, `test_activity_is_immutable_over_http`, `test_failed_writes_roll_back_activity_events`, `test_activity_event_fields_match_contract`, `test_workspace_schema_rejects_invalid_role_and_target_type`, `test_two_app_instances_share_workspace_state` |

## 6. Slice 1 regression note

The complete Slice 1 suite (46 tests: auth register/login/logout, profile, health, validation envelope, security, restart persistence, uvicorn boot) ran unmodified inside the 98-test Slice 2 run and passed **46/46**. No Slice 1 test was weakened, skipped, or altered; the only Slice-1-module changes were additive (`app/deps.py` gained workspace helpers, `app/errors.py` gained 403/409 helpers, `app/db.py` migrated to schema v2 idempotently from v1).

---

# Appendix — TEST-EXECUTION-REPORT.md — Slice 1 (Issue #1)

**Date:** 2026-12-26 · **Python:** 3.12.11 · **OS:** Linux (container)
**Branch:** `feature/slice-1-skeleton-auth-profile` (off `main` @ `16d5661`)
**Installed stack:** fastapi 0.168.5 · starlette 1.11.2 · uvicorn 0.58.0 · pydantic 2.14.4 · httpx 0.28.1 · httpx2 2.18.2 · pytest 9.2.0 · flake8 7.5.0 · bandit 1.9.4

## Gate commands and results (all final-stack runs)

| # | Command (verbatim) | Expected | Observed | Status |
|---|---|---|---|---|
| 1 | `flake8 . --count --select=E9,F63,F7,F82` | `0` (exit 0) | `0`, exit code 0 | PASS |
| 2 | `python -B -m pytest -v` | 100% pass, 0 skipped/xfail | `46 passed in 12.28s` — 46 passed, 0 failed, 0 skipped, 0 xfail, 0 warnings, exit 0 | PASS |
| 3 | `bandit -r app/ -ll` | no unverified Medium/High | `No issues identified.` — Low/Medium/High = 0/0/0; 0 `#nosec` | PASS |
| 4 | `IT_DB_PATH=/tmp/it-uat/uat.db python -B -m uvicorn run:app --host 0.0.0.0 --port 40813` then `GET /api/health` | `200` `{"status":"ok"}` | `HTTP/1.1 200 OK` + `{"status":"ok"}` (transcript below) | PASS |
| 5 | `python -m pip_audit -r requirements.txt` (SEC-026) | zero known vulnerabilities | `No known vulnerabilities found` | PASS |

No `pytest.mark.skip` / `pytest.mark.xfail` / `pytest.skip` / `pytest.xfail` exists in `tests/` (grep returned no matches).

## 1. flake8 evidence

```
$ flake8 . --count --select=E9,F63,F7,F82
0
exit code: 0
```

## 2. pytest -v evidence (46 tests)

```
============================= test session starts ==============================
collecting ... collected 46 items
tests/test_auth_login.py::test_login_returns_token_and_user_shape PASSED [  2%]
tests/test_auth_login.py::test_login_email_is_case_insensitive PASSED    [  4%]
tests/test_auth_login.py::test_login_wrong_password_and_unknown_email_are_indistinguishable PASSED [  6%]
tests/test_auth_login.py::test_login_tokens_are_unique_per_session PASSED [  8%]
tests/test_auth_logout.py::test_logout_returns_204_and_invalidates_only_current_token PASSED [ 10%]
tests/test_auth_logout.py::test_logout_requires_authentication PASSED    [ 13%]
tests/test_auth_logout.py::test_logout_with_unknown_token_is_401 PASSED  [ 15%]
tests/test_auth_register.py::test_register_creates_user_with_lowercased_email PASSED [ 17%]
tests/test_auth_register.py::test_register_duplicate_email_is_case_insensitive_422 PASSED [ 19%]
tests/test_auth_register.py::test_register_rejects_invalid_email_format PASSED [ 21%]
tests/test_auth_register.py::test_register_rejects_out_of_range_fields PASSED [ 23%]
tests/test_auth_register.py::test_register_malformed_json_returns_400_validation_error PASSED [ 26%]
tests/test_boot_uvicorn.py::test_run_module_exposes_app PASSED           [ 28%]
tests/test_boot_uvicorn.py::test_uvicorn_boot_health_200 PASSED          [ 30%]
tests/test_health.py::test_health_returns_200_ok PASSED                  [ 32%]
tests/test_health.py::test_health_is_public PASSED                       [ 34%]
tests/test_health.py::test_health_returns_json_content_type PASSED       [ 36%]
tests/test_profile.py::test_get_me_returns_own_public_profile PASSED     [ 39%]
tests/test_profile.py::test_patch_me_updates_display_name PASSED         [ 41%]
tests/test_profile.py::test_patch_me_cannot_escalate_email_or_other_ids PASSED [ 43%]
tests/test_profile.py::test_me_endpoints_require_authentication PASSED   [ 45%]
tests/test_profile.py::test_patch_me_invalid_display_name_is_422 PASSED  [ 47%]
tests/test_profile.py::test_patch_me_does_not_modify_another_user PASSED [ 50%]
tests/test_profile.py::test_patch_me_requires_display_name_field PASSED  [ 52%]
tests/test_restart_persistence.py::test_data_survives_process_restart PASSED [ 54%]
tests/test_restart_persistence.py::test_logout_survives_process_restart PASSED [ 56%]
tests/test_security.py::test_password_hash_is_scrypt_encoded_with_unique_salt PASSED [ 58%]
tests/test_security.py::test_verify_password_rejects_corrupt_encoded_hash PASSED [ 60%]
tests/test_security.py::test_tokens_are_256_bit_urlsafe_and_hashed_in_db PASSED [ 63%]
tests/test_security.py::test_password_hash_is_never_returned_by_any_endpoint PASSED [ 65%]
tests/test_security.py::test_login_rate_limit_returns_429_after_burst PASSED [ 67%]
tests/test_security.py::test_rate_limit_resets_after_window PASSED       [ 69%]
tests/test_validation_envelope.py::test_unknown_endpoint_returns_404_envelope PASSED [ 71%]
tests/test_validation_envelope.py::test_unsupported_verb_returns_405_envelope PASSED [ 73%]
tests/test_validation_envelope.py::test_missing_bearer_token_is_401_unauthenticated PASSED [ 76%]
tests/test_validation_envelope.py::test_malformed_authorization_header_is_401 PASSED [ 78%]
tests/test_validation_envelope.py::test_logged_out_token_is_401 PASSED   [ 80%]
tests/test_validation_envelope.py::test_register_validation_matrix PASSED [ 82%]
tests/test_validation_envelope.py::test_register_boundary_values_succeed PASSED [ 84%]
tests/test_validation_envelope.py::test_password_whitespace_is_never_trimmed PASSED [ 86%]
tests/test_validation_envelope.py::test_non_object_json_body_is_422 PASSED [ 89%]
tests/test_validation_envelope.py::test_oversized_body_is_rejected PASSED [ 91%]
tests/test_validation_envelope.py::test_duplicate_email_response_is_stable_envelope PASSED [ 93%]
tests/test_validation_envelope.py::test_missing_required_fields_are_422 PASSED [ 95%]
tests/test_validation_envelope.py::test_malformed_json_on_login_is_400 PASSED [ 97%]
tests/test_validation_envelope.py::test_unhandled_exception_masks_details PASSED [100%]
============================= 46 passed in 12.28s ==============================
```

## 3. bandit evidence

```
$ bandit -r app/ -ll
Run started:2026-12-26 17:00:45.538704+00:00

Test results:
	No issues identified.

Code scanned:
	Total lines of code: 638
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

## 4. Live boot + UAT-01 manual transcript (real uvicorn, curl over HTTP)

```
### UAT-01 live smoke (uvicorn run:app, IT_DB_PATH=/tmp/it-uat/uat.db)

$ curl -i http://127.0.0.1:40813/api/health
HTTP/1.1 200 OK
date: Sat, 26 Dec 2026 16:58:57 GMT
server: uvicorn
content-length: 15
content-type: application/json
vary: Origin

{"status":"ok"}

$ curl -s -X POST http://127.0.0.1:40813/api/auth/register (201)
{"id":"f834fd73db5b4a5e98ba5a71d6467fd0","email":"ada@example.com","display_name":"Ada"}
[http 201]

$ duplicate register (422)
{"error":{"code":"VALIDATION_ERROR","message":"Request validation failed","details":[{"field":"email","reason":"is already registered"}]}}
[http 422]

$ login (200)
{"token":"sXEPSvTvFqZeXaY3M73uT5oFyJoHNEscaIOEmq7I3Ak","user":{"id":"f834fd73db5b4a5e98ba5a71d6467fd0","email":"ada@example.com","display_name":"Ada"}}

$ wrong password (401)
{"error":{"code":"AUTHENTICATION_FAILED","message":"Invalid email or password"}}
[http 401]
$ unknown email (401)
{"error":{"code":"AUTHENTICATION_FAILED","message":"Invalid email or password"}}
[http 401]
$ GET /api/me
{"id":"f834fd73db5b4a5e98ba5a71d6467fd0","email":"ada@example.com","display_name":"Ada"}
[http 200]
$ PATCH /api/me
{"id":"f834fd73db5b4a5e98ba5a71d6467fd0","email":"ada@example.com","display_name":"Ada Lovelace"}
[http 200]
$ GET /api/me (persisted)
{"id":"f834fd73db5b4a5e98ba5a71d6467fd0","email":"ada@example.com","display_name":"Ada Lovelace"}
[http 200]
$ logout
[http 204]
$ GET /api/me after logout (401)
{"error":{"code":"UNAUTHENTICATED","message":"Authentication required"}}
[http 401]
$ second login -> token_b
token_b=iIgDaz7iNLfmfYAtaJgTH0g2EgjysNs6suA4EJA9F-A

$ logout with token_a
[http 401]
$ /api/me with token_a (401 expected)
{"error":{"code":"UNAUTHENTICATED","message":"Authentication required"}}
[http 401]
$ /api/me with token_b (200 expected)
{"id":"f834fd73db5b4a5e98ba5a71d6467fd0","email":"ada@example.com","display_name":"Ada Lovelace"}
[http 200]
$ db session count after both logouts
1 sessions remain
```

## Per-AC automated proof

| AC | Proven by (tests/) |
|---|---|
| AC-1.1 | `test_auth_register.py::test_register_creates_user_with_lowercased_email`, `::test_register_duplicate_email_is_case_insensitive_422` (asserts `SELECT COUNT(*) FROM users == 1`), `test_validation_envelope.py::test_duplicate_email_response_is_stable_envelope` |
| AC-1.2 | `test_auth_login.py::test_login_returns_token_and_user_shape`, `::test_login_wrong_password_and_unknown_email_are_indistinguishable` (byte-identical 401 bodies), `test_login_tokens_are_unique_per_session` |
| AC-1.3 | `test_auth_logout.py::test_logout_returns_204_and_invalidates_only_current_token` (token_a → 401, token_b → 200), `test_logout_requires_authentication`, `test_logout_with_unknown_token_is_401` |
| AC-1.4 | `test_profile.py::test_get_me_returns_own_public_profile`, `::test_patch_me_updates_display_name` (re-read persistence), `::test_patch_me_cannot_escalate_email_or_other_ids`, `::test_patch_me_does_not_modify_another_user` (second user's profile intact), `::test_patch_me_invalid_display_name_is_422` |
| AC-7.1 (partial — health + validation) | `test_health.py` (3), `test_validation_envelope.py::test_register_validation_matrix`, `::test_register_boundary_values_succeed`, `::test_password_whitespace_is_never_trimmed`, `::test_non_object_json_body_is_422`, `::test_oversized_body_is_rejected`, `::test_missing_required_fields_are_422` |
| AC-7.2 (partial — error envelope) | `test_validation_envelope.py::test_unknown_endpoint_returns_404_envelope`, `::test_unsupported_verb_returns_405_envelope`, `::test_missing_bearer_token_is_401_unauthenticated`, `::test_logged_out_token_is_401`, `::test_unhandled_exception_masks_details` (forced 500 → generic `INTERNAL_ERROR`) |
| NFR-009 | `test_restart_persistence.py::test_data_survives_process_restart`, `::test_logout_survives_process_restart` |
| NFR-003 (boot) | `test_boot_uvicorn.py::test_uvicorn_boot_health_200` (real `uvicorn run:app` subprocess on free port) |
| SEC-001/002/003/004 | `test_security.py` (6 tests) |
