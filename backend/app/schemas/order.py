"""Orders, payments, deliveries, reviews, returns, reminders, and dashboard schemas."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    OrderStatus,
    PaymentEntryType,
    PaymentStatus,
    ReturnStatus,
    UserRole,
)
from app.schemas.auth import UserResponse
from app.schemas.restaurant import MenuItemResponse, RestaurantResponse


class OrderItemCreate(BaseModel):
    menu_item_id: uuid.UUID
    quantity: int = Field(ge=1, le=50)


class OrderCreateRequest(BaseModel):
    restaurant_id: uuid.UUID
    delivery_address: str = Field(min_length=4, max_length=300)
    notes: str | None = Field(default=None, max_length=500)
    items: list[OrderItemCreate] = Field(min_length=1, max_length=50)


class OrderUpdateRequest(BaseModel):
    delivery_address: str | None = Field(default=None, min_length=4, max_length=300)
    notes: str | None = Field(default=None, max_length=500)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: uuid.UUID
    menu_item_id: uuid.UUID | None = None
    quantity: int
    item_name: str
    unit_price: float


class OrderStatusUpdateRequest(BaseModel):
    status: OrderStatus


class OrderStatusResponse(BaseModel):
    order_id: uuid.UUID
    status: OrderStatus
    payment_status: PaymentStatus
    return_status: ReturnStatus
    delivery_partner_id: uuid.UUID | None = None
    updated_at: datetime


class AssignDeliveryPartnerRequest(BaseModel):
    delivery_partner_id: uuid.UUID


class DeliveryAvailabilityItem(BaseModel):
    partner: UserResponse
    active_deliveries: int
    is_available: bool


class DeliveryAssignBodyRequest(BaseModel):
    order_id: uuid.UUID
    delivery_partner_id: uuid.UUID


class DeliveryDetailResponse(BaseModel):
    order_id: uuid.UUID
    status: OrderStatus
    restaurant_id: uuid.UUID
    restaurant_name: str | None = None
    pickup_address: str | None = None
    dropoff_address: str
    customer_name: str | None = None
    delivery_partner_id: uuid.UUID | None = None
    delivery_partner_name: str | None = None
    notes: str | None = None
    placed_at: datetime
    updated_at: datetime


class DeliveryStatusResponse(BaseModel):
    order_id: uuid.UUID
    status: OrderStatus
    delivery_partner_id: uuid.UUID | None = None
    delivery_partner_name: str | None = None
    updated_at: datetime


class PaymentRequest(BaseModel):
    order_id: uuid.UUID
    method: str = Field(min_length=2, max_length=40, description="Dummy method: upi, wallet, or cod")

    @field_validator("method")
    @classmethod
    def normalize_method(cls, v: str) -> str:
        normalized = v.strip().lower().replace(" ", "_")
        aliases = {
            "cash_on_delivery": "cod",
            "cash": "cod",
            "cod": "cod",
            "upi": "upi",
            "wallet": "wallet",
            "card": "card",
        }
        if normalized not in aliases:
            raise ValueError("Supported dummy payment methods are: upi, wallet, cod, card.")
        return aliases[normalized]


class PaymentLedgerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    entry_type: PaymentEntryType
    amount: float
    note: str
    created_by_user_id: uuid.UUID
    created_at: datetime


class ReviewCreateRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class ReviewStandaloneCreateRequest(BaseModel):
    order_id: uuid.UUID
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str | None = None
    rating: int
    comment: str
    created_at: datetime


class ReturnRequestCreate(BaseModel):
    reason: str = Field(min_length=4, max_length=500)


class ReturnDecisionRequest(BaseModel):
    decision: str = Field(description="'approved' or 'rejected'")
    note: str | None = Field(default=None, max_length=300)

    @field_validator("decision")
    @classmethod
    def validate_decision(cls, v: str) -> str:
        normalized = v.strip().lower()
        if normalized not in {"approved", "rejected"}:
            raise ValueError("Decision must be 'approved' or 'rejected'.")
        return normalized


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str | None = None
    restaurant_id: uuid.UUID
    restaurant_name: str | None = None
    delivery_partner_id: uuid.UUID | None = None
    delivery_partner_name: str | None = None
    status: OrderStatus
    delivery_address: str
    notes: str | None = None
    subtotal: float
    payment_status: PaymentStatus
    payment_method: str | None = None
    return_status: ReturnStatus
    return_reason: str | None = None
    placed_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse] = []
    review: ReviewResponse | None = None
    payment_entries: list[PaymentLedgerResponse] = []


class PaymentActionResponse(BaseModel):
    message: str
    order: OrderResponse
    ledger_entry: PaymentLedgerResponse


class AdminReminderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: uuid.UUID
    restaurant_id: uuid.UUID
    restaurant_name: str | None = None
    message: str
    is_read: bool
    created_at: datetime


class DashboardResponse(BaseModel):
    role: UserRole
    user: UserResponse
    stats: dict[str, Any]
    orders: list[OrderResponse]
    menu_items: list[MenuItemResponse] = []
    restaurants: list[RestaurantResponse] = []
    delivery_partners: list[UserResponse] = []
    reminders: list[AdminReminderResponse] = []
    payment_ledger: list[PaymentLedgerResponse] = []
    users: list[UserResponse] = []
