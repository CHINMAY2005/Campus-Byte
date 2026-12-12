"""Authentication and user profile Pydantic schemas."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import UserRole
from app.schemas.common import validate_safe_url


class UserSignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    role: UserRole = UserRole.CUSTOMER
    profile_url: str | None = Field(default=None, max_length=500)
    restaurant_name: str | None = Field(default=None, min_length=2, max_length=150)
    restaurant_cuisine: str | None = Field(default="Multi-Cuisine", max_length=100)
    restaurant_address: str | None = Field(default="Campus Food Court", max_length=255)
    restaurant_phone: str | None = Field(default=None, max_length=40)

    @field_validator("profile_url")
    @classmethod
    def check_profile_url(cls, v: str | None) -> str | None:
        return validate_safe_url(v)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    profile_url: str | None = Field(default=None, max_length=500)

    @field_validator("profile_url")
    @classmethod
    def check_profile_url(cls, v: str | None) -> str | None:
        return validate_safe_url(v)


class AdminUserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    role: UserRole | None = None
    restaurant_id: uuid.UUID | None = None
    profile_url: str | None = Field(default=None, max_length=500)

    @field_validator("profile_url")
    @classmethod
    def check_profile_url(cls, v: str | None) -> str | None:
        return validate_safe_url(v)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: UserRole
    restaurant_id: uuid.UUID | None = None
    profile_url: str | None = None
    created_at: datetime
    updated_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserResponse


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=10)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=10)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)
