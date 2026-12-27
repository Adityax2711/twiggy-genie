from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.models.user_profile import UserProfile
from app.schemas.cart import (
    CartItemAddRequest,
    CartItemResponse,
    CartItemUpdateRequest,
    CartResponse,
)
from app.services.guardrail_service import validate_dish_for_profile


class DishNotFoundError(Exception):
    """Raised when a dish ID does not exist."""


class CartItemNotFoundError(Exception):
    """Raised when a dish is not present in the user's cart."""


class RestaurantClosedError(Exception):
    """Raised when attempting to add or order from a closed restaurant."""


class DishUnavailableError(Exception):
    """Raised when attempting to add or order an unavailable/out-of-stock dish."""


class DifferentRestaurantCartError(Exception):
    """Raised when adding an item from a different restaurant than the current cart."""


def _load_user_cart(db: Session, user_id: UUID) -> Cart | None:
    stmt = (
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(
            selectinload(Cart.restaurant),
            selectinload(Cart.items).selectinload(CartItem.dish),
        )
        .execution_options(populate_existing=True)
    )
    return db.execute(stmt).scalar_one_or_none()


def _serialize_cart(user_id: UUID, cart: Cart | None) -> CartResponse:
    if cart is None:
        return CartResponse(user_id=user_id)

    item_responses: list[CartItemResponse] = []
    subtotal = 0
    item_count = 0

    for item in cart.items:
        dish = item.dish
        line_total = dish.price * item.quantity
        subtotal += line_total
        item_count += item.quantity
        item_responses.append(
            CartItemResponse(
                id=item.id,
                dish_id=dish.id,
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=list(dish.allergens or []),
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=line_total,
                is_available=dish.is_available,
            )
        )

    return CartResponse(
        id=cart.id,
        user_id=cart.user_id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=cart.restaurant.name if cart.restaurant else None,
        restaurant_is_open=cart.restaurant.is_open if cart.restaurant else None,
        items=item_responses,
        item_count=item_count,
        subtotal=subtotal,
        updated_at=cart.updated_at,
    )


def get_cart_view(db: Session, user_id: UUID) -> CartResponse:
    cart = _load_user_cart(db, user_id)
    return _serialize_cart(user_id, cart)


def add_item_to_cart(
    db: Session,
    user_id: UUID,
    payload: CartItemAddRequest,
) -> CartResponse:
    dish_stmt = (
        select(Dish)
        .where(Dish.id == payload.dish_id)
        .options(selectinload(Dish.restaurant))
    )
    dish = db.execute(dish_stmt).scalar_one_or_none()
    if dish is None:
        raise DishNotFoundError(f"Dish '{payload.dish_id}' not found.")

    if not dish.restaurant.is_open:
        raise RestaurantClosedError(
            f"Restaurant '{dish.restaurant.name}' ({dish.restaurant_id}) is currently closed."
        )
    if not dish.is_available:
        raise DishUnavailableError(f"Dish '{dish.name}' ({dish.id}) is currently unavailable.")

    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()
    validate_dish_for_profile(dish, profile)

    cart = _load_user_cart(db, user_id)
    if cart is None:
        cart = Cart(user_id=user_id, restaurant_id=dish.restaurant_id)
        db.add(cart)
        db.flush()
    else:
        if cart.items and cart.restaurant_id != dish.restaurant_id:
            raise DifferentRestaurantCartError(
                f"Cart already contains items from restaurant '{cart.restaurant_id}'. "
                "Clear your cart before adding items from a different restaurant."
            )
        cart.restaurant_id = dish.restaurant_id

    existing_item = next(
        (item for item in cart.items if item.dish_id == dish.id),
        None,
    )
    if existing_item is not None:
        existing_item.quantity += payload.quantity
    else:
        cart_item = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=payload.quantity,
        )
        db.add(cart_item)

    db.commit()
    refreshed = _load_user_cart(db, user_id)
    return _serialize_cart(user_id, refreshed)


def update_cart_item(
    db: Session,
    user_id: UUID,
    dish_id: str,
    payload: CartItemUpdateRequest,
) -> CartResponse:
    cart = _load_user_cart(db, user_id)
    if cart is None:
        raise CartItemNotFoundError(f"Dish '{dish_id}' is not in your cart.")

    target_item = next((item for item in cart.items if item.dish_id == dish_id), None)
    if target_item is None:
        raise CartItemNotFoundError(f"Dish '{dish_id}' is not in your cart.")

    if payload.quantity == 0:
        db.delete(target_item)
        db.flush()
        remaining = [item for item in cart.items if item.dish_id != dish_id]
        if not remaining:
            cart.restaurant_id = None
    else:
        if cart.restaurant and not cart.restaurant.is_open:
            raise RestaurantClosedError(
                f"Restaurant '{cart.restaurant.name}' ({cart.restaurant_id}) is currently closed."
            )
        if not target_item.dish.is_available:
            raise DishUnavailableError(
                f"Dish '{target_item.dish.name}' ({target_item.dish_id}) is currently unavailable."
            )
        profile = db.execute(
            select(UserProfile).where(UserProfile.user_id == user_id)
        ).scalar_one_or_none()
        validate_dish_for_profile(target_item.dish, profile)
        target_item.quantity = payload.quantity

    db.commit()
    refreshed = _load_user_cart(db, user_id)
    return _serialize_cart(user_id, refreshed)


def remove_cart_item(
    db: Session,
    user_id: UUID,
    dish_id: str,
) -> CartResponse:
    cart = _load_user_cart(db, user_id)
    if cart is None:
        raise CartItemNotFoundError(f"Dish '{dish_id}' is not in your cart.")

    target_item = next((item for item in cart.items if item.dish_id == dish_id), None)
    if target_item is None:
        raise CartItemNotFoundError(f"Dish '{dish_id}' is not in your cart.")

    db.delete(target_item)
    db.flush()
    remaining = [item for item in cart.items if item.dish_id != dish_id]
    if not remaining:
        cart.restaurant_id = None

    db.commit()
    refreshed = _load_user_cart(db, user_id)
    return _serialize_cart(user_id, refreshed)


def clear_cart(db: Session, user_id: UUID) -> CartResponse:
    cart = _load_user_cart(db, user_id)
    if cart is None:
        return CartResponse(user_id=user_id)

    for item in list(cart.items):
        db.delete(item)
    cart.restaurant_id = None
    db.commit()

    refreshed = _load_user_cart(db, user_id)
    return _serialize_cart(user_id, refreshed)
