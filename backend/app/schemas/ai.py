"""AI insights, conversational chat, and demand prediction schemas."""

from typing import Any
import uuid

from pydantic import BaseModel, Field, field_validator


class InsightsRequest(BaseModel):
    prompt_type: str = Field(default="insights", description="'summary' or 'insights'")
    months: int = Field(default=2, ge=1, le=12)
    order_limit: int = Field(default=5, ge=1, le=50)
    prompt_focus: str | None = Field(default=None, max_length=300)

    @field_validator("prompt_type")
    @classmethod
    def check_prompt_type(cls, v: str) -> str:
        normalized = v.strip().lower()
        if normalized not in {"summary", "insights"}:
            raise ValueError("prompt_type must be 'summary' or 'insights'.")
        return normalized


class InsightsResponse(BaseModel):
    source: str
    prompt_type: str = "insights"
    months_analyzed: int
    total_orders: int
    total_spent_inr: float
    top_items: list[dict[str, Any]]
    top_restaurants: list[dict[str, Any]]
    summary: str
    recommendations: list[str]


class AIChatMessage(BaseModel):
    role: str = Field(description="'user' or 'assistant'")
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("role")
    @classmethod
    def check_role(cls, v: str) -> str:
        normalized = v.strip().lower()
        if normalized not in {"user", "assistant"}:
            raise ValueError("Chat message role must be 'user' or 'assistant'.")
        return normalized


class AIChatRequest(BaseModel):
    messages: list[AIChatMessage] = Field(min_length=1, max_length=20)
    months: int = Field(default=2, ge=1, le=12)


class AIChatResponse(BaseModel):
    source: str
    reply: str
    suggested_items: list[str] = []


class DemandPredictionRequest(BaseModel):
    restaurant_id: uuid.UUID | None = None
    lookback_days: int = Field(default=30, ge=7, le=180)
    horizon_hours: int = Field(default=24, ge=1, le=168)


class DemandPredictionResponse(BaseModel):
    source: str
    restaurant_id: uuid.UUID | None = None
    restaurant_name: str
    historical_orders: int
    peak_hours: list[str]
    top_demanded_items: list[dict[str, Any]]
    predicted_orders_next_window: int
    forecast_summary: str
    prep_recommendations: list[str]
