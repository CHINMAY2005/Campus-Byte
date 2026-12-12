"""Orders, dummy payment ledger, delivery assignment, reviews, and return/refund routes."""

from datetime import date, datetime, timezone
from decimal import Decimal
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models import (
    MenuItem,
    Order,
    OrderItem,
    OrderStatus,
    PaymentEntryType,
    PaymentLedger,
    PaymentStatus,
    Restaurant,
    ReturnStatus,
    Review,
    User,
    UserRole,
)
from app.schemas import (
    AssignDeliveryPartnerRequest,
    OrderCreateRequest,
    OrderResponse,
    OrderStatusResponse,
    OrderStatusUpdateRequest,
    OrderUpdateRequest,
    PaginatedResponse,
    PaymentActionResponse,
    PaymentLedgerResponse,
    PaymentRequest,
    ReturnDecisionRequest,
    ReturnRequestCreate,
    ReviewCreateRequest,
    ReviewResponse,
    ReviewStandaloneCreateRequest,
)
from app.services.order_state import validate_order_transition
from app.services.serializers import (
    query_filtered_orders,
    serialize_order,
    serialize_payment_entry,
    serialize_review,
)
from app.utils.pagination import paginate_sequence

logger = logging.getLogger("campusbite.orders")

router = APIRouter(tags=["Orders & Payments"])


def load_order_or_404(db: Session, order_id: uuid.UUID) -> Order:
    """Load an order with all related items, actors, review, and payment ledger entries."""
    order = (
        db.scalars(
            select(Order)
            .execution_options(populate_existing=True)
            .options(
                joinedload(Order.items),
                joinedload(Order.customer),
                joinedload(Order.delivery_partner),
                joinedload(Order.restaurant),
                joinedload(Order.review).joinedload(Review.customer),
                joinedload(Order.payment_entries),
            )
            .where(Order.id == order_id)
        )
        .unique()
        .first()
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return order


def assert_order_read_access(order: Order, user: User) -> None:
    """Enforce role and ownership access on reading an order or its delivery state."""
    if user.role == UserRole.ADMIN:
        return
    if user.role == UserRole.CUSTOMER and order.customer_id == user.id:
        return
    if user.role == UserRole.RESTAURANT_OWNER and order.restaurant_id == user.restaurant_id:
        return
    if user.role == UserRole.DELIVERY_PARTNER and order.delivery_partner_id == user.id:
        return
    logger.warning(
        "Order read RBAC denied order=%s user=%s role=%s",
        order.id,
        user.id,
        user.role.value,
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to view this order.",
    )


def apply_order_status_change(
    db: Session,
    order_id: uuid.UUID,
    target_status: OrderStatus,
    current_user: User,
) -> Order:
    """Shared state-machine transition executor for /orders/{id}/status and /deliveries/{id}/status."""
    order = load_order_or_404(db, order_id)
    validate_order_transition(order, target_status, current_user)

    now = datetime.now(timezone.utc)
    if target_status == OrderStatus.CANCELLED and order.payment_status == PaymentStatus.PAID:
        order.payment_status = PaymentStatus.REFUNDED
        db.add(
            PaymentLedger(
                order_id=order.id,
                entry_type=PaymentEntryType.REFUND,
                amount=order.subtotal,
                note=f"Automatic refund on order cancellation by {current_user.role.value}",
                created_by_user_id=current_user.id,
                created_at=now,
            )
        )

    order.status = target_status
    order.updated_at = now
    db.add(order)
    db.commit()

    updated = load_order_or_404(db, order.id)
    logger.info(
        "Order status updated order=%s new_status=%s by user=%s (%s)",
        order.id,
        target_status.value,
        current_user.id,
        current_user.role.value,
    )
    return updated


def assign_partner_to_order(
    db: Session,
    order_id: uuid.UUID,
    delivery_partner_id: uuid.UUID,
    current_user: User,
) -> Order:
    """Assign a delivery partner and transition Ready -> Assigned automatically."""
    order = load_order_or_404(db, order_id)

    if (
        current_user.role == UserRole.RESTAURANT_OWNER
        and current_user.restaurant_id != order.restaurant_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only assign delivery partners to your own restaurant's orders.",
        )

    if order.status not in {
        OrderStatus.PLACED,
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
        OrderStatus.ASSIGNED,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot assign delivery partner when order is '{order.status.value}'.",
        )

    partner = db.get(User, delivery_partner_id)
    if partner is None or partner.role != UserRole.DELIVERY_PARTNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected user is not a valid delivery partner.",
        )

    order.delivery_partner_id = partner.id
    if order.status == OrderStatus.READY:
        order.status = OrderStatus.ASSIGNED
    order.updated_at = datetime.now(timezone.utc)
    db.add(order)
    db.commit()

    updated = load_order_or_404(db, order.id)
    logger.info(
        "Assigned delivery_partner=%s to order=%s (status=%s) by user=%s",
        partner.id,
        order.id,
        updated.status.value,
        current_user.id,
    )
    return updated


def _create_review_for_order(
    db: Session,
    order_id: uuid.UUID,
    rating: int,
    comment: str,
    current_user: User,
) -> ReviewResponse:
    order = load_order_or_404(db, order_id)

    if order.customer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only review your own orders.",
        )
    if order.status != OrderStatus.DELIVERED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You can only review an order after it has been delivered.",
        )
    if order.review is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A review has already been submitted for this order.",
        )

    review = Review(
        order_id=order.id,
        customer_id=current_user.id,
        rating=rating,
        comment=comment.strip(),
    )
    db.add(review)
    db.commit()

    loaded = db.scalars(
        select(Review).options(joinedload(Review.customer)).where(Review.id == review.id)
    ).first()
    logger.info("Review created order=%s rating=%s customer=%s", order.id, rating, current_user.id)
    return serialize_review(loaded)


@router.get("/orders", response_model=PaginatedResponse[OrderResponse])
def list_orders(
    status_filter: OrderStatus | None = Query(default=None, alias="status"),
    payment_status: PaymentStatus | None = Query(default=None),
    return_status: ReturnStatus | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    search: str | None = Query(default=None),
    sort: str = Query(default="placed_at_desc"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List orders scoped to the caller's role with multi-filter, sort, and pagination."""
    kwargs: dict = {
        "status_filter": status_filter,
        "payment_status": payment_status,
        "return_status": return_status,
        "date_from": date_from,
        "date_to": date_to,
        "search": search,
        "sort": sort,
    }
    if current_user.role == UserRole.CUSTOMER:
        kwargs["customer_id"] = current_user.id
    elif current_user.role == UserRole.RESTAURANT_OWNER:
        if not current_user.restaurant_id:
            return PaginatedResponse(**paginate_sequence([], page=page, limit=limit))
        kwargs["restaurant_id"] = current_user.restaurant_id
    elif current_user.role == UserRole.DELIVERY_PARTNER:
        kwargs["delivery_partner_id"] = current_user.id

    orders = query_filtered_orders(db, **kwargs)
    serialized = [serialize_order(order) for order in orders]
    return PaginatedResponse(**paginate_sequence(serialized, page=page, limit=limit))


@router.post("/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreateRequest,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    """Place a single-restaurant food order (Customer only). Subtotal computed server-side."""
    restaurant = db.get(Restaurant, payload.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")
    if not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{restaurant.name} is currently closed.",
        )

    qty_by_item: dict[uuid.UUID, int] = {}
    for line in payload.items:
        qty_by_item[line.menu_item_id] = qty_by_item.get(line.menu_item_id, 0) + line.quantity

    menu_items = db.scalars(
        select(MenuItem).where(MenuItem.id.in_(list(qty_by_item.keys())))
    ).all()
    items_map = {item.id: item for item in menu_items}

    if len(items_map) != len(qty_by_item):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or more selected menu items do not exist.",
        )

    subtotal = Decimal("0.00")
    order_items: list[OrderItem] = []
    for item_id, qty in qty_by_item.items():
        menu_item = items_map[item_id]
        if menu_item.restaurant_id != payload.restaurant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="All items in an order must belong to the same restaurant.",
            )
        if not menu_item.is_available:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"'{menu_item.name}' is currently unavailable.",
            )
        unit_price = Decimal(str(menu_item.price))
        subtotal += unit_price * qty
        order_items.append(
            OrderItem(
                menu_item_id=menu_item.id,
                quantity=qty,
                item_name=menu_item.name,
                unit_price=unit_price,
            )
        )

    now = datetime.now(timezone.utc)
    order = Order(
        customer_id=current_user.id,
        restaurant_id=payload.restaurant_id,
        status=OrderStatus.PENDING,
        delivery_address=payload.delivery_address.strip(),
        notes=payload.notes.strip() if payload.notes else None,
        subtotal=subtotal,
        payment_status=PaymentStatus.UNPAID,
        return_status=ReturnStatus.NONE,
        placed_at=now,
        updated_at=now,
        items=order_items,
    )
    db.add(order)
    db.commit()

    loaded = load_order_or_404(db, order.id)
    logger.info(
        "Order placed order=%s customer=%s restaurant=%s subtotal=%.2f",
        loaded.id,
        current_user.id,
        payload.restaurant_id,
        float(subtotal),
    )
    return serialize_order(loaded)


@router.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve a single order if authorized by role and ownership."""
    order = load_order_or_404(db, order_id)
    assert_order_read_access(order, current_user)
    return serialize_order(order)


@router.get("/orders/{order_id}/status", response_model=OrderStatusResponse)
def get_order_status(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return current order status and payment/return state (RBAC enforced)."""
    order = load_order_or_404(db, order_id)
    assert_order_read_access(order, current_user)
    return OrderStatusResponse(
        order_id=order.id,
        status=order.status,
        payment_status=order.payment_status,
        return_status=order.return_status,
        delivery_partner_id=order.delivery_partner_id,
        updated_at=order.updated_at,
    )


@router.patch("/orders/{order_id}", response_model=OrderResponse)
def update_order_details(
    order_id: uuid.UUID,
    payload: OrderUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Update delivery address or notes on an order prior to restaurant acceptance."""
    order = load_order_or_404(db, order_id)
    if current_user.role == UserRole.CUSTOMER and order.customer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own orders.",
        )
    if order.status not in {OrderStatus.PENDING, OrderStatus.PLACED}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order details cannot be modified after the restaurant accepts the order.",
        )

    if "delivery_address" in payload.model_fields_set and payload.delivery_address is not None:
        order.delivery_address = payload.delivery_address.strip()
    if "notes" in payload.model_fields_set:
        order.notes = payload.notes.strip() if payload.notes else None

    order.updated_at = datetime.now(timezone.utc)
    db.add(order)
    db.commit()
    return serialize_order(load_order_or_404(db, order.id))


@router.delete("/orders/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pending_order(
    order_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Delete an unpaid pending draft order (Customer owner or Admin)."""
    order = load_order_or_404(db, order_id)
    if current_user.role == UserRole.CUSTOMER and order.customer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own pending orders.",
        )
    if order.status != OrderStatus.PENDING or order.payment_status != PaymentStatus.UNPAID:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only unpaid pending orders can be deleted. Cancel paid orders via "
                "PATCH /orders/{id}/status so payment ledger records remain intact."
            ),
        )

    db.delete(order)
    db.commit()
    logger.info("Deleted pending unpaid order=%s by user=%s", order_id, current_user.id)
    return None


@router.patch("/orders/{order_id}/status", response_model=OrderResponse)
def update_order_status(
    order_id: uuid.UUID,
    payload: OrderStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Advance an order status, enforcing strict forward state machine and RBAC."""
    updated = apply_order_status_change(db, order_id, payload.status, current_user)
    return serialize_order(updated)


@router.patch("/orders/{order_id}/assign-delivery", response_model=OrderResponse)
def assign_delivery_partner(
    order_id: uuid.UUID,
    payload: AssignDeliveryPartnerRequest,
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Manually assign a delivery partner to an active order (Owner or Admin)."""
    updated = assign_partner_to_order(db, order_id, payload.delivery_partner_id, current_user)
    return serialize_order(updated)


@router.post("/payment", response_model=PaymentActionResponse)
def make_dummy_payment(
    payload: PaymentRequest,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Process a dummy payment (upi, wallet, cod, card) and move pending order to placed."""
    order = load_order_or_404(db, payload.order_id)

    if current_user.role == UserRole.CUSTOMER and order.customer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only pay for your own orders.",
        )

    if order.payment_status != PaymentStatus.UNPAID or order.status != OrderStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This order has already been paid or is no longer awaiting payment.",
        )

    now = datetime.now(timezone.utc)
    ledger_entry = PaymentLedger(
        order_id=order.id,
        entry_type=PaymentEntryType.CHARGE,
        amount=order.subtotal,
        note=f"Dummy payment via {payload.method.upper()} - charged",
        created_by_user_id=current_user.id,
        created_at=now,
    )
    db.add(ledger_entry)

    order.payment_status = PaymentStatus.PAID
    order.payment_method = payload.method
    order.status = OrderStatus.PLACED
    order.updated_at = now
    db.add(order)
    db.commit()
    db.refresh(ledger_entry)

    updated = load_order_or_404(db, order.id)
    logger.info(
        "Dummy payment charged order=%s method=%s amount=%.2f user=%s",
        order.id,
        payload.method,
        float(order.subtotal),
        current_user.id,
    )
    return PaymentActionResponse(
        message=f"Payment charged successfully via {payload.method.upper()}.",
        order=serialize_order(updated),
        ledger_entry=serialize_payment_entry(ledger_entry),
    )


@router.get("/payments", response_model=PaginatedResponse[PaymentLedgerResponse])
def list_payment_ledger(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(
        require_roles(UserRole.CUSTOMER, UserRole.RESTAURANT_OWNER, UserRole.ADMIN)
    ),
    db: Session = Depends(get_db),
):
    """List payment ledger entries scoped to caller's role with pagination."""
    stmt = select(PaymentLedger).join(Order, PaymentLedger.order_id == Order.id)
    if current_user.role == UserRole.CUSTOMER:
        stmt = stmt.where(Order.customer_id == current_user.id)
    elif current_user.role == UserRole.RESTAURANT_OWNER:
        if not current_user.restaurant_id:
            return PaginatedResponse(**paginate_sequence([], page=page, limit=limit))
        stmt = stmt.where(Order.restaurant_id == current_user.restaurant_id)

    entries = db.scalars(stmt.order_by(PaymentLedger.created_at.desc())).all()
    serialized = [serialize_payment_entry(e) for e in entries]
    return PaginatedResponse(**paginate_sequence(serialized, page=page, limit=limit))


@router.post(
    "/orders/{order_id}/review",
    response_model=ReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_review(
    order_id: uuid.UUID,
    payload: ReviewCreateRequest,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    """Submit a 1-5 star review for a delivered order (Customer only)."""
    return _create_review_for_order(db, order_id, payload.rating, payload.comment, current_user)


@router.post("/review", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
def submit_review_standalone(
    payload: ReviewStandaloneCreateRequest,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    """Submit a 1-5 star review with order_id in request body (Customer only)."""
    return _create_review_for_order(
        db, payload.order_id, payload.rating, payload.comment, current_user
    )


@router.post("/orders/{order_id}/return", response_model=OrderResponse)
def request_return_or_refund(
    order_id: uuid.UUID,
    payload: ReturnRequestCreate,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    """Request a return/refund after an order is delivered (Customer only)."""
    order = load_order_or_404(db, order_id)

    if order.customer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only request refunds for your own orders.",
        )
    if order.status != OrderStatus.DELIVERED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Returns or refunds can only be requested after delivery.",
        )
    if order.payment_status != PaymentStatus.PAID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only paid orders are eligible for a refund request.",
        )
    if order.return_status != ReturnStatus.NONE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Return request already has status '{order.return_status.value}'.",
        )

    order.return_status = ReturnStatus.REQUESTED
    order.return_reason = payload.reason.strip()
    order.updated_at = datetime.now(timezone.utc)
    db.add(order)
    db.commit()

    updated = load_order_or_404(db, order.id)
    logger.info("Return requested order=%s customer=%s", order.id, current_user.id)
    return serialize_order(updated)


@router.patch("/orders/{order_id}/return", response_model=OrderResponse)
def decide_return_or_refund(
    order_id: uuid.UUID,
    payload: ReturnDecisionRequest,
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Approve or reject a customer return/refund request (Restaurant Owner or Admin)."""
    order = load_order_or_404(db, order_id)

    if (
        current_user.role == UserRole.RESTAURANT_OWNER
        and current_user.restaurant_id != order.restaurant_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only review refund requests for your own restaurant.",
        )
    if order.return_status != ReturnStatus.REQUESTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This order does not have a pending return request.",
        )

    now = datetime.now(timezone.utc)
    if payload.decision == "approved":
        order.return_status = ReturnStatus.APPROVED
        order.payment_status = PaymentStatus.REFUNDED
        db.add(
            PaymentLedger(
                order_id=order.id,
                entry_type=PaymentEntryType.REFUND,
                amount=order.subtotal,
                note=payload.note.strip() if payload.note else "Return/refund approved by restaurant",
                created_by_user_id=current_user.id,
                created_at=now,
            )
        )
    else:
        order.return_status = ReturnStatus.REJECTED
        order.payment_status = PaymentStatus.REFUND_REJECTED

    order.updated_at = now
    db.add(order)
    db.commit()

    updated = load_order_or_404(db, order.id)
    logger.info(
        "Return decision=%s order=%s by user=%s",
        payload.decision,
        order.id,
        current_user.id,
    )
    return serialize_order(updated)
