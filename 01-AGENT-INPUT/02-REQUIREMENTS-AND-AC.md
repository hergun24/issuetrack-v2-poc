# Functional Requirements and Acceptance Criteria
Version: 1.0.0 — Normative Specification. Every acceptance criterion uses a stable identifier and measurable Gherkin conditions aligned with `06-API-CONTRACT-REFERENCE.md`.

---

## 1. Authentication and Profile

### AC-1.1 — User Registration and Duplicate Email Protection (FR-001)
- **Given** an unauthenticated client submitting `POST /api/auth/register` with email, password (8–128 chars), and display_name (1–100 chars),
- **When** the email is new (case-insensitively), registration is submitted, and then repeated with the same email in different letter casing,
- **Then** the first request returns HTTP `201` with `{id, email, display_name}` normalized to lowercase email (omitting password/hash), and the duplicate request returns HTTP `422` `VALIDATION_ERROR` without creating a second user record.

### AC-1.2 — User Login and Generic Failure Semantics (FR-002)
- **Given** a registered user account in storage,
- **When** `POST /api/auth/login` is called with valid credentials versus wrong password or an unknown email,
- **Then** valid credentials return HTTP `200` with `{token, user: {id, email, display_name}}`, while both wrong password and unknown email return HTTP `401` with the identical generic `AUTHENTICATION_FAILED` error body.

### AC-1.3 — Session Logout and Concurrent Token Isolation (FR-003)
- **Given** a user holding two active bearer tokens (`token_a` and `token_b`) from two separate logins,
- **When** the user calls `POST /api/auth/logout` authenticating with `token_a`,
- **Then** logout returns HTTP `204`, any subsequent protected request with `token_a` returns HTTP `401` `UNAUTHENTICATED`, and `token_b` remains valid for protected requests.

### AC-1.4 — Own Profile Read and Display Name Update (FR-004)
- **Given** an authenticated user calling `GET /api/me` and `PATCH /api/me`,
- **When** the user updates `display_name` to a valid 1–100 character string (or attempts to pass another user's `id`/`email` in the payload),
- **Then** HTTP `200` returns the caller's updated `{id, email, display_name}` persisted across subsequent reads, and no other user's record or caller's email is modified.

---

## 2. Workspaces and Membership

### AC-2.1 — Workspace Creation Establishes Creator as Initial Admin (FR-010)
- **Given** an authenticated user,
- **When** the user submits `POST /api/workspaces` with a valid `name` (1–100 chars),
- **Then** the server returns HTTP `201` `{id, name, role: "ADMIN"}`, persists one initial `ADMIN` membership for the creator, and records a `WORKSPACE_CREATED` activity event.

### AC-2.2 — Multi-Workspace Membership Scoping (FR-011)
- **Given** a user who is a member of Workspace A and Workspace B, and not a member of Workspace C,
- **When** the user calls `GET /api/workspaces` and queries resources under `/api/workspaces/{wid}/`,
- **Then** `GET /api/workspaces` lists only Workspace A and Workspace B with the caller's respective roles, and each workspace endpoint returns strictly the selected workspace's records.

### AC-2.3 — Admin Adds Registered User by Email (FR-012)
- **Given** an `ADMIN` of a workspace and an existing registered user not yet in that workspace,
- **When** the Admin calls `POST /api/workspaces/{wid}/members` with `{email, role}` versus with an unregistered email,
- **Then** the existing user is added once with HTTP `201` and `MEMBER_ADDED` audited, whereas an unknown email (or duplicate member) is rejected with HTTP `422` without creating any user account.

### AC-2.4 — Admin Updates Member Role Immediately (FR-013)
- **Given** a workspace with at least two members including an `ADMIN` and a `MEMBER`,
- **When** the Admin calls `PATCH /api/workspaces/{wid}/members/{userId}` changing the member's role between `MEMBER` and `ADMIN`,
- **Then** HTTP `200` returns the updated membership, `MEMBER_ROLE_CHANGED` is recorded, and the target user's very next request reflects the new role permissions.

### AC-2.5 — Member Removal and Last-Admin Invariant Under Concurrency (FR-014)
- **Given** a workspace where User A is the sole `ADMIN` and User B is a `MEMBER` (or two Admins attempting concurrent self/peer demotion or removal),
- **When** an Admin removes User B versus attempts to remove or demote the last remaining `ADMIN` (sequentially or concurrently),
- **Then** removing User B returns HTTP `204`, while any operation that would leave zero Admins returns HTTP `409` `CONFLICT` and leaves at least one `ADMIN` intact.

### AC-2.6 — Strict Tenant Isolation Against Non-Members (FR-015)
- **Given** an authenticated user who is not a member of Workspace X,
- **When** that user attempts to read or mutate Workspace X's members, projects, issues, comments, activity, or dashboard by direct ID or URL tampering,
- **Then** the server denies every request with HTTP `404` `NOT_FOUND` without leaking whether the target resource exists.

### AC-2.7 — Role-Safe Member Directory Fields (FR-016)
- **Given** a workspace containing both an `ADMIN` user and a `MEMBER` user,
- **When** `GET /api/workspaces/{wid}/members` is called by the `ADMIN` versus by the `MEMBER`,
- **Then** the `ADMIN` receives `{user_id, display_name, role, email}` for each member, whereas the `MEMBER` receives `{user_id, display_name, role}` with `email` omitted.

### AC-2.8 — Member Removal Auto-Unassigns Workspace Issues and Audits (FR-017)
- **Given** a workspace member assigned to two issues in Workspace A and one issue in Workspace B,
- **When** an Admin removes that member from Workspace A via `DELETE /api/workspaces/{wid}/members/{userId}`,
- **Then** both issues in Workspace A have `assignee_id` set to `null`, Workspace A activity records `MEMBER_REMOVED` plus two `MEMBER_ISSUES_UNASSIGNED` events, and the issue assignment in Workspace B remains untouched.

### AC-2.9 — Immediate Revocation and Privilege Transition on Next Request (FR-018)
- **Given** an authenticated user holding an active bearer token whose workspace membership is removed or demoted from `ADMIN` to `MEMBER`,
- **When** that user immediately sends their next request to the workspace (or to an Admin-only endpoint after demotion),
- **Then** the removed user receives HTTP `404` `NOT_FOUND` and the demoted user receives HTTP `403` `FORBIDDEN` without requiring token expiration.

---

## 3. Projects

### AC-3.1 — List and View Active and Archived Projects (FR-020)
- **Given** a workspace containing both active (`archived: false`) and archived (`archived: true`) projects,
- **When** a workspace member calls `GET /api/workspaces/{wid}/projects` or `GET /api/workspaces/{wid}/projects/{pid}`,
- **Then** HTTP `200` returns both active and archived projects with accurate `archived` boolean flags and metadata.

### AC-3.2 — Project Creation Scoped Permanently to Workspace (FR-021)
- **Given** an authenticated member of Workspace A,
- **When** the member calls `POST /api/workspaces/{wid}/projects` with `{name, description}` (and even if a spoofed `workspace_id` is injected in payload or PATCH),
- **Then** HTTP `201` creates the project bound permanently to Workspace A with `archived: false`, emits `PROJECT_CREATED`, and never allows `workspace_id` to change.

### AC-3.3 — Admin-Only Project Metadata Edit and Archiving (FR-022)
- **Given** an active project in a workspace with an `ADMIN` and a `MEMBER`,
- **When** the `MEMBER` versus the `ADMIN` sends `PATCH /api/workspaces/{wid}/projects/{pid}` to update `name`/`description` or set `archived: true`,
- **Then** the `MEMBER` request is rejected with HTTP `403` `FORBIDDEN`, while the `ADMIN` request succeeds with HTTP `200` and emits `PROJECT_UPDATED` or `PROJECT_ARCHIVED`.

### AC-3.4 — Archived Projects Enforce Read-Only Protection (FR-023)
- **Given** a project that has been archived (`archived: true`),
- **When** a member or Admin reads project/issues/comments versus attempts to create, update, or delete an issue or add a comment in that project,
- **Then** all read requests return HTTP `200`, while every write/delete mutation in the archived project is rejected with HTTP `409` `CONFLICT`.

### AC-3.5 — Admin Unarchives Project to Restore Writes (FR-024)
- **Given** an archived project in a workspace,
- **When** a `MEMBER` versus an `ADMIN` calls `PATCH /api/workspaces/{wid}/projects/{pid}` with `{"archived": false}`,
- **Then** the `MEMBER` receives HTTP `403` `FORBIDDEN`, while the `ADMIN` receives HTTP `200` with `archived: false`, `PROJECT_UNARCHIVED` is recorded, and issue/comment writes succeed again.

### AC-3.6 — Archived Projects Excluded From Dashboard Aggregates (FR-025)
- **Given** a workspace having open past-due issues inside an active project and inside an archived project,
- **When** a member requests `GET /api/workspaces/{wid}/dashboard`,
- **Then** issues belonging to the archived project are excluded from `status_totals`, `priority_totals`, `overdue_count`, and `overdue_issue_ids`.

---

## 4. Issues

### AC-4.1 — Issue Creation With Contract Defaults (FR-030)
- **Given** an active project in a workspace,
- **When** a workspace member calls `POST /api/workspaces/{wid}/issues` providing `{project_id, title}` without optional `type`, `priority`, `assignee_id`, or `due_date`,
- **Then** HTTP `201` creates the issue with `type: "BUG"`, `status: "OPEN"`, `priority: "MEDIUM"`, `assignee_id: null`, `due_date: null`, and emits `ISSUE_CREATED`.

### AC-4.2 — Workspace-Scoped Non-Deleted Issue Listing (FR-031)
- **Given** non-deleted and deleted issues in Workspace A plus issues in Workspace B,
- **When** a member of Workspace A calls `GET /api/workspaces/{wid}/issues`,
- **Then** HTTP `200` returns only non-deleted issues belonging to Workspace A and zero rows from Workspace B.

### AC-4.3 — Issue Field Updates Persist and Advance Timestamp (FR-032)
- **Given** an existing non-deleted issue in an active project,
- **When** a workspace member calls `PATCH /api/workspaces/{wid}/issues/{iid}` with updated `title`, `description`, `type`, or `priority`,
- **Then** HTTP `200` returns the persisted field values, `updated_at` is current UTC ISO-8601 (`Z`), and an activity event is recorded.

### AC-4.4 — Assignee Workspace Membership Validation and Clearing (FR-033)
- **Given** an active issue in Workspace A, a member User M in Workspace A, and User X outside Workspace A,
- **When** a member assigns the issue to User X versus assigns to User M and subsequently patches `{"assignee_id": null}`,
- **Then** assigning User X fails with HTTP `422` `VALIDATION_ERROR`, assigning User M succeeds with HTTP `200`, and setting `null` clears `assignee_id` with HTTP `200`.

### AC-4.5 — Admin-Only Issue Deletion (FR-034)
- **Given** an active issue in an active project of a workspace,
- **When** a `MEMBER` versus an `ADMIN` calls `DELETE /api/workspaces/{wid}/issues/{iid}`,
- **Then** the `MEMBER` is denied with HTTP `403` `FORBIDDEN`, whereas the `ADMIN` receives HTTP `204` and `ISSUE_DELETED` is recorded in activity.

### AC-4.6 — Date-Only Due Date Semantics (FR-035)
- **Given** a member creating or updating an issue in an active project,
- **When** `due_date` is supplied as `null`, a past `YYYY-MM-DD`, today's UTC `YYYY-MM-DD`, or a future `YYYY-MM-DD` (versus a malformed timestamp/invalid calendar date),
- **Then** valid `YYYY-MM-DD` dates (including past dates) and `null` succeed with HTTP `200`/`201`, malformed dates fail with HTTP `422`, and `null` due dates are never counted overdue.

### AC-4.7 — Issue List Filters and Pagination Envelope (FR-036)
- **Given** a workspace populated with issues varying across status, priority, assignee, and due dates,
- **When** `GET /api/workspaces/{wid}/issues` is queried with `status`, `priority`, `assignee_id`, `overdue=true|false`, `page`, and `page_size`,
- **Then** HTTP `200` returns `{items, page, page_size, total_items, total_pages}` containing the exact matching subset without overlapping records across pages.

### AC-4.8 — Unrestricted 16-Pair Status Transitions (FR-037)
- **Given** an active issue in an active project,
- **When** a member patches `status` across all 16 ordered pairs among `OPEN`, `IN_PROGRESS`, `RESOLVED`, and `CLOSED` (including `CLOSED` to `OPEN` and same-status updates),
- **Then** every transition succeeds with HTTP `200` without imposing any restricted state-machine graph.

### AC-4.9 — Canonical Activity Event Selection on Issue Patch (FR-038)
- **Given** an active issue in a workspace,
- **When** a member performs (a) a status-only change, (b) an assignee-only set, (c) an assignee-only clear to `null`, and (d) any other or multi-field update,
- **Then** the workspace activity feed records `ISSUE_STATUS_CHANGED`, `ISSUE_ASSIGNED`, `ISSUE_UNASSIGNED`, and `ISSUE_UPDATED` respectively.

### AC-4.10 — Deleted Issues Behave as Absent Across Endpoints (FR-039)
- **Given** an issue deleted by a workspace Admin,
- **When** any member requests `GET` detail on that issue, lists workspace issues, views dashboard totals, posts a comment to it, or views workspace activity,
- **Then** issue detail and comment creation return HTTP `404` `NOT_FOUND`, lists and dashboard exclude the issue, and the `ISSUE_DELETED` event remains preserved in activity.

---

## 5. Comments and Activity

### AC-5.1 — Immutable Comments on Active Non-Deleted Issues (FR-040)
- **Given** a workspace member and an active issue (versus a deleted issue or an issue in an archived project),
- **When** the member calls `POST /api/workspaces/{wid}/issues/{iid}/comments` with `{body}` and `GET` comments list,
- **Then** active issues return HTTP `201` `{id, issue_id, author_id, body, created_at}` and paginated comments, deleted issues return HTTP `404`, and archived projects return HTTP `409`.

### AC-5.2 — Complete Activity Audit Trail for Material Actions (FR-041)
- **Given** workspace members executing workspace, membership, project, issue, and comment mutations,
- **When** `GET /api/workspaces/{wid}/activity` is queried,
- **Then** every mutation produces an `ActivityEvent` containing `{id, workspace_id, actor_id, action, target_type, target_id, created_at}` in UTC ISO-8601 format.

### AC-5.3 — Activity Feed Immutability via Application Interfaces (FR-042)
- **Given** recorded activity events in a workspace,
- **When** any client attempts `POST`, `PUT`, `PATCH`, or `DELETE` against `/api/workspaces/{wid}/activity` or individual event paths,
- **Then** no activity record is modified or deleted and the server rejects the request with HTTP `404` or `405` using the contract error envelope.

### AC-5.4 — Workspace-Scoped Newest-First Paginated Activity Feed (FR-043)
- **Given** multiple chronological activity events in Workspace A and a non-member User X,
- **When** a Workspace A member requests `GET /api/workspaces/{wid}/activity?page=1&page_size=10` versus User X requesting the same URL,
- **Then** the member receives HTTP `200` ordered newest-first with valid pagination metadata, and User X receives HTTP `404` `NOT_FOUND`.

### AC-5.5 — Strict 16-Action Canonical Vocabulary Compliance (FR-044)
- **Given** all lifecycle operations executed across workspaces, members, projects, issues, and comments,
- **When** every emitted `action` field in `GET /api/workspaces/{wid}/activity` is inspected,
- **Then** 100% of emitted action names belong strictly to the 16 canonical strings defined in `06-API-CONTRACT-REFERENCE.md`.

---

## 6. Dashboard

### AC-6.1 — Separate Status and Priority Aggregate Totals (FR-050)
- **Given** a workspace seeded with active-project issues across statuses and priorities alongside deleted issues and archived-project issues,
- **When** a member calls `GET /api/workspaces/{wid}/dashboard`,
- **Then** HTTP `200` returns exact `status_totals` (4 keys) and `priority_totals` (4 keys) counting only non-deleted issues in non-archived projects.

### AC-6.2 — UTC Midnight Overdue Boundary Rule (FR-051)
- **Given** open issues in an active project with `due_date` set to yesterday UTC, today UTC, tomorrow UTC, and `null`, plus past-due issues in `RESOLVED` and `CLOSED` statuses,
- **When** `GET /api/workspaces/{wid}/dashboard` is evaluated regardless of the host OS local timezone,
- **Then** only the open/in-progress issue with `due_date` strictly earlier than current UTC date is counted in `overdue_count` and `overdue_issue_ids` (today UTC, `null`, `RESOLVED`, and `CLOSED` are excluded).

### AC-6.3 — Workspace Isolation on Dashboard Aggregates (FR-052)
- **Given** a user belonging to Workspace A (5 issues) and Workspace B (2 issues),
- **When** the user queries `GET /api/workspaces/{widA}/dashboard` and `GET /api/workspaces/{widB}/dashboard`,
- **Then** each response reflects solely its own workspace's counts and overdue IDs with zero cross-tenant contamination.

### AC-6.4 — Consistency Between Dashboard Overdue IDs and Issue Overdue Filter (FR-053)
- **Given** a workspace containing mixed overdue and non-overdue issues across active and archived projects,
- **When** a member compares `overdue_issue_ids` from `GET /api/workspaces/{wid}/dashboard` against the IDs returned by `GET /api/workspaces/{wid}/issues?overdue=true&page_size=100`,
- **Then** both sets of issue IDs are identical.

---

## 7. Validation, Error Safety, and UX

### AC-7.1 — Strict Input Validation Limits and Public Health Endpoint (FR-060)
- **Given** any client calling `GET /api/health` or sending malformed JSON, missing required fields, oversized strings, trimmed-empty required strings, invalid enums, or invalid date strings to API routes,
- **When** the server processes those requests,
- **Then** `GET /api/health` returns HTTP `200` `{"status": "ok"}` without auth, malformed JSON returns HTTP `400` `VALIDATION_ERROR`, and semantic limit/enum/format violations return HTTP `422` `VALIDATION_ERROR`.

### AC-7.2 — Safe Error Envelope Without Internal Leakage (FR-061)
- **Given** client requests triggering `400`, `401`, `403`, `404`, `405`, `409`, `422`, or unexpected `500` internal exceptions,
- **When** the HTTP error response payload is returned,
- **Then** every response conforms to `{"error": {"code": "...", "message": "..."}}` and never exposes Python tracebacks, SQL text, environment secrets, session tokens, or password hashes.

### AC-7.3 — Responsive Layout and Keyboard-Accessible Primary Workflows (FR-062)
- **Given** a user accessing the browser UI at `375px` mobile width and `1280px` desktop width,
- **When** the user navigates via keyboard to log in, select a workspace, create a project, create/update an issue, and add a comment,
- **Then** all controls have accessible labels and visible focus indicators, loading/empty/error states render clearly, status/priority appear as visible text, and layouts remain operable without horizontal overflow breakage.
