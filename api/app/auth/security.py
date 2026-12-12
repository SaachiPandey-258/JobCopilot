"""Password hashing, signed session cookies, and CSRF helpers."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Response
from itsdangerous import BadSignature, URLSafeSerializer

from app.core.config import settings

SESSION_COOKIE_NAME = "jc_session"
CSRF_COOKIE_NAME = "jc_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

_password_hasher = PasswordHasher()
DUMMY_PASSWORD_HASH = _password_hasher.hash("dummy-timing-equalization-password")


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a datetime to UTC-aware (handles SQLite naive datetimes in tests)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def generate_session_id() -> str:
    """Generate a cryptographically random 32-byte hex session token."""
    return secrets.token_hex(32)


def hash_session_id(raw_session_id: str) -> str:
    """Hash a session token with SHA-256 for storage at rest."""
    return hashlib.sha256(raw_session_id.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate a cryptographically random 32-byte hex CSRF token."""
    return secrets.token_hex(32)


def _serializer() -> URLSafeSerializer:
    return URLSafeSerializer(settings.secret_key, salt="jc-session")


def sign_session_id(session_id: str) -> str:
    """Sign a session ID for storage in an HttpOnly cookie."""
    return _serializer().dumps(session_id)


def unsign_session_id(cookie_value: str) -> str | None:
    """Verify and extract a session ID from a signed cookie value."""
    try:
        raw = _serializer().loads(cookie_value)
    except BadSignature:
        return None
    return raw if isinstance(raw, str) else None


def verify_csrf_token(expected: str, provided: str | None) -> bool:
    """Constant-time comparison of CSRF tokens."""
    if not provided:
        return False
    return hmac.compare_digest(expected, provided)


def set_auth_cookies(response: Response, session_id: str, csrf_token: str) -> None:
    """Set HttpOnly signed session cookie and readable CSRF cookie."""
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=sign_session_id(session_id),
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    """Clear session and CSRF cookies."""
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
