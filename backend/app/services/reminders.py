"""Background reminder checker for stale restaurant orders."""

import asyncio
from datetime import datetime, timedelta, timezone
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import AdminReminder, Order, OrderStatus

logger = logging.getLogger("campusbite.reminders")

ACTIVE_RESTAURANT_STALE_STATUSES = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.READY,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def check_stale_orders(db: Session, threshold_minutes: int | None = None) -> list[AdminReminder]:
    """Scan active orders stuck past threshold_minutes and create reminder nudges."""
    settings = get_settings()
    threshold = (
        threshold_minutes
        if threshold_minutes is not None
        else settings.ORDER_STALE_THRESHOLD_MINUTES
    )
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=threshold)

    stmt = select(Order).where(
        Order.status.in_(ACTIVE_RESTAURANT_STALE_STATUSES),
        Order.updated_at <= cutoff,
    )
    stale_orders = db.scalars(stmt).all()

    created_reminders: list[AdminReminder] = []
    for order in stale_orders:
        order_updated = _ensure_utc(order.updated_at)
        existing_stmt = select(AdminReminder).where(
            AdminReminder.order_id == order.id,
            AdminReminder.created_at >= order_updated,
        )
        already_reminded = db.scalars(existing_stmt).first()
        if already_reminded is not None:
            continue

        short_id = str(order.id)[:8]
        elapsed_mins = max(1, int((now - order_updated).total_seconds() // 60))
        if order.status == OrderStatus.PLACED:
            message = (
                f"Order #{short_id} has been waiting in 'placed' for {elapsed_mins} min. "
                "Please accept or update the order promptly."
            )
        elif order.status == OrderStatus.READY and not order.delivery_partner_id:
            message = (
                f"Order #{short_id} has been ready for {elapsed_mins} min "
                "with no delivery partner assigned. Please assign a delivery partner."
            )
        else:
            message = (
                f"Order #{short_id} has remained in '{order.status.value}' for {elapsed_mins} min "
                "without a status update. Please review and advance the order."
            )

        reminder = AdminReminder(
            order_id=order.id,
            restaurant_id=order.restaurant_id,
            message=message,
            is_read=False,
            created_at=now,
        )
        db.add(reminder)
        created_reminders.append(reminder)

    if created_reminders:
        db.commit()
        for r in created_reminders:
            db.refresh(r)
        logger.info("Created %d stale order reminder(s).", len(created_reminders))

    return created_reminders


async def reminder_worker(stop_event: asyncio.Event) -> None:
    """Periodically check for stale orders until application shutdown."""
    settings = get_settings()
    interval = max(5, settings.REMINDER_POLL_INTERVAL_SECONDS)
    logger.info(
        "Started stale-order reminder background worker (interval=%ss, threshold=%sm).",
        interval,
        settings.ORDER_STALE_THRESHOLD_MINUTES,
    )
    while not stop_event.is_set():
        try:
            with SessionLocal() as db:
                check_stale_orders(db)
        except Exception:
            logger.exception("Error in stale-order reminder background worker.")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
    logger.info("Stopped stale-order reminder background worker.")
