from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.enums import VegType
from app.schemas.restaurant import (
    DishResponse,
    RestaurantListResponse,
    RestaurantMenuResponse,
    RestaurantResponse,
)
from app.services.restaurant_service import (
    RestaurantNotFoundError,
    get_restaurant,
    get_restaurant_menu,
    list_restaurants,
)

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get(
    "",
    response_model=RestaurantListResponse,
    status_code=status.HTTP_200_OK,
)
def search_restaurants(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    is_open: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    price_band: int | None = Query(default=None, ge=1, le=4),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> RestaurantListResponse:
    total, items = list_restaurants(
        db,
        city=city,
        cuisine=cuisine,
        is_open=is_open,
        q=q,
        min_rating=min_rating,
        price_band=price_band,
        limit=limit,
        offset=offset,
    )
    return RestaurantListResponse(
        total=total,
        items=[RestaurantResponse.model_validate(r) for r in items],
    )


@router.get(
    "/{restaurant_id}",
    response_model=RestaurantResponse,
    status_code=status.HTTP_200_OK,
)
def read_restaurant(
    restaurant_id: str,
    db: Session = Depends(get_db),
) -> RestaurantResponse:
    try:
        restaurant = get_restaurant(db, restaurant_id)
    except RestaurantNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return RestaurantResponse.model_validate(restaurant)


@router.get(
    "/{restaurant_id}/menu",
    response_model=RestaurantMenuResponse,
    status_code=status.HTTP_200_OK,
)
def read_restaurant_menu(
    restaurant_id: str,
    veg_type: VegType | None = Query(default=None),
    jain_friendly: bool | None = Query(default=None),
    exclude_allergens: list[str] | None = Query(default=None),
    max_price: int | None = Query(default=None, gt=0),
    is_available: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RestaurantMenuResponse:
    # Support both repeated query params (?exclude_allergens=peanut&exclude_allergens=dairy)
    # and comma-separated values (?exclude_allergens=peanut,dairy).
    normalized_allergens: list[str] | None = None
    if exclude_allergens:
        normalized_allergens = [
            part.strip()
            for entry in exclude_allergens
            for part in entry.split(",")
            if part.strip()
        ]

    try:
        restaurant, dishes = get_restaurant_menu(
            db,
            restaurant_id,
            veg_type=veg_type,
            jain_friendly=jain_friendly,
            exclude_allergens=normalized_allergens,
            max_price=max_price,
            is_available=is_available,
            q=q,
        )
    except RestaurantNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return RestaurantMenuResponse(
        restaurant=RestaurantResponse.model_validate(restaurant),
        total=len(dishes),
        items=[DishResponse.model_validate(d) for d in dishes],
    )
