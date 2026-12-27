# TRACEABILITY-MATRIX.md — Slice 5 (Issue #9: static browser UI, AC-7.3, UAT-08 closure)

**Spec sources (never modified):** `01-AGENT-INPUT/02-REQUIREMENTS-AND-AC.md`,
`01-AGENT-INPUT/03-SECURITY-AND-NFR.md`, `01-AGENT-INPUT/04-TECHNICAL-CONSTRAINTS.md`,
`01-AGENT-INPUT/06-API-CONTRACT-REFERENCE.md`, `01-AGENT-INPUT/UAT-SCENARIOS.md`.

Status legend: **DONE** = implemented and verified in this PR; **LATER** = belongs to a later slice.

## Acceptance Criteria — Slice 5 (Issue #9)

| AC | Requirement (short) | Implementation | Automated proof | Manual/UAT proof | Status |
|---|---|---|---|---|---|
| **AC-7.3** | Responsive layout and keyboard-accessible primary workflows (FR-062): semantic HTML shell, accessible labels, operable at 375px and 1280px without horizontal overflow; safe DOM (`textContent`, no unsafe `innerHTML`); visible focus indicators; status/priority as text; loading/empty/success/error states; `GET /` serves the UI with `/api/*` unchanged | `static/index.html` (semantic landmarks, `<label for>` on every control, unique ids, `data-testid` hooks), `static/styles.css` (`:focus-visible` outline, `@media` breakpoints, `overflow-wrap: anywhere`, text status/priority), `static/app.js` (`textContent`/`createElement` only, `api()` bearer-token client, `formatApiError()` maps `{"error":{code,message}}`), `app/main.py` (`STATIC_DIR`, `app.mount("/static", StaticFiles(...))`, `GET /` → `FileResponse(index.html)`) | `tests/test_static_ui.py` (11 tests: root HTML shell, bundle assets, API reachability, unknown-path JSON envelope, accessible labels/unique ids, flow hooks, focus ring + responsive CSS, safe-DOM audit, expected API paths, end-to-end primary journey, inert script payload) | UAT-08 live probe: 39/39 checks (`evidence/uat-08-results.json`) — API legs + Playwright Chromium at 1280×720 and 375px, keyboard-only login → workspace → project → issue create/update → comment, focus ring, XSS payload inert, no horizontal overflow | **DONE** |
| **AC-7.1** (reaffirmed) | Enum/date validation and error envelope on all error paths | unchanged from Slices 1–4 (`app/errors.py`, `app/validation.py`) | `tests/test_validation_envelope.py`, `tests/test_static_ui.py::test_unknown_paths_keep_json_error_envelope` | UAT-08 API legs: 400 malformed JSON, 422 validation, 404 unknown API, 405 wrong verb, 500 generic envelope only | **DONE** |
| **AC-7.2** (reaffirmed) | `403`/`404`/`409`/`422` envelopes; no stack traces or secrets | unchanged (`app/errors.py`); UI maps `{"error":{code,message}}` without leaking internals | `tests/test_static_ui.py::test_unknown_paths_keep_json_error_envelope` | UAT-08 API legs + browser error-state leg (`AUTHENTICATION_FAILED` shown, no `Traceback`) | **DONE** |

## Security & NFR — Slice-5 scope

| ID | Requirement | Implementation / evidence | Proof | Status |
|---|---|---|---|---|
| SEC-021 | XSS-safe rendering in browser: `textContent`/escaping only, no unsafe `innerHTML` with user-controlled strings | `static/app.js` uses `document.createElement` + `textContent` exclusively; no `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`/`eval` anywhere | `tests/test_static_ui.py::test_app_js_uses_safe_dom_only`, `::test_script_payload_is_stored_as_inert_text`; UAT-08 browser leg "XSS payload rendered as inert text" | **DONE** |
| NFR-001 | Responsive layout at 375px and 1280px without horizontal overflow | `static/styles.css` (`@media` breakpoints, `overflow-wrap: anywhere`, fluid widths) | UAT-08 browser legs at 1280×720 and 375px (`scrollWidth <= innerWidth` on load and after full flow) | **DONE** |
| NFR-002 | Clear loading / empty / success / error states per workflow | `static/app.js` `setStatus`/`setError`/`makeEmpty` per section; `formatApiError` maps the API envelope | `tests/test_static_ui.py::test_primary_ui_journey_end_to_end`; UAT-08 browser legs (empty workspace/project states, login error state, API error envelope mapped) | **DONE** |
| NFR-003 | Keyboard-operable primary workflows with visible focus ring and accessible form labels | semantic `<label for>` on every input/select/textarea; native buttons/selects; `:focus-visible` outline in `static/styles.css` | `tests/test_static_ui.py::test_index_has_accessible_labels_and_unique_ids`, `::test_styles_have_focus_ring_and_responsive_breakpoints`; UAT-08 keyboard-only flow (Tab/Enter) at both viewports | **DONE** |
| NFR-007 | 100% suite pass | `tests/` | 170/170 in 162.00 s, 0 skipped/xfail | **DONE** |

## Out-of-scope ACs (later slices)

| AC group | Slice | Status |
|---|---|---|
| NFR-004 (benchmark dataset / performance certification) | post-MVP | **LATER** (explicitly out of scope for Issue #9) |

## UAT scenario → status

| Scenario | Scope | Status |
|---|---|---|
| UAT-01 (auth/profile) | Slice 1 | **PASS** — Slice 1 appendix |
| UAT-02 (workspaces, isolation, directory) | Slice 2 | **PASS** — Slice 2 appendix |
| UAT-03 (role changes, revocation, last-admin, AC-2.8 auto-unassign) | Slice 2 + Slice 4 | **PASS** — Slice 2 appendix + UAT-05 live step 6 |
| UAT-04 (projects lifecycle, archive read-only, dashboard exclusion) | Slice 3 | **PASS** — Slice 3 appendix |
| UAT-05 (issue CRUD, defaults, assignee validation, 16 transitions, deletion, AC-2.8) | Slice 4 | **PASS** — 31/31 checks (`evidence/uat-05-results.json`) |
| UAT-06 (immutable comments, append-only 16-action activity feed) | Slice 4 | **PASS** — 35/35 checks (`evidence/uat-06-results.json`) |
| UAT-07 (dashboard aggregation, UTC overdue consistency) | Slice 4 | **PASS** — 13/13 checks (`evidence/uat-07-results.json`) |
| UAT-08 (health, error envelope safety, responsive/keyboard UI) | **Slice 5 (this PR)** | **PASS** — live `uvicorn run:app`, 39/39 checks (`evidence/uat-08-results.json`): API legs + Playwright Chromium 1280×720 & 375px keyboard-only flow |

---

# Appendix — TRACEABILITY-MATRIX.md — Slice 4 (Issue #7: full issues domain, AC-2.8, comments & dashboard parity)

**Spec sources (never modified):** `01-AGENT-INPUT/02-REQUIREMENTS-AND-AC.md`,
`01-AGENT-INPUT/03-SECURITY-AND-NFR.md`, `01-AGENT-INPUT/06-API-CONTRACT-REFERENCE.md`,
`01-AGENT-INPUT/UAT-SCENARIOS.md`.

Status legend: **DONE** = implemented and verified in this PR; **LATER** = belongs to a later slice (explicitly out of scope for Issue #7).

## Acceptance Criteria — Slice 4 (Issue #7)

| AC | Requirement (short) | Implementation | Automated proof (`tests/test_issues_slice4.py`) | Manual/UAT proof | Status |
|---|---|---|---|---|---|
| **AC-2.8** | Removing a member sets `assignee_id = null` on every issue of that workspace assigned to them (other workspaces untouched); `MEMBER_REMOVED` + one `MEMBER_ISSUES_UNASSIGNED` per unassigned issue in the same transaction; removed member's next request → `404` | `app/routers/workspaces.py::delete_member` (calls `issues.unassign_member_issues` inside the write tx, then records one `MEMBER_ISSUES_UNASSIGNED` per returned id), `app/store/issues.py::unassign_member_issues` (`WHERE workspace_id = ? AND assignee_id = ? AND deleted = 0`) | `test_ac28_member_removal_unassigns_workspace_issues_and_audits`, `test_ac28_member_removal_skips_deleted_issues_and_other_assignees`, `test_ac28_member_removal_without_assigned_issues_emits_only_removed` | UAT-05 live step 6 (6a–6e): Alice `DELETE /members/{bob}` → `204`; Alpha issues unassigned; Beta issue untouched; `MEMBER_REMOVED` + `MEMBER_ISSUES_UNASSIGNED` recorded; Bob's next request → `404` | **DONE** |
| **AC-4.1** | `POST /{wid}/issues` with `{project_id, title}` → `201` with `type=BUG`, `status=OPEN`, `priority=MEDIUM`, `assignee_id=null`, `due_date=null`; `ISSUE_CREATED` | `app/routers/workspace_resources.py::create_issue`, `app/validation.py::parse_issue_create` (contract defaults; ignores client `status`/`workspace_id`/`id`/`deleted`), `app/store/issues.py::create_issue` | `test_ac41_create_issue_defaults_and_created_event`, `test_ac41_create_ignores_client_supplied_status_and_workspace` | UAT-05 live 1a/1b: `201`, defaults `BUG/OPEN/MEDIUM/null/null` | **DONE** |
| **AC-4.2** | `GET /{wid}/issues` returns only non-deleted issues of the workspace, zero rows from another workspace | `app/routers/workspace_resources.py::list_issues`, `app/store/issues.py::list_filtered` / `::count_filtered` (`WHERE i.workspace_id = ? AND i.deleted = 0 AND p.workspace_id = ?`) | `test_ac42_list_excludes_deleted_and_other_workspace_issues`, `test_slice4_cross_workspace_isolation` | UAT-05 live 5d: deleted issue absent from list; UAT-07 live 4a/4b: Beta list/dashboard isolated | **DONE** |
| **AC-4.3** | `PATCH /{wid}/issues/{iid}` persists `title`/`description`/`type`/`priority`; `updated_at` is current UTC ISO-8601 `Z` and strictly advances; activity recorded | `app/routers/workspace_resources.py::patch_issue`, `app/validation.py::parse_issue_patch` (whitelist; immutable `workspace_id`/`project_id`/`id`/`deleted` ignored), `app/store/issues.py::update_issue` (fixed-column `UPDATE`, `_advance_timestamp`) | `test_ac43_patch_persists_fields_and_advances_updated_at`, `test_ac43_patch_ignores_immutable_fields` | UAT-05 live 2a: `PATCH description/priority` → `200` | **DONE** |
| **AC-4.4** | Assignee must be a workspace member (`422` for outsider/unknown); assign succeeds `200`; `{"assignee_id": null}` clears `200` | `app/routers/workspace_resources.py::_validate_assignee` (membership lookup scoped to `{wid}`), `app/validation.py::parse_issue_patch` | `test_ac44_assignee_membership_validation_and_clearing` | UAT-05 live 2d/2e/2f: outsider → `422`; assign Bob → `200`; clear → `200 null` | **DONE** |
| **AC-4.5** | `DELETE /{wid}/issues/{iid}`: `MEMBER` → `403 FORBIDDEN`; `ADMIN` → `204` + `ISSUE_DELETED` | `app/routers/workspace_resources.py::delete_issue` (`require_workspace_admin` + `workspaces.require_admin` in-tx), `app/store/issues.py::soft_delete_issue` | `test_ac45_delete_issue_admin_only_and_audited` | UAT-05 live 5a/5b/5g: Bob `DELETE` → `403`; Alice `DELETE` → `204`; `ISSUE_DELETED` in activity | **DONE** |
| **AC-4.6** | Date-only `due_date`: `null`, past, today, future `YYYY-MM-DD` accepted; malformed timestamp/invalid calendar date → `422`; `null` never overdue | `app/validation.py::validate_due_date` (strict `YYYY-MM-DD` + real calendar date), `app/store/issues.py::dashboard_aggregates` / `_FILTER_WHERE` (`due_date IS NOT NULL AND due_date < ?`) | `test_ac46_due_date_matrix_and_malformed_rejection`, `test_ac46_null_due_date_never_overdue` | UAT-05 live 2b/2c: past/today/future/null → `200`; malformed → `422` | **DONE** |
| **AC-4.7** | `GET /{wid}/issues` filters `status`, `priority`, `assignee_id`, `overdue=true\|false`, `page`, `page_size`; envelope `{items, page, page_size, total_items, total_pages}` with no overlap across pages | `app/validation.py::parse_issue_filters` (empty → absent; invalid enum/bool → `422`), `app/store/issues.py::_FILTER_WHERE` / `_LIST_SQL` / `_COUNT_SQL` / `_filter_params` / `list_filtered` / `count_filtered`, `app/routers/workspace_resources.py::list_issues` | `test_ac47_filters_status_priority_assignee_and_overdue`, `test_ac47_filter_validation_errors`, `test_ac47_pagination_envelope_no_overlap` | UAT-05 live 4a–4e: status/priority/assignee/overdue filters + pagination envelope | **DONE** |
| **AC-4.8** | All 16 ordered status pairs among `OPEN`, `IN_PROGRESS`, `RESOLVED`, `CLOSED` succeed `200` (no state-machine graph); invalid status → `422` | `app/routers/workspace_resources.py::patch_issue` (no transition restriction), `app/validation.py::validate_enum` | `test_ac48_all_sixteen_status_transitions_succeed`, `test_ac48_invalid_status_is_422` | UAT-05 live 3a: all 16 transitions → `200` | **DONE** |
| **AC-4.9** | Patch event selection: status-only → `ISSUE_STATUS_CHANGED`; assignee-only set → `ISSUE_ASSIGNED`; assignee-only clear → `ISSUE_UNASSIGNED`; any other/multi-field → `ISSUE_UPDATED`; empty body → no event | `app/routers/workspace_resources.py::_issue_patch_action(changes)` + empty-patch early return in `patch_issue` | `test_ac49_patch_event_selection_matrix` | UAT-05 live 5h: `ISSUE_ASSIGNED`/`ISSUE_UNASSIGNED`/`ISSUE_STATUS_CHANGED`/`ISSUE_UPDATED` present | **DONE** |
| **AC-4.10** | Soft-deleted issue: `404` on detail, absent from list/dashboard, `404` on comment create **and** comment list, `ISSUE_DELETED` preserved in activity | `app/store/issues.py::soft_delete_issue` (`deleted = 1`), `app/store/issues.py::find_issue` (`deleted = 0`), `app/routers/workspace_resources.py::list_issue_comments` (`404` for unknown/deleted), `::create_issue_comment` (`404`), `::get_issue` (`404`) | `test_ac410_deleted_issue_is_absent_everywhere_but_activity`, `test_ac55_comment_archived_409_and_deleted_404` | UAT-05 live 5c–5g: detail `404`, absent from list/dashboard, comment `404`, `ISSUE_DELETED` preserved; UAT-06 live 1g/1h: comment create/list on deleted issue → `404` | **DONE** |
| **AC-5.1** | Comments on active non-deleted issues: `POST` → `201 {id, issue_id, author_id, body, created_at}`; paginated `GET`; immutable; deleted issue → `404`; archived project → `409` | `app/routers/workspace_resources.py::create_issue_comment` / `::list_issue_comments`, `app/store/issues.py::create_comment` / `list_comments` / `count_comments` / `to_comment_public`, `app/validation.py::parse_comment_create` | `test_ac51_comment_create_list_pagination_and_shape`, `test_ac51_comments_are_immutable_over_http`, `test_ac55_comment_archived_409_and_deleted_404` | UAT-06 live 1a–1j: 3 comments `201` with `author_id` + UTC `created_at`; pagination page 1/2; PATCH/DELETE/PUT rejected; deleted `404`; archived `409` (list `200`) | **DONE** |
| **AC-5.2** | Every mutation produces an `ActivityEvent` with `{id, workspace_id, actor_id, action, target_type, target_id, created_at}` in UTC ISO-8601 | `app/store/activity.py::record` called inside every `write_transaction`; `app/routers/workspace_resources.py` + `app/routers/workspaces.py` | `test_ac52_activity_feed_newest_first_and_all_sixteen_actions` | UAT-06 live 2a–2g: feed `200`, all 16 canonical actions present, complete shape, UTC `Z` timestamps, newest-first | **DONE** |
| **AC-5.3** | Activity feed immutable via HTTP: `POST`/`PUT`/`PATCH`/`DELETE` on `/activity` or event paths rejected `404`/`405`; history unchanged | no mutating route registered on `/activity`; `app/routers/workspace_resources.py::list_activity` is `GET`-only | `test_ac54_activity_has_no_mutation_verbs` | UAT-06 live 3a/3b/3c: POST/PUT/PATCH/DELETE `/activity` rejected; `/activity/{id}` → `404`; history unchanged | **DONE** |
| **AC-5.4** | Workspace-scoped newest-first paginated activity feed; non-member → `404 NOT_FOUND` | `app/routers/workspace_resources.py::list_activity` (`require_workspace_member`), `app/store/activity.py::list_for_workspace` (`ORDER BY created_at DESC, rowid DESC`) | `test_ac54_activity_feed_pagination_metadata`, `test_ac53_outsider_gets_404_on_activity` | UAT-06 live 2b/2b2/2h: pagination metadata + `page_size=20` envelope; outsider → `404` | **DONE** |
| **AC-5.5** | 100% of emitted `action` values belong to the 16 canonical strings | `app/store/activity.py` (canonical vocabulary), `app/db.py` schema CHECK on `activity_events.action` | `test_ac52_activity_feed_newest_first_and_all_sixteen_actions` (actions ⊆ canonical vocabulary), `test_slice4_issue_schema_check_rejects_invalid_enums` | UAT-06 live 2c/2d: all 16 canonical actions present; every action in vocabulary | **DONE** |
| **AC-6.1** | `GET /{wid}/dashboard` returns exact `status_totals` (4 keys) and `priority_totals` (4 keys) counting only non-deleted issues in non-archived projects | `app/store/issues.py::dashboard_aggregates` (`JOIN projects p … i.deleted = 0 AND p.archived = 0`), `app/routers/workspace_resources.py::get_dashboard` | `test_ac61_dashboard_totals_exclude_deleted_and_archived` | UAT-07 live 2a–2d: dashboard `200`, shape, exact `status_totals` / `priority_totals` | **DONE** |
| **AC-6.2** | Overdue = `due_date < today UTC` and status ∉ {RESOLVED, CLOSED}, not deleted, project not archived; today UTC / `null` / `RESOLVED` / `CLOSED` excluded | `app/store/issues.py::today_utc` (UTC calendar date), `::dashboard_aggregates` overdue predicate, `_FILTER_WHERE` overdue predicate | `test_ac62_utc_overdue_boundary_rule` | UAT-07 live 2e–2g: `overdue_count` counts only strictly-past open/in-progress issues; today/null/RESOLVED/CLOSED/deleted/archived excluded | **DONE** |
| **AC-6.3** | Dashboard aggregates are workspace-isolated (zero cross-tenant contamination) | `app/store/issues.py::dashboard_aggregates` (`WHERE i.workspace_id = ? AND p.workspace_id = ?`), `app/routers/workspace_resources.py::get_dashboard` (`require_workspace_member`) | `test_ac63_dashboard_workspace_isolation`, `test_slice4_cross_workspace_isolation` | UAT-07 live 4a/4b/5a: Beta dashboard isolated; Alpha unchanged by Beta; outsider → `404` | **DONE** |
| **AC-6.4** | `dashboard.overdue_issue_ids` set == `GET /{wid}/issues?overdue=true&page_size=100` ids (100%) | shared overdue predicate in `app/store/issues.py::_FILTER_WHERE` and `::dashboard_aggregates`; `app/validation.py::parse_issue_filters` (`overdue=true\|false`) | `test_ac64_dashboard_overdue_ids_match_overdue_filter` | UAT-07 live 3a/3b: `?overdue=true` matches dashboard ids; `overdue=true`/`false` partition all issues | **DONE** |

## Supporting routes delivered / completed in Slice 4

| Route | Behaviour in this slice | Implementation | Proof | Status |
|---|---|---|---|---|
| `GET /{wid}/issues` | `200` paginated non-deleted issues with `status`/`priority`/`assignee_id`/`overdue` filters; invalid filter → `422`; archived-project issues listed for unfiltered reads (AC-3.4) but excluded by the `overdue` predicate (AC-6.4) | `app/routers/workspace_resources.py::list_issues`, `app/validation.py::parse_issue_filters`, `app/store/issues.py::list_filtered` / `count_filtered` | `test_ac47_*`, `test_ac42_*`, `test_ac64_*` | **DONE** |
| `POST /{wid}/issues` | `201` with contract defaults; `409` archived project; `422` cross-workspace/unknown `project_id` or non-member assignee; `ISSUE_CREATED` | `::create_issue`, `validation.parse_issue_create` | `test_ac41_*`, `test_ac46_*` | **DONE** |
| `GET /{wid}/issues/{iid}` | `200`; `404` if absent, soft-deleted, or cross-workspace | `::get_issue`, `issues.find_issue` | `test_ac410_*`, `test_slice4_cross_workspace_isolation` | **DONE** |
| `PATCH /{wid}/issues/{iid}` | `200`; all 16 status transitions legal; `422` invalid enum/date/assignee; `409` archived project; event selection per AC-4.9; empty body → no-op, no event | `::patch_issue`, `::_issue_patch_action`, `issues.update_issue` | `test_ac43_*`, `test_ac44_*`, `test_ac48_*`, `test_ac49_*` | **DONE** |
| `DELETE /{wid}/issues/{iid}` | ADMIN only → `204` soft delete (`deleted=1`), `ISSUE_DELETED`; `403` MEMBER; `409` archived project | `::delete_issue`, `issues.soft_delete_issue` | `test_ac45_*`, `test_ac410_*` | **DONE** |
| `POST /{wid}/issues/{iid}/comments` | `201 Comment`; `404` deleted/unknown issue; `409` archived project; `422` empty/oversized body; `COMMENT_ADDED` | `::create_issue_comment`, `issues.create_comment` | `test_ac51_*`, `test_ac55_*` | **DONE** |
| `GET /{wid}/issues/{iid}/comments` | `200` paginated comments; **`404 NOT_FOUND` for unknown/deleted/cross-workspace issue** (Slice 3 debt tightened); archived project reads stay `200` | `::list_issue_comments`, `issues.list_comments` / `count_comments` | `test_ac51_*`, `test_ac55_*`, `test_ac410_*` | **DONE** |
| `GET /{wid}/dashboard` | `200 {status_totals, priority_totals, overdue_count, overdue_issue_ids}` over non-deleted issues in non-archived projects; overdue = `due_date < today UTC` and status ∉ {RESOLVED, CLOSED} | `::get_dashboard`, `issues.dashboard_aggregates` | `test_ac61_*`..`test_ac64_*` | **DONE** |
| `DELETE /{wid}/members/{userId}` | `204`; unassigns every non-deleted issue of `{wid}` assigned to the removed user; `MEMBER_REMOVED` + one `MEMBER_ISSUES_UNASSIGNED` per issue in the same tx; other workspaces untouched | `app/routers/workspaces.py::delete_member`, `issues.unassign_member_issues` | `test_ac28_*` | **DONE** |
| `GET /{wid}/activity` | `200` newest-first paginated feed; outsider `404`; no mutation verbs | `::list_activity`, `activity.list_for_workspace` | `test_ac52_*`, `test_ac53_*`, `test_ac54_*` | **DONE** |

## Security & NFR — Slice-4 scope

| ID | Requirement | Implementation / evidence | Proof | Status |
|---|---|---|---|---|
| SEC-011 | Membership verified on every read/write; zero cross-workspace rows in list/dashboard/activity | per-request `require_workspace_member`; `WHERE i.workspace_id = ? AND p.workspace_id = ?` in `_FILTER_WHERE` and `dashboard_aggregates` | `test_slice4_cross_workspace_isolation`, `test_ac63_dashboard_workspace_isolation` | **DONE** |
| SEC-012 | Client-supplied IDs verified against workspace hierarchy (`404` on tampering) | workspace-scoped `issues.find_issue`; cross-workspace issue id → `404` on detail/patch/delete/comments | `test_slice4_cross_workspace_isolation` | **DONE** |
| SEC-013 | Cross-workspace references rejected (`422`); mass assignment of `workspace_id`/`project_id`/`status`/`deleted` prevented | `_validate_assignee` → `422` for non-member; `parse_issue_create`/`parse_issue_patch` whitelist fields; `update_issue` fixed-column `UPDATE` | `test_ac41_create_ignores_client_supplied_status_and_workspace`, `test_ac43_patch_ignores_immutable_fields`, `test_ac44_assignee_membership_validation_and_clearing` | **DONE** |
| SEC-014 | Server-side role enforcement: `MEMBER` cannot delete issues (`403`) | `deps.require_workspace_admin` + `workspaces.require_admin` inside the write tx | `test_ac45_delete_issue_admin_only_and_audited` | **DONE** |
| SEC-022 | Parameterized SQL only; bandit clean | static `_FILTER_WHERE`/`_LIST_SQL`/`_COUNT_SQL` constants with `?` bindings (no string-built SQL); `SECURITY-AUDIT-REPORT.md` §1 (bandit 0 issues, 2173 LOC, 0 `#nosec`) | bandit run | **DONE** |
| SEC-030/031/032 | Canonical activity vocabulary; immutable feed; state + event atomic | `activity.record` inside `write_transaction` in every mutating route; no mutating `/activity` route; `MEMBER_ISSUES_UNASSIGNED` recorded in the same tx as the unassign | `test_ac52_*`, `test_ac54_*`, `test_ac28_*` | **DONE** |
| AC-7.2 | `403 FORBIDDEN` / `404 NOT_FOUND` / `409 CONFLICT` / `422 VALIDATION_ERROR` envelopes | `app/errors.py` helpers | assertions on `response.json()["error"]["code"]` across `test_issues_slice4.py` | **DONE** |
| NFR-007 | 100% suite pass | `tests/` | 159/159 in 139.61 s (46 + 52 + 29 + 32), 0 skipped/xfail | **DONE** |
| NFR-010 | UTC date semantics for overdue | `app/store/issues.py::today_utc()`; `due_date < today` (strict, date-only) | `test_ac62_utc_overdue_boundary_rule`, `test_ac64_*` | **DONE** |

## Out-of-scope ACs (later slices)

| AC group | Slice | Status |
|---|---|---|
| AC-7.3 (responsive/keyboard static browser UI, UAT-08) | Slice 7 | **LATER** (explicitly out of scope for Issue #7) |
| NFR-001/002/004 (performance/latency targets beyond existing habits) | Slice 6–7 | **LATER** |

## UAT scenario → status

| Scenario | Scope | Status |
|---|---|---|
| UAT-01 (auth/profile) | Slice 1 | **PASS** — Slice 1 appendix |
| UAT-02 (workspaces, isolation, directory) | Slice 2 | **PASS** — Slice 2 appendix |
| UAT-03 (role changes, revocation, last-admin, AC-2.8 auto-unassign) | Slice 2 + **Slice 4 (AC-2.8)** | **PASS** — Slice 2 appendix + UAT-05 live step 6 (6a–6e) |
| UAT-04 (projects lifecycle, archive read-only, dashboard exclusion) | Slice 3 | **PASS** — Slice 3 appendix |
| UAT-05 (issue CRUD, defaults, assignee validation, 16 transitions, deletion, AC-2.8) | **Slice 4 (this PR)** | **PASS** — live `uvicorn run:app`, 31/31 checks (`evidence/uat-05-results.json`) |
| UAT-06 (immutable comments, append-only 16-action activity feed) | **Slice 4 (this PR)** | **PASS** — live `uvicorn run:app`, 35/35 checks (`evidence/uat-06-results.json`) |
| UAT-07 (dashboard aggregation, UTC overdue consistency) | **Slice 4 (this PR)** | **PASS** — live `uvicorn run:app`, 13/13 checks (`evidence/uat-07-results.json`) |
| UAT-08 (health, error envelope safety, responsive/keyboard UI) | Slice 7 (UI part) | **LATER** — AC-7.3 out of scope for Issue #7 |

---

# Appendix — TRACEABILITY-MATRIX.md — Slice 3 (Issue #5: projects lifecycle, archive rules, dashboard)

**Spec sources (never modified):** `01-AGENT-INPUT/02-REQUIREMENTS-AND-AC.md`,
`01-AGENT-INPUT/03-SECURITY-AND-NFR.md`, `01-AGENT-INPUT/06-API-CONTRACT-REFERENCE.md`,
`01-AGENT-INPUT/UAT-SCENARIOS.md`.

Status legend: **DONE** = implemented and verified in this PR; **LATER** = belongs to a later slice (explicitly out of scope for Issue #5).

## Acceptance Criteria — Slice 3 (Issue #5)

| AC | Requirement (short) | Implementation | Automated proof (`tests/test_projects_slice3.py`) | Manual/UAT proof | Status |
|---|---|---|---|---|---|
| **AC-3.1** | `GET /{wid}/projects` and `GET /{wid}/projects/{pid}` return active **and** archived projects with the correct boolean `archived` flag | `app/routers/workspace_resources.py::list_projects` / `::get_project`, `app/store/projects.py::list_for_workspace` (no `archived` filter), `::to_public` (`bool(row["archived"])`) | `test_ac31_create_project_returns_contract_shape`, `test_ac31_list_and_detail_include_archived_projects`, `test_ac31_whitespace_description_normalizes_to_null` | UAT-04 live: after archive, `GET /projects` still lists `P1` with `archived: true`; `GET /projects/{pid}` → `200` `archived: true` | **DONE** |
| **AC-3.2** | Any member may create a project; `workspace_id` is bound to the URL workspace (spoofed body value ignored); created with `archived: false`; `PROJECT_CREATED` recorded | `app/routers/workspace_resources.py::create_project` (path `wid` only), `app/validation.py::parse_project_create` (ignores `workspace_id`/`id`/`archived`), `app/store/projects.py::create_project` (`archived=0`), `activity.record(PROJECT_CREATED)` in same tx | `test_ac32_member_creates_project_bound_to_url_workspace`, `test_ac32_spoofed_workspace_id_in_create_body_is_ignored`, `test_ac32_spoofed_workspace_id_in_patch_is_ignored`, `test_ac32_create_emits_project_created_activity`, `test_ac32_project_name_validation` | UAT-04 live: MEMBER Bob `POST /projects {"name":"P1","workspace_id":"<other ws>"}` → `201` with `workspace_id == Alpha`; `archived: false`; activity `PROJECT_CREATED project <pid>` | **DONE** |
| **AC-3.3** | Only `ADMIN` may `PATCH` project `name`/`description`/`archived`; `MEMBER` → `403 FORBIDDEN`; events `PROJECT_UPDATED`, `PROJECT_ARCHIVED` | `app/routers/workspace_resources.py::patch_project` (`require_workspace_admin` + `workspaces.require_admin` in-tx), `app/validation.py::parse_project_patch`, `app/store/projects.py::update_project` (fixed-column `UPDATE`; `workspace_id` never set), event selection in route | `test_ac33_member_cannot_patch_project_name_or_description`, `test_ac33_member_cannot_archive_project`, `test_ac33_admin_patch_emits_project_updated_and_archived`, `test_ac33_patch_non_existent_project_is_404`, `test_ac33_patch_archived_must_be_boolean`, `test_ac33_cross_workspace_project_patch_is_404` | UAT-04 live: Bob `PATCH {"name":"Hijack"}` → `403 FORBIDDEN`; Bob `PATCH {"archived":true}` → `403 FORBIDDEN`; Alice `PATCH` metadata → `200` + `PROJECT_UPDATED`; Alice archive → `200` + `PROJECT_ARCHIVED` | **DONE** |
| **AC-3.4** | Archived project: all reads still `200`; every issue/comment **write** → `409 CONFLICT` (create issue, patch issue, delete issue, create comment) | `app/routers/workspace_resources.py::_require_project_writable` / `::_require_issue_writable` (checked before any mutation, inside the write tx), `GET` routes never call them | `test_ac34_archived_project_reads_return_200`, `test_ac34_all_issue_and_comment_writes_conflict_when_archived`, `test_ac34_conflict_write_leaves_no_activity_event`, `test_ac34_issue_in_active_project_still_writable` | UAT-04 live: reads (projects list/detail, issues list/detail, comments) all `200`; `POST /issues`, `PATCH /issues/{iid}`, `DELETE /issues/{iid}`, `POST /comments` all `409 {"code":"CONFLICT","message":"Project is archived; all writes are rejected"}` | **DONE** |
| **AC-3.5** | Only `ADMIN` may unarchive (`archived: false`); `MEMBER` → `403 FORBIDDEN`; `PROJECT_UNARCHIVED` recorded; writes resume | `app/routers/workspace_resources.py::patch_project` (admin gate) + `PROJECT_UNARCHIVED` event on `archived: true → false` | `test_ac35_member_unarchive_is_403_and_admin_unarchive_restores_writes`, `test_ac35_archive_unarchive_is_idempotent_without_duplicate_events` | UAT-04 live: Bob unarchive → `403`; Alice unarchive → `200 archived:false`; next `PATCH /issues/{iid}` → `200`; activity includes `PROJECT_UNARCHIVED` | **DONE** |
| **AC-3.6** | Issues in archived projects are excluded from `status_totals`, `priority_totals`, `overdue_count`, `overdue_issue_ids` on `GET /{wid}/dashboard` | `app/store/issues.py::dashboard_aggregates` (`JOIN projects p … p.archived = 0`), `app/routers/workspace_resources.py::get_dashboard` | `test_ac36_archived_project_issues_excluded_from_dashboard`, `test_ac36_dashboard_shape_and_empty_workspace`, `test_ac36_overdue_rule_excludes_future_today_and_resolved` | UAT-04 live: overdue issue in archived project → dashboard `overdue_count: 0`, `status_totals.OPEN: 0`; after unarchive → `overdue_count: 1`, `overdue_issue_ids: [iid]` | **DONE** |

## Supporting routes delivered for AC-3.4 / AC-3.6

| Route | Behaviour in this slice | Implementation | Proof | Status |
|---|---|---|---|---|
| `GET /{wid}/projects` | `200 {"items":[Project…]}` incl. archived (member) | `app/routers/workspace_resources.py::list_projects` | `test_ac31_list_and_detail_include_archived_projects` | **DONE** |
| `POST /{wid}/projects` | `201 Project` (member), `PROJECT_CREATED` | `::create_project` | `test_ac32_*` | **DONE** |
| `GET /{wid}/projects/{pid}` | `200 Project` (member), `404` cross-workspace | `::get_project` | `test_ac31_*`, `test_ac32_spoofed_workspace_id_in_patch_is_ignored` | **DONE** |
| `PATCH /{wid}/projects/{pid}` | ADMIN only (`403` MEMBER); `PROJECT_UPDATED` / `PROJECT_ARCHIVED` / `PROJECT_UNARCHIVED` | `::patch_project` | `test_ac33_*`, `test_ac35_*` | **DONE** |
| `GET /{wid}/issues` | `200` paginated non-deleted issues of the workspace (member; includes issues of archived projects) | `::list_issues`, `app/store/issues.py::list_for_workspace` | `test_ac34_archived_project_reads_return_200` | **DONE (minimal — filters are Slice 4)** |
| `POST /{wid}/issues` | `201 Issue` with contract defaults (`BUG`/`OPEN`/`MEDIUM`), `409` archived project, `422` cross-workspace/unknown `project_id` or non-member assignee, `ISSUE_CREATED` | `::create_issue`, `validation.parse_issue_create` | `test_issue_defaults_and_comment_roundtrip`, `test_issue_create_rejects_invalid_assignee_and_project`, `test_ac34_*` | **DONE (minimal — AC-4.1 defaults only)** |
| `GET /{wid}/issues/{iid}` | `200 Issue`; `404` if absent or soft-deleted | `::get_issue` | `test_issue_delete_is_admin_only_and_deleted_issue_is_404` | **DONE** |
| `PATCH /{wid}/issues/{iid}` | `200 Issue`; `409` archived project; event `ISSUE_STATUS_CHANGED` / `ISSUE_ASSIGNED` / `ISSUE_UNASSIGNED` / `ISSUE_UPDATED` | `::patch_issue`, `::_issue_patch_action` | `test_ac35_*`, `test_ac36_overdue_*`, `test_activity_covers_all_project_lifecycle_actions_and_vocabulary` | **DONE (minimal — transition matrix/filters are Slice 4)** |
| `DELETE /{wid}/issues/{iid}` | ADMIN only → `204` soft delete (`deleted=1`), `ISSUE_DELETED`; `409` archived project; `403` MEMBER | `::delete_issue`, `app/store/issues.py::soft_delete` | `test_issue_delete_is_admin_only_and_deleted_issue_is_404`, `test_ac34_all_issue_and_comment_writes_conflict_when_archived` | **DONE** |
| `POST /{wid}/issues/{iid}/comments` | `201 Comment {id, issue_id, author_id, body, created_at}`; `409` archived project; `404` deleted/absent issue; `COMMENT_ADDED` | `::create_comment`, `app/store/issues.py::create_comment` | `test_issue_defaults_and_comment_roundtrip`, `test_ac34_*` | **DONE (minimal — immutable-comment depth is Slice 4/5)** |
| `GET /{wid}/issues/{iid}/comments` | `200` paginated comments of the issue (member); `200` empty envelope for an unknown issue id (preserves Slice 2 stub assertion) | `::list_issue_comments`, `app/store/issues.py::list_comments` | `test_issue_defaults_and_comment_roundtrip` | **DONE (minimal — deleted-issue `404` lands in Slice 4)** |
| `GET /{wid}/dashboard` | `200 {status_totals, priority_totals, overdue_count, overdue_issue_ids}` computed over non-deleted issues in **non-archived** projects; overdue = `due_date < today UTC` and status ∉ {RESOLVED, CLOSED} | `::get_dashboard`, `app/store/issues.py::dashboard_aggregates` | `test_ac36_*` | **DONE (per AC-3.6; full AC-6.x criteria are Slice 6)** |

## Security & NFR — Slice-3 scope

| ID | Requirement | Implementation / evidence | Proof | Status |
|---|---|---|---|---|
| SEC-011 | Membership verified on every read/write; zero cross-workspace rows in list/dashboard/activity | per-request `require_workspace_member`; `WHERE workspace_id = ?` in every Slice 3 query (incl. `JOIN projects p ON p.workspace_id = i.workspace_id`) | `test_cross_workspace_isolation_and_outsider_404` | **DONE** |
| SEC-012 | Client-supplied IDs verified against workspace hierarchy (`404` on tampering) | workspace-scoped `projects.find_project` / `issues.find_issue` | `test_ac33_cross_workspace_project_patch_is_404`, `test_cross_workspace_isolation_and_outsider_404` | **DONE** |
| SEC-013 | Cross-workspace references rejected (`422`); mass assignment of `workspace_id`/`archived`/`status` prevented | `_require_project_writable` → `422` for a `project_id` not in `{wid}`; `_validate_assignee` → `422` for a non-member assignee; parsers whitelist fields | `test_ac32_spoofed_workspace_id_in_create_body_is_ignored`, `test_ac32_spoofed_workspace_id_in_patch_is_ignored`, `test_issue_create_rejects_invalid_assignee_and_project` | **DONE** |
| SEC-014 | Server-side role enforcement: `MEMBER` cannot edit/archive/unarchive projects or delete issues (`403`) | `deps.require_workspace_admin` + `workspaces.require_admin` inside the write tx | `test_ac33_member_cannot_patch_project_name_or_description`, `test_ac33_member_cannot_archive_project`, `test_ac35_member_unarchive_is_403_and_admin_unarchive_restores_writes`, `test_issue_delete_is_admin_only_and_deleted_issue_is_404` | **DONE** |
| SEC-022 | Parameterized SQL only; bandit clean | `?` bindings throughout `app/store/projects.py` / `app/store/issues.py`; literal column lists (no f-string SQL) | `SECURITY-AUDIT-REPORT.md` §1 (bandit 0 issues) | **DONE** |
| SEC-030/031/032 | Canonical activity vocabulary; immutable feed; state + event atomic | `activity.record(conn, …)` inside `write_transaction` in every mutating route; no new mutating `/activity` route | `test_activity_covers_all_project_lifecycle_actions_and_vocabulary`, `test_ac34_conflict_write_leaves_no_activity_event` | **DONE** |
| AC-7.2 | `403 FORBIDDEN` / `409 CONFLICT` / `422 VALIDATION_ERROR` envelopes | `app/errors.py::forbidden_error`, `::conflict_error`, `::validation_error` | assertions on `response.json()["error"]["code"]` in `test_ac33/34/35` | **DONE** |
| NFR-007 | 100% suite pass | `tests/` | 127/127 in 89.81 s (46 + 52 + 29) | **DONE** |
| NFR-010 | UTC date semantics for overdue | `app/store/issues.py::today_utc()`; `due_date < today` (strict, date-only) | `test_ac36_overdue_rule_excludes_future_today_and_resolved` | **DONE** |

## Out-of-scope ACs (later slices)

| AC group | Slice | Status |
|---|---|---|
| AC-2.8 (member removal auto-unassign + `MEMBER_ISSUES_UNASSIGNED`) | Slice 4 (issues) | **LATER (still deferred per Issue #5)** |
| AC-4.1..4.10 (issue filters, 16-transition matrix, deletion-rule depth, per-field event selection breadth) | Slice 4 | **LATER** (only the AC-4.1 defaults + event selection needed by AC-3.4/3.6 are live) |
| AC-5.1..5.5 (full comments immutability & activity depth) | Slice 4/5 | **LATER** (only `COMMENT_ADDED` + comment create/list for AC-3.4 are live) |
| AC-6.1..6.4 (activity completeness, dashboard criteria beyond AC-3.6) | Slice 6 | **LATER** (dashboard aggregates here serve AC-3.6) |
| AC-7.3 (responsive/keyboard UI) | Slice 7 | **LATER** |
| NFR-001/002/004 | Slice 6–7 | **LATER** |

## UAT scenario → status

| Scenario | Scope | Status |
|---|---|---|
| UAT-01 (auth/profile) | Slice 1 | **PASS** — Slice 1 appendix |
| UAT-02 (workspaces, isolation, directory) | Slice 2 | **PASS** — Slice 2 appendix |
| UAT-03 (role changes, revocation, last-admin) | Slice 2 (sans AC-2.8) | **PASS** — Slice 2 appendix |
| UAT-04 (projects lifecycle, archive read-only, dashboard exclusion) | **Slice 3 (this PR)** | **PASS** — live `uvicorn run:app`, 24/24 checks (`evidence/uat-04-results.json`) |
| UAT-05..UAT-08 (issues, comments, activity, dashboard, UI) | Slices 4–7 | **LATER** |

---

# Appendix — TRACEABILITY-MATRIX.md — Slice 2 (Issue #3: workspaces & membership)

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
