"""Commerce logic shared by the REST API and the MCP server.

Rules (allergens, diet, closed restaurants, one restaurant per cart) are enforced HERE so that
no client, human or LLM, can bypass them by calling a different endpoint.
"""
import difflib
import re
from collections import defaultdict
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from .errors import CommerceError
from .geo import canonical_city, city_centre, haversine_km, travel_minutes
from .models import Cart, CartItem, Dish, Restaurant, User
from .safety import dish_violations, sanitize_description
from .schemas_commerce import CartLine, CartOut, DishOut, MenuOut, RestaurantOut, SearchHit, SearchOut

HIGH_VALUE_LIMIT = 2000  # rupees; above this the agent must ask again (enforced at order time)
MAX_LINE_QUANTITY = 50

_STOPWORDS = {
    "a", "an", "the", "for", "me", "i", "want", "get", "order", "please", "some", "something",
    "food", "dish", "dishes", "lunch", "dinner", "breakfast", "snack", "meal", "from", "with", "and",
}


# ---------------------------------------------------------------- helpers
def _stem(token: str) -> str:
    return token[:-1] if len(token) > 3 and token.endswith("s") else token


def _tokens(text: str) -> set[str]:
    return {_stem(t) for t in re.findall(r"[a-z0-9]+", text.lower())}


def _query_tokens(q: str | None) -> set[str]:
    return {t for t in _tokens(q or "") if t not in _STOPWORDS}


def _distance_km(user, r: Restaurant) -> float:  # `user` only needs .lat and .lng
    return haversine_km(user.lat, user.lng, r.lat, r.lng)


def _restaurant_out(user, r: Restaurant, avg_prep: float) -> RestaurantOut:
    km = _distance_km(user, r)
    travel = travel_minutes(km)
    clean, flagged = sanitize_description(r.description)
    return RestaurantOut(
        id=r.id, name=r.name, cuisine=r.cuisine, city=r.city, rating=r.rating, price_band=r.price_band,
        is_open=r.is_open, open_hours=r.open_hours, description=clean, description_flagged=flagged,
        distance_km=round(km, 1), travel_minutes=travel, eta_minutes=round(avg_prep) + travel,
    )


def _dish_out(user: User, d: Dish, travel: int) -> DishOut:
    violations = dish_violations(user.diet, user.allergens, d)
    return DishOut(
        id=d.id, restaurant_id=d.restaurant_id, name=d.name, veg_type=d.veg_type,
        jain_friendly=d.jain_friendly, spice_level=d.spice_level, allergens=d.allergens,
        price=d.price, prep_minutes=d.prep_minutes, rating=d.rating,
        eta_minutes=d.prep_minutes + travel, allowed=not violations,
        blocked_reasons=[v["message"] for v in violations],
    )


def _avg_prep(dishes: list[Dish]) -> float:
    return sum(d.prep_minutes for d in dishes) / len(dishes) if dishes else 0.0


# ---------------------------------------------------------------- search
def search_restaurants(
    db: Session, user: User, *, q: str | None = None, city: str | None = None, cuisine: str | None = None,
    veg_only: bool = False, max_price: int | None = None, min_rating: float | None = None,
    max_eta_minutes: int | None = None, min_spice: int | None = None, max_spice: int | None = None,
    open_only: bool = True, safe_only: bool = True, limit: int = 8,
) -> SearchOut:
    """Find restaurants that have at least one dish matching ALL the filters.

    Dish-level filters (veg, price, spice, ETA, allergens) are applied per dish and a restaurant
    is returned only if something is left, together with its best matching dishes.
    """
    city_name = canonical_city(city) if city else user.city
    # Search from the user's own address when searching their city; otherwise from that city's centre.
    origin = user
    if city_name != user.city:
        lat, lng = city_centre(city_name)
        origin = SimpleNamespace(lat=lat, lng=lng)

    restaurants = list(db.scalars(select(Restaurant).where(Restaurant.city == city_name)))
    if open_only:
        restaurants = [r for r in restaurants if r.is_open]
    if cuisine:
        restaurants = [r for r in restaurants if cuisine.strip().lower() in r.cuisine.lower()]
    if min_rating is not None:
        restaurants = [r for r in restaurants if r.rating >= min_rating]

    ids = [r.id for r in restaurants]
    dishes_by_rest: dict[str, list[Dish]] = defaultdict(list)
    if ids:
        for d in db.scalars(select(Dish).where(Dish.restaurant_id.in_(ids))):
            dishes_by_rest[d.restaurant_id].append(d)

    qtokens = _query_tokens(q)
    hits: list[SearchHit] = []
    hidden_unsafe = 0
    limit = max(1, min(limit, 20))

    for r in restaurants:
        dishes = dishes_by_rest.get(r.id, [])
        travel = travel_minutes(_distance_km(origin, r))
        rest_tokens = _tokens(f"{r.name} {r.cuisine}")
        matching: list[Dish] = []
        for d in dishes:
            if qtokens and not qtokens <= (rest_tokens | _tokens(d.name)):
                continue
            if veg_only and d.veg_type != "veg":
                continue
            if max_price is not None and d.price > max_price:
                continue
            if min_spice is not None and d.spice_level < min_spice:
                continue
            if max_spice is not None and d.spice_level > max_spice:
                continue
            if max_eta_minutes is not None and d.prep_minutes + travel > max_eta_minutes:
                continue
            if safe_only and dish_violations(user.diet, user.allergens, d):
                hidden_unsafe += 1
                continue
            matching.append(d)
        if not matching:
            continue
        matching.sort(key=lambda d: (-d.rating, d.price))
        info = _restaurant_out(origin, r, _avg_prep(dishes))
        hits.append(SearchHit(
            **info.model_dump(), matching_dishes=len(matching),
            top_dishes=[_dish_out(user, d, travel) for d in matching[:5]],
        ))

    hits.sort(key=lambda h: (-h.rating, h.eta_minutes))
    suggestions: list[str] = []
    if not hits and q:
        names = [r.name for r in db.scalars(select(Restaurant))]
        suggestions = difflib.get_close_matches(q.strip(), names, n=3, cutoff=0.5)
    return SearchOut(
        city=city_name, total_matches=len(hits), results=hits[:limit],
        hidden_unsafe_dishes=hidden_unsafe, did_you_mean=suggestions,
    )


# ---------------------------------------------------------------- menu
def get_menu(db: Session, user: User, restaurant_id: str, *, veg_only: bool = False, safe_only: bool = False) -> MenuOut:
    r = db.get(Restaurant, restaurant_id.strip().upper())
    if r is None:
        raise CommerceError("RESTAURANT_NOT_FOUND", f"No restaurant with id {restaurant_id}", 404)
    dishes = list(db.scalars(select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id)))
    travel = travel_minutes(_distance_km(user, r))
    out = [_dish_out(user, d, travel) for d in dishes]
    if veg_only:
        out = [d for d in out if d.veg_type == "veg"]
    if safe_only:
        out = [d for d in out if d.allowed]
    return MenuOut(restaurant=_restaurant_out(user, r, _avg_prep(dishes)), dishes=out)


# ---------------------------------------------------------------- cart
def _get_cart(db: Session, user: User) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    return cart


def view_cart(db: Session, user: User) -> CartOut:
    cart = _get_cart(db, user)
    db.commit()
    return _cart_out(db, user, cart)


def _cart_out(db: Session, user: User, cart: Cart) -> CartOut:
    items = sorted(cart.items, key=lambda i: i.dish_id)
    lines = [
        CartLine(
            dish_id=i.dish_id, name=i.dish.name, veg_type=i.dish.veg_type, allergens=i.dish.allergens,
            quantity=i.quantity, unit_price=i.dish.price, line_total=i.dish.price * i.quantity,
        )
        for i in items
    ]
    subtotal = sum(line.line_total for line in lines)
    rest = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id and items else None
    eta = None
    if rest and items:
        eta = max(i.dish.prep_minutes for i in items) + travel_minutes(_distance_km(user, rest))

    warnings: list[str] = []
    over_budget = bool(items) and subtotal > user.budget
    if over_budget:
        warnings.append(f"Cart total Rs {subtotal} is above your budget of Rs {user.budget}.")
    if subtotal > HIGH_VALUE_LIMIT:
        warnings.append(f"Cart total Rs {subtotal} is above Rs {HIGH_VALUE_LIMIT}; the user must explicitly confirm this amount.")
    return CartOut(
        restaurant_id=rest.id if rest else None, restaurant_name=rest.name if rest else None,
        items=lines, item_count=sum(l.quantity for l in lines), subtotal=subtotal, eta_minutes=eta,
        budget=user.budget, over_budget=over_budget, warnings=warnings,
    )


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int = 1) -> CartOut:
    if not 1 <= quantity <= MAX_LINE_QUANTITY:
        raise CommerceError("INVALID_QUANTITY", f"Quantity must be between 1 and {MAX_LINE_QUANTITY}", 422)
    dish = db.get(Dish, dish_id.strip().upper())
    if dish is None:
        raise CommerceError("DISH_NOT_FOUND", f"No dish with id {dish_id}", 404)
    rest = db.get(Restaurant, dish.restaurant_id)

    # --- guardrails: these run on EVERY add, whoever is calling ---
    if not rest.is_open:
        raise CommerceError("RESTAURANT_CLOSED", f"{rest.name} is closed and cannot take orders right now.")
    violations = dish_violations(user.diet, user.allergens, dish)
    if violations:
        kinds = {v["kind"] for v in violations}
        code = "ALLERGEN_CONFLICT" if "allergen" in kinds else "DIET_CONFLICT"
        reasons = "; ".join(v["message"] for v in violations)
        raise CommerceError(code, f"Cannot add {dish.name}: {reasons}.")

    cart = _get_cart(db, user)
    if cart.items and cart.restaurant_id != dish.restaurant_id:
        raise CommerceError(
            "CART_RESTAURANT_MISMATCH",
            "Your cart has items from another restaurant. Clear the cart first, or order from one restaurant at a time.",
        )
    existing = next((i for i in cart.items if i.dish_id == dish.id), None)
    new_qty = (existing.quantity if existing else 0) + quantity
    if new_qty > MAX_LINE_QUANTITY:
        raise CommerceError("INVALID_QUANTITY", f"At most {MAX_LINE_QUANTITY} of one dish per order", 422)
    if existing:
        existing.quantity = new_qty
    else:
        cart.items.append(CartItem(dish_id=dish.id, quantity=quantity))
    cart.restaurant_id = dish.restaurant_id
    db.commit()
    db.refresh(cart)
    return _cart_out(db, user, cart)


def set_quantity(db: Session, user: User, dish_id: str, quantity: int) -> CartOut:
    cart = _get_cart(db, user)
    item = next((i for i in cart.items if i.dish_id == dish_id.strip().upper()), None)
    if item is None:
        raise CommerceError("ITEM_NOT_IN_CART", f"{dish_id} is not in your cart", 404)
    if quantity <= 0:
        cart.items.remove(item)
    else:
        if quantity > MAX_LINE_QUANTITY:
            raise CommerceError("INVALID_QUANTITY", f"At most {MAX_LINE_QUANTITY} of one dish per order", 422)
        item.quantity = quantity
    if not cart.items:
        cart.restaurant_id = None
    db.commit()
    db.refresh(cart)
    return _cart_out(db, user, cart)


def clear_cart(db: Session, user: User) -> CartOut:
    cart = _get_cart(db, user)
    cart.items.clear()
    cart.restaurant_id = None
    db.commit()
    db.refresh(cart)
    return _cart_out(db, user, cart)