from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.enums import VegType
from app.models.restaurant import Restaurant


class RestaurantNotFoundError(Exception):
    """Raised when a restaurant ID does not exist."""


def list_restaurants(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    is_open: bool | None = None,
    q: str | None = None,
    min_rating: float | None = None,
    price_band: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[Restaurant]]:
    stmt = select(Restaurant)

    if city:
        stmt = stmt.where(func.lower(Restaurant.city) == city.strip().lower())
    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open == is_open)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band == price_band)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Restaurant.name.ilike(pattern),
                Restaurant.cuisine.ilike(pattern),
                Restaurant.description.ilike(pattern),
            )
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int(db.execute(count_stmt).scalar_one())

    items_stmt = (
        stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())
        .limit(limit)
        .offset(offset)
    )
    items = list(db.execute(items_stmt).scalars().all())
    return total, items


def get_restaurant(db: Session, restaurant_id: str) -> Restaurant:
    stmt = select(Restaurant).where(Restaurant.id == restaurant_id)
    restaurant = db.execute(stmt).scalar_one_or_none()
    if restaurant is None:
        raise RestaurantNotFoundError(f"Restaurant '{restaurant_id}' not found.")
    return restaurant


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    *,
    category: str | None = None,
    veg_type: VegType | None = None,
    jain_friendly: bool | None = None,
    exclude_allergens: list[str] | None = None,
    max_price: int | None = None,
    is_available: bool | None = None,
    q: str | None = None,
) -> tuple[Restaurant, list[Dish]]:
    restaurant = get_restaurant(db, restaurant_id)

    stmt = select(Dish).where(Dish.restaurant_id == restaurant.id)
    if category and category.strip():
        stmt = stmt.where(func.lower(Dish.category) == category.strip().lower())
    if veg_type is not None:
        stmt = stmt.where(Dish.veg_type == veg_type)
    if jain_friendly is not None:
        stmt = stmt.where(Dish.jain_friendly == jain_friendly)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if is_available is not None:
        stmt = stmt.where(Dish.is_available == is_available)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(Dish.name.ilike(pattern))

    dishes = list(db.execute(stmt.order_by(Dish.id.asc())).scalars().all())

    if exclude_allergens:
        blocked = {a.strip().lower() for a in exclude_allergens if a.strip()}
        if blocked:
            dishes = [
                dish
                for dish in dishes
                if not blocked.intersection({a.lower() for a in (dish.allergens or [])})
            ]

    return restaurant, dishes
