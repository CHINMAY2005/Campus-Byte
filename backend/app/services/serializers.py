"""Shared ORM-to-schema serializers and query filter helpers."""

from datetime import date, datetime, time, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    AdminReminder,
    MenuItem,
    Order,
    OrderStatus,
    PaymentLedger,
    PaymentStatus,
    Restaurant,
    ReturnStatus,
    Review,
    User,
)
from app.schemas import (
    AdminReminderResponse,
    MenuItemResponse,
    OrderItemResponse,
    OrderResponse,
    PaymentLedgerResponse,
    RestaurantResponse,
    ReviewResponse,
    UserResponse,
)


def serialize_user(user: User) -> UserResponse:
    return UserResponse.model_validate(user)


def serialize_menu_item(item: MenuItem) -> MenuItemResponse:
    return MenuItemResponse(
        id=item.id,
        restaurant_id=item.restaurant_id,
        name=item.name,
        description=item.description,
        category=item.category,
        price=float(item.price),
        image_url=item.image_url,
        is_veg=item.is_veg,
        is_available=item.is_available,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_review(review: Review) -> ReviewResponse:
    return ReviewResponse(
        id=review.id,
        order_id=review.order_id,
        customer_id=review.customer_id,
        customer_name=review.customer.full_name if review.customer else None,
        rating=review.rating,
        comment=review.comment,
        created_at=review.created_at,
    )


def serialize_payment_entry(entry: PaymentLedger) -> PaymentLedgerResponse:
    return PaymentLedgerResponse(
        id=entry.id,
        order_id=entry.order_id,
        entry_type=entry.entry_type,
        amount=float(entry.amount),
        note=entry.note,
        created_by_user_id=entry.created_by_user_id,
        created_at=entry.created_at,
    )


def serialize_order(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        customer_id=order.customer_id,
        customer_name=order.customer.full_name if order.customer else None,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else None,
        delivery_partner_id=order.delivery_partner_id,
        delivery_partner_name=(
            order.delivery_partner.full_name if order.delivery_partner else None
        ),
        status=order.status,
        delivery_address=order.delivery_address,
        notes=order.notes,
        subtotal=float(order.subtotal),
        payment_status=order.payment_status,
        payment_method=order.payment_method,
        return_status=order.return_status,
        return_reason=order.return_reason,
        placed_at=order.placed_at,
        updated_at=order.updated_at,
        items=[
            OrderItemResponse(
                id=item.id,
                order_id=item.order_id,
                menu_item_id=item.menu_item_id,
                quantity=item.quantity,
                item_name=item.item_name,
                unit_price=float(item.unit_price),
            )
            for item in order.items
        ],
        review=serialize_review(order.review) if order.review else None,
        payment_entries=[
            serialize_payment_entry(entry)
            for entry in sorted(order.payment_entries, key=lambda e: e.created_at)
        ],
    )


def serialize_restaurant(db: Session, restaurant: Restaurant) -> RestaurantResponse:
    stats = db.execute(
        select(
            func.avg(Review.rating),
            func.count(Review.id),
        )
        .join(Order, Review.order_id == Order.id)
        .where(Order.restaurant_id == restaurant.id)
    ).first()
    avg_rating = round(float(stats[0]), 2) if stats and stats[0] is not None else None
    review_count = int(stats[1]) if stats and stats[1] is not None else 0

    return RestaurantResponse(
        id=restaurant.id,
        owner_id=restaurant.owner_id,
        name=restaurant.name,
        description=restaurant.description,
        cuisine=restaurant.cuisine,
        address=restaurant.address,
        contact_phone=restaurant.contact_phone,
        contact_email=restaurant.contact_email,
        image_url=restaurant.image_url,
        is_open=restaurant.is_open,
        prep_time_minutes=restaurant.prep_time_minutes,
        created_at=restaurant.created_at,
        updated_at=restaurant.updated_at,
        avg_rating=avg_rating,
        review_count=review_count,
    )


def serialize_reminder(reminder: AdminReminder) -> AdminReminderResponse:
    return AdminReminderResponse(
        id=reminder.id,
        order_id=reminder.order_id,
        restaurant_id=reminder.restaurant_id,
        restaurant_name=reminder.restaurant.name if reminder.restaurant else None,
        message=reminder.message,
        is_read=reminder.is_read,
        created_at=reminder.created_at,
    )


def query_filtered_orders(
    db: Session,
    *,
    customer_id=None,
    restaurant_id=None,
    delivery_partner_id=None,
    status_filter: OrderStatus | None = None,
    payment_status: PaymentStatus | None = None,
    return_status: ReturnStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = None,
    sort: str = "placed_at_desc",
) -> list[Order]:
    """Query orders with RBAC scope, multi-filters, date bounds, and sorting."""
    stmt = select(Order).options(
        joinedload(Order.items),
        joinedload(Order.customer),
        joinedload(Order.delivery_partner),
        joinedload(Order.restaurant),
        joinedload(Order.review).joinedload(Review.customer),
        joinedload(Order.payment_entries),
    )

    if customer_id is not None:
        stmt = stmt.where(Order.customer_id == customer_id)
    if restaurant_id is not None:
        stmt = stmt.where(Order.restaurant_id == restaurant_id)
    if delivery_partner_id is not None:
        stmt = stmt.where(Order.delivery_partner_id == delivery_partner_id)
    if status_filter is not None:
        stmt = stmt.where(Order.status == status_filter)
    if payment_status is not None:
        stmt = stmt.where(Order.payment_status == payment_status)
    if return_status is not None:
        stmt = stmt.where(Order.return_status == return_status)
    if date_from is not None:
        start_dt = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        stmt = stmt.where(Order.placed_at >= start_dt)
    if date_to is not None:
        end_dt = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        stmt = stmt.where(Order.placed_at <= end_dt)

    sort_map = {
        "placed_at_desc": Order.placed_at.desc(),
        "placed_at_asc": Order.placed_at.asc(),
        "subtotal_desc": Order.subtotal.desc(),
        "subtotal_asc": Order.subtotal.asc(),
        "updated_at_desc": Order.updated_at.desc(),
    }
    stmt = stmt.order_by(sort_map.get(sort, Order.placed_at.desc()))

    orders = db.scalars(stmt).unique().all()

    if search and search.strip():
        needle = search.strip().lower()
        filtered = []
        for order in orders:
            haystack = " ".join(
                filter(
                    None,
                    [
                        str(order.id).lower(),
                        order.delivery_address.lower(),
                        order.customer.full_name.lower() if order.customer else None,
                        order.restaurant.name.lower() if order.restaurant else None,
                        " ".join(item.item_name.lower() for item in order.items),
                    ],
                )
            )
            if needle in haystack:
                filtered.append(order)
        return filtered

    return list(orders)
