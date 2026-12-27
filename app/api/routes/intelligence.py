from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.services.analytics_service import get_user_spending_dashboard
from app.services.comparison_service import compare_dishes, compare_restaurants
from app.services.discovery_service import discover_dishes
from app.services.recommendation_service import get_personalized_recommendations

router = APIRouter(prefix="/api", tags=["intelligence"])


@router.get("/recommendations", status_code=status.HTTP_200_OK)
def read_recommendations(
    city: str | None = Query(default=None),
    limit_per_section: int = Query(default=6, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_personalized_recommendations(
        db,
        current_user.id,
        city=city,
        limit_per_section=limit_per_section,
    )


@router.get("/discover/dishes", status_code=status.HTTP_200_OK)
def search_and_rank_dishes(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    q: str | None = Query(default=None),
    max_price: int | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    min_spice: int | None = Query(default=None, ge=1, le=5),
    max_spice: int | None = Query(default=None, ge=1, le=5),
    open_now: bool = Query(default=True),
    sort_by: str = Query(default="recommended"),
    limit: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    dishes, filtered_unsafe, total = discover_dishes(
        db,
        current_user.id,
        city=city,
        cuisine=cuisine,
        search_query=q,
        max_price=max_price,
        min_rating=min_rating,
        min_spice=min_spice,
        max_spice=max_spice,
        open_now=open_now,
        sort_by=sort_by,
        limit=limit,
    )
    return {
        "total_safe_matches": total,
        "filtered_out_unsafe": filtered_unsafe,
        "sort_by": sort_by,
        "dishes": [d.to_dict() for d in dishes],
    }


@router.get("/compare/restaurants", status_code=status.HTTP_200_OK)
def compare_restaurant_options(
    restaurant_ids: str | None = Query(default=None, description="Comma-separated restaurant IDs"),
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    limit: int = Query(default=4, ge=2, le=6),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ids = [part.strip() for part in (restaurant_ids or "").split(",") if part.strip()] or None
    return compare_restaurants(
        db,
        current_user.id,
        restaurant_ids=ids,
        city=city,
        cuisine=cuisine,
        limit=limit,
    )


@router.get("/compare/dishes", status_code=status.HTTP_200_OK)
def compare_dish_options(
    dish_ids: str | None = Query(default=None, description="Comma-separated dish IDs"),
    q: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    city: str | None = Query(default=None),
    max_price: int | None = Query(default=None, gt=0),
    limit: int = Query(default=8, ge=2, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ids = [part.strip() for part in (dish_ids or "").split(",") if part.strip()] or None
    return compare_dishes(
        db,
        current_user.id,
        dish_ids=ids,
        search_query=q,
        cuisine=cuisine,
        city=city,
        max_price=max_price,
        limit=limit,
    )


@router.get("/analytics/spending", status_code=status.HTTP_200_OK)
def read_spending_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_user_spending_dashboard(db, current_user.id)
