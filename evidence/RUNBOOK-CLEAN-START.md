# RUNBOOK-CLEAN-START.md — IssueTrack Lite v2, Slice 4 (full issues domain, AC-2.8, comments & dashboard parity)

Fresh-machine setup, gates, live boot, and UAT-05/06/07 walkthrough. Requires Python 3.11+ (tested on 3.12.16) and network access to PyPI only for `pip install` (runtime is fully offline, NFR-008).

## 1. Clone and branch

```bash
git clone https://github.com/hergun24/issuetrack-v2-poc.git
cd issuetrack-v2-poc
git checkout feature/slice-4-issues-domain   # PR branch (or main after merge)
```

## 2. Install pinned dependencies (SEC-026)

```bash
python -m venv .venv && . .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt     # pin set unchanged from Slices 1–3
```

## 3. Environment (SEC-005)

Same env vars as prior slices (all optional): `IT_DB_PATH` (default `data/issuetrack.db`), `IT_SCRYPT_N/R/P`, `IT_LOGIN_RATE_LIMIT_MAX/WINDOW_S`, `IT_MAX_BODY_BYTES`, `IT_CORS_ORIGINS`, `IT_HOST`, `IT_PORT`. The boot migration upgrades an existing Slice 1/2/3 DB file in place (schema v1/v2/v3 → v3, idempotent, non-destructive).

## 4. Static gates

```bash
flake8 . --count --select=E9,F63,F7,F82        # expect: 0
bandit -r app/ -ll                              # expect: No issues identified. (2173 LOC, 0 #nosec)
```

## 5. Test suite (NFR-007)

```bash
python -B -m pytest -v                          # expect: 159 passed, 0 skipped/xfail
python -B -m pytest tests/test_issues_slice4.py -v  # slice-4 only: 32 passed
```

Time: ~140 s for the full suite; ~50 s for `test_issues_slice4.py`.

## 6. Live boot

```bash
IT_DB_PATH=./data/issuetrack.db python -B -m uvicorn run:app --host 0.0.0.0 --port 8000
curl http://127.0.0.1:8000/api/health          # expect: {"status":"ok"}
```

## 7. UAT-05 walkthrough (issues domain, AC-2.8 auto-unassign)

Run the bundled probe against a clean DB (it spawns and tears down its own uvicorn on port 8138):

```bash
python -B scripts/uat05_probe.py
# expect: UAT-05: 31/31 checks passed -> evidence/uat-05-results.json
```

Manual equivalent against any running server:

1. Register `alice@example.com` (creates workspace **Alpha** as ADMIN) and `bob@example.com`; add Bob to Alpha as `MEMBER`; create a project `P1`; create a second workspace **Beta** with Bob as a member and a project `P2`.
2. Bob `POST /api/workspaces/{alpha}/issues {"project_id":"P1","title":"Fix login timeout"}` → `201` with defaults `type=BUG`, `status=OPEN`, `priority=MEDIUM`, `assignee_id=null`, `due_date=null`.
3. Bob `PATCH /issues/{iid}` with `description`/`priority` → `200`; `due_date` past/today/future/`null` → `200`; malformed `due_date` → `422`; outsider `assignee_id` → `422`; assign Bob → `200`; `{"assignee_id": null}` → `200 null`.
4. Bob patches `status` across all 16 ordered pairs → every one `200`.
5. `GET /issues?status=OPEN`, `?priority=LOW`, `?assignee_id=<bob>`, `?overdue=true`, `?page=1&page_size=1` → exact subsets + pagination envelope.
6. Bob `DELETE /issues/{iid}` → `403`; Alice `DELETE` → `204`; detail → `404`; absent from list/dashboard; comment on deleted issue → `404`; `ISSUE_DELETED` still in activity.
7. Alice `DELETE /api/workspaces/{alpha}/members/{bob}` → `204`; Alpha issues assigned to Bob are unassigned; Beta issue assignment untouched; activity has `MEMBER_REMOVED` + `MEMBER_ISSUES_UNASSIGNED`; Bob's next request → `404`.

## 8. UAT-06 walkthrough (immutable comments, append-only activity feed)

```bash
python -B scripts/uat06_probe.py
# expect: UAT-06: 35/35 checks passed -> evidence/uat-06-results.json
```

Manual equivalent: create 3 comments on an active issue (`201` with `author_id` + UTC `created_at`), paginate `GET /comments?page=1&page_size=2` then `page=2`; `PATCH`/`PUT`/`DELETE` a comment path → `404` and the list is unchanged; comment on a deleted issue → `404`; comment on an archived project → `409` (list stays `200`); `GET /activity` → newest-first paginated feed containing all 16 canonical actions; outsider → `404`; `POST`/`PUT`/`PATCH`/`DELETE /activity` → `405`; `/activity/{id}` → `404`; history unchanged.

## 9. UAT-07 walkthrough (dashboard aggregation, UTC overdue consistency)

```bash
python -B scripts/uat07_probe.py
# expect: UAT-07: 13/13 checks passed -> evidence/uat-07-results.json
```

Manual equivalent: seed an active project with issues across statuses/priorities and due dates (yesterday UTC, today UTC, tomorrow UTC, `null`, plus past-due `RESOLVED`/`CLOSED`, a deleted issue, and an archived-project issue); `GET /dashboard` → exact `status_totals`/`priority_totals`, `overdue_count` counts only strictly-past open/in-progress issues; `GET /issues?overdue=true&page_size=100` ids == `dashboard.overdue_issue_ids`; a second workspace's dashboard is isolated; an outsider gets `404`.

---

# Appendix — RUNBOOK-CLEAN-START.md — IssueTrack Lite v2, Slice 3 (projects lifecycle, archive rules, dashboard)

Fresh-machine setup, gates, live boot, and UAT-04 walkthrough. Requires Python 3.11+ (tested on 3.12.16) and network access to PyPI only for `pip install` (runtime is fully offline, NFR-008).

## 1. Clone and branch

```bash
git clone https://github.com/hergun24/issuetrack-v2-poc.git
cd issuetrack-v2-poc
git checkout feature/slice-3-projects-lifecycle   # PR branch (or main after merge)
```

## 2. Install pinned dependencies (SEC-026)

```bash
python -m venv .venv && . .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt     # pin set unchanged from Slices 1–2
```

## 3. Environment (SEC-005)

Same env vars as prior slices (all optional): `IT_DB_PATH` (default `data/issuetrack.db`), `IT_SCRYPT_N/R/P`, `IT_LOGIN_RATE_LIMIT_MAX/WINDOW_S`, `IT_MAX_BODY_BYTES`, `IT_CORS_ORIGINS`, `IT_HOST`, `IT_PORT`. The boot migration upgrades an existing Slice 1/2 DB file in place (schema v1/v2 → v3, idempotent, non-destructive).

## 4. Static gates

```bash
flake8 . --count --select=E9,F63,F7,F82        # expect: 0
bandit -r app/ -ll                              # expect: No issues identified. (2023 LOC, 0 #nosec)
```

## 5. Test suite (NFR-007)

```bash
python -B -m pytest -v                          # expect: 127 passed, 0 skipped/xfail
python -B -m pytest tests/test_projects_slice3.py -v  # slice-3 only: 29 passed
```

Time: ~90 s for the full suite; ~26 s for `test_projects_slice3.py`.

## 6. Live boot

```bash
IT_DB_PATH=./data/issuetrack.db python -B -m uvicorn run:app --host 0.0.0.0 --port 8000
curl http://127.0.0.1:8000/api/health          # expect: {"status":"ok"}
```

## 7. UAT-04 walkthrough (projects lifecycle, archive read-only, dashboard exclusion)

Run the bundled probe against a clean DB (it spawns and tears down its own uvicorn on port 8137):

```bash
python -B scripts/uat04_probe.py
# expect: UAT-04: 24/24 checks passed -> evidence/uat-04-results.json
```

Manual equivalent against any running server:

1. Register `alice@example.com` (creates workspace **Alpha** as ADMIN) and `bob@example.com`; add Bob to Alpha as `MEMBER`.
2. Bob `POST /api/workspaces/{alpha}/projects {"name":"P1","workspace_id":"<other-ws>"}` → `201` with `workspace_id == Alpha` (spoofed value ignored), `archived: false`; activity `PROJECT_CREATED`.
3. Bob `POST /api/workspaces/{alpha}/issues {"project_id":"P1","due_date":"<yesterday>","priority":"HIGH"}` → `201` (overdue issue).
4. Bob `PATCH /api/workspaces/{alpha}/projects/{P1} {"name":"Hijack"}` → `403 FORBIDDEN`; `{"archived":true}` → `403 FORBIDDEN`.
5. Alice `PATCH {P1} {"archived":true}` → `200 archived:true` + `PROJECT_ARCHIVED`. Then as Bob: `GET /projects` lists P1 (archived), `GET /projects/{P1}`, `GET /issues`, `GET /issues/{iid}`, `GET /issues/{iid}/comments` all `200`; `POST /issues`, `PATCH /issues/{iid}`, `DELETE /issues/{iid}`, `POST /issues/{iid}/comments` all `409 CONFLICT`. Dashboard `overdue_count` is `0`.
6. Bob `PATCH {P1} {"archived":false}` → `403`; Alice does it → `200 archived:false` + `PROJECT_UNARCHIVED`; Bob `PATCH /issues/{iid}` → `200`; dashboard `overdue_count` is `1` again.

---

# Appendix — RUNBOOK-CLEAN-START.md — Slice 2 (workspaces & membership)

Fresh-machine setup, gates, live boot, and UAT-02/UAT-03 walkthrough. Requires Python 3.11+ (tested on 3.12.11) and network access to PyPI only for `pip install` (runtime is fully offline, NFR-008).

## 1. Clone and branch

```bash
git clone https://github.com/hergun24/issuetrack-v2-poc.git
cd issuetrack-v2-poc
git checkout feature/slice-2-workspaces-membership   # PR branch (or main after merge)
```

## 2. Install pinned dependencies (SEC-026)

```bash
python -m venv .venv && . .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt     # pin set unchanged from Slice 1
```

## 3. Environment (SEC-005)

Same env vars as Slice 1 (all optional): `IT_DB_PATH` (default `data/issuetrack.db`), `IT_SCRYPT_N/R/P`, `IT_LOGIN_RATE_LIMIT_MAX/WINDOW_S`, `IT_MAX_BODY_BYTES`, `IT_CORS_ORIGINS`, `IT_HOST`, `IT_PORT`. The boot migration upgrades an existing Slice-1 DB file in place (schema v1 → v2, idempotent, non-destructive).

## 4. Static gates

```bash
flake8 . --count --select=E9,F63,F7,F82        # expect: 0
bandit -r app/ -ll                              # expect: No issues identified. (1308 LOC, 0 #nosec)
```

## 5. Test suite (NFR-007)

```bash
python -B -m pytest -v                          # expect: 98 passed, 0 skipped/xfail
python -B -m pytest tests/test_workspaces.py -v # slice-2 only: 52 passed
```

Time: ~56 s for the full suite; ~46 s for `test_workspaces.py`.

## 6. Live boot (acceptance gate)

```bash
IT_DB_PATH=/tmp/it-uat2/uat.db python -B -m uvicorn run:app --host 0.0.0.0 --port 42998
# in another shell:
curl -i http://127.0.0.1:42998/api/health
# expect: HTTP/1.1 200 OK  +  {"status":"ok"}
```

## 7. UAT-02 / UAT-03 walkthrough (curl outline, AC-2.8 excluded from Issue #3)

Register three users (`alice@example.com`, `bob@example.com`, `charlie@example.com`) and capture bearer tokens `TA`, `TB`, `TC` via `/api/auth/login`.

```bash
# AC-2.1 — Alice creates Alpha and Beta; she is ADMIN in both, WORKSPACE_CREATED recorded
curl -s -X POST localhost:42998/api/workspaces -H "Authorization: Bearer $TA" -d '{"name":"Alpha"}'   # 201 {id,name,role:"ADMIN"}
curl -s -X POST localhost:42998/api/workspaces -H "Authorization: Bearer $TA" -d '{"name":"Beta"}'    # 201
ALPHA=<id from Alpha>; BETA=<id from Beta>

# AC-2.3 — Alice adds Bob as MEMBER; ghost email rejected 422
curl -s -X POST localhost:42998/api/workspaces/$ALPHA/members -H "Authorization: Bearer $TA" -d '{"email":"bob@example.com","role":"MEMBER"}'   # 201
curl -s -X POST localhost:42998/api/workspaces/$ALPHA/members -H "Authorization: Bearer $TA" -d '{"email":"ghost@example.com","role":"MEMBER"}' # 422

# AC-2.7 — ADMIN directory includes email; MEMBER directory omits it
curl -s localhost:42998/api/workspaces/$ALPHA/members -H "Authorization: Bearer $TA"   # email present
curl -s localhost:42998/api/workspaces/$ALPHA/members -H "Authorization: Bearer $TB"   # no email key

# AC-2.2 / AC-2.6 — Bob sees only Alpha; Charlie (non-member) gets 404 on every Alpha URL
curl -s localhost:42998/api/workspaces -H "Authorization: Bearer $TB"                               # only Alpha, role MEMBER
curl -s -o /dev/null -w '%{http_code}\n' localhost:42998/api/workspaces/$ALPHA/members   -H "Authorization: Bearer $TC"  # 404
curl -s -o /dev/null -w '%{http_code}\n' localhost:42998/api/workspaces/$ALPHA/projects  -H "Authorization: Bearer $TC"  # 404
curl -s -o /dev/null -w '%{http_code}\n' localhost:42998/api/workspaces/$ALPHA/issues    -H "Authorization: Bearer $TC"  # 404
curl -s -o /dev/null -w '%{http_code}\n' localhost:42998/api/workspaces/$ALPHA/activity  -H "Authorization: Bearer $TC"  # 404
curl -s -o /dev/null -w '%{http_code}\n' localhost:42998/api/workspaces/$ALPHA/dashboard -H "Authorization: Bearer $TC"  # 404

# AC-2.4 / AC-2.9 — promote Bob, his next admin action works; demote, next admin action 403
BOB=<bob user_id>
curl -s -X PATCH localhost:42998/api/workspaces/$ALPHA/members/$BOB -H "Authorization: Bearer $TA" -d '{"role":"ADMIN"}'  # 200
curl -s -X POST  localhost:42998/api/workspaces/$ALPHA/members -H "Authorization: Bearer $TB" -d '{"email":"charlie@example.com","role":"MEMBER"}' # 201
curl -s -X PATCH localhost:42998/api/workspaces/$ALPHA/members/$BOB -H "Authorization: Bearer $TA" -d '{"role":"MEMBER"}'  # 200
curl -s -X POST  localhost:42998/api/workspaces/$ALPHA/members -H "Authorization: Bearer $TB" -d '{"email":"dave@example.com","role":"MEMBER"}' # 403 FORBIDDEN

# AC-2.5 — sole ADMIN self-demote/self-remove on Beta → 409; remove Bob from Alpha → 204
curl -s -X PATCH  localhost:42998/api/workspaces/$BETA/members/<alice_id> -H "Authorization: Bearer $TA" -d '{"role":"MEMBER"}'   # 409 CONFLICT
curl -s -X DELETE localhost:42998/api/workspaces/$BETA/members/<alice_id> -H "Authorization: Bearer $TA"                           # 409 CONFLICT
curl -s -X DELETE localhost:42998/api/workspaces/$ALPHA/members/$BOB -H "Authorization: Bearer $TA"                               # 204

# AC-2.9 — Bob's next workspace requests are 404 with the same still-valid token
curl -s -o /dev/null -w '%{http_code}\n' localhost:42998/api/workspaces/$ALPHA/issues  -H "Authorization: Bearer $TB"   # 404
curl -s localhost:42998/api/workspaces -H "Authorization: Bearer $TB"                                                    # {"items":[]}
curl -s localhost:42998/api/me -H "Authorization: Bearer $TB"                                                           # 200 (token still valid)

# Activity feed (newest-first): WORKSPACE_CREATED, MEMBER_ADDED, MEMBER_ROLE_CHANGED, MEMBER_REMOVED
curl -s "localhost:42998/api/workspaces/$ALPHA/activity?page=1&page_size=50" -H "Authorization: Bearer $TA"

# Stub routes for members
curl -s localhost:42998/api/workspaces/$ALPHA/projects   -H "Authorization: Bearer $TA"   # {"items":[]}
curl -s localhost:42998/api/workspaces/$ALPHA/issues     -H "Authorization: Bearer $TA"   # empty paginated envelope
curl -s localhost:42998/api/workspaces/$ALPHA/dashboard  -H "Authorization: Bearer $TA"   # zeroed aggregates
```

Expected evidence from the recorded run is in `TEST-EXECUTION-REPORT.md` §4.2. **AC-2.8 is out of scope for Issue #3** — removing a member does not yet unassign issues (see KNOWN-LIMITATIONS.md).

## 8. Stop the server

```bash
ps aux | grep '[u]vicorn run:app'     # find the exact PID
kill <pid>
```

## 9. Artifacts

- `evidence/TEST-EXECUTION-REPORT.md` §4.2 — full live UAT-02/UAT-03 transcript
- `evidence/TRACEABILITY-MATRIX.md` — AC-2.1..2.7, 2.9 → tests/live evidence
- `evidence/SECURITY-AUDIT-REPORT.md` — bandit + SEC-010..015, SEC-030..032
- `evidence/KNOWN-LIMITATIONS.md` — AC-2.8 and stub-route scope

---

# Appendix — RUNBOOK-CLEAN-START.md — IssueTrack Lite v2, Slice 1

Fresh-machine setup, gates, live boot, and UAT-01 walkthrough. Requires Python 3.11+ (tested on 3.12.11) and network access to PyPI only for `pip install` (runtime is fully offline, NFR-008).

## 1. Clone and branch

```bash
git clone https://github.com/hergun24/issuetrack-v2-poc.git
cd issuetrack-v2-poc
git checkout feature/slice-1-skeleton-auth-profile   # PR branch (or main after merge)
```

## 2. Install pinned dependencies (SEC-026)

```bash
python -m venv .venv && . .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 3. Skeleton environment file (SEC-005)

```bash
cp .env.example .env        # edit if needed; never commit .env
# Minimal: the app boots with defaults and creates data/issuetrack.db
```

Env vars (all optional):
`IT_DB_PATH` (default `data/issuetrack.db`), `IT_SCRYPT_N/R/P`, `IT_LOGIN_RATE_LIMIT_MAX/WINDOW_S`, `IT_MAX_BODY_BYTES`, `IT_CORS_ORIGINS`, `IT_HOST`, `IT_PORT`.

## 4. Static gates

```bash
flake8 . --count --select=E9,F63,F7,F82        # expect: 0
bandit -r app/ -ll                              # expect: No issues identified.
python -m pip_audit -r requirements.txt         # expect: No known vulnerabilities found
```

## 5. Test suite (NFR-007)

```bash
python -B -m pytest -v                          # expect: 46 passed, 0 skipped/xfail
```

Time: ~12 s (well under the 5-minute clean-start budget).

## 6. Live boot (acceptance gate)

```bash
IT_DB_PATH=/tmp/it-uat/uat.db python -B -m uvicorn run:app --host 0.0.0.0 --port 40813
# in another shell:
curl -i http://127.0.0.1:40813/api/health
# expect: HTTP/1.1 200 OK  +  {"status":"ok"}
```

## 7. UAT-01 manual walkthrough (curl transcript, run 2026-12-26)

```text
### UAT-01 live smoke (uvicorn run:app, IT_DB_PATH=/tmp/it-uat/uat.db)

$ curl -i http://127.0.0.1:40813/api/health
HTTP/1.1 200 OK
content-type: application/json

{"status":"ok"}

$ curl -X POST /api/auth/register  (Ada@Example.com)
{"id":"f834fd73db5b4a5e98ba5a71d6467fd0","email":"ada@example.com","display_name":"Ada"}   [http 201]

$ duplicate register (ADA@EXAMPLE.COM)
{"error":{"code":"VALIDATION_ERROR","message":"Request validation failed",
          "details":[{"field":"email","reason":"is already registered"}]}}                  [http 422]

$ login (200)
{"token":"<token_1>","user":{"id":"...fd0","email":"ada@example.com","display_name":"Ada"}}

$ wrong password (401)  {"error":{"code":"AUTHENTICATION_FAILED","message":"Invalid email or password"}}
$ unknown email (401)   {"error":{"code":"AUTHENTICATION_FAILED","message":"Invalid email or password"}}
$ GET /api/me           {"id":"...fd0","email":"ada@example.com","display_name":"Ada"}      [http 200]
$ PATCH /api/me {"display_name":"Ada Lovelace"}  ...
                        {"id":"...fd0","email":"ada@example.com","display_name":"Ada Lovelace"} [http 200]
$ GET /api/me           {"id":"...fd0","email":"ada@example.com","display_name":"Ada Lovelace"} [http 200]
$ logout [http 204]
$ GET /api/me after logout  {"error":{"code":"UNAUTHENTICATED","message":"Authentication required"}} [http 401]

# two-token isolation:
$ second login -> token_b
$ logout with token_a  [http 401]   (token_a was already invalidated above)
$ GET /api/me with token_a -> 401 UNAUTHENTICATED
$ GET /api/me with token_b -> 200   {"display_name":"Ada Lovelace"}
```

Expected UAT-01 result: **PASS** — every expected outcome in `UAT-SCENARIOS.md` matched.

## 8. Stop the server

```bash
# find the exact PID and stop it (avoid broad pkill patterns)
pgrep -f "uvicorn run:app --host 0.0.0.0 --port 40813" | xargs -r kill
```

## 9. Artifacts

- `evidence/` — 7 evidence documents (this pack).
- `data/` / `*.db` and `.env` — gitignored, never committed.
