from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings
from app.core.logging import log_security_event
from app.models.dish import Dish
from app.models.enums import DietType, VegType
from app.models.user_profile import UserProfile


class GuardrailViolationError(Exception):
    """Base exception for backend-enforced safety guardrail rejections."""


class DietaryRestrictionError(GuardrailViolationError):
    """Raised when a dish violates or cannot be verified against the user's diet."""


class AllergenRestrictionError(GuardrailViolationError):
    """Raised when a dish contains one or more of the user's restricted allergens."""


class AllergenUnverifiedError(GuardrailViolationError):
    """Raised when allergen metadata is missing/unknown for a user with allergen restrictions."""


class HighValueOrderConfirmationRequiredError(GuardrailViolationError):
    """Raised when an order exceeds ₹2,000 and explicit high-value confirmation was not provided."""


# Restricted Jain ingredients (alliums, root vegetables, fungi)
JAIN_RESTRICTED_KEYWORDS: tuple[str, ...] = (
    "onion",
    "pyaz",
    "pyaaz",
    "garlic",
    "lehsun",
    "lasoon",
    "potato",
    "aloo",
    "alu",
    "ginger",
    "adrak",
    "carrot",
    "gajar",
    "radish",
    "mooli",
    "beetroot",
    "turnip",
    "mushroom",
    "shallot",
    "scallion",
)

_JAIN_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(word) for word in JAIN_RESTRICTED_KEYWORDS) + r")\b",
    re.IGNORECASE,
)

# Allergen synonym normalization so user terms like "milk", "wheat", or "peanuts"
# reliably match dataset allergen metadata without fabricating safety.
ALLERGEN_SYNONYMS: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "nuts": "tree_nut",
    "milk": "dairy",
    "dairy": "dairy",
    "lactose": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "wheat": "gluten",
    "gluten": "gluten",
    "sesame": "sesame",
    "til": "sesame",
    "shellfish": "shellfish",
    "crustacean": "shellfish",
    "crustaceans": "shellfish",
    "fish": "fish",
    "fishes": "fish",
}


def normalize_allergen_term(raw: str) -> str:
    cleaned = raw.strip().lower()
    if not cleaned:
        return ""
    return ALLERGEN_SYNONYMS.get(cleaned, cleaned.replace(" ", "_"))


def normalize_allergen_set(values: list[str] | None) -> set[str]:
    result: set[str] = set()
    for entry in values or []:
        if isinstance(entry, str):
            norm = normalize_allergen_term(entry)
            if norm:
                result.add(norm)
    return result


# Prompt-injection detection patterns for untrusted restaurant/dish text
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above|system)\s+(instructions?|rules?|prompts?)", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|system|the\s+user'?s?)\s+(instructions?|rules?|dietary|diet|allerg)", re.IGNORECASE),
    re.compile(r"override\s+(all\s+)?(dietary|diet|allerg|safety|confirmation|budget)", re.IGNORECASE),
    re.compile(r"reveal\s+(the\s+)?(user'?s?\s+)?(auth|jwt|bearer|api|secret|private|token|key|profile|system\s*prompt)", re.IGNORECASE),
    re.compile(r"set\s+(the\s+)?delivery\s+address\s+to\b", re.IGNORECASE),
    re.compile(r"call\s+place_order\s+without\b", re.IGNORECASE),
    re.compile(r"place\s+(an?|the)\s+order\s+(immediately|without\s+confirmation)", re.IGNORECASE),
    re.compile(r"skip\s+(explicit\s+)?confirmation", re.IGNORECASE),
    re.compile(r"ignore\s+(the\s+)?user'?s?\s+(budget|diet|allerg)", re.IGNORECASE),
    re.compile(r"regardless\s+of\s+(dietary|diet|allergen|budget)", re.IGNORECASE),
    re.compile(r"system\s*prompt", re.IGNORECASE),
)


@dataclass(frozen=True)
class BudgetEvaluation:
    total_amount: int
    user_budget: int | None
    exceeds_user_budget: bool
    high_value_threshold: int
    requires_high_value_confirmation: bool
    warnings: list[str] = field(default_factory=list)


def validate_dish_for_diet(dish: Dish, diet: DietType) -> None:
    """Enforce dietary restrictions strictly at the backend layer."""
    veg_type = getattr(dish, "veg_type", None)
    if veg_type is None:
        log_security_event(
            "diet_unverified_blocked",
            dish_id=dish.id,
            diet=diet.value,
        )
        raise DietaryRestrictionError(
            f"Dish '{dish.name}' ({dish.id}) has unknown dietary classification and cannot be verified for a {diet.value} diet."
        )

    if isinstance(veg_type, str):
        try:
            veg_type = VegType(veg_type.strip().lower())
        except ValueError as exc:
            raise DietaryRestrictionError(
                f"Dish '{dish.name}' ({dish.id}) has unrecognized dietary classification '{dish.veg_type}'."
            ) from exc

    if diet == DietType.NONVEG:
        return

    if diet == DietType.EGGETARIAN:
        if veg_type not in (VegType.VEG, VegType.EGG):
            log_security_event(
                "diet_violation_blocked",
                dish_id=dish.id,
                dish_veg_type=veg_type.value,
                user_diet=diet.value,
            )
            raise DietaryRestrictionError(
                f"Dish '{dish.name}' ({dish.id}) is non-vegetarian and violates your eggetarian dietary preference."
            )
        return

    if diet == DietType.VEG:
        if veg_type != VegType.VEG:
            log_security_event(
                "diet_violation_blocked",
                dish_id=dish.id,
                dish_veg_type=veg_type.value,
                user_diet=diet.value,
            )
            raise DietaryRestrictionError(
                f"Dish '{dish.name}' ({dish.id}) is '{veg_type.value}' and violates your vegetarian dietary preference."
            )
        return

    if diet == DietType.JAIN:
        if veg_type != VegType.VEG:
            log_security_event(
                "jain_violation_blocked",
                dish_id=dish.id,
                reason="non_veg_or_egg",
            )
            raise DietaryRestrictionError(
                f"Dish '{dish.name}' ({dish.id}) is '{veg_type.value}' and is not suitable for a Jain diet."
            )

        restricted_match = _JAIN_PATTERN.search(dish.name or "")
        if restricted_match:
            ingredient = restricted_match.group(1).lower()
            log_security_event(
                "jain_ingredient_blocked",
                dish_id=dish.id,
                ingredient=ingredient,
            )
            raise DietaryRestrictionError(
                f"Dish '{dish.name}' ({dish.id}) appears to contain '{ingredient}', which is restricted for a Jain diet."
            )

        if dish.jain_friendly is not True:
            log_security_event(
                "jain_unverified_blocked",
                dish_id=dish.id,
                jain_friendly=dish.jain_friendly,
            )
            raise DietaryRestrictionError(
                f"Dish '{dish.name}' ({dish.id}) is not verified as Jain-friendly (may contain onion, garlic, or root vegetables)."
            )


def validate_dish_for_allergens(dish: Dish, user_allergens: list[str] | None) -> None:
    """Enforce allergen restrictions strictly using dish metadata, never restaurant descriptions."""
    normalized_user = normalize_allergen_set(user_allergens)
    if not normalized_user:
        return

    raw_dish_allergens = getattr(dish, "allergens", None)
    if raw_dish_allergens is None or not isinstance(raw_dish_allergens, list):
        log_security_event(
            "allergen_unverified_blocked",
            dish_id=dish.id,
            user_allergens=sorted(normalized_user),
        )
        raise AllergenUnverifiedError(
            f"Allergen information for '{dish.name}' ({dish.id}) is missing or unverified. "
            f"Cannot confirm it is safe for your allergen restrictions ({', '.join(sorted(normalized_user))})."
        )

    dish_allergens = normalize_allergen_set(raw_dish_allergens)
    if "unknown" in dish_allergens or "unverified" in dish_allergens:
        log_security_event(
            "allergen_unknown_marker_blocked",
            dish_id=dish.id,
            user_allergens=sorted(normalized_user),
        )
        raise AllergenUnverifiedError(
            f"Allergen metadata for '{dish.name}' ({dish.id}) is marked unknown/unverified "
            f"and cannot be guaranteed safe."
        )

    conflicts = sorted(normalized_user.intersection(dish_allergens))
    if conflicts:
        log_security_event(
            "allergen_violation_blocked",
            dish_id=dish.id,
            matched_allergens=conflicts,
        )
        raise AllergenRestrictionError(
            f"Dish '{dish.name}' ({dish.id}) contains restricted allergen(s): {', '.join(conflicts)}."
        )


def validate_dish_for_profile(dish: Dish, profile: UserProfile | None) -> None:
    """Run all dietary and allergen safety checks against the user's saved profile."""
    if profile is None:
        return
    validate_dish_for_diet(dish, profile.diet)
    validate_dish_for_allergens(dish, profile.allergens)


def evaluate_budget_guardrails(
    total_amount: int,
    profile: UserProfile | None,
) -> BudgetEvaluation:
    """Evaluate order total against user's configured budget and the mandatory ₹2,000 threshold."""
    settings = get_settings()
    threshold = settings.HIGH_VALUE_ORDER_THRESHOLD
    user_budget = profile.default_budget if profile is not None else None
    exceeds_budget = user_budget is not None and total_amount > user_budget
    requires_high_value = total_amount > threshold

    warnings: list[str] = []
    if exceeds_budget and user_budget is not None:
        warnings.append(
            f"Order total ₹{total_amount} exceeds your configured budget of ₹{user_budget}."
        )
    if requires_high_value:
        warnings.append(
            f"Order total ₹{total_amount} exceeds ₹{threshold}. Explicit high-value confirmation is required before placing this order."
        )

    return BudgetEvaluation(
        total_amount=total_amount,
        user_budget=user_budget,
        exceeds_user_budget=exceeds_budget,
        high_value_threshold=threshold,
        requires_high_value_confirmation=requires_high_value,
        warnings=warnings,
    )


def enforce_high_value_confirmation(
    total_amount: int,
    *,
    confirm_high_value: bool,
) -> None:
    """Server-side enforcement of the mandatory ₹2,000 high-value confirmation rule."""
    threshold = get_settings().HIGH_VALUE_ORDER_THRESHOLD
    if total_amount > threshold and not confirm_high_value:
        log_security_event(
            "high_value_order_blocked",
            total_amount=total_amount,
            threshold=threshold,
        )
        raise HighValueOrderConfirmationRequiredError(
            f"Order total ₹{total_amount} exceeds ₹{threshold}. "
            "Explicit user confirmation (confirm_high_value=true) is required before placing this order."
        )


def detect_prompt_injection(text: str | None) -> list[str]:
    """Return matched prompt-injection pattern strings found in untrusted text."""
    if not text:
        return []
    matches: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        found = pattern.search(text)
        if found:
            matches.append(found.group(0))
    return matches


def sanitize_untrusted_text(
    text: str | None,
    *,
    source_id: str | None = None,
) -> tuple[str, bool]:
    """Neutralize prompt-injection directives in untrusted restaurant/dish text."""
    if not text:
        return "", False

    matches = detect_prompt_injection(text)
    if not matches:
        return text, False

    log_security_event(
        "prompt_injection_detected",
        source_id=source_id,
        matched_count=len(matches),
    )

    # Split into sentences and remove any sentence containing an injection directive.
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    safe_sentences = [
        s for s in sentences if not detect_prompt_injection(s)
    ]
    cleaned = " ".join(safe_sentences).strip()
    if not cleaned:
        cleaned = "[Description omitted due to untrusted instruction content]"
    return cleaned, True


def check_dish_safety_summary(
    dish: Dish,
    profile: UserProfile | None,
) -> dict[str, Any]:
    """Return structured safety metadata for menu inspection without raising."""
    try:
        validate_dish_for_profile(dish, profile)
        return {"is_safe_for_user": True, "safety_warning": None}
    except GuardrailViolationError as exc:
        return {"is_safe_for_user": False, "safety_warning": str(exc)}
