from fastapi.testclient import TestClient


def test_list_and_filter_restaurants(client: TestClient) -> None:
    all_resp = client.get("/api/restaurants?limit=200")
    assert all_resp.status_code == 200
    assert all_resp.json()["total"] == 120
    assert len(all_resp.json()["items"]) == 120

    open_resp = client.get("/api/restaurants?is_open=true&limit=200")
    assert open_resp.status_code == 200
    assert open_resp.json()["total"] == 111
    assert all(r["is_open"] is True for r in open_resp.json()["items"])

    closed_resp = client.get("/api/restaurants?is_open=false&limit=200")
    assert closed_resp.status_code == 200
    assert closed_resp.json()["total"] == 9
    assert all(r["is_open"] is False for r in closed_resp.json()["items"])

    city_cuisine_resp = client.get(
        "/api/restaurants?city=Bengaluru&cuisine=South%20Indian&is_open=true"
    )
    assert city_cuisine_resp.status_code == 200
    items = city_cuisine_resp.json()["items"]
    assert len(items) > 0
    assert all(
        r["city"] == "Bengaluru"
        and r["cuisine"] == "South Indian"
        and r["is_open"] is True
        for r in items
    )

    search_resp = client.get("/api/restaurants?q=Chaat%20Hub")
    assert search_resp.status_code == 200
    assert any(r["id"] == "R001" for r in search_resp.json()["items"])


def test_get_restaurant_details_and_not_found(client: TestClient) -> None:
    resp = client.get("/api/restaurants/R001")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == "R001"
    assert data["city"] == "Bengaluru"
    assert data["is_open"] is True

    missing = client.get("/api/restaurants/R999")
    assert missing.status_code == 404


def test_get_restaurant_menu_and_filters(client: TestClient) -> None:
    menu_resp = client.get("/api/restaurants/R001/menu")
    assert menu_resp.status_code == 200
    body = menu_resp.json()
    assert body["restaurant"]["id"] == "R001"
    assert body["total"] == 25
    assert len(body["items"]) == 25
    assert any(d["id"] == "D0001" for d in body["items"])

    first_dish = body["items"][0]
    assert "price" in first_dish
    assert "category" in first_dish
    assert "veg_type" in first_dish
    assert "jain_friendly" in first_dish
    assert "allergens" in first_dish

    veg_menu = client.get(
        "/api/restaurants/R001/menu?veg_type=veg&exclude_allergens=peanut,dairy"
    )
    assert veg_menu.status_code == 200
    for dish in veg_menu.json()["items"]:
        assert dish["veg_type"] == "veg"
        assert "peanut" not in dish["allergens"]
        assert "dairy" not in dish["allergens"]

    jain_menu = client.get("/api/restaurants/R001/menu?jain_friendly=true")
    assert jain_menu.status_code == 200
    assert all(d["jain_friendly"] is True for d in jain_menu.json()["items"])

    missing_menu = client.get("/api/restaurants/R999/menu")
    assert missing_menu.status_code == 404
