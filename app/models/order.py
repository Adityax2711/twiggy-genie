from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import OrderStatus

if TYPE_CHECKING:
    from app.models.dish import Dish
    from app.models.restaurant import Restaurant
    from app.models.user import User


def _order_status_enum() -> SAEnum:
    return SAEnum(
        OrderStatus,
        name="order_status",
        values_callable=lambda enum_cls: [item.value for item in enum_cls],
        native_enum=True,
        validate_strings=True,
    )


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    restaurant_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("restaurants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[OrderStatus] = mapped_column(
        _order_status_enum(),
        default=OrderStatus.PENDING,
        nullable=False,
        index=True,
    )
    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_delivery_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_city: Mapped[str] = mapped_column(String(120), nullable=False)
    delivery_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    delivery_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    promo_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped[User] = relationship("User")
    restaurant: Mapped[Restaurant] = relationship("Restaurant")
    items: Mapped[list[OrderItem]] = relationship(
        "OrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
    )
    status_history: Mapped[list[OrderStatusHistory]] = relationship(
        "OrderStatusHistory",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusHistory.changed_at",
    )

    @property
    def restaurant_name(self) -> str | None:
        restaurant = self.__dict__.get("restaurant")
        return restaurant.name if restaurant is not None else None

    @property
    def restaurant_groups(self) -> list[dict]:
        items = self.__dict__.get("items")
        if not items:
            return []
        groups: dict[str, dict] = {}
        fallback_rest = self.__dict__.get("restaurant")
        for item in items:
            item_rest = item.__dict__.get("restaurant")
            if item_rest is None:
                dish = item.__dict__.get("dish")
                if dish is not None:
                    item_rest = dish.__dict__.get("restaurant")
            rid = item.restaurant_id or (item_rest.id if item_rest is not None else self.restaurant_id)
            rname = (
                item.restaurant_name
                or (item_rest.name if item_rest is not None else None)
                or (fallback_rest.name if fallback_rest is not None and rid == self.restaurant_id else rid)
            )
            rcuisine = item_rest.cuisine if item_rest is not None else None
            group = groups.get(rid)
            if group is None:
                group = {
                    "restaurant_id": rid,
                    "restaurant_name": rname,
                    "cuisine": rcuisine,
                    "item_count": 0,
                    "subtotal": 0,
                    "items": [],
                }
                groups[rid] = group
            group["item_count"] += item.quantity
            group["subtotal"] += item.line_total
            group["items"].append(
                {
                    "dish_id": item.dish_id,
                    "restaurant_id": rid,
                    "restaurant_name": rname,
                    "dish_name": item.dish_name,
                    "unit_price": item.unit_price,
                    "quantity": item.quantity,
                    "line_total": item.line_total,
                }
            )
        return list(groups.values())

    @property
    def restaurant_count(self) -> int:
        groups = self.restaurant_groups
        return len(groups) if groups else 1

    @property
    def is_multi_restaurant(self) -> bool:
        return self.restaurant_count > 1


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dish_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("dishes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    restaurant_id: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey("restaurants.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    restaurant_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    dish_name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total: Mapped[int] = mapped_column(Integer, nullable=False)

    order: Mapped[Order] = relationship("Order", back_populates="items")
    dish: Mapped[Dish] = relationship("Dish")
    restaurant: Mapped[Restaurant | None] = relationship("Restaurant")


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_status: Mapped[OrderStatus | None] = mapped_column(
        _order_status_enum(),
        nullable=True,
    )
    to_status: Mapped[OrderStatus] = mapped_column(
        _order_status_enum(),
        nullable=False,
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    order: Mapped[Order] = relationship("Order", back_populates="status_history")
