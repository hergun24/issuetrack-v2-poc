# ARCHITECTURE-DECISIONS.md — Slice 1 (Issue #1)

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
