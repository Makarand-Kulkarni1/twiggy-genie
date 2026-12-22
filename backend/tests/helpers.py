def make_user(client, diet="veg", allergens=None, city="Bengaluru", budget=500):
    """Create a fresh eval user and return auth headers, exactly like the graders do."""
    r = client.post("/api/eval/token", json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}