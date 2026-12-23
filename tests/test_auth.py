from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.user import User


def _signup_payload(**overrides) -> dict:
    payload = {
        "email": "alice@example.com",
        "password": "StrongPassword123!",
        "full_name": "Alice Rao",
        "city": "Bengaluru",
        "address": "100 Feet Road, Indiranagar",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "diet": "veg",
        "allergens": ["peanut", "dairy"],
        "default_budget": 500,
    }
    payload.update(overrides)
    return payload


def test_successful_user_signup(client: TestClient, db_session: Session) -> None:
    response = client.post("/api/auth/signup", json=_signup_payload())
    assert response.status_code == 201

    data = response.json()
    assert data["user"]["email"] == "alice@example.com"
    assert data["user"]["is_active"] is True
    assert data["profile"]["city"] == "Bengaluru"
    assert data["profile"]["diet"] == "veg"
    assert data["profile"]["allergens"] == ["peanut", "dairy"]
    assert data["profile"]["default_budget"] == 500
    assert data["access_token"]
    assert data["token_type"] == "bearer"

    db_user = db_session.execute(
        select(User).where(User.email == "alice@example.com")
    ).scalar_one()
    assert db_user.password_hash != "StrongPassword123!"
    assert db_user.password_hash.startswith("$argon2")


def test_duplicate_email_rejection(client: TestClient) -> None:
    first = client.post("/api/auth/signup", json=_signup_payload())
    assert first.status_code == 201

    duplicate_same_case = client.post("/api/auth/signup", json=_signup_payload())
    assert duplicate_same_case.status_code == 409

    duplicate_diff_case = client.post(
        "/api/auth/signup",
        json=_signup_payload(email="ALICE@EXAMPLE.COM"),
    )
    assert duplicate_diff_case.status_code == 409


def test_successful_login(client: TestClient) -> None:
    signup = client.post("/api/auth/signup", json=_signup_payload())
    assert signup.status_code == 201

    response = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["access_token"]
    assert data["token_type"] == "bearer"


def test_incorrect_password_rejection(client: TestClient) -> None:
    signup = client.post("/api/auth/signup", json=_signup_payload())
    assert signup.status_code == 201

    response = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword999!"},
    )
    assert response.status_code == 401


def test_authenticated_current_user_endpoint(client: TestClient) -> None:
    signup = client.post("/api/auth/signup", json=_signup_payload())
    assert signup.status_code == 201
    user_id = signup.json()["user"]["id"]

    login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    token = login.json()["access_token"]

    me_response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_response.status_code == 200
    me_data = me_response.json()
    assert me_data["id"] == user_id
    assert me_data["email"] == "alice@example.com"
    assert me_data["is_active"] is True


def test_unauthorized_request_rejection(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/profile").status_code == 401
    assert client.put("/api/profile", json={"city": "Mumbai"}).status_code == 401

    assert (
        client.get(
            "/api/auth/me",
            headers={"Authorization": "Bearer not-a-valid-jwt"},
        ).status_code
        == 401
    )

    signup = client.post("/api/auth/signup", json=_signup_payload())
    user_id = signup.json()["user"]["id"]
    expired_token = create_access_token(user_id, expires_delta=timedelta(seconds=-5))
    assert (
        client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        ).status_code
        == 401
    )
