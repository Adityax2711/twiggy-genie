from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.enums import VegType
from app.models.restaurant import Restaurant
from app.models.user_profile import UserProfile
from app.services.discovery_service import (
    RankedDish,
    _load_order_history_affinities,
    compute_transparent_dish_score,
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
    """Generate personalized, strictly safety-filtered food recommendations from real DB data.

    Optimized to run ONE profile load, ONE order-history load, and ONE candidate dish scan
    (eliminating 6x redundant sequential DB scans).
    """
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()
    target_city = city.strip() if city and city.strip() else (profile.city if profile else None)
    budget = profile.default_budget if profile else 500
    preferred_cuisines = {
        str(c).strip().lower()
        for c in (getattr(profile, "preferred_cuisines", None) or [])
        if str(c).strip()
    }
    dest_lat = profile.latitude if profile else None
    dest_lng = profile.longitude if profile else None

    dish_counts, cuisine_counts, ordered_rest_ids = _load_order_history_affinities(db, user_id)
    has_history = bool(dish_counts)

    # Single scan of open, available dishes in target city (plus any previously ordered dish IDs)
    stmt = (
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Dish.is_available.is_(True),
            Restaurant.is_open.is_(True),
        )
    )
    if target_city:
        if dish_counts:
            stmt = stmt.where(
                (func.lower(Restaurant.city) == target_city.lower())
                | (Dish.id.in_(list(dish_counts.keys())))
            )
        else:
            stmt = stmt.where(func.lower(Restaurant.city) == target_city.lower())

    rows = db.execute(stmt).all()

    safe_city_ranked: list[RankedDish] = []
    frequently_ordered: list[dict[str, Any]] = []
    popular_veg_pool: list[tuple[Dish, Restaurant, int, int, int, int]] = []
    unsafe_filtered = 0

    for dish, restaurant in rows:
        in_target_city = (
            not target_city or restaurant.city.lower() == target_city.lower()
        )
        try:
            validate_dish_for_profile(dish, profile)
        except GuardrailViolationError:
            if in_target_city:
                unsafe_filtered += 1
            continue

        delivery_fee, tax, final_cost = estimate_single_order_cost(dish.price)
        eta_mins = dish.prep_minutes + _estimate_travel_minutes(
            restaurant, dest_lat, dest_lng
        )
        prev_count = dish_counts.get(dish.id, 0)

        if prev_count > 0:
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
                    "allergen_verified": isinstance(dish.allergens, list)
                    and not (
                        {"unknown", "unverified"}
                        & {str(a).strip().lower() for a in dish.allergens}
                    ),
                    "is_available": dish.is_available,
                    "estimated_delivery_fee": delivery_fee,
                    "estimated_tax": tax,
                    "estimated_final_cost": final_cost,
                    "estimated_delivery_minutes": eta_mins,
                    "is_safe_for_user": True,
                    "safety_note": None,
                    "score": 100.0,
                    "match_reasons": [f"Ordered {prev_count}× previously"],
                    "previously_ordered_count": prev_count,
                }
            )

        if not in_target_city:
            continue

        cuisine_order_count = cuisine_counts.get(restaurant.cuisine.lower(), 0)
        score, reasons = compute_transparent_dish_score(
            dish=dish,
            restaurant=restaurant,
            profile=profile,
            budget=budget,
            min_spice=None,
            preferred_cuisines=preferred_cuisines,
            dish_order_count=prev_count,
            cuisine_order_count=cuisine_order_count,
            prioritize_cheapest=False,
        )
        safe_city_ranked.append(
            RankedDish(
                dish=dish,
                restaurant=restaurant,
                score=score,
                estimated_delivery_fee=delivery_fee,
                estimated_tax=tax,
                estimated_final_single_cost=final_cost,
                estimated_delivery_minutes=eta_mins,
                is_safe_for_user=True,
                safety_note=None,
                match_reasons=reasons,
                previously_ordered_count=prev_count,
            )
        )

        if dish.veg_type == VegType.VEG:
            popular_veg_pool.append(
                (dish, restaurant, delivery_fee, tax, final_cost, eta_mins)
            )

    # 1. Recommended For You
    by_recommended = sorted(
        safe_city_ranked, key=lambda r: (-r.score, -r.dish.rating, r.dish.price)
    )
    for_you = by_recommended[:limit_per_section]

    # 2. Frequently Ordered Dishes
    frequently_ordered.sort(key=lambda d: (-d["previously_ordered_count"], -d["rating"]))
    frequently_ordered = frequently_ordered[:limit_per_section]

    # 3. Based on Previous Meals (top past cuisine, excluding already ordered dish IDs)
    based_on_previous: list[dict[str, Any]] = []
    if cuisine_counts:
        top_cuisine = max(cuisine_counts.items(), key=lambda kv: kv[1])[0]
        by_rating_cuisine = sorted(
            (
                r
                for r in safe_city_ranked
                if r.restaurant.cuisine.lower() == top_cuisine
                and r.dish.id not in dish_counts
            ),
            key=lambda r: (-r.dish.rating, -r.restaurant.rating, r.dish.price),
        )
        based_on_previous = [c.to_dict() for c in by_rating_cuisine[:limit_per_section]]

    # 4. Budget-friendly picks
    max_budget_cap = min(budget, 250) if budget >= 250 else budget
    budget_candidates = [
        r
        for r in safe_city_ranked
        if r.dish.price <= max_budget_cap and r.dish.rating >= 3.8
    ]
    if not budget_candidates:
        budget_candidates = [r for r in safe_city_ranked if r.dish.price <= budget]
    budget_friendly = sorted(
        budget_candidates, key=lambda r: (r.dish.price, -r.dish.rating, -r.score)
    )[:limit_per_section]

    # 5. Discover Something New (restaurants never ordered from)
    discover_new = [
        c.to_dict()
        for c in sorted(
            (r for r in safe_city_ranked if r.restaurant.id not in ordered_rest_ids),
            key=lambda r: (-r.dish.rating, -r.restaurant.rating, r.dish.price),
        )[:limit_per_section]
    ]

    # 6. Popular Vegetarian Dishes
    popular_veg_pool.sort(key=lambda t: (-t[0].rating, -t[1].rating, t[0].price))
    popular_veg: list[dict[str, Any]] = []
    for dish, restaurant, delivery_fee, tax, final_cost, eta_mins in popular_veg_pool[:limit_per_section]:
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
                "allergen_verified": isinstance(dish.allergens, list)
                and not (
                    {"unknown", "unverified"}
                    & {str(a).strip().lower() for a in dish.allergens}
                ),
                "is_available": dish.is_available,
                "estimated_delivery_fee": delivery_fee,
                "estimated_tax": tax,
                "estimated_final_cost": final_cost,
                "estimated_delivery_minutes": eta_mins,
                "is_safe_for_user": True,
                "safety_note": None,
                "score": round(dish.rating * 20, 2),
                "match_reasons": [f"Top-rated vegetarian ({dish.rating:.1f}★)"],
                "previously_ordered_count": dish_counts.get(dish.id, 0),
            }
        )

    # 7. Dinner Options (savory cuisines, excluding Desserts)
    dinner_options = [
        c.to_dict()
        for c in by_recommended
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
