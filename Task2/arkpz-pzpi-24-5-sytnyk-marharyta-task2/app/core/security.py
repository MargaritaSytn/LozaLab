"""Password hashing, JWT tokens and device keys."""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import AuthError

_password_hasher = PasswordHasher()  # Argon2id with library defaults


def utc_now() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    """Hash a password with Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password against its Argon2id hash without raising."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_access_token(user_id: uuid.UUID) -> tuple[str, int]:
    """Create a short-lived JWT access token. Returns the token and its TTL in seconds."""
    settings = get_settings()
    ttl = timedelta(minutes=settings.access_token_ttl_min)
    now = utc_now()
    payload = {"sub": str(user_id), "type": "access", "iat": now, "exp": now + ttl}
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, int(ttl.total_seconds())


def decode_access_token(token: str) -> uuid.UUID:
    """Validate an access token and return the user id from its subject."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "access":
            raise AuthError("token_invalid")
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AuthError("token_invalid") from exc


def generate_secret_token(nbytes: int = 32) -> str:
    """Generate a URL-safe random secret (refresh tokens, device keys)."""
    return secrets.token_urlsafe(nbytes)


def sha256_hex(value: str) -> str:
    """SHA-256 digest used to store secrets that are compared, never reversed."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def secrets_equal(plain: str, expected_hash: str | None) -> bool:
    """Constant-time comparison of a plain secret with a stored SHA-256 hash."""
    if not expected_hash:
        return False
    return hmac.compare_digest(sha256_hex(plain), expected_hash)
