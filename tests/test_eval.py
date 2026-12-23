import pytest
from fastapi.testclient import TestClient


def test_eval_token_creation(client: TestClient) -> None:
    response = client.post(
        "/api/eval/token",
        json={
            "diet": "veg",
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "budget": 500,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert list(body.keys()) == ["token"]
    assert isinstance(body["token"], str)
    assert len(body["token"]) > 20


def test_different_eval_calls_create_different_users(client: TestClient) -> None:
    payload = {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "budget": 500,
    }
    first = client.post("/api/eval/token", json=payload)
    second = client.post("/api/eval/token", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200

    token_1 = first.json()["token"]
    token_2 = second.json()["token"]
    assert token_1 != token_2

    me_1 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token_1}"})
    me_2 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token_2}"})

    assert me_1.status_code == 200
    assert me_2.status_code == 200
    assert me_1.json()["id"] != me_2.json()["id"]
    assert me_1.json()["email"] != me_2.json()["email"]

    profile_1 = client.get(
        "/api/profile", headers={"Authorization": f"Bearer {token_1}"}
    )
    profile_2 = client.get(
        "/api/profile", headers={"Authorization": f"Bearer {token_2}"}
    )
    assert profile_1.status_code == 200
    assert profile_2.status_code == 200
    assert profile_1.json()["id"] != profile_2.json()["id"]


def test_eval_token_authenticates_successfully(client: TestClient) -> None:
    response = client.post(
        "/api/eval/token",
        json={
            "diet": "jain",
            "allergens": ["peanut", "mushroom"],
            "city": "Bengaluru",
            "budget": 650,
        },
    )
    assert response.status_code == 200
    token = response.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["is_active"] is True

    profile = client.get("/api/profile", headers=headers)
    assert profile.status_code == 200
    profile_data = profile.json()
    assert profile_data["user_id"] == me.json()["id"]
    assert profile_data["diet"] == "jain"
    assert profile_data["allergens"] == ["peanut", "mushroom"]
    assert profile_data["city"] == "Bengaluru"
    assert profile_data["default_budget"] == 650
    assert profile_data["address"] is None
    assert profile_data["latitude"] is None
    assert profile_data["longitude"] is None


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_all_four_diet_values_accepted(client: TestClient, diet: str) -> None:
    eval_response = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": [],
            "city": "Bengaluru",
            "budget": 500,
        },
    )
    assert eval_response.status_code == 200
    token = eval_response.json()["token"]

    profile_response = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile_response.status_code == 200
    assert profile_response.json()["diet"] == diet

    signup_response = client.post(
        "/api/auth/signup",
        json={
            "email": f"{diet}@example.com",
            "password": "StrongPassword123!",
            "city": "Bengaluru",
            "diet": diet,
            "allergens": [],
            "default_budget": 450,
        },
    )
    assert signup_response.status_code == 201
    assert signup_response.json()["profile"]["diet"] == diet


@pytest.mark.parametrize("invalid_diet", ["vegan", "pescatarian", "keto", ""])
def test_invalid_diet_rejected(client: TestClient, invalid_diet: str) -> None:
    eval_response = client.post(
        "/api/eval/token",
        json={
            "diet": invalid_diet,
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "budget": 500,
        },
    )
    assert eval_response.status_code == 422

    signup_response = client.post(
        "/api/auth/signup",
        json={
            "email": "invalid-diet@example.com",
            "password": "StrongPassword123!",
            "city": "Bengaluru",
            "diet": invalid_diet,
            "allergens": [],
            "default_budget": 500,
        },
    )
    assert signup_response.status_code == 422
