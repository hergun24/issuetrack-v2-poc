"""Runtime configuration sourced from environment variables (SEC-005).

Secrets and tunables are supplied exclusively via environment variables; no
value is hardcoded and `.env.example` documents safe placeholders only.
"""

from __future__ import annotations

import os
from pathlib import Path


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "")
    try:
        return int(raw) if raw.strip() else default
    except ValueError:
        return default


# --- Database -------------------------------------------------------------
DB_PATH = os.environ.get("IT_DB_PATH", "data/issuetrack.db")

# --- scrypt password hashing work factors (SEC-001: modern adaptive hash) --
SCRYPT_N = _env_int("IT_SCRYPT_N", 16384)     # CPU/memory cost (>= 16384)
SCRYPT_R = _env_int("IT_SCRYPT_R", 8)         # block size
SCRYPT_P = _env_int("IT_SCRYPT_P", 1)         # parallelization
SCRYPT_DKLEN = 32                             # derived key length (bytes)

# --- Login brute-force rate limiting (SEC-002) ----------------------------
LOGIN_RATE_LIMIT_MAX = _env_int("IT_LOGIN_RATE_LIMIT_MAX", 10)
LOGIN_RATE_LIMIT_WINDOW_S = _env_int("IT_LOGIN_RATE_LIMIT_WINDOW_S", 60)

# --- Request limits (NFR-006) --------------------------------------------
MAX_BODY_BYTES = _env_int("IT_MAX_BODY_BYTES", 1_048_576)  # 1 MiB

# --- Field limits (06-API-CONTRACT-REFERENCE.md) -------------------------
EMAIL_MIN = 3
EMAIL_MAX = 254
PASSWORD_MIN = 8
PASSWORD_MAX = 128
DISPLAY_NAME_MIN = 1
DISPLAY_NAME_MAX = 100

# --- Workspace / membership limits (06-API-CONTRACT-REFERENCE.md) ---------
WORKSPACE_NAME_MIN = 1
WORKSPACE_NAME_MAX = 100

# --- Project limits (06-API-CONTRACT-REFERENCE.md) -------------------------
PROJECT_NAME_MIN = 1
PROJECT_NAME_MAX = 200
PROJECT_DESCRIPTION_MAX = 2000

# --- Issue / comment limits (06-API-CONTRACT-REFERENCE.md) -----------------
ISSUE_TITLE_MIN = 1  # baseline 1-200 per contract
ISSUE_TITLE_MAX = 200
ISSUE_DESCRIPTION_MAX = 5000
COMMENT_BODY_MIN = 1
COMMENT_BODY_MAX = 2000

# --- Pagination defaults and bounds ---------------------------------------
PAGE_DEFAULT = 1
PAGE_SIZE_DEFAULT = 20
PAGE_SIZE_MIN = 1
PAGE_SIZE_MAX = 100


def ensure_parent_dir(path: str | Path) -> Path:
    """Create the parent directory for a database file path if needed."""
    p = Path(path)
    if str(p.parent):
        p.parent.mkdir(parents=True, exist_ok=True)
    return p
