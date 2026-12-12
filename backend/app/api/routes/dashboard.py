"""Unified /dashboard route, reminders bell, and client logging."""

from datetime import date
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models import (
    AdminReminder,
    MenuItem,
    OrderStatus,
    PaymentLedger,
    PaymentStatus,
    Restaurant,
    ReturnStatus,
    User,
    UserRole,
)
from app.schemas import (
    AdminReminderResponse,
    ClientLogRequest,
    ClientLogResponse,
    DashboardResponse,
    PaginatedResponse,
    UserResponse,
)
from app.services.reminders import check_stale_orders
from app.services.serializers import (
    query_filtered_orders,
    serialize_menu_item,
    serialize_order,
    serialize_payment_entry,
    serialize_reminder,
    serialize_restaurant,
    serialize_user,
)
from app.utils.pagination import paginate_sequence

logger = logging.getLogger("campusbite.dashboard")
client_logger = logging.getLogger("campusbite.client_log")

router = APIRouter(tags=["Dashboard, Reminders & Logs"])


@router.get("/dashboard", response_model=DashboardResponse)
def get_role_dashboard(
    status_filter: OrderStatus | None = Query(default=None, alias="status"),
    payment_status: PaymentStatus | None = Query(default=None),
    return_status: ReturnStatus | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    search: str | None = Query(default=None),
    sort: str = Query(default="placed_at_desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Single /dashboard endpoint serving role-appropriate data dictated by the JWT token."""
    filter_kwargs = {
        "status_filter": status_filter,
        "payment_status": payment_status,
        "return_status": return_status,
        "date_from": date_from,
        "date_to": date_to,
        "search": search,
        "sort": sort,
    }

    role = current_user.role

    if role == UserRole.CUSTOMER:
        all_orders = query_filtered_orders(db, customer_id=current_user.id)
        orders = query_filtered_orders(db, customer_id=current_user.id, **filter_kwargs)
        restaurants = db.scalars(select(Restaurant).order_by(Restaurant.name.asc())).all()
        active_statuses = {
            OrderStatus.PENDING,
            OrderStatus.PLACED,
            OrderStatus.ACCEPTED,
            OrderStatus.PREPARING,
            OrderStatus.READY,
            OrderStatus.ASSIGNED,
            OrderStatus.OUT_FOR_DELIVERY,
        }
        total_spent = sum(
            float(o.subtotal)
            for o in all_orders
            if o.payment_status == PaymentStatus.PAID
        )
        return DashboardResponse(
            role=role,
            user=serialize_user(current_user),
            stats={
                "total_orders": len(all_orders),
                "filtered_orders": len(orders),
                "active_orders": sum(1 for o in all_orders if o.status in active_statuses),
                "delivered_orders": sum(1 for o in all_orders if o.status == OrderStatus.DELIVERED),
                "total_spent_inr": round(total_spent, 2),
            },
            orders=[serialize_order(o) for o in orders],
            restaurants=[serialize_restaurant(db, r) for r in restaurants],
        )

    if role == UserRole.RESTAURANT_OWNER:
        rest_id = current_user.restaurant_id
        if not rest_id:
            return DashboardResponse(
                role=role,
                user=serialize_user(current_user),
                stats={"total_orders": 0, "unread_reminders": 0},
                orders=[],
            )
        all_orders = query_filtered_orders(db, restaurant_id=rest_id)
        orders = query_filtered_orders(db, restaurant_id=rest_id, **filter_kwargs)
        menu_items = db.scalars(
            select(MenuItem)
            .where(MenuItem.restaurant_id == rest_id)
            .order_by(MenuItem.category.asc(), MenuItem.name.asc())
        ).all()
        restaurant = db.get(Restaurant, rest_id)
        partners = db.scalars(
            select(User)
            .where(User.role == UserRole.DELIVERY_PARTNER)
            .order_by(User.full_name.asc())
        ).all()
        reminders = db.scalars(
            select(AdminReminder)
            .options(joinedload(AdminReminder.restaurant))
            .where(AdminReminder.restaurant_id == rest_id)
            .order_by(AdminReminder.created_at.desc())
            .limit(30)
        ).all()
        revenue = sum(
            float(o.subtotal)
            for o in all_orders
            if o.payment_status == PaymentStatus.PAID
        )
        return DashboardResponse(
            role=role,
            user=serialize_user(current_user),
            stats={
                "total_orders": len(all_orders),
                "filtered_orders": len(orders),
                "incoming_placed": sum(1 for o in all_orders if o.status == OrderStatus.PLACED),
                "in_progress": sum(
                    1
                    for o in all_orders
                    if o.status
                    in {
                        OrderStatus.ACCEPTED,
                        OrderStatus.PREPARING,
                        OrderStatus.READY,
                        OrderStatus.ASSIGNED,
                    }
                ),
                "pending_returns": sum(
                    1 for o in all_orders if o.return_status == ReturnStatus.REQUESTED
                ),
                "unread_reminders": sum(1 for r in reminders if not r.is_read),
                "revenue_inr": round(revenue, 2),
            },
            orders=[serialize_order(o) for o in orders],
            menu_items=[serialize_menu_item(m) for m in menu_items],
            restaurants=[serialize_restaurant(db, restaurant)] if restaurant else [],
            delivery_partners=[serialize_user(p) for p in partners],
            reminders=[serialize_reminder(r) for r in reminders],
        )

    if role == UserRole.DELIVERY_PARTNER:
        all_orders = query_filtered_orders(db, delivery_partner_id=current_user.id)
        orders = query_filtered_orders(db, delivery_partner_id=current_user.id, **filter_kwargs)
        return DashboardResponse(
            role=role,
            user=serialize_user(current_user),
            stats={
                "assigned_orders": len(all_orders),
                "filtered_orders": len(orders),
                "ready_assigned": sum(1 for o in all_orders if o.status == OrderStatus.ASSIGNED),
                "out_for_delivery": sum(
                    1 for o in all_orders if o.status == OrderStatus.OUT_FOR_DELIVERY
                ),
                "delivered": sum(1 for o in all_orders if o.status == OrderStatus.DELIVERED),
            },
            orders=[serialize_order(o) for o in orders],
        )

    all_orders = query_filtered_orders(db)
    orders = query_filtered_orders(db, **filter_kwargs)
    restaurants = db.scalars(select(Restaurant).order_by(Restaurant.name.asc())).all()
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    partners = [u for u in users if u.role == UserRole.DELIVERY_PARTNER]
    reminders = db.scalars(
        select(AdminReminder)
        .options(joinedload(AdminReminder.restaurant))
        .order_by(AdminReminder.created_at.desc())
        .limit(50)
    ).all()
    ledger = db.scalars(
        select(PaymentLedger).order_by(PaymentLedger.created_at.desc()).limit(50)
    ).all()
    total_volume = sum(
        float(o.subtotal) for o in all_orders if o.payment_status == PaymentStatus.PAID
    )

    return DashboardResponse(
        role=role,
        user=serialize_user(current_user),
        stats={
            "total_users": len(users),
            "total_restaurants": len(restaurants),
            "total_orders": len(all_orders),
            "filtered_orders": len(orders),
            "unread_reminders": sum(1 for r in reminders if not r.is_read),
            "paid_volume_inr": round(total_volume, 2),
        },
        orders=[serialize_order(o) for o in orders],
        restaurants=[serialize_restaurant(db, r) for r in restaurants],
        delivery_partners=[serialize_user(p) for p in partners],
        reminders=[serialize_reminder(r) for r in reminders],
        payment_ledger=[serialize_payment_entry(e) for e in ledger],
        users=[serialize_user(u) for u in users],
    )


@router.get("/delivery-partners", response_model=PaginatedResponse[UserResponse])
def list_delivery_partners(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    _current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """List delivery partners available for manual assignment with pagination."""
    partners = db.scalars(
        select(User)
        .where(User.role == UserRole.DELIVERY_PARTNER)
        .order_by(User.full_name.asc())
    ).all()
    serialized = [serialize_user(p) for p in partners]
    return PaginatedResponse(**paginate_sequence(serialized, page=page, limit=limit))


@router.get("/reminders", response_model=PaginatedResponse[AdminReminderResponse])
def list_reminders(
    unread_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Fetch stale-order notification bell reminders with pagination."""
    stmt = (
        select(AdminReminder)
        .options(joinedload(AdminReminder.restaurant))
        .order_by(AdminReminder.created_at.desc())
    )
    if current_user.role == UserRole.RESTAURANT_OWNER:
        if not current_user.restaurant_id:
            return PaginatedResponse(**paginate_sequence([], page=page, limit=limit))
        stmt = stmt.where(AdminReminder.restaurant_id == current_user.restaurant_id)
    if unread_only:
        stmt = stmt.where(AdminReminder.is_read.is_(False))

    reminders = db.scalars(stmt).all()
    serialized = [serialize_reminder(r) for r in reminders]
    return PaginatedResponse(**paginate_sequence(serialized, page=page, limit=limit))


@router.patch("/reminders/{reminder_id}/read", response_model=AdminReminderResponse)
def mark_reminder_read(
    reminder_id: int,
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Mark a notification bell reminder as read."""
    reminder = db.scalars(
        select(AdminReminder)
        .options(joinedload(AdminReminder.restaurant))
        .where(AdminReminder.id == reminder_id)
    ).first()
    if reminder is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")

    if (
        current_user.role == UserRole.RESTAURANT_OWNER
        and current_user.restaurant_id != reminder.restaurant_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only acknowledge reminders for your own restaurant.",
        )

    reminder.is_read = True
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return serialize_reminder(reminder)


@router.post("/reminders/check", response_model=list[AdminReminderResponse])
def trigger_reminder_check(
    threshold_minutes: int | None = Query(default=None, ge=0, le=1440),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.RESTAURANT_OWNER)),
    db: Session = Depends(get_db),
):
    """Run stale order check immediately (Admin or Restaurant Owner)."""
    created = check_stale_orders(db, threshold_minutes=threshold_minutes)
    if current_user.role == UserRole.RESTAURANT_OWNER:
        created = [r for r in created if r.restaurant_id == current_user.restaurant_id]
    if not created:
        return []
    ids = [r.id for r in created]
    loaded = db.scalars(
        select(AdminReminder)
        .options(joinedload(AdminReminder.restaurant))
        .where(AdminReminder.id.in_(ids))
    ).all()
    return [serialize_reminder(r) for r in loaded]


@router.post("/logs/client", response_model=ClientLogResponse, status_code=status.HTTP_202_ACCEPTED)
def ingest_client_log(payload: ClientLogRequest):
    """Capture frontend error and diagnostic logs into server logs for debugging."""
    level = payload.level.strip().lower()
    msg = (
        f"[CLIENT_LOG] level={level} route={payload.route or '-'} "
        f"message={payload.message} context={payload.context or {}}"
    )
    if level in {"error", "critical"}:
        client_logger.error(msg)
    elif level == "warn":
        client_logger.warning(msg)
    else:
        client_logger.info(msg)
    return ClientLogResponse(status="recorded")
