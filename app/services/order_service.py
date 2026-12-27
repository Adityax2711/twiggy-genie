import math
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.cart import Cart, CartItem
from app.models.enums import OrderStatus
from app.models.order import Order, OrderItem, OrderStatusHistory
from app.models.restaurant import Restaurant
from app.models.user_profile import UserProfile
from app.schemas.order import (
    OrderCreateRequest,
    OrderLinePreview,
    OrderPreviewRequest,
    OrderPreviewResponse,
)
from app.services.cart_service import DishUnavailableError, RestaurantClosedError
from app.services.guardrail_service import (
    BudgetEvaluation,
    enforce_high_value_confirmation,
    evaluate_budget_guardrails,
    validate_dish_for_profile,
)

FREE_DELIVERY_THRESHOLD = 500
BASE_DELIVERY_FEE = 40
GST_RATE = 0.05
DEFAULT_TRAVEL_MINUTES = 15
AVG_DELIVERY_SPEED_KMPH = 20.0

ALLOWED_STATUS_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
    OrderStatus.CONFIRMED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.OUT_FOR_DELIVERY},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}


class EmptyCartError(Exception):
    """Raised when attempting to preview or place an order with an empty cart."""


class OrderNotFoundError(Exception):
    """Raised when an order does not exist or does not belong to the user."""


class InvalidPromoCodeError(Exception):
    """Raised when an unknown or ineligible promo code is provided."""


class InvalidStatusTransitionError(Exception):
    """Raised when an order status transition violates lifecycle rules."""


@dataclass(frozen=True)
class _ComputedOrderTotals:
    cart: Cart
    restaurant: Restaurant
    lines: list[OrderLinePreview]
    subtotal: int
    delivery_fee: int
    tax_amount: int
    discount_amount: int
    total_amount: int
    estimated_delivery_minutes: int
    promo_code_applied: str | None
    delivery_city: str
    delivery_address: str | None
    delivery_latitude: float | None
    delivery_longitude: float | None
    budget_evaluation: BudgetEvaluation


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius_km * c


def _estimate_travel_minutes(
    restaurant: Restaurant,
    dest_lat: float | None,
    dest_lng: float | None,
) -> int:
    if dest_lat is None or dest_lng is None:
        return DEFAULT_TRAVEL_MINUTES
    distance_km = _haversine_km(restaurant.lat, restaurant.lng, dest_lat, dest_lng)
    raw_minutes = math.ceil((distance_km / AVG_DELIVERY_SPEED_KMPH) * 60)
    return max(10, min(60, raw_minutes))


def _compute_discount(subtotal: int, promo_code: str | None) -> tuple[int, str | None]:
    if promo_code is None or not promo_code.strip():
        return 0, None

    normalized = promo_code.strip().upper()
    if normalized == "TWIGGY10":
        return min(round(subtotal * 0.10), 100), normalized
    if normalized == "FIRST50":
        if subtotal < 250:
            raise InvalidPromoCodeError(
                "Promo code 'FIRST50' requires a minimum subtotal of 250."
            )
        return 50, normalized

    raise InvalidPromoCodeError(f"Invalid promo code '{promo_code}'.")


def _compute_order_from_cart(
    db: Session,
    user_id: UUID,
    payload: OrderPreviewRequest,
) -> _ComputedOrderTotals:
    cart_stmt = (
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(
            selectinload(Cart.restaurant),
            selectinload(Cart.items).selectinload(CartItem.dish),
        )
    )
    cart = db.execute(cart_stmt).scalar_one_or_none()
    if cart is None or not cart.items or cart.restaurant is None:
        raise EmptyCartError("Your cart is empty.")

    restaurant = cart.restaurant
    if not restaurant.is_open:
        raise RestaurantClosedError(
            f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders."
        )

    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()

    lines: list[OrderLinePreview] = []
    subtotal = 0
    max_prep_minutes = 0

    for item in cart.items:
        dish = item.dish
        if not dish.is_available:
            raise DishUnavailableError(
                f"Dish '{dish.name}' ({dish.id}) is currently out of stock."
            )
        validate_dish_for_profile(dish, profile)
        line_total = dish.price * item.quantity
        subtotal += line_total
        max_prep_minutes = max(max_prep_minutes, dish.prep_minutes)
        lines.append(
            OrderLinePreview(
                dish_id=dish.id,
                dish_name=dish.name,
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=line_total,
            )
        )

    discount_amount, promo_applied = _compute_discount(subtotal, payload.promo_code)
    delivery_fee = 0 if subtotal >= FREE_DELIVERY_THRESHOLD else BASE_DELIVERY_FEE
    tax_amount = round(subtotal * GST_RATE)
    total_amount = max(0, subtotal - discount_amount + delivery_fee + tax_amount)
    budget_eval = evaluate_budget_guardrails(total_amount, profile)

    delivery_city = profile.city if profile else restaurant.city
    delivery_address = (
        payload.delivery_address
        if payload.delivery_address is not None
        else (profile.address if profile else None)
    )
    delivery_latitude = (
        payload.delivery_latitude
        if payload.delivery_latitude is not None
        else (profile.latitude if profile else None)
    )
    delivery_longitude = (
        payload.delivery_longitude
        if payload.delivery_longitude is not None
        else (profile.longitude if profile else None)
    )

    travel_minutes = _estimate_travel_minutes(
        restaurant, delivery_latitude, delivery_longitude
    )
    estimated_delivery_minutes = max_prep_minutes + travel_minutes

    return _ComputedOrderTotals(
        cart=cart,
        restaurant=restaurant,
        lines=lines,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        tax_amount=tax_amount,
        discount_amount=discount_amount,
        total_amount=total_amount,
        estimated_delivery_minutes=estimated_delivery_minutes,
        promo_code_applied=promo_applied,
        delivery_city=delivery_city,
        delivery_address=delivery_address,
        delivery_latitude=delivery_latitude,
        delivery_longitude=delivery_longitude,
        budget_evaluation=budget_eval,
    )


def preview_order(
    db: Session,
    user_id: UUID,
    payload: OrderPreviewRequest,
) -> OrderPreviewResponse:
    computed = _compute_order_from_cart(db, user_id, payload)
    return OrderPreviewResponse(
        restaurant_id=computed.restaurant.id,
        restaurant_name=computed.restaurant.name,
        items=computed.lines,
        subtotal=computed.subtotal,
        delivery_fee=computed.delivery_fee,
        tax_amount=computed.tax_amount,
        discount_amount=computed.discount_amount,
        total_amount=computed.total_amount,
        estimated_delivery_minutes=computed.estimated_delivery_minutes,
        promo_code_applied=computed.promo_code_applied,
        delivery_city=computed.delivery_city,
        delivery_address=computed.delivery_address,
        user_budget=computed.budget_evaluation.user_budget,
        exceeds_user_budget=computed.budget_evaluation.exceeds_user_budget,
        requires_high_value_confirmation=computed.budget_evaluation.requires_high_value_confirmation,
        budget_warnings=computed.budget_evaluation.warnings,
    )


def _load_user_order(db: Session, user_id: UUID, order_id: UUID) -> Order:
    stmt = (
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .options(
            selectinload(Order.items),
            selectinload(Order.status_history),
            selectinload(Order.restaurant),
        )
        .execution_options(populate_existing=True)
    )
    order = db.execute(stmt).scalar_one_or_none()
    if order is None:
        raise OrderNotFoundError("Order not found.")
    return order


def create_order_from_cart(
    db: Session,
    user_id: UUID,
    payload: OrderCreateRequest,
    *,
    commit: bool = True,
) -> Order:
    computed = _compute_order_from_cart(db, user_id, payload)
    enforce_high_value_confirmation(
        computed.total_amount,
        confirm_high_value=payload.confirm_high_value,
    )

    order = Order(
        user_id=user_id,
        restaurant_id=computed.restaurant.id,
        status=OrderStatus.PENDING,
        subtotal=computed.subtotal,
        delivery_fee=computed.delivery_fee,
        tax_amount=computed.tax_amount,
        discount_amount=computed.discount_amount,
        total_amount=computed.total_amount,
        estimated_delivery_minutes=computed.estimated_delivery_minutes,
        delivery_address=computed.delivery_address,
        delivery_city=computed.delivery_city,
        delivery_latitude=computed.delivery_latitude,
        delivery_longitude=computed.delivery_longitude,
        promo_code=computed.promo_code_applied,
        notes=payload.notes,
    )
    db.add(order)
    db.flush()

    for line in computed.lines:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=line.dish_id,
                dish_name=line.dish_name,
                unit_price=line.unit_price,
                quantity=line.quantity,
                line_total=line.line_total,
            )
        )

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status=OrderStatus.PENDING,
            note="Order placed",
        )
    )

    # Clear the user's cart atomically after order creation.
    for item in list(computed.cart.items):
        db.delete(item)
    computed.cart.restaurant_id = None

    if commit:
        db.commit()
    else:
        db.flush()
    return _load_user_order(db, user_id, order.id)


def list_user_orders(
    db: Session,
    user_id: UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[Order]]:
    base_stmt = select(Order).where(Order.user_id == user_id)
    total = int(
        db.execute(select(func.count()).select_from(base_stmt.subquery())).scalar_one()
    )

    items_stmt = (
        base_stmt.options(
            selectinload(Order.items),
            selectinload(Order.status_history),
            selectinload(Order.restaurant),
        )
        .order_by(Order.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    orders = list(db.execute(items_stmt).scalars().all())
    return total, orders


def get_user_order(db: Session, user_id: UUID, order_id: UUID) -> Order:
    return _load_user_order(db, user_id, order_id)


def transition_order_status(
    db: Session,
    user_id: UUID,
    order_id: UUID,
    new_status: OrderStatus,
    note: str | None = None,
) -> Order:
    order = _load_user_order(db, user_id, order_id)
    allowed = ALLOWED_STATUS_TRANSITIONS.get(order.status, set())

    if new_status not in allowed:
        raise InvalidStatusTransitionError(
            f"Cannot transition order from '{order.status.value}' to '{new_status.value}'."
        )

    previous_status = order.status
    order.status = new_status
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=previous_status,
            to_status=new_status,
            note=note,
        )
    )
    db.commit()
    return _load_user_order(db, user_id, order.id)


def reorder_previous_order_to_cart(
    db: Session,
    user_id: UUID,
    order_id: UUID,
    *,
    replace_existing_cart: bool = True,
) -> dict:
    """Revalidate a previous authenticated order and load eligible dishes into the cart.

    Never places an order automatically. Always rechecks:
    - order ownership
    - restaurant open status
    - dish availability
    - current DB prices (reporting price differences)
    - current user dietary & allergen guardrails
    """
    from app.models.dish import Dish
    from app.services.cart_service import clear_cart, get_cart_view
    from app.services.guardrail_service import GuardrailViolationError

    order = _load_user_order(db, user_id, order_id)
    restaurant = db.get(Restaurant, order.restaurant_id)
    if restaurant is None:
        raise RestaurantClosedError(
            f"Restaurant '{order.restaurant_id}' is no longer available."
        )
    if not restaurant.is_open:
        raise RestaurantClosedError(
            f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept reorders."
        )

    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()

    added_items: list[dict] = []
    skipped_items: list[dict] = []
    price_changes: list[dict] = []
    eligible_entries: list[tuple[Dish, int]] = []

    for hist_item in order.items:
        dish = db.get(Dish, hist_item.dish_id)
        if dish is None:
            skipped_items.append(
                {
                    "dish_id": hist_item.dish_id,
                    "dish_name": hist_item.dish_name,
                    "reason": "Dish is no longer on the menu.",
                }
            )
            continue
        if not dish.is_available:
            skipped_items.append(
                {
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "reason": "Currently out of stock / unavailable.",
                }
            )
            continue
        try:
            validate_dish_for_profile(dish, profile)
        except GuardrailViolationError as exc:
            skipped_items.append(
                {
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "reason": str(exc),
                }
            )
            continue

        if dish.price != hist_item.unit_price:
            price_changes.append(
                {
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "previous_price": hist_item.unit_price,
                    "current_price": dish.price,
                }
            )

        eligible_entries.append((dish, hist_item.quantity))

    # Only clear or mutate the existing cart if at least one dish can be safely re-added.
    if not eligible_entries:
        cart_view = get_cart_view(db, user_id)
        return {
            "order_id": str(order.id),
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "cart": cart_view.model_dump(mode="json"),
            "added_items": [],
            "skipped_items": skipped_items,
            "price_changes": [],
            "warnings": [
                "No items from this previous order could be re-added due to availability or current safety restrictions. Your existing cart was preserved."
            ],
        }

    if replace_existing_cart:
        clear_cart(db, user_id)

    cart = db.execute(
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(selectinload(Cart.items))
    ).scalar_one_or_none()
    if cart is None:
        cart = Cart(user_id=user_id, restaurant_id=restaurant.id)
        db.add(cart)
        db.flush()
    elif cart.items and cart.restaurant_id != restaurant.id:
        from app.services.cart_service import DifferentRestaurantCartError

        raise DifferentRestaurantCartError(
            f"Cart already contains items from restaurant '{cart.restaurant_id}'. "
            "Set replace_existing_cart=true or clear your cart before reordering."
        )
    else:
        cart.restaurant_id = restaurant.id

    existing_by_dish = {ci.dish_id: ci for ci in cart.items}

    for dish, qty in eligible_entries:
        if dish.id in existing_by_dish:
            existing_by_dish[dish.id].quantity = min(
                50, existing_by_dish[dish.id].quantity + qty
            )
        else:
            new_ci = CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=min(50, qty),
            )
            db.add(new_ci)
            existing_by_dish[dish.id] = new_ci

        added_items.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "quantity": qty,
                "current_unit_price": dish.price,
            }
        )

    db.commit()
    cart_view = get_cart_view(db, user_id)
    warnings: list[str] = []
    if skipped_items:
        warnings.append(
            f"{len(skipped_items)} item(s) could not be re-added due to availability or current safety restrictions."
        )
    if price_changes:
        warnings.append(
            f"{len(price_changes)} item(s) changed price since your previous order. Current menu prices apply."
        )
    warnings.append(
        "Items were added to your cart for review. Please preview and explicitly confirm before placing."
    )

    return {
        "order_id": str(order.id),
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "cart": cart_view.model_dump(mode="json"),
        "added_items": added_items,
        "skipped_items": skipped_items,
        "price_changes": price_changes,
        "warnings": warnings,
    }
