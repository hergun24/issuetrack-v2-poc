# KNOWN-LIMITATIONS.md — Slice 3 (Issue #5: projects lifecycle, archive rules, dashboard)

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
