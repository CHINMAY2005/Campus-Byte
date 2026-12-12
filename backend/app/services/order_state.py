"""Server-enforced order status state machine and role transition guards."""

import logging

from fastapi import HTTPException, status

from app.models import Order, OrderStatus, User, UserRole

logger = logging.getLogger("campusbite.order_state")

ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.PLACED, OrderStatus.CANCELLED},
    OrderStatus.PLACED: {OrderStatus.ACCEPTED, OrderStatus.CANCELLED},
    OrderStatus.ACCEPTED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.READY, OrderStatus.CANCELLED},
    OrderStatus.READY: {OrderStatus.ASSIGNED, OrderStatus.CANCELLED},
    OrderStatus.ASSIGNED: {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}

OWNER_ALLOWED_TARGETS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PLACED: {OrderStatus.ACCEPTED, OrderStatus.CANCELLED},
    OrderStatus.ACCEPTED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.READY, OrderStatus.CANCELLED},
    OrderStatus.READY: {OrderStatus.ASSIGNED, OrderStatus.CANCELLED},
    OrderStatus.ASSIGNED: {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED},
}

DELIVERY_ALLOWED_TARGETS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.ASSIGNED: {OrderStatus.OUT_FOR_DELIVERY},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
}


def validate_order_transition(order: Order, target_status: OrderStatus, actor: User) -> None:
    """Validate that an order transition is strictly forward and permitted for the actor."""
    current = order.status
    if current == target_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Order is already in '{current.value}' status.",
        )

    valid_next = ALLOWED_TRANSITIONS.get(current, set())
    if target_status not in valid_next:
        logger.warning(
            "Invalid state transition blocked order=%s user=%s role=%s from=%s to=%s",
            order.id,
            actor.id,
            actor.role.value,
            current.value,
            target_status.value,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Invalid order transition from '{current.value}' to '{target_status.value}'. "
                "Orders can only move forward along valid workflow states."
            ),
        )

    if target_status in {OrderStatus.ASSIGNED, OrderStatus.OUT_FOR_DELIVERY} and not order.delivery_partner_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assign a delivery partner before advancing to assigned or out_for_delivery.",
        )

    if actor.role == UserRole.CUSTOMER:
        if order.customer_id != actor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only manage your own orders.",
            )
        if target_status != OrderStatus.CANCELLED or current not in {OrderStatus.PENDING, OrderStatus.PLACED}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Customers can only cancel orders before restaurant acceptance.",
            )
        return

    if actor.role == UserRole.RESTAURANT_OWNER:
        if actor.restaurant_id != order.restaurant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only update orders belonging to your restaurant.",
            )
        allowed_for_owner = OWNER_ALLOWED_TARGETS.get(current, set())
        if target_status not in allowed_for_owner:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Restaurant owners cannot transition orders from '{current.value}' "
                    f"to '{target_status.value}'."
                ),
            )
        return

    if actor.role == UserRole.DELIVERY_PARTNER:
        if order.delivery_partner_id != actor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only update orders assigned to you.",
            )
        allowed_for_driver = DELIVERY_ALLOWED_TARGETS.get(current, set())
        if target_status not in allowed_for_driver:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Delivery partners cannot transition orders from '{current.value}' "
                    f"to '{target_status.value}'."
                ),
            )
        return

    if actor.role == UserRole.ADMIN:
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Unsupported role for order status update.",
    )
