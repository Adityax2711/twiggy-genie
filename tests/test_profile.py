from fastapi.testclient import TestClient


def _create_user_and_token(
    client: TestClient,
    email: str,
    city: str = "Bengaluru",
    diet: str = "veg",
    budget: int = 500,
) -> tuple[str, str]:
    response = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Test User",
            "city": city,
            "address": "MG Road",
            "latitude": 12.975,
            "longitude": 77.605,
            "diet": diet,
            "allergens": ["peanut"],
            "default_budget": budget,
        },
    )
    assert response.status_code == 201
    data = response.json()
    return data["user"]["id"], data["access_token"]


def test_profile_retrieval(client: TestClient) -> None:
    user_id, token = _create_user_and_token(client, "reader@example.com")

    response = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    profile = response.json()
    assert profile["user_id"] == user_id
    assert profile["city"] == "Bengaluru"
    assert profile["diet"] == "veg"
    assert profile["allergens"] == ["peanut"]
    assert profile["default_budget"] == 500


def test_profile_update(client: TestClient) -> None:
    _, token = _create_user_and_token(client, "updater@example.com")

    update_response = client.put(
        "/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "full_name": "Updated Name",
            "city": "Mumbai",
            "address": "Bandra West",
            "latitude": 19.0596,
            "longitude": 72.8295,
            "diet": "eggetarian",
            "allergens": ["gluten", "soy"],
            "default_budget": 850,
        },
    )
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["full_name"] == "Updated Name"
    assert updated["city"] == "Mumbai"
    assert updated["address"] == "Bandra West"
    assert updated["diet"] == "eggetarian"
    assert updated["allergens"] == ["gluten", "soy"]
    assert updated["default_budget"] == 850

    refetched = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert refetched.status_code == 200
    assert refetched.json()["city"] == "Mumbai"
    assert refetched.json()["diet"] == "eggetarian"
    assert refetched.json()["default_budget"] == 850


def test_user_a_cannot_access_or_modify_user_b_profile(client: TestClient) -> None:
    user_a_id, token_a = _create_user_and_token(
        client, "usera@example.com", city="Bengaluru", diet="veg", budget=400
    )
    user_b_id, token_b = _create_user_and_token(
        client, "userb@example.com", city="Hyderabad", diet="nonveg", budget=900
    )

    # Attempting to read User B's profile by passing query parameters returns only User A's profile.
    get_attempt = client.get(
        f"/api/profile?user_id={user_b_id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert get_attempt.status_code == 200
    assert get_attempt.json()["user_id"] == user_a_id
    assert get_attempt.json()["city"] == "Bengaluru"

    # Attempting to overwrite User B's profile by injecting user_id in payload is rejected.
    put_attempt = client.put(
        "/api/profile",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"user_id": user_b_id, "city": "HackedCity"},
    )
    assert put_attempt.status_code == 422

    # Confirm User B's profile is completely intact.
    user_b_profile = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert user_b_profile.status_code == 200
    assert user_b_profile.json()["user_id"] == user_b_id
    assert user_b_profile.json()["city"] == "Hyderabad"
    assert user_b_profile.json()["diet"] == "nonveg"
    assert user_b_profile.json()["default_budget"] == 900
