from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.restaurant import Restaurant


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": [],
            "default_budget": 600,
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_cart_crud_operations(client: TestClient) -> None:
    assert client.get("/api/cart").status_code == 401

    headers = _auth_headers(client, "cartuser@example.com")

    empty = client.get("/api/cart", headers=headers)
    assert empty.status_code == 200
    assert empty.json()["items"] == []
    assert empty.json()["subtotal"] == 0

    # Add D0001 (from R001)
    added = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 2},
    )
    assert added.status_code == 200
    body = added.json()
    assert body["restaurant_id"] == "R001"
    assert body["item_count"] == 2
    assert len(body["items"]) == 1
    assert body["items"][0]["dish_id"] == "D0001"
    assert body["items"][0]["quantity"] == 2
    unit_price = body["items"][0]["unit_price"]
    assert body["subtotal"] == unit_price * 2

    # Update quantity
    updated = client.put(
        "/api/cart/items/D0001",
        headers=headers,
        json={"quantity": 3},
    )
    assert updated.status_code == 200
    assert updated.json()["item_count"] == 3
    assert updated.json()["subtotal"] == unit_price * 3

    # Add second veg item from same restaurant (D0008)
    second = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0008", "quantity": 1},
    )
    assert second.status_code == 200
    assert len(second.json()["items"]) == 2

    # Remove first item
    removed = client.delete("/api/cart/items/D0001", headers=headers)
    assert removed.status_code == 200
    assert [i["dish_id"] for i in removed.json()["items"]] == ["D0008"]

    # Clear cart
    cleared = client.delete("/api/cart", headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["items"] == []
    assert cleared.json()["restaurant_id"] is None
    assert cleared.json()["subtotal"] == 0


def test_cart_rejects_closed_restaurant_and_unavailable_dish(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers(client, "restrictions@example.com")

    closed_restaurant = db_session.execute(
        select(Restaurant).where(Restaurant.is_open.is_(False))
    ).scalars().first()
    assert closed_restaurant is not None
    closed_dish = db_session.execute(
        select(Dish).where(Dish.restaurant_id == closed_restaurant.id)
    ).scalars().first()
    assert closed_dish is not None

    closed_resp = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": closed_dish.id, "quantity": 1},
    )
    assert closed_resp.status_code == 409

    # Mark an open-restaurant dish temporarily unavailable
    dish = db_session.get(Dish, "D0001")
    assert dish is not None
    dish.is_available = False
    db_session.commit()
    try:
        unavailable_resp = client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0001", "quantity": 1},
        )
        assert unavailable_resp.status_code == 409
    finally:
        dish.is_available = True
        db_session.commit()


def test_cart_strict_user_isolation(client: TestClient) -> None:
    headers_a = _auth_headers(client, "carta@example.com")
    headers_b = _auth_headers(client, "cartb@example.com")

    add_a = client.post(
        "/api/cart/items",
        headers=headers_a,
        json={"dish_id": "D0001", "quantity": 2},
    )
    assert add_a.status_code == 200

    # User B's cart is completely empty
    cart_b = client.get("/api/cart", headers=headers_b)
    assert cart_b.status_code == 200
    assert cart_b.json()["items"] == []

    # User B cannot update or delete User A's item
    assert (
        client.put(
            "/api/cart/items/D0001",
            headers=headers_b,
            json={"quantity": 1},
        ).status_code
        == 404
    )
    assert client.delete("/api/cart/items/D0001", headers=headers_b).status_code == 404

    # Attempting to inject user_id into payload is rejected
    assert (
        client.post(
            "/api/cart/items",
            headers=headers_b,
            json={"dish_id": "D0001", "quantity": 1, "user_id": "00000000-0000-0000-0000-000000000000"},
        ).status_code
        == 422
    )

    # User B clearing their cart does not affect User A
    assert client.delete("/api/cart", headers=headers_b).status_code == 200
    cart_a = client.get("/api/cart", headers=headers_a)
    assert cart_a.status_code == 200
    assert cart_a.json()["item_count"] == 2
