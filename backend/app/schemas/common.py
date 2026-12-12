"""Common Pydantic schemas including generic pagination, messages, and logs."""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """Standard paginated response wrapper with items array and pagination metadata."""

    items: list[T]
    page: int
    limit: int
    total: int
    pages: int


class MessageResponse(BaseModel):
    message: str


class HealthResponse(BaseModel):
    status: str
    service: str


class ClientLogRequest(BaseModel):
    level: str = Field(default="error", max_length=20)
    message: str = Field(min_length=1, max_length=1000)
    route: str | None = Field(default=None, max_length=200)
    context: dict[str, Any] | None = None


class ClientLogResponse(BaseModel):
    status: str


def validate_safe_url(value: str | None) -> str | None:
    """Allow only http:// or https:// URLs (or None) to prevent javascript: XSS URLs."""
    from urllib.parse import urlparse

    if value is None:
        return None
    trimmed = value.strip()
    if not trimmed:
        return None
    parsed = urlparse(trimmed)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be a valid http:// or https:// address.")
    return trimmed
