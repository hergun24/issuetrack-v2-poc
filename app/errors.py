"""Typed application errors mapped to the standard error envelope.

Every error response (400/401/403/404/405/409/422/429/500) conforms to
`{"error": {"code": "...", "message": "..."}}` per 06-API-CONTRACT-REFERENCE.md
and never leaks stack traces, SQL text, secrets, or hashes (SEC-024).
"""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """Transport-level error carrying an HTTP status and contract error code."""

    def __init__(self, status_code: int, code: str, message: str,
                 details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details

    def to_payload(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            error["details"] = self.details
        return {"error": error}


def validation_error(message: str,
                     details: list[dict[str, Any]] | None = None) -> ApiError:
    """HTTP 422 — semantic validation failure (limits, enums, duplicates...)."""
    return ApiError(422, "VALIDATION_ERROR", message, details)


def malformed_json_error() -> ApiError:
    """HTTP 400 — malformed JSON syntax in request body."""
    return ApiError(400, "VALIDATION_ERROR", "Malformed JSON in request body")


def unauthenticated_error() -> ApiError:
    """HTTP 401 — missing, malformed, or logged-out bearer token."""
    return ApiError(401, "UNAUTHENTICATED", "Authentication required")


def authentication_failed_error() -> ApiError:
    """HTTP 401 — login failure with the generic, non-revealing body."""
    return ApiError(401, "AUTHENTICATION_FAILED",
                    "Invalid email or password")


def not_found_error() -> ApiError:
    """HTTP 404 — unknown endpoint/resource; existence is never revealed."""
    return ApiError(404, "NOT_FOUND", "Resource not found")


def forbidden_error() -> ApiError:
    """HTTP 403 — authenticated workspace MEMBER attempting an ADMIN action."""
    return ApiError(403, "FORBIDDEN", "Insufficient workspace role")


def conflict_error(message: str = "Operation violates workspace invariant"
                   ) -> ApiError:
    """HTTP 409 — last-ADMIN demotion/removal or archived-project mutation."""
    return ApiError(409, "CONFLICT", message)


def last_admin_conflict_error() -> ApiError:
    """HTTP 409 — the operation would leave a workspace with zero ADMINs."""
    return conflict_error(
        "Workspace must retain at least one ADMIN")


def rate_limited_error() -> ApiError:
    """HTTP 429 — too many login attempts within the rate-limit window."""
    return ApiError(429, "RATE_LIMITED", "Too many login attempts")


def internal_error() -> ApiError:
    """HTTP 500 — generic message only; zero internal details leaked."""
    return ApiError(500, "INTERNAL_ERROR", "Internal server error")
