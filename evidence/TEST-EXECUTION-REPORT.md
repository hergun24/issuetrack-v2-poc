# TEST-EXECUTION-REPORT.md — Slice 1 (Issue #1)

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
