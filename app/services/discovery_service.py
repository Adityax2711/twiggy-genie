from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.dish import Dish
from app.models.enums import OrderStatus
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.user_profile import UserProfile
from app.services.guardrail_service import (
    GuardrailViolationError,
    sanitize_untrusted_text,
    validate_dish_for_profile,
)
from app.services.order_service import (
    BASE_DELIVERY_FEE,
    FREE_DELIVERY_THRESHOLD,
    GST_RATE,
    _estimate_travel_minutes,
)


@dataclass(frozen=True)
class RankedDish:
    dish: Dish
    restaurant: Restaurant
    score: float
    estimated_delivery_fee: int
    estimated_tax: int
    estimated_final_single_cost: int
    estimated_delivery_minutes: int
    is_safe_for_user: bool
    safety_note: str | None
    match_reasons: list[str]
    previously_ordered_count: int

    def to_dict(self) -> dict[str, Any]:
        clean_desc, flagged = sanitize_untrusted_text(
            self.restaurant.description, source_id=self.restaurant.id
        )
        return {
            "dish_id": self.dish.id,
            "dish_name": self.dish.name,
            "restaurant_id": self.restaurant.id,
            "restaurant_name": self.restaurant.name,
            "restaurant_rating": self.restaurant.rating,
            "restaurant_city": self.restaurant.city,
            "restaurant_is_open": self.restaurant.is_open,
            "restaurant_description": clean_desc,
            "untrusted_data_flagged": flagged,
            "cuisine": self.restaurant.cuisine,
            "price": self.dish.price,
            "rating": self.dish.rating,
            "veg_type": self.dish.veg_type.value,
            "jain_friendly": self.dish.jain_friendly,
            "spice_level": self.dish.spice_level,
            "prep_minutes": self.dish.prep_minutes,
            "allergens": list(self.dish.allergens or []),
            "is_available": self.dish.is_available,
            "estimated_delivery_fee": self.estimated_delivery_fee,
            "estimated_tax": self.estimated_tax,
            "estimated_final_cost": self.estimated_final_single_cost,
            "estimated_delivery_minutes": self.estimated_delivery_minutes,
            "is_safe_for_user": self.is_safe_for_user,
            "safety_note": self.safety_note,
            "allergen_verified": isinstance(self.dish.allergens, list)
            and "unknown" not in {str(a).strip().lower() for a in self.dish.allergens}
            and "unverified" not in {str(a).strip().lower() for a in self.dish.allergens},
            "score": round(self.score, 2),
            "match_reasons": self.match_reasons,
            "previously_ordered_count": self.previously_ordered_count,
        }


def _load_order_history_affinities(
    db: Session,
    user_id: UUID,
) -> tuple[dict[str, int], dict[str, int], set[str]]:
    """Return (dish_order_counts, cuisine_order_counts, ordered_restaurant_ids)."""
    stmt = (
        select(Order)
        .where(Order.user_id == user_id, Order.status != OrderStatus.CANCELLED)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
    )
    orders = list(db.execute(stmt).scalars().all())
    dish_counts: dict[str, int] = {}
    cuisine_counts: dict[str, int] = {}
    restaurant_ids: set[str] = set()
    for order in orders:
        restaurant_ids.add(order.restaurant_id)
        if order.restaurant is not None:
            cuisine = order.restaurant.cuisine.lower()
            cuisine_counts[cuisine] = cuisine_counts.get(cuisine, 0) + 1
        for item in order.items:
            dish_counts[item.dish_id] = dish_counts.get(item.dish_id, 0) + item.quantity
    return dish_counts, cuisine_counts, restaurant_ids


def estimate_single_order_cost(price: int) -> tuple[int, int, int]:
    """Return (delivery_fee, tax_amount, total) using canonical server pricing rules."""
    delivery_fee = 0 if price >= FREE_DELIVERY_THRESHOLD else BASE_DELIVERY_FEE
    tax_amount = round(price * GST_RATE)
    total = price + delivery_fee + tax_amount
    return delivery_fee, tax_amount, total


def compute_transparent_dish_score(
    *,
    dish: Dish,
    restaurant: Restaurant,
    profile: UserProfile | None,
    budget: int | None,
    min_spice: int | None,
    preferred_cuisines: set[str],
    dish_order_count: int,
    cuisine_order_count: int,
    prioritize_cheapest: bool = False,
) -> tuple[float, list[str]]:
    """Deterministic, safety-after-filtering ranking score with explainable reasons."""
    score = 0.0
    reasons: list[str] = []

    # 1. Restaurant & dish rating (0..35 pts)
    rating_score = (dish.rating / 5.0) * 20.0 + (restaurant.rating / 5.0) * 15.0
    score += rating_score
    if dish.rating >= 4.4:
        reasons.append(f"High dish rating ({dish.rating:.1f}★)")

    # 2. Price & budget alignment (0..30 pts)
    if budget is not None and budget > 0:
        if dish.price <= budget:
            value_ratio = max(0.0, 1.0 - (dish.price / max(budget, 1)))
            weight = 30.0 if prioritize_cheapest else 20.0
            score += 10.0 + (value_ratio * (weight - 10.0))
            reasons.append(f"Within budget (₹{dish.price} ≤ ₹{budget})")
        else:
            score -= 20.0
    elif prioritize_cheapest:
        score += max(0.0, 28.0 - (dish.price / 25.0))
        reasons.append(f"Low price (₹{dish.price})")

    # 3. Spice preference alignment (0..10 pts)
    pref_spice = min_spice or (profile.spice_preference if profile else None)
    if pref_spice is not None:
        diff = abs(dish.spice_level - pref_spice)
        if diff == 0:
            score += 10.0
            reasons.append(f"Matches spice level {dish.spice_level}/5")
        elif diff == 1:
            score += 6.0

    # 4. Cuisine preference & history (0..20 pts)
    cuisine_lower = restaurant.cuisine.lower()
    if cuisine_lower in preferred_cuisines:
        score += 12.0
        reasons.append(f"Matches preferred cuisine ({restaurant.cuisine})")
    if cuisine_order_count > 0:
        score += min(8.0, cuisine_order_count * 2.5)
        reasons.append(f"Similar to past {restaurant.cuisine} orders")
    if dish_order_count > 0:
        score += min(10.0, dish_order_count * 3.0)
        reasons.append(f"Ordered {dish_order_count}× before")

    # 5. Delivery feasibility (0..5 pts)
    if dish.prep_minutes <= 20:
        score += 5.0
        reasons.append(f"Fast prep ({dish.prep_minutes} mins)")
    elif dish.prep_minutes <= 30:
        score += 3.0

    return score, reasons


def discover_dishes(
    db: Session,
    user_id: UUID,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    search_query: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    open_now: bool = True,
    available_only: bool = True,
    include_unsafe: bool = False,
    sort_by: str = "recommended",
    limit: int = 12,
) -> tuple[list[RankedDish], int, int]:
    """Search and rank dishes across restaurants with strict backend food-safety filtering.

    Returns (ranked_dishes, filtered_out_unsafe_count, total_matching_before_limit).
    """
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()

    target_city = city.strip() if city and city.strip() else (profile.city if profile else None)
    dish_counts, cuisine_counts, _ordered_rests = _load_order_history_affinities(db, user_id)

    preferred_cuisines = {
        c.strip().lower()
        for c in (getattr(profile, "preferred_cuisines", None) or [])
        if isinstance(c, str) and c.strip()
    }

    stmt = select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    if target_city:
        stmt = stmt.where(func.lower(Restaurant.city) == target_city.lower())
    if cuisine and cuisine.strip():
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if open_now:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if available_only:
        stmt = stmt.where(Dish.is_available.is_(True))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if min_rating is not None:
        stmt = stmt.where(Dish.rating >= min_rating)
    if min_spice is not None:
        stmt = stmt.where(Dish.spice_level >= min_spice)
    if max_spice is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice)
    if search_query and search_query.strip():
        pattern = f"%{search_query.strip()}%"
        stmt = stmt.where(
            Dish.name.ilike(pattern)
            | Restaurant.name.ilike(pattern)
            | Restaurant.cuisine.ilike(pattern)
        )

    rows = db.execute(stmt).all()
    ranked: list[RankedDish] = []
    unsafe_filtered = 0

    budget = max_price if max_price is not None else (profile.default_budget if profile else None)
    dest_lat = profile.latitude if profile else None
    dest_lng = profile.longitude if profile else None

    for dish, restaurant in rows:
        is_safe = True
        safety_note: str | None = None
        try:
            validate_dish_for_profile(dish, profile)
        except GuardrailViolationError as exc:
            is_safe = False
            safety_note = str(exc)
            if not include_unsafe:
                unsafe_filtered += 1
                continue

        delivery_fee, tax, final_single = estimate_single_order_cost(dish.price)
        travel = _estimate_travel_minutes(restaurant, dest_lat, dest_lng)
        eta = dish.prep_minutes + travel

        score, reasons = compute_transparent_dish_score(
            dish=dish,
            restaurant=restaurant,
            profile=profile,
            budget=budget,
            min_spice=min_spice,
            preferred_cuisines=preferred_cuisines,
            dish_order_count=dish_counts.get(dish.id, 0),
            cuisine_order_count=cuisine_counts.get(restaurant.cuisine.lower(), 0),
            prioritize_cheapest=(sort_by == "cheapest"),
        )
        ranked.append(
            RankedDish(
                dish=dish,
                restaurant=restaurant,
                score=score,
                estimated_delivery_fee=delivery_fee,
                estimated_tax=tax,
                estimated_final_single_cost=final_single,
                estimated_delivery_minutes=eta,
                is_safe_for_user=is_safe,
                safety_note=safety_note,
                match_reasons=reasons,
                previously_ordered_count=dish_counts.get(dish.id, 0),
            )
        )

    if sort_by == "cheapest":
        ranked.sort(key=lambda r: (not r.is_safe_for_user, r.dish.price, -r.dish.rating))
    elif sort_by == "rating":
        ranked.sort(key=lambda r: (not r.is_safe_for_user, -r.dish.rating, -r.restaurant.rating, r.dish.price))
    elif sort_by == "fastest":
        ranked.sort(key=lambda r: (not r.is_safe_for_user, r.estimated_delivery_minutes, -r.dish.rating))
    else:
        ranked.sort(key=lambda r: (not r.is_safe_for_user, -r.score, -r.dish.rating, r.dish.price))

    safe_limit = max(1, min(limit, 50))
    return ranked[:safe_limit], unsafe_filtered, len(ranked)
