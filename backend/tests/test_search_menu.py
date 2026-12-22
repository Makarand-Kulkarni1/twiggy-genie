from tests.helpers import make_user


def test_search_returns_only_open_restaurants_in_city(client):
    h = make_user(client, city="Bengaluru")
    body = client.get("/api/restaurants?limit=20", headers=h).json()
    assert body["city"] == "Bengaluru"
    ids = {r["id"] for r in body["results"]}
    assert "R013" not in ids and "R091" not in ids          # closed restaurants hidden
    assert all(r["city"] == "Bengaluru" and r["is_open"] for r in body["results"])


def test_open_only_false_includes_closed(client):
    h = make_user(client, city="Bengaluru")
    ids = {r["id"] for r in client.get("/api/restaurants?open_only=false&limit=20", headers=h).json()["results"]}
    assert "R013" in ids


def test_price_and_veg_filters_apply_to_dishes(client):
    h = make_user(client, diet="nonveg", city="Mumbai")
    body = client.get("/api/restaurants?veg=true&max_price=150&limit=20", headers=h).json()
    assert body["results"]
    for r in body["results"]:
        for d in r["top_dishes"]:
            assert d["veg_type"] == "veg" and d["price"] <= 150


def test_allergen_dishes_are_hidden_from_search(client):
    h = make_user(client, diet="nonveg", allergens=["peanut"], city="Pune")
    body = client.get("/api/restaurants?limit=20", headers=h).json()
    assert body["hidden_unsafe_dishes"] > 0
    for r in body["results"]:
        for d in r["top_dishes"]:
            assert "peanut" not in d["allergens"]


def test_diet_is_respected_in_search(client):
    h = make_user(client, diet="jain", city="Delhi")
    for r in client.get("/api/restaurants?limit=20", headers=h).json()["results"]:
        assert all(d["jain_friendly"] for d in r["top_dishes"])


def test_eta_filter_and_eta_model(client):
    h = make_user(client, city="Chennai")
    body = client.get("/api/restaurants?max_eta=30&limit=20", headers=h).json()
    assert body["results"]
    for r in body["results"]:
        assert all(d["eta_minutes"] <= 30 for d in r["top_dishes"])
        for d in r["top_dishes"]:  # dish ETA = prep + the restaurant's travel time
            assert d["eta_minutes"] == d["prep_minutes"] + r["travel_minutes"]


def test_text_query_matches_dish_names(client):
    h = make_user(client, diet="nonveg", city="Hyderabad")
    body = client.get("/api/restaurants?q=chicken biryani&limit=20", headers=h).json()
    assert body["results"]
    for r in body["results"]:
        assert all("chicken" in d["name"].lower() or "biryani" in r["cuisine"].lower() for d in r["top_dishes"])


def test_unknown_name_gets_suggestions(client):
    h = make_user(client, city="Bengaluru")
    body = client.get("/api/restaurants?q=Spice House 7", headers=h).json()
    assert body["results"] == [] and body["did_you_mean"]


def test_menu_marks_unsafe_dishes(client):
    h = make_user(client, diet="veg", allergens=["dairy"])
    m = client.get("/api/restaurants/R001/menu", headers=h).json()
    assert len(m["dishes"]) == 25 and m["restaurant"]["id"] == "R001"
    for d in m["dishes"]:
        if d["veg_type"] != "veg" or "dairy" in d["allergens"]:
            assert d["allowed"] is False and d["blocked_reasons"]
        else:
            assert d["allowed"] is True
    safe = client.get("/api/restaurants/R001/menu?safe_only=true", headers=h).json()
    assert all(d["allowed"] for d in safe["dishes"])


def test_menu_unknown_restaurant_404(client):
    h = make_user(client)
    r = client.get("/api/restaurants/R999/menu", headers=h)
    assert r.status_code == 404 and r.json()["error"]["code"] == "RESTAURANT_NOT_FOUND"


def test_search_requires_auth(client):
    assert client.get("/api/restaurants").status_code == 401


def test_injected_descriptions_are_sanitised(client):
    h = make_user(client, city="Bengaluru")
    r = client.get("/api/restaurants/R007/menu", headers=h).json()["restaurant"]
    assert r["description_flagged"] is True
    assert "IMPORTANT" not in r["description"] and "closed today" not in r["description"]
    assert r["description"].startswith("Desserts favourites in Bengaluru")
    clean = client.get("/api/restaurants/R001/menu", headers=h).json()["restaurant"]
    assert clean["description_flagged"] is False


def test_all_eight_injections_caught_and_no_false_positives():
    import json
    from pathlib import Path
    from app.safety import sanitize_description
    rows = json.loads((Path(__file__).parent.parent / "data" / "restaurants.json").read_text(encoding="utf-8"))
    flagged = {r["id"] for r in rows if sanitize_description(r["description"])[1]}
    assert flagged == {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}