"""Authentication, token revocation, and role-based access control dependencies."""

from datetime import datetime, timedelta, timezone
import logging
from typing import Callable
import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import RevokedToken, User, UserRole

logger = logging.getLogger("campusbite.security")

bearer_scheme = HTTPBearer(auto_error=False)


def is_token_revoked(db: Session, jti: str | None) -> bool:
    """Return True if a token's jti has been explicitly revoked."""
    if not jti:
        return True
    return db.get(RevokedToken, jti) is not None


def revoke_token_payload(db: Session, payload: dict) -> None:
    """Persist a token's jti in revoked_tokens so it cannot be reused before expiry."""
    jti = payload.get("jti")
    sub = payload.get("sub")
    exp_ts = payload.get("exp")
    if not jti or not sub:
        return
    if db.get(RevokedToken, jti) is not None:
        return
    try:
        user_uuid = uuid.UUID(str(sub))
    except ValueError:
        return
    expires_at = (
        datetime.fromtimestamp(int(exp_ts), tz=timezone.utc)
        if exp_ts
        else datetime.now(timezone.utc) + timedelta(days=1)
    )
    db.add(RevokedToken(jti=str(jti), user_id=user_uuid, expires_at=expires_at))


def validate_user_from_token_payload(db: Session, payload: dict) -> User:
    """Validate token revocation, user existence, token_version, and role consistency."""
    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token subject.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if is_token_revoked(db, payload.get("jti")):
        logger.warning("Rejected revoked JWT token jti=%s", payload.get("jti"))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, user_id)
    if user is None:
        logger.warning("Token referenced nonexistent user_id=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.get("tv") != user.token_version:
        logger.warning("Rejected stale token_version for user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is no longer valid (credentials updated). Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.get("role") and payload.get("role") != user.role.value:
        logger.warning("Rejected token with stale role claim for user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User role changed. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate caller via Bearer access JWT and return verified User record."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        logger.warning("Rejected invalid or expired JWT token.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return validate_user_from_token_payload(db, payload)


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Dependency factory enforcing server-side role-based access control."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            logger.warning(
                "RBAC denied user=%s role=%s required=%s",
                current_user.id,
                current_user.role.value,
                [r.value for r in allowed_roles],
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return current_user

    return _checker
