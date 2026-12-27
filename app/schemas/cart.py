from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import VegType


class CartItemAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(..., min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=1, le=50)


class CartItemUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(..., ge=0, le=50)


class CartItemResponse(BaseModel):
    id: UUID
    dish_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_cuisine: str | None = None
    restaurant_is_open: bool | None = None
    dish_name: str
    veg_type: VegType
    jain_friendly: bool
    allergens: list[str]
    unit_price: int
    quantity: int
    line_total: int
    is_available: bool


class CartRestaurantGroup(BaseModel):
    restaurant_id: str
    restaurant_name: str
    cuisine: str | None = None
    is_open: bool = True
    item_count: int = 0
    subtotal: int = 0
    items: list[CartItemResponse] = Field(default_factory=list)


class CartResponse(BaseModel):
    id: UUID | None = None
    user_id: UUID
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_is_open: bool | None = None
    restaurant_count: int = 0
    is_multi_restaurant: bool = False
    restaurant_groups: list[CartRestaurantGroup] = Field(default_factory=list)
    items: list[CartItemResponse] = Field(default_factory=list)
    item_count: int = 0
    subtotal: int = 0
    estimated_delivery_fee: int = 0
    estimated_tax: int = 0
    estimated_total: int = 0
    updated_at: datetime | None = None
