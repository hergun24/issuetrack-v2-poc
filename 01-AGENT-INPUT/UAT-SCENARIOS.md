# UAT Scenarios — IssueTrack Lite (Layer A — Visible DoD Baseline)
> Every Acceptance Criterion (`AC-1.1` through `AC-7.3`) in `02-REQUIREMENTS-AND-AC.md` is mapped below with 100% coverage.
> Orchestrator executes all scenarios during UAT Dry-Run prior to the Human Merge Gate.

---

## Scenarios

### UAT-01: Registration, Login, Generic Auth Failure, Logout, and Profile Management [AC-1.1, AC-1.2, AC-1.3, AC-1.4]
- **Peran:** Unauthenticated Visitor & Registered User
- **Langkah:**
  1. Call `POST /api/auth/register` with `{"email": "Alice@Example.com", "password": "Password123!", "display_name": "Alice"}`, then repeat with `"alice@example.com"`.
  2. Call `POST /api/auth/login` twice with valid credentials to obtain `token_1` and `token_2`; also test login with wrong password and with unknown email.
  3. Call `GET /api/me` and `PATCH /api/me` (`{"display_name": "Alice Updated"}`) using `token_1`.
  4. Call `POST /api/auth/logout` with `token_1`, then call `GET /api/me` with `token_1` and with `token_2`.
- **Hasil yang diharapkan:** First registration returns `201` with lowercase email `"alice@example.com"`; duplicate returns `422`. Valid logins return `200` with distinct tokens; wrong password and unknown email return identical `401 AUTHENTICATION_FAILED` JSON. Profile patch persists `"Alice Updated"`. Logout returns `204`, `token_1` subsequently fails with `401 UNAUTHENTICATED`, and `token_2` still returns `200`.
- **Hasil aktual:** _diisi saat UAT_ | **PASS/FAIL:** _ | **Percobaan ke:** _

### UAT-02: Workspace Creation, Multi-Workspace Isolation, and Role-Safe Member Directory [AC-2.1, AC-2.2, AC-2.3, AC-2.6, AC-2.7]
- **Peran:** Workspace Admin (Alice), Member (Bob), Outsider (Charlie)
- **Langkah:**
  1. Alice creates Workspace Alpha and Workspace Beta via `POST /api/workspaces`.
  2. Alice adds registered user Bob as `MEMBER` to Workspace Alpha via `POST /api/workspaces/{widAlpha}/members`, and attempts to add unregistered `ghost@example.com`.
  3. Alice (`ADMIN`) and Bob (`MEMBER`) each call `GET /api/workspaces/{widAlpha}/members`.
  4. Bob calls `GET /api/workspaces` and attempts to access Workspace Beta endpoints; Charlie attempts to read Workspace Alpha projects, issues, activity, and dashboard.
- **Hasil yang diharapkan:** Alice becomes initial `ADMIN` (`201`). Bob is added (`201`); `ghost@example.com` fails with `422`. Alice sees member `email` fields while Bob's response omits `email`. Bob sees only Workspace Alpha in his list and gets `404` on Workspace Beta; Charlie gets `404 NOT_FOUND` on every Workspace Alpha endpoint.
- **Hasil aktual:** _diisi saat UAT_ | **PASS/FAIL:** _ | **Percobaan ke:** _

### UAT-03: Role Changes, Immediate Revocation, Auto-Unassignment, and Last-Admin Protection [AC-2.4, AC-2.5, AC-2.8, AC-2.9]
- **Peran:** Workspace Admin (Alice) & Member (Bob)
- **Langkah:**
  1. Assign two issues in Workspace Alpha (and one issue in another workspace) to Bob.
  2. Alice promotes Bob to `ADMIN` via `PATCH /api/workspaces/{widAlpha}/members/{bobId}`, verifies Bob can perform an Admin action, then demotes Bob back to `MEMBER` and verifies Bob's next Admin action is rejected.
  3. While Alice is the sole `ADMIN`, Alice attempts to demote or remove herself (including paired concurrent requests).
  4. Alice removes Bob from Workspace Alpha via `DELETE /api/workspaces/{widAlpha}/members/{bobId}`, then Bob immediately requests Workspace Alpha issues.
- **Hasil yang diharapkan:** Promotion/demotion takes effect on the very next request (`200` then `403`). Last-Admin removal/demotion returns `409 CONFLICT` with Alice remaining `ADMIN`. Removing Bob returns `204`, sets `assignee_id` to `null` on both Workspace Alpha issues (leaving the other workspace's issue intact), logs `MEMBER_REMOVED` plus two `MEMBER_ISSUES_UNASSIGNED` events, and denies Bob's next request with `404`.
- **Hasil aktual:** _diisi saat UAT_ | **PASS/FAIL:** _ | **Percobaan ke:** _

### UAT-04: Project Lifecycle, Read-Only Archiving, Unarchiving, and Dashboard Exclusion [AC-3.1, AC-3.2, AC-3.3, AC-3.4, AC-3.5, AC-3.6]
- **Peran:** Workspace Admin (Alice) & Member (Bob)
- **Langkah:**
  1. Bob creates Project P1 via `POST /api/workspaces/{wid}/projects` and creates an open past-due issue inside P1.
  2. Bob attempts `PATCH /api/workspaces/{wid}/projects/{pid}` to rename or archive P1.
  3. Alice archives P1 (`{"archived": true}`), then verifies `GET` projects/issues still lists P1 (`archived: true`), checks `GET /dashboard`, and attempts issue create/patch/delete and comment create in P1.
  4. Bob attempts to unarchive P1; Alice unarchives P1 (`{"archived": false}`) and updates the issue.
- **Hasil yang diharapkan:** P1 is permanently bound to `{wid}`. Bob's project patch/archive/unarchive attempts return `403`. When archived, reads return `200`, all issue/comment mutations return `409 CONFLICT`, and P1's issues disappear from dashboard totals and overdue counts. After Alice unarchives P1, writes and dashboard inclusion resume.
- **Hasil aktual:** _diisi saat UAT_ | **PASS/FAIL:** _ | **Percobaan ke:** _

### UAT-05: Issue CRUD, Defaults, Assignee Validation, All 16 Status Transitions, and Deletion [AC-4.1, AC-4.2, AC-4.3, AC-4.4, AC-4.5, AC-4.6, AC-4.7, AC-4.8, AC-4.9, AC-4.10]
- **Peran:** Workspace Admin (Alice) & Member (Bob)
- **Langkah:**
  1. Bob creates an issue with only `{project_id, title: "Fix login timeout"}` and verifies defaults (`BUG`, `OPEN`, `MEDIUM`, `null` assignee/due_date).
  2. Bob updates `description`/`priority`, tests `due_date` with past/today/future/`null` and rejects malformed dates (`422`), rejects outside-workspace assignee (`422`), assigns Bob (`ISSUE_ASSIGNED`), and clears assignee to `null` (`ISSUE_UNASSIGNED`).
  3. Bob exercises all 16 status transition pairs across `OPEN`, `IN_PROGRESS`, `RESOLVED`, and `CLOSED` (verifying `ISSUE_STATUS_CHANGED` vs `ISSUE_UPDATED`).
  4. Query `GET /issues` with `status`, `priority`, `assignee_id`, `overdue`, `page`, and `page_size` filters.
  5. Bob attempts `DELETE` on an issue (`403`); Alice deletes the issue (`204`) and tests `GET` detail, list, dashboard, comment creation, and activity history.
- **Hasil yang diharapkan:** All defaults, validations, filters, pagination fields, 16 transitions, and specific activity event names match contract. Deleted issue returns `404` on detail and commenting, vanishes from lists and dashboard, while `ISSUE_DELETED` stays in activity.
- **Hasil aktual:** _diisi saat UAT_ | **PASS/FAIL:** _ | **Percobaan ke:** _

### UAT-06: Immutable Comments and Append-Only 16-Action Activity Feed [AC-5.1, AC-5.2, AC-5.3, AC-5.4, AC-5.5]
- **Peran:** Workspace Member (Bob) & Outsider (Charlie)
- **Langkah:**
  1. Bob posts comments on an active issue (`201`) and lists paginated comments (`200`), then tests commenting on a deleted issue (`404`) and archived project (`409`).
  2. Bob queries `GET /api/workspaces/{wid}/activity?page=1&page_size=20` after executing full workspace/member/project/issue/comment flows; Charlie requests the same activity URL.
  3. Bob sends `POST`, `PATCH`, and `DELETE` requests to `/api/workspaces/{wid}/activity`.
- **Hasil yang diharapkan:** Active comments persist with `author_id` and UTC `created_at`. Activity feed returns newest-first events covering the exact 16 canonical action strings with complete fields; outsider Charlie gets `404`; mutation attempts against activity return `404`/`405` without altering history.
- **Hasil aktual:** _diisi saat UAT_ | **PASS/FAIL:** _ | **Percobaan ke:** _

### UAT-07: Workspace Dashboard Aggregation and UTC Overdue Consistency [AC-6.1, AC-6.2, AC-6.3, AC-6.4]
- **Peran:** Workspace Admin (Alice)
- **Langkah:**
  1. In Workspace Alpha, create active issues with `due_date` set to yesterday UTC (`OPEN`), today UTC (`OPEN`), tomorrow UTC (`IN_PROGRESS`), `null` (`OPEN`), yesterday UTC (`RESOLVED`), and yesterday UTC (`CLOSED`), plus one past-due deleted issue and one past-due archived-project issue.
  2. Create separate issues in Workspace Beta.
  3. Compare `GET /api/workspaces/{widAlpha}/dashboard` against `GET /api/workspaces/{widAlpha}/issues?overdue=true` and `GET /api/workspaces/{widBeta}/dashboard`.
- **Hasil yang diharapkan:** `status_totals` and `priority_totals` match active non-deleted issues of each workspace independently. Only yesterday-UTC `OPEN`/`IN_PROGRESS` active issues appear in `overdue_issue_ids` (today UTC, `null`, `RESOLVED`, `CLOSED`, deleted, and archived are excluded), matching `?overdue=true` 100%.
- **Hasil aktual:** _diisi saat UAT_ | **PASS/FAIL:** _ | **Percobaan ke:** _

### UAT-08: Health Endpoint, Error Envelope Safety, Responsive Viewport, and Keyboard UX [AC-7.1, AC-7.2, AC-7.3]
- **Peran:** Unauthenticated Client & Browser End-User
- **Langkah:**
  1. Call `GET /api/health` without authentication; send malformed JSON (`400`), oversized strings/invalid enums (`422`), unknown route (`404`), wrong verb (`405`), and verify unexpected exception handling (`500`).
  2. Open browser UI at `1280px` desktop and `375px` mobile viewports.
  3. Using keyboard navigation (`Tab`, `Shift+Tab`, `Enter`, `Space`), complete login, workspace selection, project creation, issue creation/status update, and comment submission.
- **Hasil yang diharapkan:** `GET /api/health` returns `200 {"status": "ok"}` in under `100ms`. All error responses follow `{"error": {"code": "...", "message": "..."}}` with zero stack trace or secret leakage. Browser UI renders clear loading/empty/error states, textual status/priority labels, visible focus indicators, accessible labels, and responsive layout at both `375px` and `1280px`.
- **Hasil aktual:** _diisi saat UAT_ | **PASS/FAIL:** _ | **Percobaan ke:** _

---

## Ringkasan Hasil UAT (Diisi Saat Eksekusi)

| Metrik | Nilai |
|---|---|
| Total skenario | 8 (mencakup 41 AC — coverage 100%) |
| Lulus percobaan pertama (first-pass yield) | _diisi saat UAT_ |
| Temuan kritis / minor | _diisi saat UAT_ |
| Defect escape (temuan lolos ke UAT owner) | _diisi saat UAT_ |
