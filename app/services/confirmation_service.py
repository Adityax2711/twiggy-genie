from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.order import Order
from app.models.order_confirmation import OrderConfirmation
from app.schemas.order import (
    OrderCreateRequest,
    OrderPreviewRequest,
    OrderPreviewResponse,
)
from app.services.guardrail_service import enforce_high_value_confirmation
from app.services.order_service import create_order_from_cart, preview_order


class ConfirmationNotFoundError(Exception):
    """Raised when a confirmation ID does not exist or does not belong to the user."""


class ConfirmationExpiredError(Exception):
    """Raised when a confirmation ID has passed its expiration timestamp."""


class ConfirmationAlreadyUsedError(Exception):
    """Raised when a confirmation ID has already been consumed."""


class ConfirmationCartChangedError(Exception):
    """Raised when the user's cart or total changed after preview_order."""


def _canonical_cart_snapshot(
    preview: OrderPreviewResponse,
    promo_code: str | None = None,
) -> dict[str, Any]:
    sorted_items = sorted(
        (
            {
                "dish_id": line.dish_id,
                "restaurant_id": line.restaurant_id or preview.restaurant_id,
                "quantity": line.quantity,
                "unit_price": line.unit_price,
                "line_total": line.line_total,
            }
            for line in preview.items
        ),
        key=lambda item: item["dish_id"],
    )
    restaurant_ids = sorted({item["restaurant_id"] for item in sorted_items})
    return {
        "restaurant_id": preview.restaurant_id,
        "restaurant_ids": restaurant_ids,
        "items": sorted_items,
        "subtotal": preview.subtotal,
        "delivery_fee": preview.delivery_fee,
        "tax_amount": preview.tax_amount,
        "discount_amount": preview.discount_amount,
        "total_amount": preview.total_amount,
        "promo_code": preview.promo_code_applied or (
            promo_code.strip().upper() if promo_code and promo_code.strip() else None
        ),
    }


def create_order_confirmation(
    db: Session,
    user_id: UUID,
    payload: OrderPreviewRequest | None = None,
) -> tuple[OrderPreviewResponse, OrderConfirmation]:
    """Preview the user's order and persist a single-use server-side confirmation ID."""
    request_data = payload if payload is not None else OrderPreviewRequest()
    preview = preview_order(db, user_id, request_data)

    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.ORDER_CONFIRMATION_EXPIRE_MINUTES)
    confirmation_id = f"cnf_{secrets.token_urlsafe(32)}"

    snapshot = _canonical_cart_snapshot(preview, promo_code=request_data.promo_code)
    confirmation = OrderConfirmation(
        id=confirmation_id,
        user_id=user_id,
        restaurant_id=preview.restaurant_id,
        cart_snapshot=snapshot,
        calculated_total=preview.total_amount,
        created_at=now,
        expires_at=expires_at,
        is_used=False,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)
    return preview, confirmation


def consume_confirmation_and_place_order(
    db: Session,
    user_id: UUID,
    confirmation_id: str,
    *,
    confirm_high_value: bool = False,
    notes: str | None = None,
) -> Order:
    """Atomically validate and consume a confirmation ID, then place the order."""
    if not confirmation_id or not confirmation_id.strip():
        raise ConfirmationNotFoundError("A valid confirmation_id is required.")

    # Row-level lock prevents concurrent duplicate placement and replay races.
    stmt = (
        select(OrderConfirmation)
        .where(OrderConfirmation.id == confirmation_id.strip())
        .with_for_update()
    )
    confirmation = db.execute(stmt).scalar_one_or_none()
    if confirmation is None or confirmation.user_id != user_id:
        raise ConfirmationNotFoundError("Invalid confirmation ID.")

    if confirmation.is_used:
        raise ConfirmationAlreadyUsedError("This confirmation ID has already been used.")

    now = datetime.now(timezone.utc)
    expires_at = confirmation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise ConfirmationExpiredError(
            "This confirmation ID has expired. Please call preview_order again."
        )

    promo_code = confirmation.cart_snapshot.get("promo_code")
    current_preview = preview_order(
        db,
        user_id,
        OrderPreviewRequest(promo_code=promo_code),
    )
    current_snapshot = _canonical_cart_snapshot(current_preview, promo_code=promo_code)

    if (
        current_preview.restaurant_id != confirmation.restaurant_id
        or current_preview.total_amount != confirmation.calculated_total
        or current_snapshot != confirmation.cart_snapshot
    ):
        raise ConfirmationCartChangedError(
            "Your cart or order total has changed since preview. "
            "Please call preview_order again to get a new confirmation_id."
        )

    enforce_high_value_confirmation(
        current_preview.total_amount,
        confirm_high_value=confirm_high_value,
    )

    order = create_order_from_cart(
        db,
        user_id,
        OrderCreateRequest(
            promo_code=promo_code,
            notes=notes,
            confirm_high_value=confirm_high_value,
        ),
        commit=False,
    )

    confirmation.is_used = True
    confirmation.used_at = now
    confirmation.order_id = order.id
    db.add(confirmation)
    db.commit()

    # Reload order with all relationships after commit
    from app.services.order_service import get_user_order

    return get_user_order(db, user_id, order.id)
