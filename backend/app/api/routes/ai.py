"""AI endpoints: insights, order summaries, chat, and demand predictions with hourly quota."""

import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.core.config import get_settings
from app.core.middleware import SlidingWindowRateLimiter
from app.db.session import get_db
from app.models import User, UserRole
from app.schemas import (
    AIChatRequest,
    AIChatResponse,
    DemandPredictionRequest,
    DemandPredictionResponse,
    InsightsRequest,
    InsightsResponse,
)
from app.services.gemini_insights import (
    generate_ai_chat_reply,
    generate_order_insights,
    predict_restaurant_demand,
)

router = APIRouter(tags=["AI & Insights"])


def _check_ai_rate_limit(request: Request, user: User) -> None:
    """Enforce per-user hourly AI quota after request validation and RBAC succeed."""
    limiter: SlidingWindowRateLimiter | None = getattr(
        request.app.state, "ai_rate_limiter", None
    )
    if limiter is None:
        settings = get_settings()
        limiter = SlidingWindowRateLimiter(
            max_requests=settings.AI_REQUEST_PER_HOUR,
            window_seconds=3600.0,
        )
        request.app.state.ai_rate_limiter = limiter

    allowed, _remaining, reset_seconds = limiter.check(f"ai:{user.id}")
    if not allowed:
        retry_after = max(1, math.ceil(reset_seconds))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"AI rate limit exceeded ({limiter.max_requests} requests per hour per user). "
                "Please try again later."
            ),
            headers={"Retry-After": str(retry_after)},
        )


@router.post("/insights", response_model=InsightsResponse)
@router.post("/ai/insights", response_model=InsightsResponse)
async def get_customer_order_insights(
    request: Request,
    payload: InsightsRequest,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    """Summarize last N orders ('summary') or generate personalized taste insights ('insights')."""
    _check_ai_rate_limit(request, current_user)
    return await generate_order_insights(
        db=db,
        customer=current_user,
        months=payload.months,
        prompt_focus=payload.prompt_focus,
        prompt_type=payload.prompt_type,
        order_limit=payload.order_limit,
    )


@router.post("/ai/summary", response_model=InsightsResponse)
async def summarize_last_five_orders(
    request: Request,
    payload: InsightsRequest | None = None,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    """Summarize the customer's last 5 orders using Gemini (prompt_type='summary')."""
    _check_ai_rate_limit(request, current_user)
    req = payload or InsightsRequest(prompt_type="summary", order_limit=5)
    return await generate_order_insights(
        db=db,
        customer=current_user,
        months=req.months,
        prompt_focus=req.prompt_focus,
        prompt_type="summary",
        order_limit=req.order_limit,
    )


@router.get("/ai/recommendations", response_model=InsightsResponse)
async def get_ai_recommendations(
    request: Request,
    prompt_type: str = Query(default="insights", pattern="^(summary|insights)$"),
    months: int = Query(default=2, ge=1, le=12),
    order_limit: int = Query(default=5, ge=1, le=50),
    focus: str | None = Query(default=None, max_length=300),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    """Return personalized dish insights or last-5-order summary for the customer."""
    _check_ai_rate_limit(request, current_user)
    return await generate_order_insights(
        db=db,
        customer=current_user,
        months=months,
        prompt_focus=focus,
        prompt_type=prompt_type,
        order_limit=order_limit,
    )


@router.post("/ai/chat", response_model=AIChatResponse)
async def ai_food_chat(
    request: Request,
    payload: AIChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Chat-style AI endpoint accepting conversation messages grounded in CampusBite data."""
    _check_ai_rate_limit(request, current_user)
    return await generate_ai_chat_reply(
        db=db,
        user=current_user,
        messages=payload.messages,
        months=payload.months,
    )


@router.post("/ai/predictions/demand", response_model=DemandPredictionResponse)
async def ai_demand_prediction(
    request: Request,
    payload: DemandPredictionRequest,
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Predict upcoming kitchen order demand and prep priorities (Owner or Admin)."""
    _check_ai_rate_limit(request, current_user)
    return await predict_restaurant_demand(
        db=db,
        actor=current_user,
        restaurant_id=payload.restaurant_id,
        lookback_days=payload.lookback_days,
        horizon_hours=payload.horizon_hours,
    )
