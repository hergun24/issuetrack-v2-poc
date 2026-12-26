# API Contract Reference (Common REST/JSON Contract)
Version: 1.0.0 — Normative External Interface

The application MUST implement this exact HTTP/JSON REST API. All responses return `application/json; charset=utf-8` unless the HTTP status is `204` (empty body).

## Global conventions
- **Base URL:** server root (`http://127.0.0.1:8000` locally); all paths below are relative to root.
- **Authentication:** `Authorization: Bearer {token}` header required on every `/api/...` endpoint **except** `public` endpoints (`GET /api/health`, `POST /api/auth/register`, `POST /api/auth/login`). Logout invalidates the used bearer token immediately while leaving other sessions of the same user valid.
- **Authorization levels:** every endpoint below explicitly declares `auth: public`, `auth: bearer` (any authenticated user or current workspace member for `/api/workspaces/{wid}/...`), or `auth: admin` (authenticated current workspace `ADMIN`).
- **Workspace scoping:** all tenant resources live under `/api/workspaces/{wid}/...`. Non-members receive `404 NOT_FOUND` (resource existence hidden).
- **Identifiers:** opaque strings up to 64 chars.
- **Timestamps:** ISO-8601 UTC with second precision and `Z` suffix (example: `2026-11-15T07:30:00Z`).
- **Due dates:** date-only string `YYYY-MM-DD` or `null` (strictly validated calendar date, leading/trailing whitespace rejected; business timezone is UTC).
- **Enums:**
  - Issue `type`: `BUG` | `TASK` (default `BUG` on create)
  - Issue `status`: `OPEN` | `IN_PROGRESS` | `RESOLVED` | `CLOSED` (default `OPEN` on create)
  - Issue `priority`: `LOW` | `MEDIUM` | `HIGH` | `CRITICAL` (default `MEDIUM` on create)
  - Membership `role`: `ADMIN` | `MEMBER`
- **Input validation limits (strings trimmed where applicable):**
  - `email`: 3–254 chars, valid email format, normalized to lowercase, case-insensitively unique
  - `password`: 8–128 chars (untouched whitespace allowed, never trimmed)
  - `display_name`: 1–100 chars after trim
  - `workspace.name`: 1–100 chars after trim
  - `project.name`: 1–200 chars after trim; `project.description`: optional, max 2000 chars (blank/whitespace-only normalized to `null` or empty per schema; consistent JSON string or `null`)
  - `issue.title`: 3–200 chars after trim (or 1–200 per baseline; enforce min 1–3 consistent with unit/integration suite, max 200 after trim); `issue.description`: optional, trimmed, whitespace-only normalized to `null`, max 5000 chars
  - `comment.body`: 1–2000 chars after trim

## Standard error envelope
Every error response (`400`, `401`, `403`, `404`, `405`, `409`, `422`, `429`, `500`) returns:
`{"error": {"code": "{CODE}", "message": "{human_readable_message}"}}` (with optional `"details": [{"field": "...", "reason": "..."}]` on validation errors).

| HTTP Status | Error `code` | Trigger condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Malformed JSON syntax in request body |
| `401` | `UNAUTHENTICATED` | Missing, malformed, or logged-out bearer token on protected endpoint |
| `401` | `AUTHENTICATION_FAILED` | Login failure (identical response body for unknown email and wrong password) |
| `403` | `FORBIDDEN` | Authenticated workspace `MEMBER` attempting an `ADMIN`-only action |
| `404` | `NOT_FOUND` | Unknown endpoint/resource, deleted issue, or workspace resource where caller is not a current member |
| `405` | `METHOD_NOT_ALLOWED` | Unsupported HTTP verb on an existing route |
| `409` | `CONFLICT` | Removing/demoting last workspace `ADMIN`, or mutating issues/comments inside an archived project |
| `422` | `VALIDATION_ERROR` | Semantic validation failure (field limits, invalid enums/dates, duplicate email, unknown member email, non-member assignee) |
| `429` | `RATE_LIMITED` | Too many login attempts within rate-limit window |
| `500` | `INTERNAL_ERROR` | Unhandled server error (generic message only; zero internal details leaked) |

## Pagination envelope
Paginated endpoints (`issues`, `comments`, `activity`) accept query params `page` (integer ≥ 1, default `1`) and `page_size` (integer 1–100, default `20`) and return:
`{"items": [...], "page": 1, "page_size": 20, "total_items": 0, "total_pages": 0}`.

---

## Endpoint specification

| Method & Path | Auth | Success | Request Body / Query | Response Body |
|---|---|---|---|---|
| `GET /api/health` | `public` | `200` | None | `{"status": "ok"}` |
| `POST /api/auth/register` | `public` | `201` | `{email, password, display_name}` | `{id, email, display_name}` (`422` on duplicate email) |
| `POST /api/auth/login` | `public` | `200` | `{email, password}` | `{token, user: {id, email, display_name}}` (`401` on bad credentials) |
| `POST /api/auth/logout` | `bearer` | `204` | None | Empty body (invalidates current bearer token) |
| `GET /api/me` | `bearer` | `200` | None | `{id, email, display_name}` |
| `PATCH /api/me` | `bearer` | `200` | `{display_name}` | `{id, email, display_name}` |
| `GET /api/workspaces` | `bearer` | `200` | None | `{items: [{id, name, role}]}` |
| `POST /api/workspaces` | `bearer` | `201` | `{name}` | `{id, name, role: "ADMIN"}` |
| `GET /api/workspaces/{wid}/members` | `bearer` | `200` | None | `{items: [{user_id, display_name, role, email?}]}` (`email` included only when caller is `ADMIN`) |
| `POST /api/workspaces/{wid}/members` | `admin` | `201` | `{email, role}` | `{user_id, display_name, role, email}` (`422` if email unregistered or already member) |
| `PATCH /api/workspaces/{wid}/members/{userId}` | `admin` | `200` | `{role}` | `{user_id, display_name, role, email}` (`409` if demoting last `ADMIN`) |
| `DELETE /api/workspaces/{wid}/members/{userId}` | `admin` | `204` | None | Empty body; unassigns member's workspace issues (`409` if removing last `ADMIN`) |
| `GET /api/workspaces/{wid}/projects` | `bearer` | `200` | None | `{items: [Project]}` (includes archived projects) |
| `POST /api/workspaces/{wid}/projects` | `bearer` | `201` | `{name, description?}` | `Project` (`{id, workspace_id, name, description, archived, created_at, updated_at}`) |
| `GET /api/workspaces/{wid}/projects/{pid}` | `bearer` | `200` | None | `Project` |
| `PATCH /api/workspaces/{wid}/projects/{pid}` | `admin` | `200` | `{name?, description?, archived?}` | `Project` (`workspace_id` immutable) |
| `GET /api/workspaces/{wid}/issues` | `bearer` | `200` | `?status=&priority=&assignee_id=&overdue=&page=&page_size=` | Paginated `[Issue]` (non-deleted issues of `{wid}`) |
| `POST /api/workspaces/{wid}/issues` | `bearer` | `201` | `{project_id, title, description?, type?, priority?, assignee_id?, due_date?}` | `Issue` (`409` if project archived; `422` if assignee not in `{wid}`) |
| `GET /api/workspaces/{wid}/issues/{iid}` | `bearer` | `200` | None | `Issue` (`404` if deleted or wrong workspace) |
| `PATCH /api/workspaces/{wid}/issues/{iid}` | `bearer` | `200` | `{title?, description?, type?, status?, priority?, assignee_id?, due_date?}` | `Issue` (all 16 status transitions legal; `409` if project archived) |
| `DELETE /api/workspaces/{wid}/issues/{iid}` | `admin` | `204` | None | Empty body (`403` for `MEMBER`; `409` if project archived) |
| `GET /api/workspaces/{wid}/issues/{iid}/comments` | `bearer` | `200` | `?page=&page_size=` | Paginated `[{id, issue_id, author_id, body, created_at}]` |
| `POST /api/workspaces/{wid}/issues/{iid}/comments` | `bearer` | `201` | `{body}` | `{id, issue_id, author_id, body, created_at}` (`404` if issue deleted; `409` if project archived) |
| `GET /api/workspaces/{wid}/activity` | `bearer` | `200` | `?page=&page_size=` | Paginated `[{id, workspace_id, actor_id, action, target_type, target_id, created_at}]` newest-first |
| `GET /api/workspaces/{wid}/dashboard` | `bearer` | `200` | None | `{status_totals, priority_totals, overdue_count, overdue_issue_ids}` |

## Canonical activity vocabulary (exact 16 action strings)
`WORKSPACE_CREATED`, `MEMBER_ADDED`, `MEMBER_REMOVED`, `MEMBER_ROLE_CHANGED`, `MEMBER_ISSUES_UNASSIGNED`, `PROJECT_CREATED`, `PROJECT_UPDATED`, `PROJECT_ARCHIVED`, `PROJECT_UNARCHIVED`, `ISSUE_CREATED`, `ISSUE_UPDATED`, `ISSUE_STATUS_CHANGED`, `ISSUE_ASSIGNED`, `ISSUE_UNASSIGNED`, `ISSUE_DELETED`, `COMMENT_ADDED`.

- **Issue patch event rule:** status-only change emits `ISSUE_STATUS_CHANGED`; assignee-only set emits `ISSUE_ASSIGNED`; assignee-only clear to `null` emits `ISSUE_UNASSIGNED`; any other single-field or multi-field change emits `ISSUE_UPDATED`.
- **Target types:** `workspace` | `user` | `project` | `issue` | `comment`.
- **Dashboard & overdue rule:** counts non-deleted issues in non-archived projects of `{wid}` separately across all 4 statuses (`OPEN`, `IN_PROGRESS`, `RESOLVED`, `CLOSED`) and all 4 priorities (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`). An issue is overdue iff `due_date` is non-null and strictly earlier than current UTC date (`YYYY-MM-DD`), `status` is neither `RESOLVED` nor `CLOSED`, issue is not deleted, and project is not archived.
