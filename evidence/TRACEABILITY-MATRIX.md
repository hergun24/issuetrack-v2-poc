# TRACEABILITY-MATRIX.md — Slice 1 (Issue #1)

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
