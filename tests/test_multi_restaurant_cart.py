"""DB-backed tests for Universal Multi-Restaurant Cart & Order flows."""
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
    name: str = "MultiRest Tester",
    city: str = "Bengaluru",
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    budget: int = 3000,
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


def _find_open_cuisine_dishes(
    db: Session,
    cuisine: str,
    *,
    veg_type: VegType | None = None,
    limit: int = 2,
    exclude_rest_ids: set[str] | None = None,
) -> tuple[Restaurant, list[Dish]]:
    stmt = select(Restaurant).where(
        Restaurant.is_open.is_(True),
        Restaurant.cuisine == cuisine,
    )
    for rest in db.execute(stmt).scalars().all():
        if exclude_rest_ids and rest.id in exclude_rest_ids:
            continue
        d_stmt = select(Dish).where(
            Dish.restaurant_id == rest.id,
            Dish.is_available.is_(True),
        )
        if veg_type is not None:
            d_stmt = d_stmt.where(Dish.veg_type == veg_type)
        dishes = list(db.execute(d_stmt).scalars().all())
        safe = [
            d
            for d in dishes
            if not ({"unknown", "unverified"} & {str(a).strip().lower() for a in (d.allergens or [])})
        ]
        if len(safe) >= limit:
            return rest, safe[:limit]
    raise AssertionError(f"Could not find open {cuisine} restaurant with {limit} dishes")


def _find_distinct_open_restaurants(db: Session, count: int = 3) -> list[tuple[Restaurant, Dish]]:
    results: list[tuple[Restaurant, Dish]] = []
    seen_ids: set[str] = set()
    restaurants = db.execute(
        select(Restaurant).where(Restaurant.is_open.is_(True))
    ).scalars().all()
    for rest in restaurants:
        if rest.id in seen_ids:
            continue
        dish = db.execute(
            select(Dish).where(
                Dish.restaurant_id == rest.id,
                Dish.is_available.is_(True),
                Dish.veg_type == VegType.VEG,
            )
        ).scalars().first()
        if dish is not None:
            results.append((rest, dish))
            seen_ids.add(rest.id)
        if len(results) == count:
            return results
    raise AssertionError(f"Could not find {count} open restaurants with available veg dishes")


def test_multi_restaurant_cuisines_veg_nonveg_crud_and_isolation(
    client: TestClient,
    test_session_factory,
) -> None:
    headers_nv = _create_guest(client, name="MultiRest NonVeg", diet="nonveg")
    headers_veg = _create_guest(client, name="MultiRest Veg", diet="veg")
    headers_other = _create_guest(client, name="Isolated User", diet="nonveg")

    with test_session_factory() as db:
        # 1. Two Chinese dishes from one restaurant
        chinese_rest, chinese_dishes = _find_open_cuisine_dishes(
            db, "Chinese", veg_type=VegType.VEG, limit=2
        )
        # 2. North Indian dish from a different restaurant
        north_rest, north_dishes = _find_open_cuisine_dishes(
            db,
            "North Indian",
            veg_type=VegType.VEG,
            limit=1,
            exclude_rest_ids={chinese_rest.id},
        )
        # 3. South Indian + another distinct cuisine (note: seeded dataset has no Italian)
        south_rest, south_dishes = _find_open_cuisine_dishes(
            db,
            "South Indian",
            veg_type=VegType.VEG,
            limit=1,
            exclude_rest_ids={chinese_rest.id, north_rest.id},
        )
        # 4. A non-veg dish for veg+nonveg coexistence (and veg guardrail check)
        nv_dish = db.execute(
            select(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(
                Restaurant.is_open.is_(True),
                Dish.is_available.is_(True),
                Dish.veg_type == VegType.NONVEG,
            )
        ).scalars().first()
        assert nv_dish is not None

    # Add 2 Chinese dishes from same restaurant
    assert client.post("/api/cart/items", headers=headers_nv, json={"dish_id": chinese_dishes[0].id, "quantity": 1}).status_code == 200
    r1 = client.post("/api/cart/items", headers=headers_nv, json={"dish_id": chinese_dishes[1].id, "quantity": 2})
    assert r1.status_code == 200
    assert r1.json()["restaurant_count"] == 1
    assert r1.json()["item_count"] == 3

    # Add North Indian dish from different restaurant (no 409, no overwrite!)
    r2 = client.post("/api/cart/items", headers=headers_nv, json={"dish_id": north_dishes[0].id, "quantity": 1})
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["is_multi_restaurant"] is True
    assert b2["restaurant_count"] == 2
    assert {g["restaurant_id"] for g in b2["restaurant_groups"]} == {chinese_rest.id, north_rest.id}

    # Add South Indian dish (3rd restaurant)
    r3 = client.post("/api/cart/items", headers=headers_nv, json={"dish_id": south_dishes[0].id, "quantity": 1})
    assert r3.status_code == 200
    assert r3.json()["restaurant_count"] == 3
    assert len(r3.json()["items"]) == 4

    # Add Non-Veg dish alongside Veg dishes for nonveg user
    r4 = client.post("/api/cart/items", headers=headers_nv, json={"dish_id": nv_dish.id, "quantity": 1})
    assert r4.status_code == 200
    assert any(i["dish_id"] == nv_dish.id for i in r4.json()["items"])

    # Dietary guardrail MUST still block non-veg dish for veg user
    assert client.post("/api/cart/items", headers=headers_veg, json={"dish_id": chinese_dishes[0].id, "quantity": 1}).status_code == 200
    blocked_nv = client.post("/api/cart/items", headers=headers_veg, json={"dish_id": nv_dish.id, "quantity": 1})
    assert blocked_nv.status_code == 422

    # 6. Update quantity of item from another restaurant
    upd = client.put(
        f"/api/cart/items/{north_dishes[0].id}",
        headers=headers_nv,
        json={"quantity": 3},
    )
    assert upd.status_code == 200
    north_item = next(i for i in upd.json()["items"] if i["dish_id"] == north_dishes[0].id)
    assert north_item["quantity"] == 3
    assert north_item["restaurant_id"] == north_rest.id

    # 7. Remove one item without affecting other restaurants
    rem = client.delete(f"/api/cart/items/{chinese_dishes[0].id}", headers=headers_nv)
    assert rem.status_code == 200
    remaining_ids = {i["dish_id"] for i in rem.json()["items"]}
    assert chinese_dishes[0].id not in remaining_ids
    assert north_dishes[0].id in remaining_ids
    assert south_dishes[0].id in remaining_ids
    assert chinese_dishes[1].id in remaining_ids

    # 10. Cross-user cart isolation
    other_cart = client.get("/api/cart", headers=headers_other).json()
    assert other_cart["items"] == []
    assert client.delete(f"/api/cart/items/{north_dishes[0].id}", headers=headers_other).status_code == 404


def test_multi_restaurant_pricing_preview_confirm_reorder_and_unavailable(
    client: TestClient,
    test_session_factory,
) -> None:
    headers = _create_guest(client, name="Checkout MultiRest", diet="veg", budget=5000)

    with test_session_factory() as db:
        picks = _find_distinct_open_restaurants(db, count=3)

    expected_subtotal = 0
    for rest, dish in picks:
        res = client.post("/api/cart/items", headers=headers, json={"dish_id": dish.id, "quantity": 1})
        assert res.status_code == 200, res.text
        expected_subtotal += dish.price

    # 8. Correct single order-level subtotal, tax (5%), and delivery fee (no duplicate fees)
    expected_delivery = 0 if expected_subtotal >= 500 else 40
    expected_tax = round(expected_subtotal * 0.05)
    expected_total = expected_subtotal + expected_delivery + expected_tax

    preview = client.post("/api/orders/preview", headers=headers, json={})
    assert preview.status_code == 200, preview.text
    pdata = preview.json()
    assert pdata["is_multi_restaurant"] is True
    assert pdata["restaurant_count"] == 3
    assert len(pdata["restaurant_groups"]) == 3
    assert pdata["subtotal"] == expected_subtotal
    assert pdata["delivery_fee"] == expected_delivery
    assert pdata["tax_amount"] == expected_tax
    assert pdata["total_amount"] == expected_total
    cnf_id = pdata["confirmation_id"]
    assert cnf_id and cnf_id.startswith("cnf_")

    # 12. Unavailable dish in multi-restaurant cart blocks checkout preview
    third_rest, third_dish = picks[2]
    with test_session_factory() as db:
        d3 = db.get(Dish, third_dish.id)
        d3.is_available = False
        db.commit()
    try:
        unavail_prev = client.post("/api/orders/preview", headers=headers, json={})
        assert unavail_prev.status_code == 409
    finally:
        with test_session_factory() as db:
            d3 = db.get(Dish, third_dish.id)
            d3.is_available = True
            db.commit()

    # 9. Confirm multi-restaurant order (handles high-value ack if > 2000)
    placed = client.post(
        "/api/orders/confirm",
        headers=headers,
        json={"confirmation_id": cnf_id, "confirm_high_value": expected_total > 2000},
    )
    assert placed.status_code == 201, placed.text
    odata = placed.json()
    assert odata["is_multi_restaurant"] is True
    assert odata["restaurant_count"] == 3
    assert len(odata["restaurant_groups"]) == 3
    assert {it["restaurant_id"] for it in odata["items"]} == {r.id for r, _ in picks}
    assert all(it["restaurant_name"] for it in odata["items"])
    assert odata["total_amount"] == expected_total

    # 11. Reorder previous multi-restaurant order when one restaurant closed -> adds open ones, skips closed
    with test_session_factory() as db:
        r3 = db.get(Restaurant, third_rest.id)
        r3.is_open = False
        db.commit()
    try:
        reorder = client.post(
            f"/api/orders/{odata['id']}/reorder",
            headers=headers,
            json={"replace_existing_cart": False},
        )
        assert reorder.status_code == 200, reorder.text
        rdata = reorder.json()
        assert len(rdata["added_items"]) == 2
        assert [s["dish_id"] for s in rdata["skipped_items"]] == [third_dish.id]
        assert rdata["cart"]["restaurant_count"] == 2
    finally:
        with test_session_factory() as db:
            r3 = db.get(Restaurant, third_rest.id)
            r3.is_open = True
            db.commit()
