# KNOWN-LIMITATIONS.md — Slice 1 (Issue #1)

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
