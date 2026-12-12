"""Restaurant and MenuItem Pydantic schemas."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.common import validate_safe_url


class RestaurantCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    cuisine: str = Field(default="Multi-Cuisine", min_length=2, max_length=100)
    address: str = Field(min_length=3, max_length=255)
    owner_id: uuid.UUID | None = None
    contact_phone: str | None = Field(default=None, max_length=40)
    contact_email: EmailStr | None = None
    image_url: str | None = Field(default=None, max_length=500)
    is_open: bool = True
    prep_time_minutes: int = Field(default=20, ge=5, le=180)

    @field_validator("image_url")
    @classmethod
    def check_image_url(cls, v: str | None) -> str | None:
        return validate_safe_url(v)


class RestaurantUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    cuisine: str | None = Field(default=None, min_length=2, max_length=100)
    address: str | None = Field(default=None, min_length=3, max_length=255)
    owner_id: uuid.UUID | None = None
    contact_phone: str | None = Field(default=None, max_length=40)
    contact_email: EmailStr | None = None
    image_url: str | None = Field(default=None, max_length=500)
    is_open: bool | None = None
    prep_time_minutes: int | None = Field(default=None, ge=5, le=180)

    @field_validator("image_url")
    @classmethod
    def check_image_url(cls, v: str | None) -> str | None:
        return validate_safe_url(v)


class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID | None = None
    name: str
    description: str | None = None
    cuisine: str
    address: str
    contact_phone: str | None = None
    contact_email: str | None = None
    image_url: str | None = None
    is_open: bool
    prep_time_minutes: int
    created_at: datetime
    updated_at: datetime
    avg_rating: float | None = None
    review_count: int = 0


class MenuItemCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=500)
    category: str = Field(default="Mains", min_length=2, max_length=80)
    price: float = Field(gt=0, le=50000)
    image_url: str | None = Field(default=None, max_length=500)
    is_veg: bool = True
    is_available: bool = True

    @field_validator("image_url")
    @classmethod
    def check_image_url(cls, v: str | None) -> str | None:
        return validate_safe_url(v)


class MenuItemUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    price: float | None = Field(default=None, gt=0, le=50000)
    image_url: str | None = Field(default=None, max_length=500)
    is_veg: bool | None = None
    is_available: bool | None = None

    @field_validator("image_url")
    @classmethod
    def check_image_url(cls, v: str | None) -> str | None:
        return validate_safe_url(v)


class MenuItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    restaurant_id: uuid.UUID
    name: str
    description: str | None = None
    category: str
    price: float
    image_url: str | None = None
    is_veg: bool
    is_available: bool
    created_at: datetime
    updated_at: datetime
