"""Password hashing and opaque bearer-token primitives (SEC-001, SEC-003).

- Passwords are stored only as adaptive scrypt hashes (`n`/`r`/`p` work
  factors encoded alongside a per-password random salt). Plaintext or
  reversible storage is prohibited.
- Bearer tokens are opaque random strings (`secrets.token_urlsafe`) whose
  SHA-256 digest is persisted in the `sessions` table; the raw token is never
  written to the database or to logs.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from . import config

_SCRYPT_SCHEME = "scrypt"


def hash_password(password: str) -> str:
    """Return an encoded scrypt hash of `password` with a fresh random salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=config.SCRYPT_N,
        r=config.SCRYPT_R,
        p=config.SCRYPT_P,
        dklen=config.SCRYPT_DKLEN,
    )
    return (
        f"{_SCRYPT_SCHEME}${config.SCRYPT_N}${config.SCRYPT_R}"
        f"${config.SCRYPT_P}${salt.hex()}${derived.hex()}"
    )


def verify_password(password: str, encoded: str | None) -> bool:
    """Constant-time verification of `password` against an encoded hash.

    Returns False (never raises) for missing, NULL, or corrupt stored values.
    """
    if not isinstance(encoded, str) or not encoded:
        return False
    try:
        scheme, n_s, r_s, p_s, salt_hex, expected_hex = encoded.split("$")
        if scheme != _SCRYPT_SCHEME:
            return False
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(bytes.fromhex(expected_hex)),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(derived.hex(), expected_hex)


_DUMMY_SALT = bytes.fromhex("00" * 16)


def burn_password_check(password: str) -> None:
    """Spend comparable CPU on unknown-email logins to flatten timing."""
    hashlib.scrypt(
        password.encode("utf-8"),
        salt=_DUMMY_SALT,
        n=config.SCRYPT_N,
        r=config.SCRYPT_R,
        p=config.SCRYPT_P,
        dklen=config.SCRYPT_DKLEN,
    )


def generate_token() -> str:
    """Opaque random bearer token (never derived from user data)."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """SHA-256 digest of a bearer token, as stored in the sessions table."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
