from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.restaurant import Restaurant


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Order Tester",
            "city": "Bengaluru",
            "address": "Indiranagar 100ft Rd",
            "latitude": 12.9784,
            "longitude": 77.6408,
            "diet": "veg",
            "allergens": [],
            "default_budget": 1000,
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_server_side_totals_ignore_client_tampering(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers(client, "pricing@example.com")

    d0001 = db_session.get(Dish, "D0001")
    assert d0001 is not None

    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0001", "quantity": 1},
        ).status_code
        == 200
    )

    # Client attempts to spoof subtotal, discount, and total_amount.
    tampered_payload = {
        "subtotal": 1,
        "delivery_fee": 0,
        "tax_amount": 0,
        "discount_amount": 9999,
        "total_amount": 1,
        "promo_code": "TWIGGY10",
    }

    expected_subtotal = d0001.price
    expected_discount = min(round(expected_subtotal * 0.10), 100)
    expected_delivery = 0 if expected_subtotal >= 500 else 40
    expected_tax = round(expected_subtotal * 0.05)
    expected_total = (
        expected_subtotal - expected_discount + expected_delivery + expected_tax
    )

    preview = client.post(
        "/api/orders/preview",
        headers=headers,
        json=tampered_payload,
    )
    assert preview.status_code == 200
    p_data = preview.json()
    assert p_data["subtotal"] == expected_subtotal
    assert p_data["discount_amount"] == expected_discount
    assert p_data["delivery_fee"] == expected_delivery
    assert p_data["tax_amount"] == expected_tax
    assert p_data["total_amount"] == expected_total
    assert p_data["estimated_delivery_minutes"] >= d0001.prep_minutes + 10

    placed = client.post("/api/orders", headers=headers, json=tampered_payload)
    assert placed.status_code == 201
    o_data = placed.json()
    assert o_data["subtotal"] == expected_subtotal
    assert o_data["discount_amount"] == expected_discount
    assert o_data["delivery_fee"] == expected_delivery
    assert o_data["tax_amount"] == expected_tax
    assert o_data["total_amount"] == expected_total
    assert o_data["status"] == "pending"
    assert len(o_data["items"]) == 1
    assert len(o_data["status_history"]) == 1
    assert o_data["status_history"][0]["to_status"] == "pending"

    # Cart is cleared after placing order.
    cart_after = client.get("/api/cart", headers=headers)
    assert cart_after.status_code == 200
    assert cart_after.json()["items"] == []


def test_order_blocked_if_restaurant_closes_or_dish_unavailable(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers(client, "closedcheck@example.com")

    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0001", "quantity": 1},
        ).status_code
        == 200
    )

    # Restaurant closes after item was added to cart
    restaurant = db_session.get(Restaurant, "R001")
    assert restaurant is not None
    restaurant.is_open = False
    db_session.commit()
    try:
        assert client.post("/api/orders/preview", headers=headers, json={}).status_code == 409
        assert client.post("/api/orders", headers=headers, json={}).status_code == 409
    finally:
        restaurant.is_open = True
        db_session.commit()

    # Dish becomes out of stock after item was added to cart
    dish = db_session.get(Dish, "D0001")
    assert dish is not None
    dish.is_available = False
    db_session.commit()
    try:
        assert client.post("/api/orders/preview", headers=headers, json={}).status_code == 409
        assert client.post("/api/orders", headers=headers, json={}).status_code == 409
    finally:
        dish.is_available = True
        db_session.commit()


def test_order_lifecycle_isolation_and_cancellation_rules(client: TestClient) -> None:
    headers_a = _auth_headers(client, "ordera@example.com")
    headers_b = _auth_headers(client, "orderb@example.com")

    # Place order 1 for User A
    assert (
        client.post(
            "/api/cart/items",
            headers=headers_a,
            json={"dish_id": "D0001", "quantity": 2},
        ).status_code
        == 200
    )
    order_resp = client.post("/api/orders", headers=headers_a, json={})
    assert order_resp.status_code == 201
    order_id = order_resp.json()["id"]

    # User B cannot view or transition User A's order
    assert client.get(f"/api/orders/{order_id}", headers=headers_b).status_code == 404
    assert client.get("/api/orders", headers=headers_b).json()["total"] == 0
    assert (
        client.post(
            f"/api/orders/{order_id}/status",
            headers=headers_b,
            json={"status": "confirmed"},
        ).status_code
        == 404
    )

    # Invalid jump: pending -> delivered must fail (409)
    assert (
        client.post(
            f"/api/orders/{order_id}/status",
            headers=headers_a,
            json={"status": "delivered"},
        ).status_code
        == 409
    )

    # Valid full lifecycle: pending -> confirmed -> preparing -> out_for_delivery -> delivered
    for next_status in ["confirmed", "preparing", "out_for_delivery", "delivered"]:
        resp = client.post(
            f"/api/orders/{order_id}/status",
            headers=headers_a,
            json={"status": next_status, "note": f"Moved to {next_status}"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == next_status

        # Once preparing or later, cancellation must be rejected (409)
        if next_status in {"preparing", "out_for_delivery", "delivered"}:
            cancel_attempt = client.post(
                f"/api/orders/{order_id}/cancel",
                headers=headers_a,
                json={"note": "Too late"},
            )
            assert cancel_attempt.status_code == 409

    final_order = client.get(f"/api/orders/{order_id}", headers=headers_a).json()
    assert [h["to_status"] for h in final_order["status_history"]] == [
        "pending",
        "confirmed",
        "preparing",
        "out_for_delivery",
        "delivered",
    ]

    # Place order 2 for User A and verify valid cancellation from confirmed
    assert (
        client.post(
            "/api/cart/items",
            headers=headers_a,
            json={"dish_id": "D0002", "quantity": 1},
        ).status_code
        == 200
    )
    order2_id = client.post("/api/orders", headers=headers_a, json={}).json()["id"]
    assert (
        client.post(
            f"/api/orders/{order2_id}/status",
            headers=headers_a,
            json={"status": "confirmed"},
        ).status_code
        == 200
    )
    cancelled = client.post(
        f"/api/orders/{order2_id}/cancel",
        headers=headers_a,
        json={"note": "Changed mind"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # Terminal cancelled state cannot transition further
    assert (
        client.post(
            f"/api/orders/{order2_id}/status",
            headers=headers_a,
            json={"status": "preparing"},
        ).status_code
        == 409
    )

    # User A sees both orders in list
    orders_a = client.get("/api/orders", headers=headers_a).json()
    assert orders_a["total"] == 2
