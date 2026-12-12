"""Gemini AI order insights, recommendations, chat, and demand forecasting."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
import logging
from typing import Any
import uuid

from fastapi import HTTPException, status
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models import MenuItem, Order, OrderStatus, Restaurant, User, UserRole
from app.schemas import (
    AIChatMessage,
    AIChatResponse,
    DemandPredictionResponse,
    InsightsResponse,
)

logger = logging.getLogger("campusbite.gemini")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _strip_json_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


async def _call_gemini_json(
    system_instruction: str,
    contents: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Invoke Gemini generateContent expecting JSON output; return None on fallback."""
    settings = get_settings()
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key:
        return None

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent"
    )
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                params={"key": api_key},
                json={
                    "system_instruction": {"parts": [{"text": system_instruction}]},
                    "contents": contents,
                    "generationConfig": {
                        "temperature": 0.4,
                        "responseMimeType": "application/json",
                    },
                },
            )
        if resp.status_code != 200:
            logger.warning(
                "Gemini API returned status=%s body=%s; using fallback analytics.",
                resp.status_code,
                resp.text[:300],
            )
            return None

        data = resp.json()
        text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        return json.loads(_strip_json_fences(text))
    except Exception as exc:
        logger.warning("Gemini API call failed (%s); using fallback analytics.", exc)
        return None


def _build_fallback_insights(
    prompt_type: str,
    months: int,
    total_orders: int,
    total_spent: float,
    top_items: list[dict],
    top_restaurants: list[dict],
    history_digest: list[dict],
    catalog_suggestions: list[str],
) -> tuple[str, list[str]]:
    if total_orders == 0:
        return (
            f"You haven't placed any orders in the selected window yet. "
            "Browse open campus kitchens to start building your personalized taste profile!",
            catalog_suggestions[:3] or [
                "Try a signature combo meal from Spice Junction.",
                "Grab an iced cold brew and croissant from Midnight Brew Cafe.",
            ],
        )

    fav_item = top_items[0]["item_name"] if top_items else "your favorite dishes"
    fav_rest = top_restaurants[0]["restaurant_name"] if top_restaurants else "campus kitchens"
    avg_order = round(total_spent / total_orders, 2)

    if prompt_type == "summary":
        bullets = [
            f"Order #{entry['order_id'][:8]} ({entry['date']}, {entry['status']}): "
            f"{', '.join(entry['items'])} from {entry['restaurant']} — INR {entry['total_inr']:.2f}"
            for entry in history_digest
        ]
        summary = (
            f"Summary of your last {total_orders} order(s) totaling INR {total_spent:.2f} "
            f"(avg INR {avg_order:.2f}/order), led by {fav_rest}."
        )
        return summary, bullets[:5]

    summary = (
        f"Over the past {months} month(s), you placed {total_orders} order(s) totaling "
        f"INR {total_spent:.2f} (avg INR {avg_order:.2f}/order). Your go-to spot is "
        f"{fav_rest}, and you ordered {fav_item} most frequently."
    )
    recs = [
        f"Reorder your favorite '{fav_item}' from {fav_rest} on busy study days.",
        *catalog_suggestions[:2],
    ]
    return summary, recs[:4]


def _gather_customer_digest(
    db: Session,
    customer_id: uuid.UUID,
    months: int,
    *,
    prompt_type: str = "insights",
    order_limit: int = 5,
):
    stmt = (
        select(Order)
        .options(joinedload(Order.items), joinedload(Order.restaurant))
        .where(
            Order.customer_id == customer_id,
            Order.status != OrderStatus.CANCELLED,
        )
        .order_by(Order.placed_at.desc())
    )
    if prompt_type == "summary":
        stmt = stmt.limit(order_limit)
    else:
        cutoff = datetime.now(timezone.utc) - timedelta(days=30 * months)
        stmt = stmt.where(Order.placed_at >= cutoff)

    orders = db.scalars(stmt).unique().all()

    item_counts: Counter[str] = Counter()
    item_spend: defaultdict[str, float] = defaultdict(float)
    rest_counts: Counter[str] = Counter()
    rest_spend: defaultdict[str, float] = defaultdict(float)
    ordered_item_names: set[str] = set()
    total_spent = 0.0
    history_digest = []

    for order in orders:
        subtotal = float(order.subtotal)
        total_spent += subtotal
        rest_name = order.restaurant.name if order.restaurant else "Campus Restaurant"
        rest_counts[rest_name] += 1
        rest_spend[rest_name] += subtotal

        line_items = []
        for item in order.items:
            item_counts[item.item_name] += item.quantity
            item_spend[item.item_name] += float(item.unit_price) * item.quantity
            ordered_item_names.add(item.item_name)
            line_items.append(f"{item.quantity}x {item.item_name}")

        history_digest.append(
            {
                "order_id": str(order.id),
                "date": _ensure_utc(order.placed_at).strftime("%Y-%m-%d"),
                "placed_at": _ensure_utc(order.placed_at).isoformat(),
                "status": order.status.value,
                "restaurant": rest_name,
                "items": line_items,
                "total_inr": round(subtotal, 2),
            }
        )

    top_items = [
        {"item_name": name, "quantity": count, "total_spent_inr": round(item_spend[name], 2)}
        for name, count in item_counts.most_common(5)
    ]
    top_restaurants = [
        {"restaurant_name": name, "order_count": count, "total_spent_inr": round(rest_spend[name], 2)}
        for name, count in rest_counts.most_common(5)
    ]

    available_items = db.scalars(
        select(MenuItem)
        .join(Restaurant)
        .where(MenuItem.is_available.is_(True), Restaurant.is_open.is_(True))
        .limit(20)
    ).all()
    catalog_for_prompt = [
        f"{m.name} ({m.category}, INR {float(m.price):.0f}, {'Veg' if m.is_veg else 'Non-Veg'})"
        for m in available_items
    ]
    novel_suggestions = [
        f"Try '{m.name}' (INR {float(m.price):.0f}) in {m.category}."
        for m in available_items
        if m.name not in ordered_item_names
    ]

    return {
        "orders": orders,
        "total_spent": round(total_spent, 2),
        "top_items": top_items,
        "top_restaurants": top_restaurants,
        "history_digest": history_digest,
        "catalog_for_prompt": catalog_for_prompt,
        "novel_suggestions": novel_suggestions,
    }


async def generate_order_insights(
    db: Session,
    customer: User,
    months: int = 2,
    prompt_focus: str | None = None,
    prompt_type: str = "insights",
    order_limit: int = 5,
) -> InsightsResponse:
    """Summarize last N orders ('summary') or generate personalized taste insights ('insights')."""
    normalized_type = prompt_type.strip().lower() if prompt_type else "insights"
    digest = _gather_customer_digest(
        db,
        customer.id,
        months,
        prompt_type=normalized_type,
        order_limit=order_limit,
    )
    orders = digest["orders"]

    if not orders:
        summary, recs = _build_fallback_insights(
            normalized_type, months, 0, 0.0, [], [], [], digest["novel_suggestions"]
        )
        return InsightsResponse(
            source="local_analytics",
            prompt_type=normalized_type,
            months_analyzed=months,
            total_orders=0,
            total_spent_inr=0.0,
            top_items=[],
            top_restaurants=[],
            summary=summary,
            recommendations=recs,
        )

    prompt_payload = {
        "customer_name": customer.full_name,
        "prompt_type": normalized_type,
        "months_analyzed": months,
        "total_orders": len(orders),
        "total_spent_inr": digest["total_spent"],
        "top_items": digest["top_items"],
        "top_restaurants": digest["top_restaurants"],
        "orders": digest["history_digest"][:25],
        "available_campus_dishes": digest["catalog_for_prompt"][:15],
        "customer_focus": prompt_focus
        or (
            f"Summarize my last {len(orders)} orders with dates, items, statuses, and totals."
            if normalized_type == "summary"
            else "Summarize ordering habits and suggest dishes I might enjoy."
        ),
    }
    if normalized_type == "summary":
        system_instruction = (
            "You are CampusBite's concise order summary assistant. Summarize the customer's "
            "last orders (up to 5) using their order IDs, dates, statuses, items, and INR totals. "
            "Return strictly valid JSON with keys: 'summary' (2-3 crisp sentences covering the "
            "recent orders and total spend) and 'recommendations' (array of bullet lines recapping "
            "each recent order and one helpful reorder tip). Do not include markdown fences."
        )
    else:
        system_instruction = (
            "You are CampusBite's concise order insights assistant. Analyze the customer's "
            "past order history and return strictly valid JSON with keys: "
            "'summary' (2-3 crisp sentences summarizing ordering patterns, favorite dishes, "
            "and spend in INR) and 'recommendations' (array of 3-4 short, specific dish or "
            "meal recommendations based on their taste and available campus dishes). "
            "Do not include markdown code fences or extra keys."
        )

    parsed = await _call_gemini_json(
        system_instruction,
        [{"role": "user", "parts": [{"text": json.dumps(prompt_payload)}]}],
    )
    if parsed:
        summary = str(parsed.get("summary", "")).strip()
        recs = [str(r).strip() for r in parsed.get("recommendations", []) if str(r).strip()]
        if summary and recs:
            return InsightsResponse(
                source="gemini",
                prompt_type=normalized_type,
                months_analyzed=months,
                total_orders=len(orders),
                total_spent_inr=digest["total_spent"],
                top_items=digest["top_items"],
                top_restaurants=digest["top_restaurants"],
                summary=summary,
                recommendations=recs[:5],
            )

    summary, recs = _build_fallback_insights(
        normalized_type,
        months,
        len(orders),
        digest["total_spent"],
        digest["top_items"],
        digest["top_restaurants"],
        digest["history_digest"],
        digest["novel_suggestions"],
    )
    return InsightsResponse(
        source="local_analytics",
        prompt_type=normalized_type,
        months_analyzed=months,
        total_orders=len(orders),
        total_spent_inr=digest["total_spent"],
        top_items=digest["top_items"],
        top_restaurants=digest["top_restaurants"],
        summary=summary,
        recommendations=recs,
    )


async def generate_ai_chat_reply(
    db: Session,
    user: User,
    messages: list[AIChatMessage],
    months: int = 2,
) -> AIChatResponse:
    """Answer conversational CampusBite food & order queries grounded in user history and menus."""
    digest = _gather_customer_digest(db, user.id, months)
    context_summary = {
        "user_name": user.full_name,
        "role": user.role.value,
        "past_orders_count": len(digest["orders"]),
        "total_spent_inr": digest["total_spent"],
        "top_items": digest["top_items"],
        "top_restaurants": digest["top_restaurants"],
        "available_campus_dishes": digest["catalog_for_prompt"][:15],
    }

    system_instruction = (
        "You are CampusBite's helpful food discovery assistant. Use the provided campus menu "
        "and customer order history context to answer concisely. Return strictly valid JSON "
        "with keys 'reply' (string) and 'suggested_items' (array of up to 3 short dish strings)."
    )
    gemini_contents = [
        {"role": "user", "parts": [{"text": f"Context: {json.dumps(context_summary)}"}]},
        *[
            {
                "role": "model" if m.role == "assistant" else "user",
                "parts": [{"text": m.content}],
            }
            for m in messages
        ],
    ]
    parsed = await _call_gemini_json(system_instruction, gemini_contents)
    if parsed:
        reply = str(parsed.get("reply", "")).strip()
        suggested = [str(x).strip() for x in parsed.get("suggested_items", []) if str(x).strip()]
        if reply:
            return AIChatResponse(source="gemini", reply=reply, suggested_items=suggested[:3])

    last_question = messages[-1].content.strip()
    if digest["orders"]:
        fav = digest["top_items"][0]["item_name"] if digest["top_items"] else "your favorite meal"
        rest = (
            digest["top_restaurants"][0]["restaurant_name"]
            if digest["top_restaurants"]
            else "Campus Kitchens"
        )
        reply = (
            f"Based on your {len(digest['orders'])} order(s) over the past {months} month(s) "
            f"(INR {digest['total_spent']:.2f} spent), your top dish is {fav} from {rest}. "
            f"Regarding '{last_question[:80]}', check out the suggested campus dishes below!"
        )
    else:
        reply = (
            f"Hi {user.full_name}! You don't have recent orders yet, so here are popular open "
            f"campus picks for '{last_question[:80]}'."
        )
    return AIChatResponse(
        source="local_analytics",
        reply=reply,
        suggested_items=digest["novel_suggestions"][:3] or digest["catalog_for_prompt"][:3],
    )


async def predict_restaurant_demand(
    db: Session,
    actor: User,
    restaurant_id: uuid.UUID | None = None,
    lookback_days: int = 30,
    horizon_hours: int = 24,
) -> DemandPredictionResponse:
    """Forecast upcoming order volume and top prep items for a restaurant owner or admin."""
    target_rest_id = restaurant_id
    if actor.role == UserRole.RESTAURANT_OWNER:
        if not actor.restaurant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No restaurant is linked to this owner account.",
            )
        if target_rest_id and target_rest_id != actor.restaurant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Restaurant owners can only forecast demand for their own restaurant.",
            )
        target_rest_id = actor.restaurant_id

    restaurant_name = "All Campus Restaurants"
    if target_rest_id:
        rest = db.get(Restaurant, target_rest_id)
        if rest is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")
        restaurant_name = rest.name

    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    stmt = (
        select(Order)
        .options(joinedload(Order.items))
        .where(Order.placed_at >= cutoff, Order.status != OrderStatus.CANCELLED)
    )
    if target_rest_id:
        stmt = stmt.where(Order.restaurant_id == target_rest_id)
    orders = db.scalars(stmt).unique().all()

    hour_counts: Counter[int] = Counter()
    item_counts: Counter[str] = Counter()
    for order in orders:
        placed = _ensure_utc(order.placed_at)
        hour_counts[placed.hour] += 1
        for item in order.items:
            item_counts[item.item_name] += item.quantity

    peak_hours = [f"{hr:02d}:00-{hr:02d}:59 UTC" for hr, _ in hour_counts.most_common(3)]
    top_demanded = [{"item_name": name, "quantity": qty} for name, qty in item_counts.most_common(5)]

    daily_rate = len(orders) / max(1, lookback_days)
    predicted_orders = max(1 if orders else 0, round(daily_rate * (horizon_hours / 24.0)))

    payload = {
        "restaurant_name": restaurant_name,
        "lookback_days": lookback_days,
        "horizon_hours": horizon_hours,
        "historical_orders": len(orders),
        "predicted_orders_next_window": predicted_orders,
        "peak_hours": peak_hours,
        "top_demanded_items": top_demanded,
    }
    system_instruction = (
        "You are CampusBite's kitchen demand planning assistant. Return strictly valid JSON "
        "with keys 'forecast_summary' (2 crisp sentences) and 'prep_recommendations' "
        "(array of 3 concise kitchen prep or staffing tips)."
    )
    parsed = await _call_gemini_json(
        system_instruction,
        [{"role": "user", "parts": [{"text": json.dumps(payload)}]}],
    )
    if parsed:
        summary = str(parsed.get("forecast_summary", "")).strip()
        tips = [str(t).strip() for t in parsed.get("prep_recommendations", []) if str(t).strip()]
        if summary and tips:
            return DemandPredictionResponse(
                source="gemini",
                restaurant_id=target_rest_id,
                restaurant_name=restaurant_name,
                historical_orders=len(orders),
                peak_hours=peak_hours,
                top_demanded_items=top_demanded,
                predicted_orders_next_window=predicted_orders,
                forecast_summary=summary,
                prep_recommendations=tips[:4],
            )

    top_dish = top_demanded[0]["item_name"] if top_demanded else "signature menu items"
    peak_str = ", ".join(peak_hours) if peak_hours else "12:00-14:00 & 19:00-21:00"
    summary = (
        f"Based on {len(orders)} order(s) over the past {lookback_days} day(s), "
        f"{restaurant_name} is projected to receive ~{predicted_orders} order(s) in the next "
        f"{horizon_hours} hour(s), with peak demand around {peak_str}."
    )
    tips = [
        f"Pre-prep ingredients for '{top_dish}' ahead of peak hours.",
        "Ensure at least one delivery partner is ready prior to peak dinner/lunch rushes.",
        "Monitor pending orders promptly to avoid stale-order reminder nudges.",
    ]
    return DemandPredictionResponse(
        source="local_analytics",
        restaurant_id=target_rest_id,
        restaurant_name=restaurant_name,
        historical_orders=len(orders),
        peak_hours=peak_hours,
        top_demanded_items=top_demanded,
        predicted_orders_next_window=predicted_orders,
        forecast_summary=summary,
        prep_recommendations=tips,
    )
