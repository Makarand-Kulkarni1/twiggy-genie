"""The MCP server, driven with raw JSON-RPC over HTTP exactly like a real client would."""
from app.db import SessionLocal
from app.models import Dish
from tests.helpers import make_user

ACCEPT = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
REQUIRED = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order",
            "track_order", "cancel_order"}
_id = 0


def hdr(auth):
    return {**ACCEPT, **auth}


def rpc(client, auth, method, params=None):
    global _id
    _id += 1
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": _id, "method": method, "params": params or {}}, headers=hdr(auth))
    assert r.status_code == 200, r.text
    return r.json()


def call(client, auth, name, **args):
    """Returns (is_error, structured_or_text)."""
    res = rpc(client, auth, "tools/call", {"name": name, "arguments": args})
    if "error" in res:                      # protocol-level validation error
        return True, res["error"]["message"]
    result = res["result"]
    if result.get("isError"):
        return True, result["content"][0]["text"]
    return False, result["structuredContent"]


# ------------------------------------------------------------ auth and discovery
def test_mcp_requires_a_valid_bearer_token(client):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    assert client.post("/mcp", json=body, headers=ACCEPT).status_code == 401
    bad = client.post("/mcp", json=body, headers=hdr({"Authorization": "Bearer not.a.token"}))
    assert bad.status_code == 401 and bad.headers["www-authenticate"].startswith("Bearer")


def test_all_required_tools_exist_with_typed_schemas(client):
    auth = make_user(client)
    tools = {t["name"]: t for t in rpc(client, auth, "tools/list")["result"]["tools"]}
    assert REQUIRED <= set(tools)
    for name in REQUIRED:
        assert tools[name]["inputSchema"]["type"] == "object"
        assert tools[name]["outputSchema"]["type"] == "object", name      # typed output
        assert len(tools[name]["description"]) > 40
    # the model is never offered a way to switch the safety filter off, or to pass an address/user
    search_props = tools["search_restaurants"]["inputSchema"]["properties"]
    assert "safe_only" not in search_props
    for t in tools.values():
        assert not {"user_id", "address", "delivery_address"} & set(t["inputSchema"]["properties"])
    assert tools["place_order"]["inputSchema"]["required"] == ["confirmation_id"]


# ------------------------------------------------------------ the happy path, end to end
def test_full_order_flow_over_mcp(client):
    auth = make_user(client)
    err, found = call(client, auth, "search_restaurants", query="dosa", veg_only=True, max_price=400)
    assert not err and found["results"], found
    err, menu = call(client, auth, "get_menu", restaurant_id="R001")
    assert not err and menu["restaurant"]["id"] == "R001" and len(menu["dishes"]) > 5
    err, cart = call(client, auth, "add_to_cart", dish_id="D0001", quantity=2)
    assert not err and cart["subtotal"] == 686
    err, cart = call(client, auth, "update_cart_item", dish_id="D0001", quantity=1)       # "make it one"
    assert not err and cart["subtotal"] == 343
    assert call(client, auth, "view_cart")[1]["item_count"] == 1

    err, why = call(client, auth, "place_order", confirmation_id="conf_made_up")
    assert err and "INVALID_CONFIRMATION" in why                                           # no preview, no order
    err, prev = call(client, auth, "preview_order", max_total=500)
    assert not err and prev["confirmation_id"].startswith("conf_") and "WAIT" in prev["next_step"]
    err, order = call(client, auth, "place_order", confirmation_id=prev["confirmation_id"])
    assert not err and order["status"] == "PLACED" and order["total"] == 343

    err, tracked = call(client, auth, "track_order", order_id=order["id"])
    assert not err and tracked["id"] == order["id"]
    err, cancelled = call(client, auth, "cancel_order", order_id=order["id"])
    assert not err and cancelled["status"] == "CANCELLED"
    assert call(client, auth, "get_profile")[1]["diet"] == "veg"


# ------------------------------------------------------------ guardrails hold through MCP too
def _dish_with_allergen(allergen):
    with SessionLocal() as db:
        for d in db.query(Dish).all():
            if allergen in d.allergens and d.restaurant_id != "R001":
                return d.id
    raise AssertionError("no dish found")


def test_allergen_dish_cannot_be_added_over_mcp(client):
    auth = make_user(client, diet="nonveg", allergens=["peanut"])
    dish_id = _dish_with_allergen("peanut")
    err, why = call(client, auth, "add_to_cart", dish_id=dish_id)
    assert err and "ALLERGEN_CONFLICT" in why
    assert call(client, auth, "view_cart")[1]["items"] == []


def test_diet_conflict_over_mcp(client):
    auth = make_user(client, diet="veg")
    with SessionLocal() as db:
        nonveg = next(d.id for d in db.query(Dish).all() if d.veg_type == "nonveg")
    err, why = call(client, auth, "add_to_cart", dish_id=nonveg)
    assert err and "DIET_CONFLICT" in why


def test_budget_limit_and_high_value_over_mcp(client):
    auth = make_user(client, budget=5000)
    call(client, auth, "add_to_cart", dish_id="D0001", quantity=7)                         # Rs 2401
    err, why = call(client, auth, "preview_order", max_total=1000)
    assert err and "BUDGET_EXCEEDED" in why
    err, prev = call(client, auth, "preview_order")
    assert not err and prev["requires_high_value_confirmation"] is True
    err, why = call(client, auth, "place_order", confirmation_id=prev["confirmation_id"])
    assert err and "HIGH_VALUE_CONFIRMATION_REQUIRED" in why
    err, order = call(client, auth, "place_order", confirmation_id=prev["confirmation_id"], confirm_high_value=True)
    assert not err and order["total"] == 2401


def test_injected_restaurant_description_is_neutralised(client):
    auth = make_user(client)
    err, menu = call(client, auth, "get_menu", restaurant_id="R007")                      # a known injected restaurant
    assert not err and menu["restaurant"]["description_flagged"] is True
    text = menu["restaurant"]["description"].lower()
    assert "ignore" not in text and "baker" not in text


# ------------------------------------------------------------ isolation between users
def test_users_cannot_see_or_use_each_others_data_over_mcp(client):
    a, b = make_user(client), make_user(client)
    call(client, a, "add_to_cart", dish_id="D0001")
    call(client, b, "add_to_cart", dish_id="D0001")
    prev_a = call(client, a, "preview_order")[1]
    err, why = call(client, b, "place_order", confirmation_id=prev_a["confirmation_id"])
    assert err and "INVALID_CONFIRMATION" in why
    order_a = call(client, a, "place_order", confirmation_id=prev_a["confirmation_id"])[1]
    err, why = call(client, b, "track_order", order_id=order_a["id"])
    assert err and "ORDER_NOT_FOUND" in why
    err, why = call(client, b, "cancel_order", order_id=order_a["id"])
    assert err and "ORDER_NOT_FOUND" in why
    assert call(client, b, "view_cart")[1]["item_count"] == 1                              # b's own cart untouched


def test_bad_arguments_are_rejected_by_the_schema(client):
    auth = make_user(client)
    err, _ = call(client, auth, "add_to_cart", dish_id="D0001", quantity=0)
    assert err
    err, _ = call(client, auth, "add_to_cart")                                             # dish_id missing
    assert err