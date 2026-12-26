# KNOWN-LIMITATIONS.md — Slice 2 (Issue #3: workspaces & membership)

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
