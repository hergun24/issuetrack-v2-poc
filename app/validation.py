"""Request-body parsing and field validation (SEC-020, AC-7.1).

Rules per 06-API-CONTRACT-REFERENCE.md:
- `email`: 3–254 chars, valid format, normalized to lowercase, unique
  case-insensitively.
- `password`: 8–128 chars, whitespace allowed and never trimmed.
- `display_name`: 1–100 chars after trim.
Malformed JSON -> 400 VALIDATION_ERROR; semantic failures -> 422.
"""

from __future__ import annotations

import re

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
