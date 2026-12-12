"""Delivery availability, assignment, tracking details, and delivery status routes."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.api.routes.orders import (
    apply_order_status_change,
    assert_order_read_access,
    assign_partner_to_order,
    load_order_or_404,
)
from app.db.session import get_db
from app.models import Order, OrderStatus, User, UserRole
from app.schemas import (
    DeliveryAssignBodyRequest,
    DeliveryAvailabilityItem,
    DeliveryDetailResponse,
    DeliveryStatusResponse,
    OrderResponse,
    OrderStatusUpdateRequest,
    PaginatedResponse,
)
from app.services.serializers import serialize_order, serialize_user
from app.utils.pagination import paginate_sequence

router = APIRouter(tags=["Deliveries"])

ACTIVE_DELIVERY_STATUSES = (
    OrderStatus.ASSIGNED,
    OrderStatus.OUT_FOR_DELIVERY,
)


@router.get("/deliveries/availability", response_model=PaginatedResponse[DeliveryAvailabilityItem])
def get_delivery_partner_availability(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """List delivery partners and their active delivery counts with pagination."""
    partners = db.scalars(
        select(User)
        .where(User.role == UserRole.DELIVERY_PARTNER)
        .order_by(User.full_name.asc())
    ).all()

    counts_rows = db.execute(
        select(Order.delivery_partner_id, func.count(Order.id))
        .where(
            Order.delivery_partner_id.is_not(None),
            Order.status.in_(ACTIVE_DELIVERY_STATUSES),
        )
        .group_by(Order.delivery_partner_id)
    ).all()
    active_map = {partner_id: int(count) for partner_id, count in counts_rows}

    result = []
    for partner in partners:
        active_count = active_map.get(partner.id, 0)
        result.append(
            DeliveryAvailabilityItem(
                partner=serialize_user(partner),
                active_deliveries=active_count,
                is_available=active_count < 3,
            )
        )
    return PaginatedResponse(**paginate_sequence(result, page=page, limit=limit))


@router.post("/deliveries/assign", response_model=OrderResponse)
def assign_delivery_via_body(
    payload: DeliveryAssignBodyRequest,
    current_user: User = Depends(require_roles(UserRole.RESTAURANT_OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Assign a delivery partner to an order using order_id and delivery_partner_id in body."""
    updated = assign_partner_to_order(
        db,
        payload.order_id,
        payload.delivery_partner_id,
        current_user,
    )
    return serialize_order(updated)


@router.get("/deliveries/{order_id}", response_model=DeliveryDetailResponse)
@router.get("/delivery/{order_id}", response_model=DeliveryDetailResponse)
def get_delivery_details(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch delivery pickup/dropoff details for an order (RBAC enforced)."""
    order = load_order_or_404(db, order_id)
    assert_order_read_access(order, current_user)
    return DeliveryDetailResponse(
        order_id=order.id,
        status=order.status,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else None,
        pickup_address=order.restaurant.address if order.restaurant else None,
        dropoff_address=order.delivery_address,
        customer_name=order.customer.full_name if order.customer else None,
        delivery_partner_id=order.delivery_partner_id,
        delivery_partner_name=(
            order.delivery_partner.full_name if order.delivery_partner else None
        ),
        notes=order.notes,
        placed_at=order.placed_at,
        updated_at=order.updated_at,
    )


@router.get("/deliveries/{order_id}/status", response_model=DeliveryStatusResponse)
@router.get("/delivery/{order_id}/status", response_model=DeliveryStatusResponse)
def get_delivery_status(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch current delivery status and assigned partner for an order (RBAC enforced)."""
    order = load_order_or_404(db, order_id)
    assert_order_read_access(order, current_user)
    return DeliveryStatusResponse(
        order_id=order.id,
        status=order.status,
        delivery_partner_id=order.delivery_partner_id,
        delivery_partner_name=(
            order.delivery_partner.full_name if order.delivery_partner else None
        ),
        updated_at=order.updated_at,
    )


@router.patch("/deliveries/{order_id}/status", response_model=OrderResponse)
@router.patch("/delivery/{order_id}/status", response_model=OrderResponse)
def update_delivery_status(
    order_id: uuid.UUID,
    payload: OrderStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update delivery status, enforcing valid forward transitions and assignment ownership."""
    updated = apply_order_status_change(db, order_id, payload.status, current_user)
    return serialize_order(updated)
