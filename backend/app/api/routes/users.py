"""User profile and Admin user management REST endpoints."""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models import Restaurant, User, UserRole
from app.schemas import (
    AdminUserUpdateRequest,
    PaginatedResponse,
    UserProfileUpdateRequest,
    UserResponse,
)
from app.services.serializers import serialize_user
from app.utils.pagination import paginate_sequence

logger = logging.getLogger("campusbite.users")

router = APIRouter(tags=["Users"])


@router.get("/users/me", response_model=UserResponse)
@router.get("/user/me", response_model=UserResponse)
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile (password_hash excluded)."""
    return serialize_user(current_user)


@router.patch("/users/me", response_model=UserResponse)
@router.patch("/user/me", response_model=UserResponse)
def update_current_user_profile(
    payload: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update the authenticated user's name or profile image URL."""
    fields_set = payload.model_fields_set
    if "full_name" in fields_set and payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if "profile_url" in fields_set:
        current_user.profile_url = payload.profile_url

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    logger.info("User profile updated user_id=%s", current_user.id)
    return serialize_user(current_user)


@router.get("/users", response_model=PaginatedResponse[UserResponse])
def list_users(
    role: UserRole | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=200),
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """List users with pagination (Admin only; never exposes password hashes)."""
    stmt = select(User).order_by(User.created_at.desc())
    if role is not None:
        stmt = stmt.where(User.role == role)
    users = db.scalars(stmt).all()

    if search and search.strip():
        needle = search.strip().lower()
        users = [
            u
            for u in users
            if needle in u.full_name.lower() or needle in u.email.lower()
        ]

    serialized = [serialize_user(u) for u in users]
    return PaginatedResponse(**paginate_sequence(serialized, page=page, limit=limit))


@router.get("/users/{user_id}", response_model=UserResponse)
def get_user_by_id(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch a user by ID (Admin can fetch any user; non-admin only self)."""
    if current_user.role != UserRole.ADMIN and current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can inspect other users' profiles.",
        )
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return serialize_user(user)


@router.patch("/users/{user_id}", response_model=UserResponse)
def admin_update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdateRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Update a user's profile, role, or restaurant link (Admin only)."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    fields_set = payload.model_fields_set
    if "full_name" in fields_set and payload.full_name is not None:
        target.full_name = payload.full_name.strip()
    if "profile_url" in fields_set:
        target.profile_url = payload.profile_url
    if "restaurant_id" in fields_set:
        if payload.restaurant_id is not None and db.get(Restaurant, payload.restaurant_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced restaurant does not exist.",
            )
        target.restaurant_id = payload.restaurant_id
    if "role" in fields_set and payload.role is not None and payload.role != target.role:
        target.role = payload.role
        target.token_version += 1

    db.add(target)
    db.commit()
    db.refresh(target)
    logger.info("Admin %s updated user_id=%s", admin_user.id, target.id)
    return serialize_user(target)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_user(
    user_id: uuid.UUID,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Delete a user account (Admin only; cannot delete own active admin account)."""
    if admin_user.id == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot delete their own account.",
        )
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    db.delete(target)
    db.commit()
    logger.info("Admin %s deleted user_id=%s", admin_user.id, user_id)
    return None
