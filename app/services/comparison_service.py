from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user_profile import UserProfile
from app.services.discovery_service import discover_dishes, estimate_single_order_cost
from app.services.guardrail_service import GuardrailViolationError, validate_dish_for_profile
from app.services.order_service import (
    BASE_DELIVERY_FEE,
    FREE_DELIVERY_THRESHOLD,
    _estimate_travel_minutes,
)


def compare_restaurants(
    db: Session,
    user_id: UUID,
    *,
    restaurant_ids: list[str] | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    limit: int = 4,
) -> dict[str, Any]:
    """Compare restaurants side-by-side with safe-dish pricing, delivery fee, and rating."""
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()
    target_city = city.strip() if city and city.strip() else (profile.city if profile else None)

    stmt = select(Restaurant)
    if restaurant_ids:
        cleaned = [rid.strip() for rid in restaurant_ids if rid.strip()]
        stmt = stmt.where(Restaurant.id.in_(cleaned))
    else:
        if target_city:
            stmt = stmt.where(Restaurant.city.ilike(target_city))
        if cuisine and cuisine.strip():
            stmt = stmt.where(Restaurant.cuisine.ilike(cuisine.strip()))
        stmt = stmt.order_by(Restaurant.is_open.desc(), Restaurant.rating.desc()).limit(
            max(2, min(limit, 6))
        )

    restaurants = list(db.execute(stmt).scalars().all())
    dest_lat = profile.latitude if profile else None
    dest_lng = profile.longitude if profile else None

    # Single batched query for all compared restaurants' dishes (eliminates N+1)
    dishes_by_rest: dict[str, list[Dish]] = {r.id: [] for r in restaurants}
    if restaurants:
        all_dishes = list(
            db.execute(
                select(Dish).where(Dish.restaurant_id.in_([r.id for r in restaurants]))
            ).scalars().all()
        )
        for d in all_dishes:
            dishes_by_rest.setdefault(d.restaurant_id, []).append(d)

    rows: list[dict[str, Any]] = []
    for r in restaurants:
        dishes = dishes_by_rest.get(r.id, [])
        safe_available: list[Dish] = []
        for d in dishes:
            if not d.is_available:
                continue
            try:
                validate_dish_for_profile(d, profile)
                safe_available.append(d)
            except GuardrailViolationError:
                continue

        min_price = min((d.price for d in safe_available), default=None)
        avg_price = (
            round(sum(d.price for d in safe_available) / len(safe_available))
            if safe_available
            else None
        )
        avg_prep = (
            round(sum(d.prep_minutes for d in safe_available) / len(safe_available))
            if safe_available
            else None
        )
        delivery_fee = (
            (0 if min_price >= FREE_DELIVERY_THRESHOLD else BASE_DELIVERY_FEE)
            if min_price is not None
            else BASE_DELIVERY_FEE
        )
        est_min_total = (
            estimate_single_order_cost(min_price)[2] if min_price is not None else None
        )
        travel_mins = _estimate_travel_minutes(r, dest_lat, dest_lng)

        rows.append(
            {
                "restaurant_id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "rating": r.rating,
                "is_open": r.is_open,
                "open_hours": r.open_hours,
                "price_band": r.price_band,
                "total_dishes": len(dishes),
                "safe_available_dishes": len(safe_available),
                "min_safe_dish_price": min_price,
                "avg_safe_dish_price": avg_price,
                "estimated_delivery_fee": delivery_fee,
                "free_delivery_threshold": FREE_DELIVERY_THRESHOLD,
                "estimated_min_order_total": est_min_total,
                "estimated_delivery_minutes": (avg_prep + travel_mins) if avg_prep else None,
            }
        )

    best_pick: dict[str, Any] | None = None
    open_with_safe = [r for r in rows if r["is_open"] and r["safe_available_dishes"] > 0]
    pool = open_with_safe or rows
    if pool:
        best = max(
            pool,
            key=lambda r: (
                r["rating"] * 20
                - ((r["min_safe_dish_price"] or 600) / 30.0)
                + min(r["safe_available_dishes"], 10)
            ),
        )
        reasons = [f"Rating {best['rating']:.1f}★"]
        if best["min_safe_dish_price"] is not None:
            reasons.append(f"safe dishes starting at ₹{best['min_safe_dish_price']}")
        reasons.append(f"{best['safe_available_dishes']} safe available options")
        best_pick = {
            "restaurant_id": best["restaurant_id"],
            "name": best["name"],
            "explanation": f"{best['name']} offers the strongest balance: {', '.join(reasons)}.",
        }

    return {
        "count": len(rows),
        "diet_filter": profile.diet.value if profile else None,
        "allergens_checked": list(profile.allergens) if profile else [],
        "restaurants": rows,
        "best_option": best_pick,
    }


def compare_dishes(
    db: Session,
    user_id: UUID,
    *,
    dish_ids: list[str] | None = None,
    search_query: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    max_price: int | None = None,
    limit: int = 8,
) -> dict[str, Any]:
    """Compare dishes side-by-side including final estimated server cost and safety status."""
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()

    if dish_ids:
        cleaned = [did.strip() for did in dish_ids if did.strip()]
        stmt = (
            select(Dish, Restaurant)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Dish.id.in_(cleaned))
        )
        dest_lat = profile.latitude if profile else None
        dest_lng = profile.longitude if profile else None
        items: list[dict[str, Any]] = []
        for dish, restaurant in db.execute(stmt).all():
            is_safe = True
            safety_note: str | None = None
            try:
                validate_dish_for_profile(dish, profile)
            except GuardrailViolationError as exc:
                is_safe = False
                safety_note = str(exc)
            delivery_fee, tax, final_cost = estimate_single_order_cost(dish.price)
            items.append(
                {
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "restaurant_id": restaurant.id,
                    "restaurant_name": restaurant.name,
                    "restaurant_rating": restaurant.rating,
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
                    "is_safe_for_user": is_safe,
                    "safety_note": safety_note,
                    "estimated_delivery_fee": delivery_fee,
                    "estimated_tax": tax,
                    "estimated_final_cost": final_cost,
                    "estimated_delivery_minutes": dish.prep_minutes
                    + _estimate_travel_minutes(restaurant, dest_lat, dest_lng),
                }
            )
    else:
        ranked, _unsafe, _total = discover_dishes(
            db,
            user_id,
            city=city,
            cuisine=cuisine,
            search_query=search_query,
            max_price=max_price,
            include_unsafe=True,
            sort_by="recommended",
            limit=max(2, min(limit, 12)),
        )
        items = [r.to_dict() for r in ranked]

    safe_open = [
        it for it in items if it["is_safe_for_user"] and it["is_available"] and it["restaurant_is_open"]
    ]
    best_option: dict[str, Any] | None = None
    if safe_open:
        cheapest = min(safe_open, key=lambda x: x["estimated_final_cost"])
        highest_rated = max(safe_open, key=lambda x: (x["rating"], -x["estimated_final_cost"]))
        if cheapest["dish_id"] == highest_rated["dish_id"]:
            explanation = (
                f"{cheapest['dish_name']} at {cheapest['restaurant_name']} is both the highest-rated "
                f"({cheapest['rating']:.1f}★) and lowest estimated total (₹{cheapest['estimated_final_cost']})."
            )
            winner = cheapest
        else:
            winner = max(
                safe_open,
                key=lambda x: x["rating"] * 25 - (x["estimated_final_cost"] / 20.0),
            )
            explanation = (
                f"{winner['dish_name']} ({winner['restaurant_name']}) offers the best overall value "
                f"at ₹{winner['estimated_final_cost']} est. total and {winner['rating']:.1f}★ rating. "
                f"Lowest price is {cheapest['dish_name']} (₹{cheapest['estimated_final_cost']})."
            )
        best_option = {
            "dish_id": winner["dish_id"],
            "dish_name": winner["dish_name"],
            "restaurant_name": winner["restaurant_name"],
            "explanation": explanation,
        }

    return {
        "count": len(items),
        "query": search_query,
        "max_price": max_price,
        "diet_filter": profile.diet.value if profile else None,
        "dishes": items,
        "best_option": best_option,
    }
