"""Request-body parsing and field validation (SEC-020, AC-7.1).

Rules per 06-API-CONTRACT-REFERENCE.md:
- `email`: 3–254 chars, valid format, normalized to lowercase, unique
  case-insensitively.
- `password`: 8–128 chars, whitespace allowed and never trimmed.
- `display_name`: 1–100 chars after trim.
Malformed JSON -> 400 VALIDATION_ERROR; semantic failures -> 422.
"""

from __future__ import annotations

import datetime
import re
from typing import Any

from . import config, errors

# HTML5-standard email check: local@domain labels; a trailing dot is not
# required, so the 3-char spec minimum ("a@b") is reachable (06-API-CONTRACT
# -REFERENCE.md: "3-254 chars, valid email format").
_EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
                       r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                       r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")


def _fail(field: str, reason: str) -> errors.ApiError:
    return errors.validation_error(
        "Request validation failed",
        [{"field": field, "reason": reason}],
    )


def _require_str(body: dict, field: str) -> str:
    if field not in body:
        raise _fail(field, "is required")
    value = body[field]
    if not isinstance(value, str):
        raise _fail(field, "must be a string")
    return value


def validate_email(value: str) -> str:
    """Return the normalized lowercase email or raise 422."""
    candidate = value.strip()
    if len(candidate) < config.EMAIL_MIN or len(candidate) > config.EMAIL_MAX:
        raise _fail("email", f"must be {config.EMAIL_MIN}-{config.EMAIL_MAX} chars")
    if not _EMAIL_RE.match(candidate):
        raise _fail("email", "must be a valid email address")
    return candidate.lower()


def validate_password(value: str) -> str:
    """Password is never trimmed; length is 8–128 characters."""
    if len(value) < config.PASSWORD_MIN or len(value) > config.PASSWORD_MAX:
        raise _fail("password",
                     f"must be {config.PASSWORD_MIN}-{config.PASSWORD_MAX} chars")
    return value


def validate_display_name(value: str) -> str:
    """Display name is trimmed; 1–100 characters after trim."""
    trimmed = value.strip()
    if len(trimmed) < config.DISPLAY_NAME_MIN or \
            len(trimmed) > config.DISPLAY_NAME_MAX:
        raise _fail("display_name",
                     f"must be {config.DISPLAY_NAME_MIN}-"
                     f"{config.DISPLAY_NAME_MAX} chars")
    return trimmed


def parse_register(body: dict) -> tuple[str, str, str]:
    email = validate_email(_require_str(body, "email"))
    password = validate_password(_require_str(body, "password"))
    display_name = validate_display_name(_require_str(body, "display_name"))
    return email, password, display_name


def parse_login(body: dict) -> tuple[str, str]:
    raw_email = _require_str(body, "email")
    password = _require_str(body, "password")
    if not isinstance(raw_email, str) or not isinstance(password, str):
        raise errors.validation_error("Request validation failed")
    return raw_email.strip().lower(), password


def parse_profile_patch(body: dict) -> dict:
    """Extract only the mutable `display_name`; ignore all other fields.

    AC-1.4: other users' `id`/`email` or the caller's own `email` passed in the
    payload are NOT applied. Non-scalar/unknown keys are simply not copied.
    """
    if "display_name" not in body:
        raise _fail("display_name", "is required")
    return {"display_name": validate_display_name(
        _require_str(body, "display_name"))}


# --- Workspaces & membership (Slice 2) ------------------------------------

ROLE_VALUES = ("ADMIN", "MEMBER")


def validate_role(value: str) -> str:
    """Membership role must be exactly `ADMIN` or `MEMBER`."""
    if value not in ROLE_VALUES:
        raise _fail("role", "must be one of ADMIN, MEMBER")
    return value


def validate_workspace_name(value: str) -> str:
    """Workspace name is trimmed; 1–100 characters after trim."""
    trimmed = value.strip()
    if len(trimmed) < config.WORKSPACE_NAME_MIN or \
            len(trimmed) > config.WORKSPACE_NAME_MAX:
        raise _fail("name",
                    f"must be {config.WORKSPACE_NAME_MIN}-"
                    f"{config.WORKSPACE_NAME_MAX} chars")
    return trimmed


def parse_workspace_create(body: dict) -> dict:
    """POST /api/workspaces body: only `name` is accepted (workspace id is
    server-generated; any `id`/`role`/`workspace_id` in the payload is
    ignored — SEC-013 mass-assignment protection)."""
    return {"name": validate_workspace_name(_require_str(body, "name"))}


def parse_member_add(body: dict) -> dict:
    """POST /api/workspaces/{wid}/members body: `{email, role}`."""
    email = validate_email(_require_str(body, "email"))
    role = validate_role(_require_str(body, "role"))
    return {"email": email, "role": role}


def parse_member_role_patch(body: dict) -> dict:
    """PATCH /api/workspaces/{wid}/members/{userId} body: `{role}`.

    Only `role` is read; `user_id`, `workspace_id`, `email` and any other
    field in the payload are ignored (SEC-013).
    """
    return {"role": validate_role(_require_str(body, "role"))}


# --- Projects (Slice 3) ----------------------------------------------------

ISSUE_TYPE_VALUES = ("BUG", "TASK")
ISSUE_STATUS_VALUES = ("OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED")
ISSUE_PRIORITY_VALUES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")

_DUE_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_project_name(value: str) -> str:
    """Project name is trimmed; 1–200 characters after trim."""
    trimmed = value.strip()
    if len(trimmed) < config.PROJECT_NAME_MIN or \
            len(trimmed) > config.PROJECT_NAME_MAX:
        raise _fail("name",
                    f"must be {config.PROJECT_NAME_MIN}-"
                    f"{config.PROJECT_NAME_MAX} chars")
    return trimmed


def _optional_text(value: object, field: str, max_len: int) -> str | None:
    """Trimmed optional text; whitespace-only (or `null`) normalizes to None."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise _fail(field, "must be a string")
    trimmed = value.strip()
    if trimmed == "":
        return None
    if len(trimmed) > max_len:
        raise _fail(field, f"must be at most {max_len} chars")
    return trimmed


def parse_project_create(body: dict) -> dict:
    """POST /projects body: `{name, description?}`.

    `workspace_id`/`id`/`archived` in the payload are ignored — the project is
    always bound to the URL workspace and starts unarchived (AC-3.2, SEC-013).
    """
    parsed: dict = {"name": validate_project_name(_require_str(body, "name"))}
    if "description" in body:
        parsed["description"] = _optional_text(
            body["description"], "description", config.PROJECT_DESCRIPTION_MAX)
    else:
        parsed["description"] = None
    return parsed


def parse_project_patch(body: dict) -> dict:
    """PATCH /projects/{pid}: any subset of `{name?, description?, archived?}`.

    `workspace_id` is never accepted (immutable, AC-3.2).
    """
    parsed: dict = {}
    if "name" in body:
        parsed["name"] = validate_project_name(
            _require_str(body, "name"))
    if "description" in body:
        parsed["description"] = _optional_text(
            body["description"], "description", config.PROJECT_DESCRIPTION_MAX)
    if "archived" in body:
        archived = body["archived"]
        if not isinstance(archived, bool):
            raise _fail("archived", "must be a boolean")
        parsed["archived"] = archived
    return parsed


# --- Issues (minimal Slice 3 subset) ---------------------------------------


def validate_issue_title(value: str) -> str:
    """Issue title is trimmed; 1–200 characters after trim."""
    trimmed = value.strip()
    if len(trimmed) < config.ISSUE_TITLE_MIN or \
            len(trimmed) > config.ISSUE_TITLE_MAX:
        raise _fail("title",
                    f"must be {config.ISSUE_TITLE_MIN}-"
                    f"{config.ISSUE_TITLE_MAX} chars")
    return trimmed


def validate_enum(field: str, value: object, allowed: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise _fail(field, "must be one of " + ", ".join(allowed))
    return value


def validate_due_date(value: object) -> str | None:
    """Strict `YYYY-MM-DD` calendar date (UTC) or `null` (AC-4.6).

    Leading/trailing whitespace and timestamp forms are rejected.
    """
    if value is None:
        return None
    if not isinstance(value, str) or not _DUE_DATE_RE.match(value):
        raise _fail("due_date", "must be a YYYY-MM-DD date or null")
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        raise _fail("due_date", "must be a valid calendar date") from None
    return value


def validate_assignee_id(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise _fail("assignee_id", "must be a user id string or null")
    return value.strip()


def parse_issue_create(body: dict) -> dict:
    """POST /issues: `{project_id, title, description?, type?, priority?,
    assignee_id?, due_date?}` with contract defaults (AC-4.1).

    `status` is not part of the create contract: new issues always start
    `OPEN` (a client-supplied `status`/`workspace_id` is ignored).
    """
    if "project_id" not in body:
        raise _fail("project_id", "is required")
    raw_pid = body["project_id"]
    if not isinstance(raw_pid, str) or not raw_pid.strip():
        raise _fail("project_id", "must be a string")
    parsed: dict = {
        "project_id": raw_pid.strip(),
        "title": validate_issue_title(_require_str(body, "title")),
        "description": _optional_text(
            body.get("description"), "description",
            config.ISSUE_DESCRIPTION_MAX),
        "type": validate_enum("type", body.get("type", "BUG"),
                              ISSUE_TYPE_VALUES),
        "priority": validate_enum("priority", body.get("priority", "MEDIUM"),
                                  ISSUE_PRIORITY_VALUES),
        "assignee_id": validate_assignee_id(body.get("assignee_id")),
        "due_date": validate_due_date(body.get("due_date")),
    }
    return parsed


def parse_issue_patch(body: dict) -> dict:
    """PATCH /issues/{iid}: any subset of the mutable issue fields.

    `workspace_id`, `project_id`, `id` and `deleted` are never accepted.
    """
    parsed: dict = {}
    if "title" in body:
        parsed["title"] = validate_issue_title(_require_str(body, "title"))
    if "description" in body:
        parsed["description"] = _optional_text(
            body["description"], "description", config.ISSUE_DESCRIPTION_MAX)
    if "type" in body:
        parsed["type"] = validate_enum("type", body["type"],
                                       ISSUE_TYPE_VALUES)
    if "status" in body:
        parsed["status"] = validate_enum("status", body["status"],
                                         ISSUE_STATUS_VALUES)
    if "priority" in body:
        parsed["priority"] = validate_enum("priority", body["priority"],
                                           ISSUE_PRIORITY_VALUES)
    if "assignee_id" in body:
        parsed["assignee_id"] = validate_assignee_id(body["assignee_id"])
    if "due_date" in body:
        parsed["due_date"] = validate_due_date(body["due_date"])
    return parsed


def parse_issue_filters(query_params: Any) -> dict:
    """Parse AC-4.7 issue-list filters from query params.

    Empty values are treated as absent. Invalid enum or boolean values are a
    semantic violation -> `422 VALIDATION_ERROR`.
    """
    filters: dict = {}
    raw_status = query_params.get("status")
    if raw_status not in (None, ""):
        filters["status"] = validate_enum(
            "status", raw_status, ISSUE_STATUS_VALUES)
    raw_priority = query_params.get("priority")
    if raw_priority not in (None, ""):
        filters["priority"] = validate_enum(
            "priority", raw_priority, ISSUE_PRIORITY_VALUES)
    raw_assignee = query_params.get("assignee_id")
    if raw_assignee not in (None, ""):
        filters["assignee_id"] = raw_assignee
    raw_overdue = query_params.get("overdue")
    if raw_overdue not in (None, ""):
        lowered = raw_overdue.lower()
        if lowered == "true":
            filters["overdue"] = True
        elif lowered == "false":
            filters["overdue"] = False
        else:
            raise _fail("overdue", "must be true or false")
    return filters


def parse_comment_create(body: dict) -> dict:
    """POST /issues/{iid}/comments: `{body}` trimmed, 1–2000 chars."""
    raw = _require_str(body, "body")
    trimmed = raw.strip()
    if len(trimmed) < config.COMMENT_BODY_MIN or \
            len(trimmed) > config.COMMENT_BODY_MAX:
        raise _fail("body",
                    f"must be {config.COMMENT_BODY_MIN}-"
                    f"{config.COMMENT_BODY_MAX} chars")
    return {"body": trimmed}


def build_pagination_envelope(items: list, page: int, page_size: int,
                              total_items: int) -> dict:
    """Standard pagination envelope per 06-API-CONTRACT-REFERENCE.md."""
    total_pages = 0 if total_items == 0 else \
        (total_items + page_size - 1) // page_size
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": total_pages,
    }
