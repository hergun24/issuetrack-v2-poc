# SECURITY-AUDIT-REPORT.md — Slice 1 (Issue #1)

**Date:** 2026-12-26 · **Scope:** `app/` (638 LOC) + `tests/` + `requirements.txt` + repo config · **Branch:** `feature/slice-1-skeleton-auth-profile`

## 1. Static analysis — bandit

```
$ bandit -r app/ -ll
        Total lines of code: 638
        Total issues (by severity):
                Low: 0
                Medium: 0
                High: 0
        Total issues (by confidence):
                Low: 0
                Medium: 0
                High: 0
        Files skipped (0):
        No issues identified.
exit code: 0
```

No `#nosec` suppressions exist in the codebase (bandit counters: 0 skipped).

## 2. Dependency audit — pip-audit (SEC-026)

### 2.1 Initial pin set (BEFORE) — 16 known vulnerabilities

Initial draft pins: `fastapi==0.115.6`, `uvicorn==0.32.1`, `pydantic==2.10.4`, `httpx==0.28.1`, `pytest==8.3.4`, `flake8==7.1.1`, `bandit==1.8.2`.

```
$ cat old-reqs.txt          # the superseded draft pin set
fastapi==0.115.6
uvicorn==0.32.1
pydantic==2.10.4
httpx==0.28.1
pytest==8.3.4
flake8==7.1.1
bandit==1.8.2

$ python -m pip_audit -r old-reqs.txt   # BEFORE
Found 16 known vulnerabilities in 2 packages
Name      Version ID              Fix Versions
--------- ------- --------------- ------------
pytest    8.3.4   PYSEC-2026-1845 9.0.3
pytest    8.3.4   PYSEC-2026-1845 9.0.3
starlette 0.41.3  PYSEC-2026-1941 0.47.2
starlette 0.41.3  PYSEC-2026-1942 0.49.1
starlette 0.41.3  PYSEC-2026-161  1.0.1
starlette 0.41.3  PYSEC-2026-161  1.0.1
starlette 0.41.3  PYSEC-2026-2281 1.1.0
starlette 0.41.3  PYSEC-2026-2280 1.1.0
starlette 0.41.3  PYSEC-2026-249  1.3.1
starlette 0.41.3  PYSEC-2026-248  1.3.0
starlette 0.41.3  PYSEC-2026-249  1.3.1
starlette 0.41.3  PYSEC-2026-248  1.3.0
starlette 0.41.3  PYSEC-2026-1942 0.49.1
starlette 0.41.3  PYSEC-2026-1941 0.47.2
starlette 0.41.3  PYSEC-2026-2281 1.1.0
starlette 0.41.3  PYSEC-2026-2280 1.1.0
```

### 2.2 Remediation — pin upgrade

| Package | Before | After | Reason |
|---|---|---|---|
| fastapi | 0.115.6 | **0.168.5** | raises transitive starlette floor; audit-clean line |
| starlette (transitive) | 0.41.3 | **1.11.2** | fixes all 7 starlette PYSEC advisories |
| uvicorn | 0.32.1 | **0.58.0** | compatible with fastapi 0.168.5 line |
| pydantic | 2.10.4 | **2.14.4** | compatible runtime line |
| httpx | 0.28.1 | **0.28.1 (kept)** | retained; starlette 1.x deprecates httpx transport in favour of `httpx2` |
| httpx2 (added) | — | **2.18.2** | required by starlette 1.x TestClient; removes TestClient deprecation warning |
| pytest | 8.3.4 | **9.2.0** | fixes PYSEC-2026-1845 |
| flake8 | 7.1.1 | **7.5.0** | current tooling line |
| bandit | 1.8.2 | **1.9.4** | current tooling line |

### 2.3 Final pin set (AFTER) — clean

```
$ python -m pip_audit -r requirements.txt   # AFTER
No known vulnerabilities found
exit: 0
```

The upgraded stack was re-verified end-to-end: flake8 = 0; pytest 46/46 (0 warnings); bandit clean; live `uvicorn run:app` boot + `GET /api/health` 200 `{"status":"ok"}`; full UAT-01 curl flow.

## 3. Manual review findings

### 3.1 Password storage (SEC-001)
- `app/security.py` uses stdlib `hashlib.scrypt` (N=16384, R=8, P=1, dklen=32) with a fresh 16-byte `os.urandom` salt per password; encoded as `scrypt$N$r$p$salt_hex$dk_hex`.
- No plaintext/reversible password column exists (`app/db.py` schema v1: `users.password_hash` only).
- Work factors are env-tunable (`IT_SCRYPT_N/R/P`) for future hardening without code change.

### 3.2 Session tokens (SEC-003/SEC-004)
- Tokens are 256-bit `secrets.token_urlsafe`; **only the SHA-256 digest is stored** (`sessions.token_hash`), so DB theft cannot be replayed as bearer tokens.
- Lookup, logout, and auth all resolve by digest; tokens appear only in the `Authorization: Bearer` header — never in URLs, query strings, or logs.

### 3.3 Authentication failure semantics (SEC-002)
- Wrong password and unknown email produce **byte-identical** `401 {"error":{"code":"AUTHENTICATION_FAILED","message":"Invalid email or password"}}` bodies (asserted by test).
- An unknown email burns a dummy scrypt verification to equalize timing.
- Login is rate limited by a sliding window (default 10 attempts / 60 s) → `429 RATE_LIMITED`; the window expires (non-permanent lockout) — verified by `test_security.py::test_rate_limit_resets_after_window`.

### 3.4 Input validation (SEC-020) and error safety (SEC-024)
- `app/validation.py` enforces email format/length (3–254, trimmed + lowercased), password length (8–128, whitespace never trimmed), display_name (1–100 after trim); malformed JSON → `400 VALIDATION_ERROR`; semantic violations → `422 VALIDATION_ERROR` with per-field `details`.
- Bodies over 1 MiB are rejected (NFR-006).
- All error paths — 400/401/404/405/422/429 and unexpected `500` — emit the contract envelope; the 500 handler masks internals and logs only `type(exc).__name__` (no traceback, SQL, paths, tokens, or hashes). Proven by the forced-500 test.

### 3.5 SQL injection (SEC-022)
- Every query in `app/db.py` / `app/store/users.py` uses `?` bound parameters; no string-formatted SQL exists. bandit reports 0 issues.

### 3.6 CORS (SEC-025)
- `app/main.py` builds `CORSMiddleware` from the `IT_CORS_ORIGINS` allow-list (default `http://localhost:8000`, `http://127.0.0.1:8000`) with `allow_credentials=False`; no wildcard origin is possible.

### 3.7 Secrets handling (SEC-005)
- No hardcoded credentials: configuration comes from env vars (`IT_*`) with safe defaults; `.env.example` contains placeholders only; `.gitignore` excludes `.env` and runtime SQLite files. A repo-wide grep for `password\s*=\s*["']` / `secret` / API-key patterns finds no committed secrets.

### 3.8 Logging (SEC-033)
- The only log emission is the 500 handler's `logger.error("Unhandled exception: %s", type(exc).__name__)`; uvicorn access logs contain paths only. No password, bearer token, or secret key is logged anywhere.

## 4. Residual risk / accepted for POC

| Item | Assessment |
|---|---|
| In-process rate limiter (per worker) | Acceptable for single-process POC; must be shared (e.g. Redis) before multi-worker/multi-node deployment. Tracked in KNOWN-LIMITATIONS.md. |
| Sessions never expire | Token theft window is bounded only by logout; consider TTL + rotation in a hardening slice. Tracked in KNOWN-LIMITATIONS.md. |
| HTTP (no TLS) local runtime | Local/offline POC constraint (NFR-008); TLS is a deployment concern. |
