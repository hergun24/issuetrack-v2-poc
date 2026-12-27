# KNOWN-LIMITATIONS.md — Slice 5 (Issue #9: static browser UI, AC-7.3, UAT-08 closure)

Transparent list of what this slice does **not** do, and accepted trade-offs. None of these weaken any Issue #9 AC; they are scoped-out features or POC-scale simplifications recorded for later work.

## Reconciliation of Slice 4 limitations (closed in this PR)

| Slice 4 limitation | Status in Slice 5 |
|---|---|
| **Static browser UI (AC-7.3, UAT-08)** deferred — "not in this slice; the orchestrator Playwright suite may `test.skip` UI until `static/` ships" | **CLOSED** — `static/index.html`, `static/app.js`, `static/styles.css` ship and are mounted by FastAPI (`GET /` → `index.html`, `/static/*` assets). AC-7.3 primary workflows (login, workspace selection, project creation, issue create/update, comment) are keyboard-operable at 375px and 1280px with visible focus rings, accessible labels, text status/priority, and loading/empty/success/error states. Proven by `tests/test_static_ui.py` (11 tests) and UAT-08 live probe 39/39 (`evidence/uat-08-results.json`). |

## Functional scope (explicitly out of scope for Issue #9)

- **NFR-004 benchmark dataset / performance certification** — not in this slice.
- **Heavy SPA toolchain (Vite/Webpack)** — deliberately not used; the UI is the plain static trio per `04-TECHNICAL-CONSTRAINTS.md`.
- **New REST endpoints or contract changes** — none; `/api/*` is unchanged.

## Technical trade-offs (accepted for POC scale)

| # | Limitation | Why accepted | Follow-up |
|---|---|---|---|
| 1 | The UI is a single-page static shell with no client-side router; all state lives in memory plus the bearer token in `localStorage`. | AC-7.3 requires the primary workflows, not deep-linkable URLs. | Add hash routing if deep links are ever required. |
| 2 | The session token is persisted in `localStorage` (per the issue's "persist session token client-side per existing auth contract"). | The auth contract is an opaque bearer token; no cookie/session store exists. | Move to an HttpOnly cookie if the contract gains one. |
| 3 | The UI does not expose every API capability (e.g. member management, activity feed, dashboard, issue delete, filters/pagination). | AC-7.3 enumerates the primary workflows only; the API remains the full surface. | Add UI panels if a later slice requires them. |
| 4 | Playwright is **not** added to `requirements.txt`; browser proof is produced by `scripts/uat08_probe.py` (which degrades gracefully if Playwright is unavailable) rather than a pinned pytest browser suite. | The issue allows either pinned Playwright or a probe script; keeping `requirements.txt` unchanged avoids re-pinning the whole stack. | Pin Playwright in `requirements.txt` if browser tests must run in CI. |
| 5 | Unknown non-API paths return the JSON `404 NOT_FOUND` envelope (no SPA fallback to `index.html`). | The issue requires that unknown non-API paths "should not break JSON clients"; a JSON envelope is the safest behaviour and keeps `/api/*` semantics uniform. | Add a document-navigation-only fallback if a client-side router is introduced. |

## Environmental note

- All Slice 5 gate results were produced with the same pinned set as Slices 1–4 (`requirements.txt` unchanged). The live UAT-08 probe ran a real `uvicorn run:app` on port 8141 against an isolated `IT_DB_PATH=/tmp/uat08-issuetrack.db`, plus a second throwaway app on port 8142 to exercise the generic `500` handler. Browser legs used Playwright Chromium (1.55.0, browsers at `/opt/playwright-browsers`) at 1280×720 and 375×720.

---

# Appendix — KNOWN-LIMITATIONS.md — Slice 4 (Issue #7: full issues domain, AC-2.8, comments & dashboard parity)

Transparent list of what this slice does **not** do, and accepted trade-offs. None of these weaken any Issue #7 AC; they are scoped-out features or POC-scale simplifications recorded for later slices.

## Reconciliation of Slice 3 limitations (closed in this PR)

| Slice 3 limitation | Status in Slice 4 |
|---|---|
| **AC-2.8** deferred (member removal only recorded `MEMBER_REMOVED`) | **CLOSED** — `DELETE /{wid}/members/{userId}` now unassigns every non-deleted issue of `{wid}` assigned to the removed user and records `MEMBER_REMOVED` + one `MEMBER_ISSUES_UNASSIGNED` per issue in the same transaction (`app/routers/workspaces.py::delete_member`, `app/store/issues.py::unassign_member_issues`). Proven by `test_ac28_*` and UAT-05 step 6. |
| Limitation 1 — `GET /{wid}/issues/{iid}/comments` returned `200` + empty envelope for an unknown issue id | **CLOSED** — unknown, cross-workspace, or soft-deleted issue ids now return `404 NOT_FOUND` (AC-4.10, AC-5.1). The Slice 2 stub assertion `tests/test_workspaces.py::test_stub_routes_return_empty_envelopes_for_members` was reconciled to assert `404 NOT_FOUND` for the comments route (contract-demanded; no other assertion weakened). |
| Limitation 2 — `PATCH /issues/{iid}` had no transition matrix / event-selection depth | **CLOSED** — all 16 ordered status pairs succeed (AC-4.8); event selection is `ISSUE_STATUS_CHANGED` / `ISSUE_ASSIGNED` / `ISSUE_UNASSIGNED` / `ISSUE_UPDATED` (AC-4.9); empty body is a no-op with no event. |
| Slice 3 "Slice 4 full issues domain" deferral (filters, 16 transitions, comment pagination, deleted-issue 404) | **CLOSED** — `?status=`, `?priority=`, `?assignee_id=`, `?overdue=true\|false`, `page`/`page_size` filters (AC-4.7); comment pagination (AC-5.1); deleted-issue `404` on detail/comment create/comment list (AC-4.10). |
| Slice 3 "AC-5.2/5.5 depth" deferral (complete 16-action matrix) | **CLOSED** — all 16 canonical actions are emitted and asserted (`test_ac52_activity_feed_newest_first_and_all_sixteen_actions`, UAT-06 2c/2d). |
| Slice 3 "AC-6.x beyond AC-3.6" deferral | **CLOSED for AC-6.1..6.4** — exact `status_totals`/`priority_totals`, UTC overdue boundary, workspace isolation, and `?overdue=true` ↔ `overdue_issue_ids` parity are proven (`test_ac61_*`..`test_ac64_*`, UAT-07). |

## Functional scope (explicitly out of scope for Issue #7)

- **Static browser UI (AC-7.3, UAT-08)** — not in this slice; the orchestrator Playwright suite may `test.skip` UI until `static/` ships.
- **Performance NFR beyond existing latency habits** — no new latency targets are asserted in this slice.

## Technical trade-offs (accepted for POC scale)

| # | Limitation | Why accepted | Follow-up |
|---|---|---|---|
| 1 | `GET /{wid}/issues` orders by `created_at ASC, rowid ASC`; the contract does not specify an issue-list ordering, so the order is deterministic but not configurable. | AC-4.7 only requires the exact matching subset and non-overlapping pages. | Add an ordering parameter only if the contract gains one. |
| 2 | `overdue_issue_ids` are ordered by `id ASC` (deterministic, not chronological). | AC-6.2/6.4 require the set, not an order. | Implement ordering if the contract adds one. |
| 3 | `?overdue=false` is the exact complement of the overdue predicate **within non-deleted issues of the workspace**; issues in archived projects are never overdue, so they appear under `overdue=false`. | Matches the AC-6.4 definition (overdue excludes archived projects) and keeps `overdue=true` ∪ `overdue=false` a partition of the workspace's non-deleted issues. | None — documented behaviour. |
| 4 | `updated_at` is bumped by one second when two writes land in the same wall-clock second (`_advance_timestamp`), so `updated_at` can be up to 1 s ahead of the real clock under rapid successive writes. | `db.utc_now()` has second precision; AC-4.3 requires `updated_at` to advance, and sleeping would slow the suite. | Switch to millisecond precision if the contract ever requires it. |
| 5 | `MEMBER_ISSUES_UNASSIGNED` is emitted only for **non-deleted** issues assigned to the removed member; soft-deleted issues are skipped. | A deleted issue is absent from every read surface (AC-4.10), so unassigning it would produce an event for an invisible target. | None — documented behaviour. |
| 6 | `PATCH /{wid}/issues/{iid}` with an empty body returns `200` with the unchanged issue and emits no event. | AC-4.9 defines event selection for actual changes; an empty patch is a no-op. | None — documented behaviour. |
| 7 | `COMMENT_BODY_MIN = 1` — a comment of a single whitespace character is rejected as empty after trim (`422`); a single non-whitespace character is valid. | Mirrors the `ISSUE_TITLE_MIN = 1` convention. | None — documented behaviour. |
| 8 | Comments have no update/delete endpoints (immutable by construction); `PATCH`/`PUT`/`DELETE` on a comment path return `404`. | AC-5.1 requires immutability; the contract defines no comment mutation route. | None — documented behaviour. |

## Environmental note

- All Slice 4 gate results were produced with the same pinned set as Slices 1–3 (`requirements.txt` unchanged). The live UAT-05/06/07 probes each ran a real `uvicorn run:app` on ports 8138/8139/8140 against isolated `IT_DB_PATH` files (`/tmp/uat05-issuetrack.db`, `/tmp/uat06-issuetrack.db`, `/tmp/uat07-issuetrack.db`).

---

# Appendix — KNOWN-LIMITATIONS.md — Slice 3 (Issue #5: projects lifecycle, archive rules, dashboard)

Transparent list of what this slice does **not** do, and accepted trade-offs. None of these weaken any Issue #5 AC; they are scoped-out features or POC-scale simplifications recorded for later slices.

## Functional scope (explicitly out of scope for Issue #5)

- **AC-2.8** (member removal auto-unassigns workspace issues + `MEMBER_ISSUES_UNASSIGNED` events) remains **deferred** per the issue. `DELETE /api/workspaces/{wid}/members/{userId}` still only records `MEMBER_REMOVED`. The unassign-on-removal behaviour lands with the full issues domain in Slice 4.
- **Slice 4 full issues domain**: list filters (`?status=`, `?priority=`, `?assignee_id=`, `?overdue=`), the 16-pair unrestricted status-transition matrix, comment-paginated depth, and the deleted-issue `404`-on-comment-read rule (AC-4.x / AC-5.1). This slice ships the minimal create/patch/delete/get + comment create/get surface needed for AC-3.4/3.6.
- **Deleted-issue read behaviour.** A soft-deleted issue is hidden from list, dashboard, and detail `GET /issues/{iid}` (`404`); however `GET /issues/{iid}/comments` on an *unknown* issue id currently returns `200` with an empty envelope (preserving the Slice 2 stub assertion `test_stub_routes_return_empty_envelopes_for_members`). The record `404` for deleted-issue comment reads lands in Slice 4; the current behaviour is documented below as Limitation 1.
- **AC-5.2/5.5 depth** — every mutation in this slice does emit a canonical event, but the complete activity matrix across all 16 actions (e.g. `MEMBER_ISSUES_UNASSIGNED`) needs AC-2.8 + Slice 4.
- **AC-6.x beyond AC-3.6** — the dashboard computes the four aggregates from the AC-3.6/AC-6.1 shape; the full dashboard criteria (performance, criteria combinations) are Slice 6.
- Static browser UI (AC-7.3) is not in this slice.

## Technical trade-offs (accepted for POC scale)

| # | Limitation | Why accepted | Follow-up |
|---|---|---|---|
| 1 | `GET /{wid}/issues/{iid}/comments` returns `200` + empty envelope when the issue id is unknown (not `404`). | Preserves the Slice 2 test `test_stub_routes_return_empty_envelopes_for_members` (`items == []` on an arbitrary id), which the constraint "never delete/skip existing tests" forbids weakening. | Slice 4 will tighten to `404` for deleted/unknown issues once the full issues domain lands (AC-5.1). |
| 2 | `PATCH /{wid}/issues/{iid}` accepts every enum value for `status` (no transition matrix), and `type`/`priority`/`title`/`description`/`assignee_id`/`due_date` are the only mutable fields. | AC-4.8 (16 unrestricted transitions) and the full field/event-selection matrix belong to Slice 4; this slice only needs enough to prove archive `409` (AC-3.4) and status changes affecting the dashboard. | Add the 16-transition matrix + `ISSUE_ASSIGNED`/`ISSUE_UNASSIGNED`/`ISSUE_UPDATED` depth in Slice 4 (the event-selection helper `::_issue_patch_action` already emits them). |
| 3 | Dashboard excludes issues only via `JOIN projects p WHERE p.archived = 0`; a deleted **project** would still be reachable if the contract ever allowed project deletion (it does not — projects have no DELETE endpoint in this slice). | No project deletion exists; archived is the only read-hiding state. | Revisit if a project DELETE is ever added. |
| 4 | `overdue_issue_ids` are ordered by `id ASC` (deterministic but not chronological). | The AC only requires the set; order is unspecified. NFR-010 UTC date rule is applied via `today_utc()`. | If the contract gains an ordering rule, implement it. |
| 5 | `GET /{wid}/projects` and `GET /{wid}/issues` are not paginated beyond the issues envelope; the projects list is flat `{items: [...]}` per the Slice 3 contract. | The contract specifies a flat project list; issues use the existing `build_pagination_envelope`. | Add pagination only if the contract changes. |
| 6 | `COMMENT_BODY_MIN = 1` — a comment of a single whitespace character is rejected as empty after trim (`422`); a single non-whitespace character is valid. | Mirrors the `ISSUE_TITLE_MIN = 1` convention. | None — documented behaviour. |

## Environmental note

- All Slice 3 gate results were produced with the same pinned set as Slices 1–2 (`requirements.txt` unchanged). The live UAT-04 probe ran a real `uvicorn run:app` on port 8137 against an isolated `IT_DB_PATH=/tmp/uat04-issuetrack.db`.

---

# Appendix — KNOWN-LIMITATIONS.md — Slice 2 (Issue #3: workspaces & membership)

Transparent list of what this slice does **not** do, and accepted trade-offs. None of these weaken any Issue #3 AC; they are scoped-out features or POC-scale simplifications recorded for later slices.

## Functional scope (explicitly out of scope for Issue #3)

- **AC-2.8** (member removal auto-unassigns workspace issues + `MEMBER_ISSUES_UNASSIGNED` events) is **not implemented** — there is no issues domain yet. `DELETE /api/workspaces/{wid}/members/{userId}` currently just removes the membership and records `MEMBER_REMOVED`. When the issues slice lands, removal must additionally set `assignee_id = NULL` on that workspace's issues and emit the unassign events in the same transaction.
- Projects (AC-3.x), issues (AC-4.x), comments (AC-5.x), dashboard metrics (AC-6.x) are **not implemented**. Only member-only `GET` stubs exist (`.../projects` → `{items:[]}`, `.../issues` → paginated empty, `.../issues/{iid}/comments` → paginated empty, `.../dashboard` → zeroed aggregates) so tenant isolation can be proven on every workspace-scoped URL. The **activity feed** route `GET /api/workspaces/{wid}/activity` *is* real (it serves the events recorded by this slice).
- Static browser UI (AC-7.3) is not in this slice.

## Technical trade-offs (accepted for POC scale)

| # | Limitation | Why accepted | Follow-up |
|---|---|---|---|
| 1 | `GET /{wid}/projects`, `/{wid}/issues`, `/{wid}/issues/{iid}/comments`, `/{wid}/dashboard` return empty/zeroed stubs regardless of workspace state. | The domains arrive in later slices; the issue explicitly allows stubs and requires AC-2.6 isolation on these URLs now. | Replace each stub body with the real query in Slices 3–6; the auth/isolation dependency stays unchanged. |
| 2 | Mutating verbs on the stub collections are not registered. | Out of Issue #3 scope; unregistered verbs correctly return `405 METHOD_NOT_ALLOWED` per the contract envelope. | Register them with their domains. |
| 3 | Activity `created_at` is minute/second resolution UTC ISO-8601 (`...Z`); multiple events in the same second order deterministically by `created_at DESC` with the rowid as an implicit tiebreak. | Sequential list semantics are sufficient for the feed; no event ordering AC requires sub-second precision. | Add a monotonic sequence column if a future AC requires strict intra-second ordering. |
| 4 | Last-ADMIN enforcement relies on SQLite `BEGIN IMMEDIATE` serializing writers within one process/one DB file (server is single-process uvicorn). | POC runtime is one uvicorn process against one SQLite file; `busy_timeout=30000` + `BEGIN IMMEDIATE` is sufficient and proven by concurrent-request tests. | A multi-process write topology would need the same conditional SQL (already race-safe at the DB level) plus a shared DB; the invariant itself is in the database, not in process memory. |
| 5 | No workspace deletion, rename, or archive endpoint. | Not in the Issue #3 contract (only `GET/POST /api/workspaces`). | Add in a later slice if the contract expands. |
| 6 | Inviting users who have not registered is impossible (only existing users can be added by email). | AC-2.3 explicitly requires `422` for unregistered emails and forbids creating user accounts. | None — this is the specified behaviour. |
| 7 | No pagination on `GET /api/workspaces` or `GET /{wid}/members`. | The contract specifies a flat `{items: [...]}` for both. | Add pagination only if the contract changes. |
| 8 | `PATCH /{wid}/members/{userId}` on a no-op role change does not record `MEMBER_ROLE_CHANGED`. | "Role changed" should mean it actually changed; the AC implies a change between MEMBER and ADMIN. | None — documented behaviour. |

## Environmental note

- All Slice 2 gate results were produced with the pinned set in `requirements.txt` (fastapi 0.168.5, starlette 1.11.2, uvicorn 0.58.0, pydantic 2.14.4, httpx 0.28.1, pytest 9.2.0, flake8 7.5.0, bandit 1.9.4). The live UAT ran real `uvicorn` on port 42998 against an isolated `IT_DB_PATH`.

---

# Appendix — KNOWN-LIMITATIONS.md — Slice 1 (Issue #1)

Transparent list of what this slice does **not** do, and accepted trade-offs. None of these weaken any Issue #1 AC; they are scoped-out features or POC-scale simplifications recorded for later slices.

## Functional scope (explicitly out of scope for Issue #1)

- Workspaces, membership, roles (AC-2.x), projects (AC-3.x), issues (AC-4.x), comments (AC-5.x), activity feed & dashboard (AC-6.x), and the static browser UI (AC-7.3) are **not implemented** — later slices per the issue's out-of-scope clause. Consequently AC-7.1's enum/date validation and AC-7.2's 403/409 codes have no triggering routes yet (envelope support and handlers are already in place and tested with 400/401/404/405/422/500).
- Only `display_name` is updatable on `PATCH /api/me`; `email` changes (with uniqueness re-check) are not in the Slice 1 contract.

## Technical trade-offs (accepted for POC scale)

| # | Limitation | Why accepted | Follow-up |
|---|---|---|---|
| 1 | Login rate limiter is in-process (per worker). | Single-process POC runtime; SEC-002 behaviour verified by tests. | Move to a shared store (e.g. Redis/DB table) before multi-worker deployment. |
| 2 | Sessions have no TTL/rotation; validity is bounded by logout. | AC-1.3 requires immediate logout invalidation, which is implemented; expiry is not in the contract. | Add `expires_at` + rotation in a hardening slice. |
| 3 | Rate limiter counts failed attempts per email only; no per-IP dimension. | Keeps the POC dependency-free; brute-force on a single account is covered. | Add per-IP limiting with the same limiter primitive. |
| 4 | `GET /api/health` reports static `{"status":"ok"}`; no DB ping. | The AC-7.1 contract fixes the response body; extra fields would break contract-exactness. | Add an optional `/api/health/details` in a later slice if ops tooling needs it. |
| 5 | Local runtime is plain HTTP; no TLS. | Offline/local POC constraint (NFR-008); TLS is a deployment concern. | Terminate TLS at a reverse proxy when deployed. |
| 6 | Tests use FastAPI's `TestClient` (in-process ASGI) plus two real `uvicorn` subprocess boot tests. | Balances speed and realism; the live gate + UAT-01 were additionally run against a real server. | Optionally add an HTTP-level integration layer per slice. |
| 7 | No CI pipeline configured yet. | Issue #1 requires local gates + evidence pack; CI wiring is a repo-infra task. | Add GitHub Actions running the same gate commands verbatim. |

## Environmental note

- The development container initially had older pre-installed pins; all reported gate results were produced with the final pinned set in `requirements.txt` (see SECURITY-AUDIT-REPORT.md §2 for the before/after audit and re-verification).
