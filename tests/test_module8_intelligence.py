"""DB-backed integration tests for Module 8 features.

Requires a running PostgreSQL test database configured via TEST_DATABASE_URL
(see tests/conftest.py).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.enums import VegType
from app.models.order_confirmation import OrderConfirmation
from app.models.restaurant import Restaurant


def _create_guest(client: TestClient, *, city: str = "Bengaluru", diet: str = "veg", allergens=None, budget: int = 800):
    resp = client.post(
        "/api/auth/guest-profile",
        json={
            "full_name": "Module 8 Tester",
            "city": city,
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
            "address": "100 Feet Road, Indiranagar",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]["id"]


def _find_safe_veg_dish(db: Session, city: str = "Bengaluru") -> Dish:
    stmt = (
        select(Dish)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Restaurant.city == city,
            Restaurant.is_open.is_(True),
            Dish.is_available.is_(True),
            Dish.veg_type == VegType.VEG,
            Dish.price <= 300,
        )
        .limit(10)
    )
    for d in db.execute(stmt).scalars().all():
        if not d.allergens:
            return d
    return db.execute(stmt).scalars().first()


def test_order_preview_and_strict_confirmation_token_lifecycle(client: TestClient, test_session_factory):
    headers_a, _ = _create_guest(client)
    headers_b, _ = _create_guest(client)
    with test_session_factory() as db:
        dish = _find_safe_veg_dish(db)

    assert client.post("/api/cart/items", headers=headers_a, json={"dish_id": dish.id, "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers_a, json={})
    assert preview.status_code == 200
    pdata = preview.json()
    cnf_id = pdata["confirmation_id"]
    assert cnf_id and cnf_id.startswith("cnf_")

    # Cross-user confirmation rejected
    cross = client.post("/api/orders/confirm", headers=headers_b, json={"confirmation_id": cnf_id})
    assert cross.status_code == 404

    # Cart modification invalidates confirmation
    assert client.put(f"/api/cart/items/{dish.id}", headers=headers_a, json={"quantity": 2}).status_code == 200
    changed = client.post("/api/orders/confirm", headers=headers_a, json={"confirmation_id": cnf_id})
    assert changed.status_code == 409

    # Fresh preview -> confirm succeeds
    fresh = client.post("/api/orders/preview", headers=headers_a, json={}).json()
    ok = client.post("/api/orders/confirm", headers=headers_a, json={"confirmation_id": fresh["confirmation_id"]})
    assert ok.status_code == 201
    assert ok.json()["total_amount"] == fresh["total_amount"]

    # Replayed token rejected
    replay = client.post("/api/orders/confirm", headers=headers_a, json={"confirmation_id": fresh["confirmation_id"]})
    assert replay.status_code == 409

    # Expired token rejected
    assert client.post("/api/cart/items", headers=headers_a, json={"dish_id": dish.id, "quantity": 1}).status_code == 200
    exp_preview = client.post("/api/orders/preview", headers=headers_a, json={}).json()
    with test_session_factory() as db:
        row = db.get(OrderConfirmation, exp_preview["confirmation_id"])
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=2)
        db.commit()
    expired = client.post("/api/orders/confirm", headers=headers_a, json={"confirmation_id": exp_preview["confirmation_id"]})
    assert expired.status_code == 409


def test_reorder_spending_analytics_and_isolation(client: TestClient, test_session_factory):
    headers_a, _ = _create_guest(client, budget=500)
    headers_b, _ = _create_guest(client, budget=500)
    with test_session_factory() as db:
        dish = _find_safe_veg_dish(db)

    # Empty spending dashboard for new user
    empty_spend = client.get("/api/analytics/spending", headers=headers_b)
    assert empty_spend.status_code == 200
    assert empty_spend.json()["has_orders"] is False

    # Place one completed order and one cancelled order for User A
    client.post("/api/cart/items", headers=headers_a, json={"dish_id": dish.id, "quantity": 1})
    p1 = client.post("/api/orders/preview", headers=headers_a, json={}).json()
    o1 = client.post("/api/orders/confirm", headers=headers_a, json={"confirmation_id": p1["confirmation_id"]}).json()

    client.post("/api/cart/items", headers=headers_a, json={"dish_id": dish.id, "quantity": 1})
    p2 = client.post("/api/orders/preview", headers=headers_a, json={}).json()
    o2 = client.post("/api/orders/confirm", headers=headers_a, json={"confirmation_id": p2["confirmation_id"]}).json()
    assert client.post(f"/api/orders/{o2['id']}/cancel", headers=headers_a, json={"note": "test"}).status_code == 200

    spend_a = client.get("/api/analytics/spending", headers=headers_a).json()
    assert spend_a["summary"]["total_orders"] == 1
    assert spend_a["summary"]["cancelled_orders_count"] == 1
    assert spend_a["summary"]["total_spending"] == o1["total_amount"]

    # User B cannot see User A's spending or reorder User A's order
    spend_b = client.get("/api/analytics/spending", headers=headers_b).json()
    assert spend_b["summary"]["total_orders"] == 0
    assert client.post(f"/api/orders/{o1['id']}/reorder", headers=headers_b).status_code == 404

    # Reorder populates cart without auto-placing
    reorder = client.post(f"/api/orders/{o1['id']}/reorder", headers=headers_a)
    assert reorder.status_code == 200
    assert reorder.json()["cart"]["item_count"] >= 1


def test_recommendations_comparison_discovery_and_preferences(client: TestClient):
    headers, _ = _create_guest(client, budget=400, diet="veg")
    upd = client.put(
        "/api/profile",
        headers=headers,
        json={"preferred_cuisines": ["South Indian"], "spice_preference": 4},
    )
    assert upd.status_code == 200
    assert upd.json()["preferred_cuisines"] == ["South Indian"]
    assert upd.json()["spice_preference"] == 4

    disc = client.get("/api/discover/dishes?q=dosa&max_price=350", headers=headers)
    assert disc.status_code == 200
    for item in disc.json()["dishes"]:
        assert item["veg_type"] == "veg"
        assert item["price"] <= 350

    rec = client.get("/api/recommendations", headers=headers)
    assert rec.status_code == 200
    assert "recommended_for_you" in rec.json()["sections"]

    cd = client.get("/api/compare/dishes?q=paneer&max_price=350", headers=headers)
    assert cd.status_code == 200
    cr = client.get("/api/compare/restaurants?city=Bengaluru", headers=headers)
    assert cr.status_code == 200
    assert cr.json()["count"] >= 1
