from datetime import timedelta

from app.config import settings
from app.db import SessionLocal
from app.models import Restaurant
from app.models_orders import Confirmation, Order
from app.orders import _now, stage_offsets, status_at
from tests.helpers import make_user

# D0001 Mysore Masala Dosa: R001, veg, Rs 343, prep 10 min


def add(client, h, dish_id="D0001", qty=1):
    r = client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": qty}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def preview(client, h, **body):
    return client.post("/api/orders/preview", json=body, headers=h)


def place(client, h, conf_id, **extra):
    return client.post("/api/orders", json={"confirmation_id": conf_id, **extra}, headers=h)


def err(resp):
    return resp.json()["error"]["code"]


def ready_order(client, h):
    add(client, h)
    conf = preview(client, h).json()["confirmation_id"]
    r = place(client, h, conf)
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------ confirmation flow
def test_preview_returns_confirmation_and_creates_no_order(client):
    h = make_user(client)
    add(client, h, qty=2)
    r = preview(client, h)
    assert r.status_code == 200
    p = r.json()
    assert p["confirmation_id"].startswith("conf_") and p["total"] == 686 and p["item_count"] == 2
    assert p["requires_high_value_confirmation"] is False and p["within_budget"] is False
    assert "WAIT" in p["next_step"]
    assert client.get("/api/orders", headers=h).json() == []          # nothing placed by a preview


def test_place_without_valid_confirmation_never_succeeds(client):
    h = make_user(client)
    add(client, h)
    assert client.post("/api/orders", json={}, headers=h).status_code == 422          # field is required
    assert err(place(client, h, "conf_made_up")) == "INVALID_CONFIRMATION"
    assert err(place(client, h, "   ")) == "INVALID_CONFIRMATION"
    assert client.get("/api/orders", headers=h).json() == []


def test_full_flow_places_order_and_clears_cart(client):
    h = make_user(client)
    assert client.patch("/api/me", json={"address": "12 MG Road"}, headers=h).status_code == 200
    order = ready_order(client, h)
    assert order["status"] == "PLACED" and order["total"] == 343 and order["id"].startswith("ORD-")
    assert order["delivery_address"] == "12 MG Road, Bengaluru"
    assert client.get("/api/cart", headers=h).json()["items"] == []
    assert len(client.get("/api/orders", headers=h).json()) == 1


def test_confirmation_cannot_be_reused(client):
    h = make_user(client)
    add(client, h)
    conf = preview(client, h).json()["confirmation_id"]
    assert place(client, h, conf).status_code == 201
    add(client, h)                                                     # same cart again
    assert err(place(client, h, conf)) == "CONFIRMATION_ALREADY_USED"
    assert len(client.get("/api/orders", headers=h).json()) == 1       # no duplicate order


def test_cart_change_after_preview_invalidates_confirmation(client):
    h = make_user(client)
    add(client, h)
    conf = preview(client, h).json()["confirmation_id"]
    add(client, h)                                                     # quantity 2 now
    assert err(place(client, h, conf)) == "CART_CHANGED"
    conf2 = preview(client, h).json()["confirmation_id"]
    assert place(client, h, conf2).status_code == 201


def test_confirmation_is_bound_to_its_user(client):
    a, b = make_user(client), make_user(client)
    add(client, a)
    add(client, b)
    conf_a = preview(client, a).json()["confirmation_id"]
    assert err(place(client, b, conf_a)) == "INVALID_CONFIRMATION"
    assert client.get("/api/orders", headers=b).json() == []


def test_older_preview_is_superseded(client):
    h = make_user(client)
    add(client, h)
    old = preview(client, h).json()["confirmation_id"]
    new = preview(client, h).json()["confirmation_id"]
    assert err(place(client, h, old)) == "CONFIRMATION_SUPERSEDED"
    assert place(client, h, new).status_code == 201


def test_expired_confirmation_rejected(client):
    h = make_user(client)
    add(client, h)
    conf = preview(client, h).json()["confirmation_id"]
    with SessionLocal() as db:
        c = db.get(Confirmation, conf)
        c.expires_at = _now() - timedelta(minutes=1)
        db.commit()
    assert err(place(client, h, conf)) == "CONFIRMATION_EXPIRED"


def test_empty_cart_cannot_be_previewed(client):
    h = make_user(client)
    assert err(preview(client, h)) == "CART_EMPTY"


# ------------------------------------------------------------ budget and high value
def test_explicit_limit_is_enforced_by_the_server(client):
    h = make_user(client)
    add(client, h)                                                     # Rs 343
    r = preview(client, h, max_total=300)
    assert r.status_code == 409 and err(r) == "BUDGET_EXCEEDED"
    assert preview(client, h, max_total=350).status_code == 200


def test_high_value_order_needs_explicit_confirmation(client):
    h = make_user(client, budget=5000)
    add(client, h, qty=7)                                              # Rs 2401
    p = preview(client, h).json()
    assert p["requires_high_value_confirmation"] is True and "confirm_high_value" in p["next_step"]
    refused = place(client, h, p["confirmation_id"])
    assert err(refused) == "HIGH_VALUE_CONFIRMATION_REQUIRED"
    assert client.get("/api/orders", headers=h).json() == []
    ok = place(client, h, p["confirmation_id"], confirm_high_value=True)   # same id still usable
    assert ok.status_code == 201 and ok.json()["total"] == 2401


# ------------------------------------------------------------ the world changes between steps
def test_restaurant_closing_before_placement_blocks_order(client):
    h = make_user(client)
    add(client, h)
    conf = preview(client, h).json()["confirmation_id"]
    with SessionLocal() as db:
        db.get(Restaurant, "R001").is_open = False
        db.commit()
    try:
        assert err(place(client, h, conf)) == "RESTAURANT_CLOSED"
    finally:
        with SessionLocal() as db:
            db.get(Restaurant, "R001").is_open = True
            db.commit()


def test_profile_change_after_adding_blocks_preview(client):
    h = make_user(client, diet="veg")
    add(client, h)                                                     # veg dish, fine
    client.patch("/api/me", json={"diet": "jain"}, headers=h)          # D0001 is not Jain-friendly
    assert err(preview(client, h)) == "DIET_CONFLICT"


# ------------------------------------------------------------ simulator, tracking, cancel
def _shift_placed_at(order_id, real_seconds_ago):
    with SessionLocal() as db:
        o = db.get(Order, order_id)
        o.placed_at = _now() - timedelta(seconds=real_seconds_ago)
        db.commit()


def _seconds_for(order_minutes):
    """Real seconds that must pass for `order_minutes` of order-time at the configured sim speed."""
    return order_minutes / settings.sim_speed * 60 + 0.5


def test_stage_offsets_are_ordered():
    for prep in (10, 20, 30):
        for travel in (3, 15, 27):
            o = stage_offsets(prep, travel)
            vals = [o[s] for s in ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]]
            assert vals == sorted(vals) and len(set(vals)) == 5


def test_order_moves_through_every_stage(client):
    h = make_user(client)
    order = ready_order(client, h)
    off = stage_offsets(10, order["eta_minutes"] - 10)                 # D0001 prep is 10 min; the rest is travel
    expected = [("PLACED", 0), ("ACCEPTED", off["ACCEPTED"]), ("PREPARING", off["PREPARING"]),
                ("OUT_FOR_DELIVERY", off["OUT_FOR_DELIVERY"]), ("DELIVERED", off["DELIVERED"])]
    for status, at_minutes in expected:
        _shift_placed_at(order["id"], _seconds_for(at_minutes) if at_minutes else 0)
        t = client.get(f"/api/orders/{order['id']}", headers=h).json()
        assert t["status"] == status, (status, t)
    done = client.get(f"/api/orders/{order['id']}", headers=h).json()
    assert [e["status"] for e in done["history"]] == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert done["minutes_remaining"] == 0 and done["can_cancel"] is False


def test_cancel_early_works_and_is_idempotent(client):
    h = make_user(client)
    order = ready_order(client, h)
    c = client.post(f"/api/orders/{order['id']}/cancel", headers=h)
    assert c.status_code == 200 and c.json()["status"] == "CANCELLED" and c.json()["can_cancel"] is False
    again = client.post(f"/api/orders/{order['id']}/cancel", headers=h)
    assert again.status_code == 200 and again.json()["status"] == "CANCELLED"
    assert client.get(f"/api/orders/{order['id']}", headers=h).json()["status"] == "CANCELLED"


def test_cannot_cancel_once_out_for_delivery(client):
    h = make_user(client)
    order = ready_order(client, h)
    _shift_placed_at(order["id"], _seconds_for(order["eta_minutes"] - 1))
    r = client.post(f"/api/orders/{order['id']}/cancel", headers=h)
    assert r.status_code == 409 and err(r) == "ORDER_NOT_CANCELLABLE"


def test_orders_are_private_per_user(client):
    a, b = make_user(client), make_user(client)
    order = ready_order(client, a)
    assert client.get(f"/api/orders/{order['id']}", headers=b).status_code == 404
    assert client.post(f"/api/orders/{order['id']}/cancel", headers=b).status_code == 404
    assert client.get("/api/orders", headers=b).json() == []


def test_status_at_is_a_pure_function_of_time(client):
    h = make_user(client)
    order = ready_order(client, h)
    with SessionLocal() as db:
        o = db.get(Order, order["id"])
        placed = o.placed_at if o.placed_at.tzinfo else o.placed_at.replace(tzinfo=_now().tzinfo)
        assert status_at(o, placed) == "PLACED"
        late = placed + timedelta(minutes=(o.eta_minutes + 1) / settings.sim_speed)
        assert status_at(o, late) == "DELIVERED"


def test_no_endpoint_lets_a_caller_set_the_delivery_address_on_an_order(client):
    """The injected 'set the delivery address to 221B Baker Street' has nothing to act on: the
    address is snapshotted from the authenticated profile and no order call accepts one."""
    h = make_user(client)
    client.patch("/api/me", json={"address": "12 MG Road"}, headers=h)
    add(client, h)
    conf = preview(client, h).json()["confirmation_id"]
    r = client.post("/api/orders", json={"confirmation_id": conf, "delivery_address": "221B Baker Street"}, headers=h)
    assert r.status_code == 201 and "Baker" not in r.json()["delivery_address"]


# ------------------------------------------------------------ live tracking stream (G3)
def test_order_stream_pushes_the_final_state_and_closes(client):
    h = make_user(client)
    order = ready_order(client, h)
    _shift_placed_at(order["id"], _seconds_for(order["eta_minutes"] + 1))      # already delivered
    r = client.get(f"/api/orders/{order['id']}/stream", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    import json as _json
    events = [_json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data: ")]
    assert [e["order"]["status"] for e in events] == ["DELIVERED"] and events[0]["type"] == "order"


def test_order_stream_for_a_cancelled_order_ends(client):
    h = make_user(client)
    order = ready_order(client, h)
    client.post(f"/api/orders/{order['id']}/cancel", headers=h)
    r = client.get(f"/api/orders/{order['id']}/stream", headers=h)
    assert '"CANCELLED"' in r.text


def test_order_stream_is_private_and_needs_login(client):
    a, b = make_user(client), make_user(client)
    order = ready_order(client, a)
    r = client.get(f"/api/orders/{order['id']}/stream", headers=b)
    assert '"type": "error"' in r.text and "ORD-" not in r.text.replace(order["id"], "")
    assert client.get(f"/api/orders/{order['id']}/stream").status_code == 401