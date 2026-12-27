"""DB-backed tests for Order History, Order Details, and safe Reorder flows."""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.enums import VegType
from app.models.restaurant import Restaurant


def _create_guest(
    client: TestClient,
    *,
    name: str = "History Tester",
    city: str = "Bengaluru",
    diet: str = "veg",
    allergens: list[str] | None = None,
    budget: int = 1200,
) -> dict[str, str]:
    resp = client.post(
        "/api/auth/guest-profile",
        json={
            "full_name": name,
            "city": city,
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
            "address": "100 Feet Road, Indiranagar",
        },
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _find_two_safe_veg_dishes_same_restaurant(db: Session, city: str = "Bengaluru") -> tuple[Restaurant, Dish, Dish]:
    restaurants = db.execute(
        select(Restaurant).where(Restaurant.city == city, Restaurant.is_open.is_(True))
    ).scalars().all()
    for rest in restaurants:
        dishes = db.execute(
            select(Dish).where(
                Dish.restaurant_id == rest.id,
                Dish.is_available.is_(True),
                Dish.veg_type == VegType.VEG,
                Dish.price <= 400,
            )
        ).scalars().all()
        safe = [d for d in dishes if not d.allergens]
        if len(safe) >= 2:
            return rest, safe[0], safe[1]
    raise AssertionError("Could not find open restaurant with 2 safe veg dishes")


def _find_safe_veg_dish_other_restaurant(db: Session, exclude_restaurant_id: str, city: str = "Bengaluru") -> tuple[Restaurant, Dish]:
    stmt = (
        select(Restaurant, Dish)
        .join(Dish, Dish.restaurant_id == Restaurant.id)
        .where(
            Restaurant.city == city,
            Restaurant.is_open.is_(True),
            Restaurant.id != exclude_restaurant_id,
            Dish.is_available.is_(True),
            Dish.veg_type == VegType.VEG,
            Dish.price <= 400,
        )
    )
    for rest, dish in db.execute(stmt).all():
        if not dish.allergens:
            return rest, dish
    raise AssertionError("Could not find safe veg dish at another restaurant")


def _find_nonveg_dish_in_open_restaurant(db: Session, city: str = "Bengaluru") -> tuple[Restaurant, Dish]:
    stmt = (
        select(Restaurant, Dish)
        .join(Dish, Dish.restaurant_id == Restaurant.id)
        .where(
            Restaurant.city == city,
            Restaurant.is_open.is_(True),
            Dish.is_available.is_(True),
            Dish.veg_type == VegType.NONVEG,
        )
    )
    row = db.execute(stmt).first()
    assert row is not None
    return row[0], row[1]


def _place_via_preview_confirm(client: TestClient, headers: dict[str, str], *, notes: str | None = None) -> dict:
    preview = client.post("/api/orders/preview", headers=headers, json={})
    assert preview.status_code == 200, preview.text
    cnf_id = preview.json()["confirmation_id"]
    assert cnf_id
    placed = client.post(
        "/api/orders/confirm",
        headers=headers,
        json={"confirmation_id": cnf_id, **({"notes": notes} if notes else {})},
    )
    assert placed.status_code == 201, placed.text
    return placed.json()


def test_empty_order_history_and_multiple_orders_with_details(
    client: TestClient,
    test_session_factory,
) -> None:
    headers = _create_guest(client)

    # New user has empty order history
    empty = client.get("/api/orders", headers=headers)
    assert empty.status_code == 200
    assert empty.json() == {"total": 0, "items": []}

    with test_session_factory() as db:
        rest, dish1, dish2 = _find_two_safe_veg_dishes_same_restaurant(db)

    # Place first order
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": dish1.id, "quantity": 1}).status_code == 200
    order1 = _place_via_preview_confirm(client, headers, notes="Ring the bell")
    assert order1["restaurant_name"] == rest.name

    # Place second order
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": dish2.id, "quantity": 2}).status_code == 200
    order2 = _place_via_preview_confirm(client, headers, notes="Extra napkins")
    assert order2["restaurant_name"] == rest.name

    # List returns newest first with restaurant_name
    listing = client.get("/api/orders", headers=headers)
    assert listing.status_code == 200
    ldata = listing.json()
    assert ldata["total"] == 2
    assert [o["id"] for o in ldata["items"]] == [order2["id"], order1["id"]]
    assert all(o["restaurant_name"] == rest.name for o in ldata["items"])

    # Detail endpoint includes full bill breakdown, unit prices, notes, and status_history
    detail = client.get(f"/api/orders/{order1['id']}", headers=headers)
    assert detail.status_code == 200
    d = detail.json()
    assert d["restaurant_name"] == rest.name
    assert d["notes"] == "Ring the bell"
    assert d["subtotal"] == dish1.price
    assert d["tax_amount"] == round(dish1.price * 0.05)
    assert d["delivery_fee"] == (0 if dish1.price >= 500 else 40)
    assert d["total_amount"] == d["subtotal"] - d["discount_amount"] + d["delivery_fee"] + d["tax_amount"]
    assert d["items"][0]["unit_price"] == dish1.price
    assert d["items"][0]["line_total"] == dish1.price
    assert len(d["status_history"]) == 1
    assert d["status_history"][0]["to_status"] == "pending"


def test_reorder_unavailable_dishes_and_preserves_cart_when_all_unavailable(
    client: TestClient,
    test_session_factory,
) -> None:
    headers = _create_guest(client)
    with test_session_factory() as db:
        rest, dish1, dish2 = _find_two_safe_veg_dishes_same_restaurant(db)
        _, other_dish = _find_safe_veg_dish_other_restaurant(db, rest.id)

    assert client.post("/api/cart/items", headers=headers, json={"dish_id": dish1.id, "quantity": 1}).status_code == 200
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": dish2.id, "quantity": 1}).status_code == 200
    order = _place_via_preview_confirm(client, headers)

    # Mark dish2 unavailable -> partial reorder succeeds for dish1 and reports dish2
    with test_session_factory() as db:
        d2 = db.get(Dish, dish2.id)
        d2.is_available = False
        db.commit()
    try:
        partial = client.post(
            f"/api/orders/{order['id']}/reorder",
            headers=headers,
            json={"replace_existing_cart": False},
        )
        assert partial.status_code == 200, partial.text
        pdata = partial.json()
        assert pdata["restaurant_name"] == rest.name
        assert [i["dish_id"] for i in pdata["added_items"]] == [dish1.id]
        assert [i["dish_id"] for i in pdata["skipped_items"]] == [dish2.id]
        assert any("unavailable" in i["reason"].lower() or "out of stock" in i["reason"].lower() for i in pdata["skipped_items"])

        # Now put other_dish in cart and mark BOTH dish1 and dish2 unavailable -> cart must be preserved
        assert client.delete("/api/cart", headers=headers).status_code == 200
        assert client.post("/api/cart/items", headers=headers, json={"dish_id": other_dish.id, "quantity": 1}).status_code == 200
        with test_session_factory() as db:
            d1 = db.get(Dish, dish1.id)
            d1.is_available = False
            db.commit()
        try:
            none_added = client.post(
                f"/api/orders/{order['id']}/reorder",
                headers=headers,
                json={"replace_existing_cart": True},
            )
            assert none_added.status_code == 200
            ndata = none_added.json()
            assert ndata["added_items"] == []
            assert len(ndata["skipped_items"]) == 2
            assert ndata["cart"]["items"][0]["dish_id"] == other_dish.id
        finally:
            with test_session_factory() as db:
                d1 = db.get(Dish, dish1.id)
                d1.is_available = True
                db.commit()
    finally:
        with test_session_factory() as db:
            d2 = db.get(Dish, dish2.id)
            d2.is_available = True
            db.commit()


def test_reorder_closed_restaurant_cart_conflict_and_cross_user_isolation(
    client: TestClient,
    test_session_factory,
) -> None:
    headers_a = _create_guest(client, name="User A")
    headers_b = _create_guest(client, name="User B")

    with test_session_factory() as db:
        rest, dish1, _ = _find_two_safe_veg_dishes_same_restaurant(db)
        other_rest, other_dish = _find_safe_veg_dish_other_restaurant(db, rest.id)

    assert client.post("/api/cart/items", headers=headers_a, json={"dish_id": dish1.id, "quantity": 1}).status_code == 200
    order = _place_via_preview_confirm(client, headers_a)

    # Cross-user access denied
    assert client.get(f"/api/orders/{order['id']}", headers=headers_b).status_code == 404
    assert client.post(f"/api/orders/{order['id']}/reorder", headers=headers_b).status_code == 404

    # Restaurant closed -> 409
    with test_session_factory() as db:
        r = db.get(Restaurant, rest.id)
        r.is_open = False
        db.commit()
    try:
        closed_resp = client.post(f"/api/orders/{order['id']}/reorder", headers=headers_a)
        assert closed_resp.status_code == 409
    finally:
        with test_session_factory() as db:
            r = db.get(Restaurant, rest.id)
            r.is_open = True
            db.commit()

    # Cart contains item from different restaurant -> replace_existing_cart=False merges both restaurants
    assert client.post("/api/cart/items", headers=headers_a, json={"dish_id": other_dish.id, "quantity": 1}).status_code == 200
    merged = client.post(
        f"/api/orders/{order['id']}/reorder",
        headers=headers_a,
        json={"replace_existing_cart": False},
    )
    assert merged.status_code == 200, merged.text
    mdata = merged.json()
    assert mdata["cart"]["is_multi_restaurant"] is True
    assert {i["dish_id"] for i in mdata["cart"]["items"]} == {other_dish.id, dish1.id}

    # Explicit replace_existing_cart=True replaces cart with order's restaurant
    replaced = client.post(
        f"/api/orders/{order['id']}/reorder",
        headers=headers_a,
        json={"replace_existing_cart": True},
    )
    assert replaced.status_code == 200
    rdata = replaced.json()
    assert rdata["restaurant_name"] == rest.name
    assert rdata["cart"]["restaurant_id"] == rest.id
    assert len(rdata["cart"]["items"]) == 1
    assert rdata["cart"]["items"][0]["dish_id"] == dish1.id


def test_reorder_uses_current_server_price_and_requires_explicit_confirmation(
    client: TestClient,
    test_session_factory,
) -> None:
    headers = _create_guest(client, budget=1500)
    with test_session_factory() as db:
        rest, dish1, _ = _find_two_safe_veg_dishes_same_restaurant(db)
        original_price = dish1.price

    assert client.post("/api/cart/items", headers=headers, json={"dish_id": dish1.id, "quantity": 1}).status_code == 200
    order = _place_via_preview_confirm(client, headers)
    assert client.get("/api/orders", headers=headers).json()["total"] == 1

    updated_price = original_price + 45
    with test_session_factory() as db:
        d = db.get(Dish, dish1.id)
        d.price = updated_price
        db.commit()
    try:
        reorder = client.post(
            f"/api/orders/{order['id']}/reorder",
            headers=headers,
            json={"replace_existing_cart": False},
        )
        assert reorder.status_code == 200, reorder.text
        rdata = reorder.json()
        assert rdata["restaurant_name"] == rest.name
        assert rdata["price_changes"] == [
            {
                "dish_id": dish1.id,
                "dish_name": dish1.name,
                "previous_price": original_price,
                "current_price": updated_price,
            }
        ]
        assert rdata["cart"]["items"][0]["unit_price"] == updated_price
        assert rdata["cart"]["subtotal"] == updated_price

        # Never auto-placed: order count stays 1
        assert client.get("/api/orders", headers=headers).json()["total"] == 1

        # Confirming without valid server-issued confirmation_id fails
        bad_confirm = client.post(
            "/api/orders/confirm",
            headers=headers,
            json={"confirmation_id": "cnf_invalid_token"},
        )
        assert bad_confirm.status_code == 404
        assert client.get("/api/orders", headers=headers).json()["total"] == 1

        # Normal preview -> explicit confirm places the new order at updated price
        new_order = _place_via_preview_confirm(client, headers)
        assert new_order["subtotal"] == updated_price
        assert new_order["restaurant_name"] == rest.name
        assert client.get("/api/orders", headers=headers).json()["total"] == 2
    finally:
        with test_session_factory() as db:
            d = db.get(Dish, dish1.id)
            d.price = original_price
            db.commit()


def test_reorder_reapplies_current_dietary_restrictions(
    client: TestClient,
    test_session_factory,
) -> None:
    headers = _create_guest(client, diet="nonveg", budget=1500)
    with test_session_factory() as db:
        _, nv_dish = _find_nonveg_dish_in_open_restaurant(db)

    assert client.post("/api/cart/items", headers=headers, json={"dish_id": nv_dish.id, "quantity": 1}).status_code == 200
    order = _place_via_preview_confirm(client, headers)

    # User switches profile to vegetarian -> non-veg dish must be skipped on reorder
    upd = client.put("/api/profile", headers=headers, json={"diet": "veg"})
    assert upd.status_code == 200

    reorder = client.post(
        f"/api/orders/{order['id']}/reorder",
        headers=headers,
        json={"replace_existing_cart": False},
    )
    assert reorder.status_code == 200
    rdata = reorder.json()
    assert rdata["added_items"] == []
    assert len(rdata["skipped_items"]) == 1
    assert rdata["skipped_items"][0]["dish_id"] == nv_dish.id


def test_cancel_order_rules_and_cross_user_prevention(
    client: TestClient,
    test_session_factory,
) -> None:
    headers_a = _create_guest(client, name="Cancel User A")
    headers_b = _create_guest(client, name="Cancel User B")

    with test_session_factory() as db:
        rest, dish1, _ = _find_two_safe_veg_dishes_same_restaurant(db)

    # 1. Pending order cancellation succeeds and updates status_history
    assert client.post("/api/cart/items", headers=headers_a, json={"dish_id": dish1.id, "quantity": 1}).status_code == 200
    pending_order = _place_via_preview_confirm(client, headers_a)
    assert pending_order["status"] == "pending"

    # Cross-user cancel attempt is rejected with 404 and leaves order pending
    cross_cancel = client.post(
        f"/api/orders/{pending_order['id']}/cancel",
        headers=headers_b,
        json={"note": "Unauthorized cancel"},
    )
    assert cross_cancel.status_code == 404
    assert client.get(f"/api/orders/{pending_order['id']}", headers=headers_a).json()["status"] == "pending"

    cancelled = client.post(
        f"/api/orders/{pending_order['id']}/cancel",
        headers=headers_a,
        json={"note": "Ordered by mistake"},
    )
    assert cancelled.status_code == 200, cancelled.text
    cdata = cancelled.json()
    assert cdata["status"] == "cancelled"
    assert cdata["restaurant_name"] == rest.name
    assert [h["to_status"] for h in cdata["status_history"]] == ["pending", "cancelled"]
    assert cdata["status_history"][-1]["note"] == "Ordered by mistake"

    # 2. Already-cancelled order cannot be cancelled again (409)
    double_cancel = client.post(
        f"/api/orders/{pending_order['id']}/cancel",
        headers=headers_a,
        json={"note": "Retry cancel"},
    )
    assert double_cancel.status_code == 409

    # 3. Non-cancellable order (preparing) cannot be cancelled (409)
    assert client.post("/api/cart/items", headers=headers_a, json={"dish_id": dish1.id, "quantity": 1}).status_code == 200
    prep_order = _place_via_preview_confirm(client, headers_a)
    assert client.post(
        f"/api/orders/{prep_order['id']}/status",
        headers=headers_a,
        json={"status": "confirmed"},
    ).status_code == 200
    assert client.post(
        f"/api/orders/{prep_order['id']}/status",
        headers=headers_a,
        json={"status": "preparing"},
    ).status_code == 200

    blocked = client.post(
        f"/api/orders/{prep_order['id']}/cancel",
        headers=headers_a,
        json={"note": "Too late"},
    )
    assert blocked.status_code == 409
    assert client.get(f"/api/orders/{prep_order['id']}", headers=headers_a).json()["status"] == "preparing"
