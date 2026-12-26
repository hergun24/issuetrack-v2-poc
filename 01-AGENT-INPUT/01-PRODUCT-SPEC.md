# IssueTrack Lite — Product Specification
Version: 1.0.0 (Template v1.0 Compliant Baseline)

## Vision
IssueTrack Lite is a small-team web application to record, assign, discuss, track, and resolve project issues (Bugs and Tasks). It exercises authentication, tenant isolation, role-based authorization, CRUD, state transitions, append-only auditability, dashboard aggregation, automated testing, and operational readiness without enterprise bloat.

## Users and domain concepts
- **User:** authenticated identity; may belong to multiple workspaces simultaneously.
- **Workspace:** strict tenant boundary isolating projects, members, issues, comments, activity, and dashboard aggregates.
- **Membership:** unique user/workspace association with role `ADMIN` or `MEMBER`, scoped to that workspace.
- **Workspace Admin (`ADMIN`):** manages workspace members and projects (including archiving/unarchiving and issue deletion) and performs all normal member work.
- **Workspace Member (`MEMBER`):** creates and views projects, creates/updates issues, assigns issues to current workspace members, posts comments, and views workspace activity and dashboard metrics.
- **Project:** belongs permanently to one workspace; cannot move between workspaces.
- **Issue:** belongs to one project within a workspace; type `BUG` or `TASK`.
- **Comment:** immutable user-authored message attached to an active project's non-deleted issue.
- **Activity event:** append-only audit record of a material business action within a workspace.

## In-scope MVP capabilities

### 1. Authentication and profile
Users register with email, password, and display name, log in to obtain a bearer token, log out to invalidate that session token immediately, and view or update their own display name.

### 2. Workspace and membership management
Any authenticated user can create a workspace and becomes its initial `ADMIN`. An Admin adds already-registered users by email with role `ADMIN` or `MEMBER` (unknown emails are rejected without creating an account).
- Removing a member automatically unassigns all issues assigned to that member in that workspace (`assignee_id` becomes `null`), recording `MEMBER_REMOVED` and one `MEMBER_ISSUES_UNASSIGNED` event per affected issue.
- Role changes and member removals take effect immediately on the affected user's very next request.
- **Last-Admin invariant:** the last `ADMIN` of a workspace can never be removed or demoted, including under concurrent requests.
- **Member field visibility:** `ADMIN` callers see `user_id`, `display_name`, `role`, and `email`; `MEMBER` callers see `user_id`, `display_name`, and `role` (without `email`).

### 3. Projects
Members list, view, and create projects (including viewing archived projects with their `archived` flag). Only Admins edit project metadata or archive/unarchive projects.
- Archived projects remain readable (project detail, issues, comments, activity), but all writes (issue create/update/delete and comment creation) are rejected with HTTP `409`.
- Unarchiving restores write operations. `workspace_id` is permanently immutable.

### 4. Issues and issue listing
Members create, view, and update issues in active projects. Defaults at creation: `type="BUG"`, `status="OPEN"`, `priority="MEDIUM"`. Assignee (when non-null) must be a current member of the same workspace.
- **Free status transitions:** all 16 ordered transitions across `OPEN`, `IN_PROGRESS`, `RESOLVED`, and `CLOSED` (including `CLOSED` to `OPEN` and self-transitions) are valid.
- **Deletion:** only `ADMIN` can delete issues (`204`, audited via `ISSUE_DELETED`). Deleted issues return `404` on detail, disappear from lists and dashboard aggregates, and reject comments.
- **Filtering and pagination:** workspace-scoped list supports `status`, `priority`, `assignee_id`, and `overdue` (`true`/`false`) filters plus `page` and `page_size` pagination.

### 5. Comments and activity feed
Members add immutable comments to non-deleted issues in active projects. The append-only workspace activity feed records all 16 canonical action types with actor, action, target type/id, workspace id, and UTC timestamp, paginated newest-first for current workspace members only.

### 6. Workspace dashboard
Returns two separate aggregate groupings (`status_totals` across all 4 statuses and `priority_totals` across all 4 priorities) plus `overdue_count` and `overdue_issue_ids` for non-deleted issues in active (non-archived) projects of the selected workspace.
- **Overdue rule (UTC):** `due_date` (`YYYY-MM-DD`) is strictly earlier than the current UTC date AND `status` is neither `RESOLVED` nor `CLOSED` AND the issue is not deleted AND its project is not archived. A `due_date` equal to today (UTC) or `null` is never overdue.

### 7. Browser UX
Responsive layout at `375px` and `1280px` widths, explicit loading/empty/success/error states, confirmation before destructive actions, textual status/priority labels (not color alone), accessible form labels, and keyboard navigation across primary journeys.

## Out of scope
Password reset, social OAuth login, MFA, email verification, billing/subscriptions, real-time chat/presence, file attachments, external email/webhook notifications, AI assistant features, custom roles, project-level ACLs, time tracking, sprint boards, CSV/PDF exports, custom fields, localization/i18n, native mobile apps, workspace self-leave, and automated backup/restore tooling.
