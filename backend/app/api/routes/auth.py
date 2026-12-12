"""Authentication, token refresh, logout revocation, and password security endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import (
    bearer_scheme,
    get_current_user,
    revoke_token_payload,
    validate_user_from_token_payload,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models import Restaurant, User, UserRole
from app.schemas import (
    AuthTokenResponse,
    ChangePasswordRequest,
    LogoutRequest,
    MessageResponse,
    RefreshTokenRequest,
    UserLoginRequest,
    UserProfileUpdateRequest,
    UserResponse,
    UserSignupRequest,
)
from app.services.serializers import serialize_user

logger = logging.getLogger("campusbite.auth")

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _issue_token_pair(user: User) -> AuthTokenResponse:
    return AuthTokenResponse(
        access_token=create_access_token(
            user_id=str(user.id),
            email=user.email,
            role=user.role.value,
            token_version=user.token_version,
        ),
        refresh_token=create_refresh_token(
            user_id=str(user.id),
            role=user.role.value,
            token_version=user.token_version,
        ),
        user=serialize_user(user),
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
@router.post("/signup", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserSignupRequest, db: Session = Depends(get_db)):
    """Register a new customer, restaurant owner, or delivery partner."""
    if payload.role == UserRole.ADMIN:
        logger.warning("Blocked public admin signup attempt for email=%s", payload.email)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin accounts cannot be created via public signup.",
        )

    normalized_email = payload.email.strip().lower()
    existing = db.scalars(select(User).where(User.email == normalized_email)).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    restaurant = None
    if payload.role == UserRole.RESTAURANT_OWNER:
        if not payload.restaurant_name or not payload.restaurant_name.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="restaurant_name is required when registering as a restaurant owner.",
            )
        restaurant = Restaurant(
            name=payload.restaurant_name.strip(),
            cuisine=(payload.restaurant_cuisine or "Multi-Cuisine").strip(),
            address=(payload.restaurant_address or "Campus Food Court").strip(),
            contact_phone=payload.restaurant_phone,
            contact_email=normalized_email,
            is_open=True,
        )
        db.add(restaurant)
        db.flush()

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=payload.role,
        restaurant_id=restaurant.id if restaurant else None,
        profile_url=payload.profile_url,
    )
    db.add(user)
    db.flush()

    if restaurant is not None:
        restaurant.owner_id = user.id
        db.add(restaurant)

    db.commit()
    db.refresh(user)

    logger.info("User registered user_id=%s role=%s", user.id, user.role.value)
    return _issue_token_pair(user)


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
    """Authenticate a user with email and password and issue access + refresh JWTs."""
    normalized_email = payload.email.strip().lower()
    user = db.scalars(select(User).where(User.email == normalized_email)).first()

    if user is None or not verify_password(payload.password, user.password_hash):
        logger.warning("Failed login attempt for email=%s", normalized_email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    logger.info("User logged in user_id=%s role=%s", user.id, user.role.value)
    return _issue_token_pair(user)


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_tokens(
    _request: Request,
    payload: RefreshTokenRequest | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    """Issue a new access + refresh JWT pair from a valid refresh token (with rotation)."""
    raw_refresh = payload.refresh_token if payload else None
    if raw_refresh:
        try:
            decoded = decode_token(raw_refresh, expected_type="refresh")
        except InvalidTokenError:
            logger.warning("Rejected invalid or expired refresh token.")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user = validate_user_from_token_payload(db, decoded)
        revoke_token_payload(db, decoded)
        db.commit()
        logger.info("Rotated refresh token for user_id=%s", user.id)
        return _issue_token_pair(user)

    if credentials and credentials.scheme.lower() == "bearer":
        try:
            decoded = decode_token(credentials.credentials, expected_type="access")
        except InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Access token expired or invalid. Provide a valid refresh_token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user = validate_user_from_token_payload(db, decoded)
        revoke_token_payload(db, decoded)
        db.commit()
        logger.info("Refreshed active access session for user_id=%s", user.id)
        return _issue_token_pair(user)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Provide refresh_token or an active Bearer token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    payload: LogoutRequest | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    """Revoke the caller's current access and/or refresh JWT so it cannot be reused."""
    revoked_any = False

    if credentials and credentials.scheme.lower() == "bearer":
        try:
            access_payload = decode_token(credentials.credentials, expected_type="access")
            revoke_token_payload(db, access_payload)
            revoked_any = True
        except InvalidTokenError:
            pass

    if payload and payload.refresh_token:
        try:
            refresh_payload = decode_token(payload.refresh_token, expected_type="refresh")
            revoke_token_payload(db, refresh_payload)
            revoked_any = True
        except InvalidTokenError:
            pass

    if revoked_any:
        db.commit()
    logger.info("Processed logout revoked_any=%s", revoked_any)
    return MessageResponse(message="Logged out successfully.")


@router.post("/change-password", response_model=AuthTokenResponse)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change password, invalidate all older tokens via token_version, and return fresh JWTs."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )

    current_user.password_hash = hash_password(payload.new_password)
    current_user.token_version += 1
    db.add(current_user)
    db.commit()
    db.refresh(current_user)

    logger.info("Password changed and tokens rotated for user_id=%s", current_user.id)
    return _issue_token_pair(current_user)


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile (never exposes password_hash)."""
    return serialize_user(current_user)


@router.patch("/me", response_model=UserResponse)
def update_profile(
    payload: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update the authenticated user's full name or profile image URL."""
    fields_set = payload.model_fields_set
    if "full_name" in fields_set and payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if "profile_url" in fields_set:
        current_user.profile_url = payload.profile_url

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    logger.info("Profile updated user_id=%s", current_user.id)
    return serialize_user(current_user)
