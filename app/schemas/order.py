from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import OrderStatus


class OrderPreviewRequest(BaseModel):
    """Client-supplied pricing fields (if any) are intentionally ignored."""

    model_config = ConfigDict(extra="ignore")

    promo_code: str | None = Field(default=None, max_length=64)
    delivery_address: str | None = Field(default=None, max_length=1000)
    delivery_latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    delivery_longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    issue_confirmation: bool = True


class OrderCreateRequest(OrderPreviewRequest):
    notes: str | None = Field(default=None, max_length=500)
    confirm_high_value: bool = False
    confirmation_id: str | None = Field(default=None, max_length=128)


class OrderConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(..., min_length=4, max_length=128)
    notes: str | None = Field(default=None, max_length=500)
    confirm_high_value: bool = False


class ReorderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    replace_existing_cart: bool = True


class OrderLinePreview(BaseModel):
    dish_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int


class OrderRestaurantGroup(BaseModel):
    restaurant_id: str
    restaurant_name: str
    cuisine: str | None = None
    item_count: int = 0
    subtotal: int = 0
    items: list[OrderLinePreview] = Field(default_factory=list)


class OrderPreviewResponse(BaseModel):
    restaurant_id: str
    restaurant_name: str
    restaurant_count: int = 1
    is_multi_restaurant: bool = False
    restaurant_groups: list[OrderRestaurantGroup] = Field(default_factory=list)
    items: list[OrderLinePreview]
    subtotal: int
    delivery_fee: int
    tax_amount: int
    discount_amount: int
    total_amount: int
    estimated_delivery_minutes: int
    promo_code_applied: str | None = None
    delivery_city: str
    delivery_address: str | None = None
    user_budget: int | None = None
    exceeds_user_budget: bool = False
    requires_high_value_confirmation: bool = False
    budget_warnings: list[str] = Field(default_factory=list)
    confirmation_id: str | None = None
    expires_at: datetime | None = None


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dish_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int


class OrderStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    from_status: OrderStatus | None
    to_status: OrderStatus
    note: str | None
    changed_at: datetime


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    restaurant_id: str
    restaurant_name: str | None = None
    restaurant_count: int = 1
    is_multi_restaurant: bool = False
    restaurant_groups: list[OrderRestaurantGroup] = Field(default_factory=list)
    status: OrderStatus
    subtotal: int
    delivery_fee: int
    tax_amount: int
    discount_amount: int
    total_amount: int
    estimated_delivery_minutes: int
    delivery_address: str | None
    delivery_city: str
    delivery_latitude: float | None
    delivery_longitude: float | None
    promo_code: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse]
    status_history: list[OrderStatusHistoryResponse]


class OrderListResponse(BaseModel):
    total: int
    items: list[OrderResponse]


class OrderStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: OrderStatus
    note: str | None = Field(default=None, max_length=500)


class OrderCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)
