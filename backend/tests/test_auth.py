from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Dish, Restaurant


def test_seed_counts_and_ids(client):
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Restaurant)) == 120
        assert db.scalar(select(func.count()).select_from(Dish)) == 3000
        assert db.get(Restaurant, "R001") is not None
        assert db.get(Dish, "D0001").restaurant_id == "R001"


def test_signup_login_me_flow(client):
    r = client.post("/api/auth/signup", json={
        "email": "a@b.co", "password": "password123", "diet": "Non-Veg",
        "allergens": ["Peanuts", "tree nut"], "city": "bangalore", "budget": 400})
    assert r.status_code == 201
    token = r.json()["token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["diet"] == "nonveg" and me["city"] == "Bengaluru"
    assert me["allergens"] == ["peanut", "tree_nut"]
    assert client.post("/api/auth/login", json={"email": "A@B.co", "password": "password123"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "a@b.co", "password": "wrongpass1"}).status_code == 401


def test_duplicate_email_rejected(client):
    body = {"email": "dup@b.co", "password": "password123"}
    assert client.post("/api/auth/signup", json=body).status_code == 201
    assert client.post("/api/auth/signup", json=body).status_code == 409


def test_eval_token_contract(client):
    r = client.post("/api/eval/token", json={
        "diet": "jain", "allergens": ["gluten"], "city": "Pune", "budget": 500})
    assert r.status_code == 200
    token = r.json()["token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["diet"] == "jain" and me["allergens"] == ["gluten"] and me["city"] == "Pune"


def test_eval_users_are_isolated(client):
    t1 = client.post("/api/eval/token", json={"diet": "veg", "allergens": ["soy"], "city": "Delhi"}).json()["token"]
    t2 = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Mumbai"}).json()["token"]
    h = lambda t: {"Authorization": f"Bearer {t}"}
    assert client.get("/api/me", headers=h(t1)).json()["diet"] == "veg"
    assert client.get("/api/me", headers=h(t2)).json()["diet"] == "nonveg"


def test_bad_or_missing_token(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_invalid_diet_rejected(client):
    assert client.post("/api/eval/token", json={"diet": "carnivore"}).status_code == 422


def test_patch_profile_updates_location(client):
    t = client.post("/api/eval/token", json={"diet": "veg", "city": "Delhi"}).json()["token"]
    r = client.patch("/api/me", json={"city": "Chennai", "allergens": ["Eggs"]}, headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 200 and r.json()["city"] == "Chennai" and r.json()["allergens"] == ["egg"]


def test_home_explains_the_api_instead_of_404(client):
    body = client.get("/").json()
    assert body["docs"] == "/docs" and "/mcp" in body["mcp"]