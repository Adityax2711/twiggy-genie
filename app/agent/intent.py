from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.models.enums import DietType
from app.models.user_profile import UserProfile

KNOWN_CUISINES: tuple[str, ...] = (
    "South Indian",
    "North Indian",
    "Biryani",
    "Chinese",
    "Street Food",
    "Desserts",
    "Healthy",
    "Seafood",
)

DISH_KEYWORDS: tuple[str, ...] = (
    "paneer",
    "dosa",
    "idli",
    "vada",
    "uttapam",
    "biryani",
    "pulao",
    "noodles",
    "hakka",
    "fried rice",
    "manchurian",
    "momos",
    "roll",
    "burger",
    "pizza",
    "chaat",
    "samosa",
    "pav",
    "dal",
    "tikka",
    "masala",
    "curry",
    "paratha",
    "naan",
    "chole",
    "salad",
    "soup",
    "fish",
    "prawn",
    "chicken",
    "mutton",
    "egg",
    "gulab jamun",
    "halwa",
    "ice cream",
    "kulfi",
    "brownie",
    "cake",
    "payasam",
    "lassi",
    "coffee",
    "tea",
    "chai",
)

_ORDINAL_MAP: dict[str, int] = {
    "first": 0,
    "1st": 0,
    "pehla": 0,
    "second": 1,
    "2nd": 1,
    "dusra": 1,
    "doosra": 1,
    "third": 2,
    "3rd": 2,
    "teesra": 2,
    "fourth": 3,
    "4th": 3,
    "fifth": 4,
    "5th": 4,
    "last": -1,
    "aakhri": -1,
}


@dataclass(frozen=True)
class FoodIntent:
    raw_query: str
    diet: DietType | None = None
    cuisine: str | None = None
    search_keywords: list[str] = field(default_factory=list)
    max_price: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    meal_type: str | None = None
    sort_by: str = "recommended"
    near_location: bool = False
    high_protein_requested: bool = False
    use_previous_orders: bool = False
    explicit_restaurant_id: str | None = None
    positional_index: int | None = None
    refers_to_previous_restaurants: bool = False
    refers_to_previous_dish: bool = False
    wants_comparison: bool = False
    wants_add_to_cart: bool = False
    wants_empty_clarification: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "diet": self.diet.value if self.diet else None,
            "cuisine": self.cuisine,
            "search_keywords": self.search_keywords,
            "max_price": self.max_price,
            "min_spice": self.min_spice,
            "max_spice": self.max_spice,
            "meal_type": self.meal_type,
            "sort_by": self.sort_by,
            "near_location": self.near_location,
            "high_protein_requested": self.high_protein_requested,
            "use_previous_orders": self.use_previous_orders,
            "explicit_restaurant_id": self.explicit_restaurant_id,
            "positional_index": self.positional_index,
            "refers_to_previous_restaurants": self.refers_to_previous_restaurants,
            "refers_to_previous_dish": self.refers_to_previous_dish,
            "wants_comparison": self.wants_comparison,
            "wants_add_to_cart": self.wants_add_to_cart,
        }


def parse_food_intent(query: str) -> FoodIntent:
    """Deterministically parse food-discovery, ranking, and follow-up intent from English/Hinglish."""
    text = (query or "").strip()
    low = text.lower()

    # Dietary preference (explicit mention only; backend profile remains authoritative)
    diet: DietType | None = None
    if re.search(r"\b(jain|no onion|without onion|no garlic|without garlic|satvik)\b", low):
        diet = DietType.JAIN
    elif re.search(r"\b(eggetarian|egg\s*only|veg\s*\+?\s*egg)\b", low):
        diet = DietType.EGGETARIAN
    elif re.search(r"\b(non[\s-]?veg|meat|chicken|mutton|seafood|fish|prawn)\b", low):
        diet = DietType.NONVEG
    elif re.search(r"\b(vegetarian|pure veg|\bveg\b|shakahari)\b", low):
        diet = DietType.VEG

    # Cuisine extraction
    cuisine: str | None = None
    for c in KNOWN_CUISINES:
        if c.lower() in low:
            cuisine = c
            break
    if cuisine is None:
        if re.search(r"\b(sweet|dessert|mithai|meetha|ice cream|cake|gulab)\b", low):
            cuisine = "Desserts"
        elif re.search(r"\b(chaat|samosa|street|pani puri|bhel|pav bhaji)\b", low):
            cuisine = "Street Food"
        elif re.search(r"\b(salad|healthy|diet meal|light meal|protein)\b", low):
            cuisine = "Healthy"

    # Budget extraction (₹250, Rs 250, under 250, below 300, within 400, 250 tak)
    max_price: int | None = None
    budget_match = re.search(
        r"(?:under|below|within|less\s+than|max(?:imum)?|up\s*to|<=?)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})",
        low,
    )
    if not budget_match:
        budget_match = re.search(r"(?:₹|rs\.?|inr)\s*(\d{2,5})\s*(?:tak|ke\s+andar|max|or\s+less)?", low)
    if budget_match:
        parsed = int(budget_match.group(1))
        if 30 <= parsed <= 100000:
            max_price = parsed

    # Spice preference
    min_spice: int | None = None
    max_spice: int | None = None
    if re.search(r"\b(very spicy|extra spicy|super spicy|bahut teekha|hot and spicy)\b", low):
        min_spice = 4
    elif re.search(r"\b(spicy|teekha|tikha|masaledar|masala|fiery|hot)\b", low) and not re.search(
        r"\b(less spicy|not spicy|mild|no spice|kam mirchi)\b", low
    ):
        min_spice = 4
    elif re.search(r"\b(mild|less spicy|not spicy|no spice|kam mirchi|low spice)\b", low):
        max_spice = 2

    # Meal type
    meal_type: str | None = None
    if re.search(r"\b(breakfast|nashta|morning)\b", low):
        meal_type = "breakfast"
    elif re.search(r"\b(lunch|afternoon)\b", low):
        meal_type = "lunch"
    elif re.search(r"\b(dinner|night|raat)\b", low):
        meal_type = "dinner"
    elif re.search(r"\b(dessert|sweet|after dinner|mithai|meetha)\b", low):
        meal_type = "dessert"
    elif re.search(r"\b(snack|evening|shaam|starter)\b", low):
        meal_type = "snack"

    # Sort / rating preference
    sort_by = "recommended"
    if re.search(r"\b(cheapest|lowest price|sasta|most affordable|budget[\s-]?friendly|affordable)\b", low):
        sort_by = "cheapest"
    elif re.search(r"\b(best[\s-]?rated|top[\s-]?rated|highest[\s-]?rated|good rating|best)\b", low):
        sort_by = "rating"
    elif re.search(r"\b(fastest|quickest|jaldi|fast delivery)\b", low):
        sort_by = "fastest"

    # Flags
    near_location = bool(
        re.search(r"\b(near me|nearby|near my|closest|delivery location|around me)\b", low)
    )
    high_protein_requested = bool(re.search(r"\b(high[\s-]?protein|protein[\s-]?rich|protein)\b", low))
    use_previous_orders = bool(
        re.search(r"\b(previous orders?|past orders?|last time|ordered before|history|again|reorder)\b", low)
    )
    wants_comparison = bool(re.search(r"\b(compare|vs\.?|versus|difference between|which is better)\b", low))
    wants_add_to_cart = bool(re.search(r"\b(add|put in cart|daal do|order the)\b", low))

    # Dish keywords
    keywords = [kw for kw in DISH_KEYWORDS if re.search(rf"\b{re.escape(kw)}\b", low)]

    # Explicit restaurant ID (e.g., R001, R120)
    rest_match = re.search(r"\b(R\d{3})\b", text, re.IGNORECASE)
    explicit_restaurant_id = rest_match.group(1).upper() if rest_match else None

    # Multi-turn positional & contextual references
    positional_index: int | None = None
    for word, idx in _ORDINAL_MAP.items():
        if re.search(rf"\b{re.escape(word)}\b", low):
            positional_index = idx
            break

    refers_to_previous_restaurants = bool(
        re.search(r"\b(their|those restaurants?|these restaurants?|same restaurant|that restaurant|there)\b", low)
    )
    refers_to_previous_dish = bool(
        re.search(r"\b(that dish|this dish|that one|this one|it|same dish)\b", low)
    )

    wants_empty_clarification = len(text) < 3

    return FoodIntent(
        raw_query=text,
        diet=diet,
        cuisine=cuisine,
        search_keywords=keywords,
        max_price=max_price,
        min_spice=min_spice,
        max_spice=max_spice,
        meal_type=meal_type,
        sort_by=sort_by,
        near_location=near_location,
        high_protein_requested=high_protein_requested,
        use_previous_orders=use_previous_orders,
        explicit_restaurant_id=explicit_restaurant_id,
        positional_index=positional_index,
        refers_to_previous_restaurants=refers_to_previous_restaurants,
        refers_to_previous_dish=refers_to_previous_dish,
        wants_comparison=wants_comparison,
        wants_add_to_cart=wants_add_to_cart,
        wants_empty_clarification=wants_empty_clarification,
    )


def extract_prior_context(
    messages: list[Any],
) -> dict[str, list[dict[str, Any]]]:
    """Extract ordered restaurants and dishes from an authenticated conversation's tool_calls.

    Always scoped to the single Conversation object loaded for the authenticated user.
    """
    restaurants: list[dict[str, Any]] = []
    dishes: list[dict[str, Any]] = []

    for msg in messages:
        role = getattr(msg, "role", None) if not isinstance(msg, dict) else msg.get("role")
        tool_calls = (
            getattr(msg, "tool_calls", None)
            if not isinstance(msg, dict)
            else msg.get("tool_calls")
        )
        if role != "assistant" or not tool_calls:
            continue
        for tc in tool_calls:
            if not isinstance(tc, dict) or tc.get("is_error"):
                continue
            name = tc.get("tool")
            res = tc.get("result")
            if not isinstance(res, dict):
                continue
            if name == "search_restaurants" and isinstance(res.get("restaurants"), list):
                latest_r = [
                    {
                        "id": r.get("id"),
                        "name": r.get("name"),
                        "cuisine": r.get("cuisine"),
                        "rating": r.get("rating"),
                        "is_open": r.get("is_open"),
                    }
                    for r in res["restaurants"][:10]
                    if isinstance(r, dict) and r.get("id")
                ]
                if latest_r:
                    restaurants = latest_r
            elif name == "get_menu" and isinstance(res.get("dishes"), list):
                rest = res.get("restaurant") if isinstance(res.get("restaurant"), dict) else {}
                latest_d = [
                    {
                        "id": d.get("id"),
                        "name": d.get("name"),
                        "restaurant_id": d.get("restaurant_id") or rest.get("id"),
                        "restaurant_name": rest.get("name"),
                        "cuisine": rest.get("cuisine"),
                        "price": d.get("price"),
                        "rating": d.get("rating"),
                        "is_available": d.get("is_available"),
                        "is_safe_for_user": d.get("is_safe_for_user"),
                    }
                    for d in res["dishes"][:16]
                    if isinstance(d, dict) and d.get("id")
                ]
                if latest_d:
                    dishes = latest_d
                if rest.get("id") and not any(r.get("id") == rest.get("id") for r in restaurants):
                    restaurants.insert(
                        0,
                        {
                            "id": rest.get("id"),
                            "name": rest.get("name"),
                            "cuisine": rest.get("cuisine"),
                            "rating": rest.get("rating"),
                            "is_open": rest.get("is_open"),
                        },
                    )
    return {"restaurants": restaurants, "dishes": dishes}


def resolve_reference(
    intent: FoodIntent,
    prior_context: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Resolve references like 'second dish', 'their cheapest paneer', or 'same restaurant'."""
    dishes = prior_context.get("dishes") or []
    restaurants = prior_context.get("restaurants") or []

    resolved_dish: dict[str, Any] | None = None
    resolved_restaurant: dict[str, Any] | None = None
    ambiguous = False
    clarification: str | None = None

    if intent.positional_index is not None and intent.wants_add_to_cart:
        if dishes:
            idx = intent.positional_index
            if -len(dishes) <= idx < len(dishes):
                resolved_dish = dishes[idx]
            else:
                ambiguous = True
                clarification = (
                    f"Only {len(dishes)} dish(es) were shown in the last menu. "
                    "Please specify which dish name or ID you'd like to add."
                )
        elif restaurants and not intent.search_keywords:
            idx = intent.positional_index
            if -len(restaurants) <= idx < len(restaurants):
                resolved_restaurant = restaurants[idx]
            else:
                ambiguous = True
                clarification = "I couldn't match that position to the previously shown list. Please share the restaurant name or ID."
        else:
            ambiguous = True
            clarification = "I don't have a prior dish list in this conversation yet. Which restaurant or dish would you like to view?"
    elif intent.refers_to_previous_dish:
        if len(dishes) == 1:
            resolved_dish = dishes[0]
        elif len(dishes) > 1:
            ambiguous = True
            names = ", ".join(f"{i+1}. {d['name']} ({d['id']})" for i, d in enumerate(dishes[:4]))
            clarification = f"Which dish do you mean? Earlier we viewed: {names}."
        else:
            ambiguous = True
            clarification = "Could you share the dish name or ID you're referring to?"

    if intent.refers_to_previous_restaurants:
        if restaurants:
            resolved_restaurant = restaurants[0]
        else:
            ambiguous = True
            clarification = "Which restaurant would you like me to check? I don't have one from an earlier turn yet."

    return {
        "resolved_dish": resolved_dish,
        "resolved_restaurant": resolved_restaurant,
        "prior_restaurants": restaurants[:5],
        "prior_dishes": dishes[:8],
        "ambiguous": ambiguous,
        "clarification": clarification,
    }


def build_intent_context_note(
    intent: FoodIntent,
    resolved: dict[str, Any],
    profile: UserProfile | None,
) -> str:
    """Build a concise, grounded turn note for the LLM without inventing data."""
    parts: list[str] = ["\nCURRENT TURN INTENT ANALYSIS (derived from user message):"]
    effective_budget = intent.max_price or (profile.default_budget if profile else None)
    if intent.diet:
        parts.append(f"- Mentioned diet: {intent.diet.value}")
    if intent.cuisine:
        parts.append(f"- Mentioned cuisine: {intent.cuisine}")
    if intent.search_keywords:
        parts.append(f"- Dish keywords: {', '.join(intent.search_keywords)}")
    if effective_budget:
        label = "Requested budget" if intent.max_price else "User default budget"
        parts.append(f"- {label}: ₹{effective_budget}")
    if intent.min_spice:
        parts.append(f"- Spice preference: spicy (>= {intent.min_spice}/5)")
    elif intent.max_spice:
        parts.append(f"- Spice preference: mild (<= {intent.max_spice}/5)")
    if intent.meal_type:
        parts.append(f"- Meal context: {intent.meal_type}")
    if intent.sort_by != "recommended":
        parts.append(f"- Ranking priority: {intent.sort_by}")
    if intent.near_location:
        city = profile.city if profile else "ask user"
        parts.append(f"- Near delivery location: search open kitchens in {city}")
    if intent.high_protein_requested:
        parts.append(
            "- HONESTY REQUIREMENT: The user asked for high-protein food, but the Twiggy dataset "
            "does NOT contain nutrition/protein gram metadata. Explicitly tell the user protein grams "
            "are not verified in the dataset; suggest verified vegetarian/protein-oriented dish types "
            "(e.g., paneer, dal, sprouts, healthy bowls) from real menus without inventing gram numbers."
        )
    if intent.use_previous_orders:
        parts.append(
            "- Personalization request: prioritize cuisines/items grounded in RECENT AUTHENTICATED ORDERS above."
        )
    if resolved.get("resolved_dish"):
        d = resolved["resolved_dish"]
        parts.append(
            f"- Resolved dish reference: {d.get('name')} (dish_id={d.get('id')}, restaurant_id={d.get('restaurant_id')}, ₹{d.get('price')})"
        )
    if resolved.get("resolved_restaurant"):
        r = resolved["resolved_restaurant"]
        parts.append(
            f"- Resolved restaurant reference: {r.get('name')} (restaurant_id={r.get('id')})"
        )
    if resolved.get("ambiguous") and resolved.get("clarification"):
        parts.append(
            f"- AMBIGUOUS REFERENCE: Ask the user concisely to clarify — e.g.: \"{resolved['clarification']}\""
        )
    return "\n".join(parts) + "\n"
