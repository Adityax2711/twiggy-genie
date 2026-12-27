from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.models.user_profile import UserProfile
from app.schemas.cart import (
    CartItemAddRequest,
    CartItemResponse,
    CartItemUpdateRequest,
    CartResponse,
    CartRestaurantGroup,
)
from app.services.guardrail_service import validate_dish_for_profile

# Canonical order-level fee/tax constants (mirrors order_service.py)
_FREE_DELIVERY_THRESHOLD = 500
_BASE_DELIVERY_FEE = 40
_GST_RATE = 0.05


class DishNotFoundError(Exception):
    """Raised when a dish ID does not exist."""


class CartItemNotFoundError(Exception):
    """Raised when a dish is not present in the user's cart."""


class RestaurantClosedError(Exception):
    """Raised when attempting to add or order from a closed restaurant."""


class DishUnavailableError(Exception):
    """Raised when attempting to add or order an unavailable/out-of-stock dish."""


class DifferentRestaurantCartError(Exception):
    """Deprecated compatibility exception (multi-restaurant carts are now allowed)."""


def _load_user_cart_with_items(db: Session, user_id: UUID) -> tuple[Cart | None, list[CartItem]]:
    """Load cart + all items/dishes/restaurants in at most 2 flat SQL queries (no N+1, no joinedload quirks)."""
    cart = db.execute(
        select(Cart).where(Cart.user_id == user_id).options(joinedload(Cart.restaurant))
    ).scalar_one_or_none()
    if cart is None:
        return None, []
    items = list(
        db.execute(
            select(CartItem)
            .where(CartItem.cart_id == cart.id)
            .options(
                joinedload(CartItem.dish).joinedload(Dish.restaurant),
                joinedload(CartItem.restaurant),
            )
            .order_by(CartItem.created_at.asc())
        )
        .unique()
        .scalars()
        .all()
    )
    return cart, items


def _load_user_cart(db: Session, user_id: UUID) -> Cart | None:
    cart, items = _load_user_cart_with_items(db, user_id)
    if cart is not None:
        cart.items = items
    return cart


def _serialize_cart(
    user_id: UUID,
    cart: Cart | None,
    items_override: list[CartItem] | None = None,
) -> CartResponse:
    items = items_override if items_override is not None else (list(cart.items) if cart else [])
    if cart is None or not items:
        return CartResponse(
            id=cart.id if cart else None,
            user_id=user_id,
            updated_at=cart.updated_at if cart else None,
        )

    item_responses: list[CartItemResponse] = []
    groups_map: dict[str, CartRestaurantGroup] = {}
    subtotal = 0
    item_count = 0

    for item in items:
        dish = item.dish
        rest = item.restaurant or dish.restaurant
        rest_id = item.restaurant_id or dish.restaurant_id
        rest_name = rest.name if rest else rest_id
        rest_cuisine = rest.cuisine if rest else None
        rest_is_open = rest.is_open if rest else True

        line_total = dish.price * item.quantity
        subtotal += line_total
        item_count += item.quantity

        serialized_item = CartItemResponse(
            id=item.id,
            dish_id=dish.id,
            restaurant_id=rest_id,
            restaurant_name=rest_name,
            restaurant_cuisine=rest_cuisine,
            restaurant_is_open=rest_is_open,
            dish_name=dish.name,
            veg_type=dish.veg_type,
            jain_friendly=dish.jain_friendly,
            allergens=list(dish.allergens or []),
            unit_price=dish.price,
            quantity=item.quantity,
            line_total=line_total,
            is_available=dish.is_available,
        )
        item_responses.append(serialized_item)

        group = groups_map.get(rest_id)
        if group is None:
            group = CartRestaurantGroup(
                restaurant_id=rest_id,
                restaurant_name=rest_name,
                cuisine=rest_cuisine,
                is_open=rest_is_open,
                item_count=0,
                subtotal=0,
                items=[],
            )
            groups_map[rest_id] = group
        group.item_count += item.quantity
        group.subtotal += line_total
        group.items.append(serialized_item)

    groups = list(groups_map.values())
    primary_group = groups[0]
    all_open = all(g.is_open for g in groups)

    est_delivery_fee = 0 if subtotal >= _FREE_DELIVERY_THRESHOLD else _BASE_DELIVERY_FEE
    est_tax = round(subtotal * _GST_RATE)
    est_total = subtotal + est_delivery_fee + est_tax

    return CartResponse(
        id=cart.id,
        user_id=cart.user_id,
        restaurant_id=primary_group.restaurant_id,
        restaurant_name=primary_group.restaurant_name,
        restaurant_is_open=all_open,
        restaurant_count=len(groups),
        is_multi_restaurant=len(groups) > 1,
        restaurant_groups=groups,
        items=item_responses,
        item_count=item_count,
        subtotal=subtotal,
        estimated_delivery_fee=est_delivery_fee,
        estimated_tax=est_tax,
        estimated_total=est_total,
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
        .options(joinedload(Dish.restaurant))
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
    elif cart.restaurant_id is None:
        cart.restaurant_id = dish.restaurant_id

    existing_item = next(
        (item for item in cart.items if item.dish_id == dish.id),
        None,
    )
    if existing_item is not None:
        existing_item.quantity = min(50, existing_item.quantity + payload.quantity)
        existing_item.restaurant_id = dish.restaurant_id
        current_items = list(cart.items)
    else:
        cart_item = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            restaurant_id=dish.restaurant_id,
            quantity=payload.quantity,
        )
        cart_item.dish = dish
        cart_item.restaurant = dish.restaurant
        db.add(cart_item)
        current_items = [*cart.items, cart_item]

    db.commit()
    # Serialize directly from in-memory loaded objects (expire_on_commit=False)
    # — eliminates a full extra multi-table re-SELECT round trip on every Add click.
    return _serialize_cart(user_id, cart, items_override=current_items)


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
        remaining = [item for item in cart.items if item.dish_id != dish_id]
        db.delete(target_item)
        cart.items = remaining
        if not remaining:
            cart.restaurant_id = None
        else:
            cart.restaurant_id = remaining[0].restaurant_id or remaining[0].dish.restaurant_id
        current_items = remaining
    else:
        item_rest = target_item.restaurant or target_item.dish.restaurant
        if item_rest and not item_rest.is_open:
            raise RestaurantClosedError(
                f"Restaurant '{item_rest.name}' ({item_rest.id}) is currently closed."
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
        target_item.restaurant_id = target_item.dish.restaurant_id
        current_items = list(cart.items)

    db.commit()
    return _serialize_cart(user_id, cart, items_override=current_items)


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

    remaining = [item for item in cart.items if item.dish_id != dish_id]
    db.delete(target_item)
    cart.items = remaining
    if not remaining:
        cart.restaurant_id = None
    else:
        cart.restaurant_id = remaining[0].restaurant_id or remaining[0].dish.restaurant_id

    db.commit()
    return _serialize_cart(user_id, cart, items_override=remaining)


def clear_cart(db: Session, user_id: UUID) -> CartResponse:
    cart = _load_user_cart(db, user_id)
    if cart is None:
        return CartResponse(user_id=user_id)

    for item in list(cart.items):
        db.delete(item)
    cart.items = []
    cart.restaurant_id = None
    db.commit()

    return _serialize_cart(user_id, cart, items_override=[])
