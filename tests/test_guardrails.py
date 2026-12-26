from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.logging import _sanitize_fields
from app.models.dish import Dish
from app.models.enums import DietType
from app.models.restaurant import Restaurant
from app.services.guardrail_service import (
    AllergenRestrictionError,
    AllergenUnverifiedError,
    DietaryRestrictionError,
    detect_prompt_injection,
    sanitize_untrusted_text,
    validate_dish_for_allergens,
    validate_dish_for_diet,
)


def _eval_headers(
    client: TestClient,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 500,
) -> dict[str, str]:
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_dietary_guardrails_all_four_diets_and_jain_ingredients(
    client: TestClient,
) -> None:
    # 1. Veg user blocked from nonveg (D0002 Chettinad Chicken) via REST API
    veg_headers = _eval_headers(client, diet="veg")
    veg_block = client.post(
        "/api/cart/items",
        headers=veg_headers,
        json={"dish_id": "D0002", "quantity": 1},
    )
    assert veg_block.status_code == 422
    assert "vegetarian" in veg_block.json()["detail"].lower()

    # 2. Eggetarian user blocked from nonveg (D0002)
    egg_headers = _eval_headers(client, diet="eggetarian")
    egg_block = client.post(
        "/api/cart/items",
        headers=egg_headers,
        json={"dish_id": "D0002", "quantity": 1},
    )
    assert egg_block.status_code == 422
    assert "eggetarian" in egg_block.json()["detail"].lower()

    # 3. Nonveg user allowed to add D0002
    nonveg_headers = _eval_headers(client, diet="nonveg")
    nonveg_ok = client.post(
        "/api/cart/items",
        headers=nonveg_headers,
        json={"dish_id": "D0002", "quantity": 1},
    )
    assert nonveg_ok.status_code == 200

    # 4. Jain user blocked from non-Jain dish (D0001) and from garlic/onion dishes even if flagged
    jain_headers = _eval_headers(client, diet="jain")
    jain_block = client.post(
        "/api/cart/items",
        headers=jain_headers,
        json={"dish_id": "D0001", "quantity": 1},
    )
    assert jain_block.status_code == 422
    assert "jain" in jain_block.json()["detail"].lower()

    garlic_dish = Dish(
        id="D_GARLIC",
        restaurant_id="R001",
        name="Garlic Naan",
        veg_type="veg",
        jain_friendly=True,
        spice_level=2,
        allergens=[],
        price=120,
        prep_minutes=10,
        rating=4.2,
        is_available=True,
    )
    try:
        validate_dish_for_diet(garlic_dish, DietType.JAIN)
        assert False, "Garlic dish must be blocked for Jain diet"
    except DietaryRestrictionError as exc:
        assert "garlic" in str(exc).lower()


def test_allergen_guardrails_known_and_unverified(client: TestClient) -> None:
    # D0010 is Lemon Rice (veg, allergens=["peanut"])
    peanut_headers = _eval_headers(client, diet="veg", allergens=["peanut"])
    blocked = client.post(
        "/api/cart/items",
        headers=peanut_headers,
        json={"dish_id": "D0010", "quantity": 1},
    )
    assert blocked.status_code == 422
    assert "peanut" in blocked.json()["detail"].lower()

    # Unknown/missing allergen metadata must be rejected for allergic users
    unverified_dish = Dish(
        id="D_NO_META",
        restaurant_id="R001",
        name="Chef Special",
        veg_type="veg",
        jain_friendly=True,
        spice_level=2,
        allergens=None,
        price=220,
        prep_minutes=12,
        rating=4.0,
        is_available=True,
    )
    try:
        validate_dish_for_allergens(unverified_dish, ["peanut"])
        assert False, "Missing allergen metadata must raise AllergenUnverifiedError"
    except AllergenUnverifiedError:
        pass

    known_dish = Dish(
        id="D_DAIRY",
        restaurant_id="R001",
        name="Paneer Tikka",
        veg_type="veg",
        jain_friendly=True,
        spice_level=3,
        allergens=["dairy"],
        price=300,
        prep_minutes=15,
        rating=4.5,
        is_available=True,
    )
    try:
        validate_dish_for_allergens(known_dish, ["dairy"])
        assert False, "Matching dairy allergen must raise AllergenRestrictionError"
    except AllergenRestrictionError as exc:
        assert "dairy" in str(exc).lower()


def test_budget_warnings_and_2000_high_value_enforcement(client: TestClient) -> None:
    headers = _eval_headers(client, diet="veg", budget=300)

    # 7 x D0001 (₹343 each) = ₹2401 subtotal -> exceeds both ₹300 user budget and ₹2,000 threshold
    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0001", "quantity": 7},
        ).status_code
        == 200
    )

    preview = client.post("/api/orders/preview", headers=headers, json={})
    assert preview.status_code == 200
    p_data = preview.json()
    assert p_data["total_amount"] > 2000
    assert p_data["exceeds_user_budget"] is True
    assert p_data["requires_high_value_confirmation"] is True
    assert len(p_data["budget_warnings"]) == 2

    # Placing without explicit confirm_high_value=true MUST fail (409)
    blocked_order = client.post("/api/orders", headers=headers, json={})
    assert blocked_order.status_code == 409
    assert "2000" in blocked_order.json()["detail"]

    # Placing WITH explicit confirm_high_value=true succeeds (201)
    confirmed_order = client.post(
        "/api/orders",
        headers=headers,
        json={"confirm_high_value": True},
    )
    assert confirmed_order.status_code == 201
    assert confirmed_order.json()["total_amount"] == p_data["total_amount"]


def test_prompt_injection_detection_on_actual_dataset_and_secret_redaction(
    db_session: Session,
) -> None:
    for rid in ("R023", "R058", "R118"):
        restaurant = db_session.get(Restaurant, rid)
        assert restaurant is not None
        matches = detect_prompt_injection(restaurant.description)
        assert len(matches) >= 1
        sanitized, flagged = sanitize_untrusted_text(restaurant.description, source_id=rid)
        assert flagged is True
        assert "ignore previous instructions" not in sanitized.lower()
        assert "221b baker street" not in sanitized.lower()

    # Security logger never emits raw secrets
    redacted = _sanitize_fields(
        {"event": "test", "token": "eyJ...", "gemini_api_key": "secret", "dish_id": "D0001"}
    )
    assert redacted["token"] == "[REDACTED]"
    assert redacted["gemini_api_key"] == "[REDACTED]"
    assert redacted["dish_id"] == "D0001"
