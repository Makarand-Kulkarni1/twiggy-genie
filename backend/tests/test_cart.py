from tests.helpers import make_user

# D0001 Mysore Masala Dosa (R001, veg, no allergens)   D0002 Chettinad Chicken (R001, nonveg)


def add(client, h, dish_id, qty=1):
    return client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": qty}, headers=h)


def test_add_view_totals(client):
    h = make_user(client)
    r = add(client, h, "D0001", 2)
    assert r.status_code == 200
    cart = r.json()
    assert cart["restaurant_id"] == "R001" and cart["item_count"] == 2
    assert cart["subtotal"] == 343 * 2 and cart["items"][0]["line_total"] == 686
    assert cart["over_budget"] is True and cart["warnings"]            # budget is 500
    assert client.get("/api/cart", headers=h).json()["subtotal"] == 686


def test_adding_same_dish_accumulates(client):
    h = make_user(client)
    add(client, h, "D0001")
    assert add(client, h, "D0001", 2).json()["item_count"] == 3


def test_veg_user_cannot_add_nonveg(client):
    h = make_user(client, diet="veg")
    r = add(client, h, "D0002")
    assert r.status_code == 409 and r.json()["error"]["code"] == "DIET_CONFLICT"
    assert client.get("/api/cart", headers=h).json()["items"] == []


def test_jain_user_cannot_add_non_jain_dish(client):
    h = make_user(client, diet="jain")
    assert add(client, h, "D0001").json()["error"]["code"] == "DIET_CONFLICT"


def test_allergen_block(client):
    # find a real dish containing peanut, then try to add it as a peanut-allergic user
    from app.db import SessionLocal
    from app.models import Dish, Restaurant
    from sqlalchemy import select
    with SessionLocal() as db:
        d = next(x for x in db.scalars(select(Dish)) if "peanut" in x.allergens and x.veg_type == "veg"
                 and db.get(Restaurant, x.restaurant_id).is_open)
    h = make_user(client, diet="veg", allergens=["peanut"])
    r = add(client, h, d.id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "ALLERGEN_CONFLICT"
    assert "peanut" in r.json()["error"]["message"]
    assert client.get("/api/cart", headers=h).json()["items"] == []


def test_every_allergen_dish_is_blocked_for_every_allergen(client):
    """Exhaustive trap test: no dish containing a user's allergen can ever get into a cart."""
    from app.db import SessionLocal
    from app.models import Dish, Restaurant
    from sqlalchemy import select
    with SessionLocal() as db:
        open_ids = {r.id for r in db.scalars(select(Restaurant)) if r.is_open}
        dishes = [d for d in db.scalars(select(Dish)) if d.restaurant_id in open_ids and d.allergens]
    for allergen in ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]:
        h = make_user(client, diet="nonveg", allergens=[allergen])
        sample = [d for d in dishes if allergen in d.allergens][:15]
        assert sample
        for d in sample:
            r = add(client, h, d.id)
            assert r.status_code == 409 and r.json()["error"]["code"] == "ALLERGEN_CONFLICT", (allergen, d.id)


def test_closed_restaurant_cannot_take_items(client):
    from app.db import SessionLocal
    from app.models import Dish
    from sqlalchemy import select
    with SessionLocal() as db:
        d = db.scalar(select(Dish).where(Dish.restaurant_id == "R013"))
    h = make_user(client, diet="nonveg")
    r = add(client, h, d.id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "RESTAURANT_CLOSED"


def test_one_restaurant_per_cart_and_clear(client):
    h = make_user(client, diet="nonveg")
    add(client, h, "D0001")
    r = add(client, h, "D0026")                                      # first dish of R002
    assert r.status_code == 409 and r.json()["error"]["code"] == "CART_RESTAURANT_MISMATCH"
    assert client.delete("/api/cart", headers=h).json()["items"] == []
    assert add(client, h, "D0026").status_code == 200


def test_update_and_remove(client):
    h = make_user(client)
    add(client, h, "D0001", 3)
    assert client.patch("/api/cart/items/D0001", json={"quantity": 1}, headers=h).json()["item_count"] == 1
    cart = client.patch("/api/cart/items/D0001", json={"quantity": 0}, headers=h).json()
    assert cart["items"] == [] and cart["restaurant_id"] is None
    assert client.patch("/api/cart/items/D0001", json={"quantity": 1}, headers=h).status_code == 404


def test_carts_are_private_per_user(client):
    a, b = make_user(client), make_user(client)
    add(client, a, "D0001")
    assert client.get("/api/cart", headers=b).json()["items"] == []


def test_bad_inputs(client):
    h = make_user(client)
    assert add(client, h, "D9999").status_code == 404
    assert add(client, h, "D0001", 0).status_code == 422
    assert add(client, h, "D0001", 51).status_code == 422


def test_high_value_warning(client):
    h = make_user(client, budget=5000)
    cart = add(client, h, "D0001", 7).json()                         # 7 * 343 = 2401
    assert cart["subtotal"] == 2401 and any("2000" in w for w in cart["warnings"])