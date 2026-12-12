"""Bcrypt password hashing and JWT access/refresh token utilities."""

from datetime import datetime, timedelta, timezone
import hashlib
import uuid

import bcrypt
import jwt
from jwt import InvalidTokenError

from app.core.config import get_settings


def _normalize_bcrypt_secret(password: str) -> bytes:
    """Pre-hash secrets >72 bytes with SHA-256 hex so bcrypt never truncates/errors."""
    raw = password.encode("utf-8")
    if len(raw) > 72:
        return hashlib.sha256(raw).hexdigest().encode("ascii")
    return raw


def hash_password(password: str) -> str:
    """Create a salted irreversible Bcrypt password hash."""
    secret = _normalize_bcrypt_secret(password)
    hashed = bcrypt.hashpw(secret, bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored Bcrypt hash."""
    if not stored_hash or not stored_hash.startswith("$2"):
        return False
    try:
        secret = _normalize_bcrypt_secret(plain_password)
        return bcrypt.checkpw(secret, stored_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(
    *,
    user_id: str,
    email: str,
    role: str,
    token_version: int,
) -> str:
    """Sign a short-lived JWT access token containing user identity, role, and version."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "tv": token_version,
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(
    *,
    user_id: str,
    role: str,
    token_version: int,
) -> str:
    """Sign a longer-lived JWT refresh token bound to token_version."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS)
    payload = {
        "sub": user_id,
        "role": role,
        "tv": token_version,
        "type": "refresh",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str, *, expected_type: str | None = None) -> dict:
    """Decode and cryptographically verify a JWT token and its optional token type."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.JWT_SECRET,
        algorithms=[settings.JWT_ALGORITHM],
    )
    if expected_type is not None and payload.get("type") != expected_type:
        raise InvalidTokenError(f"Expected '{expected_type}' token type.")
    return payload


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    return decode_token(token, expected_type="access")


def get_user_id_from_bearer(auth_header: str | None) -> str | None:
    """Extract user_id from Authorization header for rate limiting without failing."""
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header[7:].strip()
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        sub = payload.get("sub")
        return str(sub) if sub else None
    except InvalidTokenError:
        return None
