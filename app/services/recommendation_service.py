from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.dish import Dish
from app.models.enums import OrderStatus, VegType
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.user_profile import UserProfile
from app.services.discovery_service import (
    _load_order_history_affinities,
    discover_dishes,
    estimate_single_order_cost,
)
from app.services.guardrail_service import GuardrailViolationError, validate_dish_for_profile
from app.services.order_service import _estimate_travel_minutes


def get_personalized_recommendations(
    db: Session,
    user_id: UUID,
    *,
    city: str | None = None,
    limit_per_section: int = 6,
) -> dict[str, Any]:
    """Generate personalized, strictly safety-filtered food recommendations from real DB data."""
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()
    target_city = city.strip() if city and city.strip() else (profile.city if profile else None)
    budget = profile.default_budget if profile else 500
    dish_counts, cuisine_counts, ordered_rest_ids = _load_order_history_affinities(db, user_id)
    has_history = bool(dish_counts)

    # 1. Recommended For You (full safety + personalization ranking)
    for_you, unsafe_filtered, _ = discover_dishes(
        db,
        user_id,
        city=target_city,
        sort_by="recommended",
        limit=limit_per_section,
    )

    # 2. Frequently Ordered Dishes (strictly from real non-cancelled order history, revalidated)
    frequently_ordered: list[dict[str, Any]] = []
    if dish_counts:
        top_dish_ids = [
            did for did, _cnt in sorted(dish_counts.items(), key=lambda kv: -kv[1])[:20]
        ]
        stmt = (
            select(Dish, Restaurant)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Dish.id.in_(top_dish_ids))
        )
        rows = db.execute(stmt).all()
        dest_lat = profile.latitude if profile else None
        dest_lng = profile.longitude if profile else None
        for dish, restaurant in rows:
            if not dish.is_available or not restaurant.is_open:
                continue
            try:
                validate_dish_for_profile(dish, profile)
            except GuardrailViolationError:
                continue
            delivery_fee, tax, final_cost = estimate_single_order_cost(dish.price)
            frequently_ordered.append(
                {
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "restaurant_id": restaurant.id,
                    "restaurant_name": restaurant.name,
                    "restaurant_rating": restaurant.rating,
                    "restaurant_city": restaurant.city,
                    "restaurant_is_open": restaurant.is_open,
                    "cuisine": restaurant.cuisine,
                    "price": dish.price,
                    "rating": dish.rating,
                    "veg_type": dish.veg_type.value,
                    "jain_friendly": dish.jain_friendly,
                    "spice_level": dish.spice_level,
                    "prep_minutes": dish.prep_minutes,
                    "allergens": list(dish.allergens or []),
                    "is_available": dish.is_available,
                    "estimated_delivery_fee": delivery_fee,
                    "estimated_tax": tax,
                    "estimated_final_cost": final_cost,
                    "estimated_delivery_minutes": dish.prep_minutes
                    + _estimate_travel_minutes(restaurant, dest_lat, dest_lng),
                    "is_safe_for_user": True,
                    "safety_note": None,
                    "score": 100.0,
                    "match_reasons": [f"Ordered {dish_counts[dish.id]}× previously"],
                    "previously_ordered_count": dish_counts[dish.id],
                }
            )
        frequently_ordered.sort(key=lambda d: -d["previously_ordered_count"])
        frequently_ordered = frequently_ordered[:limit_per_section]

    # 3. Based on Previous Meals (top past cuisine, excluding already ordered dish IDs)
    based_on_previous: list[dict[str, Any]] = []
    if cuisine_counts:
        top_cuisine = max(cuisine_counts.items(), key=lambda kv: kv[1])[0]
        candidates, _, _ = discover_dishes(
            db,
            user_id,
            city=target_city,
            cuisine=top_cuisine,
            sort_by="rating",
            limit=limit_per_section * 2,
        )
        based_on_previous = [
            c.to_dict() for c in candidates if c.dish.id not in dish_counts
        ][:limit_per_section]

    # 4. Budget-friendly picks (strictly <= user budget, sorted cheapest with good ratings)
    budget_friendly, _, _ = discover_dishes(
        db,
        user_id,
        city=target_city,
        max_price=min(budget, 250) if budget >= 250 else budget,
        min_rating=3.8,
        sort_by="cheapest",
        limit=limit_per_section,
    )
    if not budget_friendly:
        budget_friendly, _, _ = discover_dishes(
            db,
            user_id,
            city=target_city,
            max_price=budget,
            sort_by="cheapest",
            limit=limit_per_section,
        )

    # 5. Discover Something New (restaurants user has never ordered from)
    new_candidates, _, _ = discover_dishes(
        db,
        user_id,
        city=target_city,
        sort_by="rating",
        limit=limit_per_section * 3,
    )
    discover_new = [
        c.to_dict() for c in new_candidates if c.restaurant.id not in ordered_rest_ids
    ][:limit_per_section]

    # 6. Popular Vegetarian Dishes (strictly verified veg_type == VEG + user allergen safety)
    veg_stmt = (
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Dish.veg_type == VegType.VEG,
            Dish.is_available.is_(True),
            Restaurant.is_open.is_(True),
        )
    )
    if target_city:
        veg_stmt = veg_stmt.where(func.lower(Restaurant.city) == target_city.lower())
    veg_stmt = veg_stmt.order_by(Dish.rating.desc(), Restaurant.rating.desc()).limit(60)
    popular_veg: list[dict[str, Any]] = []
    dest_lat = profile.latitude if profile else None
    dest_lng = profile.longitude if profile else None
    for dish, restaurant in db.execute(veg_stmt).all():
        try:
            validate_dish_for_profile(dish, profile)
        except GuardrailViolationError:
            continue
        delivery_fee, tax, final_cost = estimate_single_order_cost(dish.price)
        popular_veg.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "restaurant_id": restaurant.id,
                "restaurant_name": restaurant.name,
                "restaurant_rating": restaurant.rating,
                "restaurant_city": restaurant.city,
                "restaurant_is_open": restaurant.is_open,
                "cuisine": restaurant.cuisine,
                "price": dish.price,
                "rating": dish.rating,
                "veg_type": dish.veg_type.value,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "prep_minutes": dish.prep_minutes,
                "allergens": list(dish.allergens or []),
                "is_available": dish.is_available,
                "estimated_delivery_fee": delivery_fee,
                "estimated_tax": tax,
                "estimated_final_cost": final_cost,
                "estimated_delivery_minutes": dish.prep_minutes
                + _estimate_travel_minutes(restaurant, dest_lat, dest_lng),
                "is_safe_for_user": True,
                "safety_note": None,
                "score": round(dish.rating * 20, 2),
                "match_reasons": [f"Top-rated vegetarian ({dish.rating:.1f}★)"],
                "previously_ordered_count": dish_counts.get(dish.id, 0),
            }
        )
        if len(popular_veg) >= limit_per_section:
            break

    # 7. Dinner Options (savory cuisines, excluding Desserts)
    dinner_candidates, _, _ = discover_dishes(
        db,
        user_id,
        city=target_city,
        sort_by="recommended",
        limit=limit_per_section * 4,
    )
    dinner_options = [
        c.to_dict()
        for c in dinner_candidates
        if c.restaurant.cuisine.lower() != "desserts"
    ][:limit_per_section]

    return {
        "city": target_city,
        "diet": profile.diet.value if profile else None,
        "budget": budget,
        "has_order_history": has_history,
        "unsafe_filtered_count": unsafe_filtered,
        "sections": {
            "recommended_for_you": [c.to_dict() for c in for_you],
            "frequently_ordered": frequently_ordered,
            "based_on_previous_meals": based_on_previous,
            "budget_friendly": [c.to_dict() for c in budget_friendly],
            "discover_new": discover_new,
            "popular_vegetarian": popular_veg,
            "dinner_options": dinner_options,
        },
    }
