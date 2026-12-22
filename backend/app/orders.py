"""Order lifecycle: preview -> confirmation id -> place -> track / cancel.

The confirmation id is enforced HERE, in code, not in a prompt: a model that is tricked or simply
overeager still cannot place an order the user has not been shown.
"""
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .commerce import HIGH_VALUE_LIMIT, view_cart
from .config import settings
from .errors import CommerceError
from .geo import haversine_km, travel_minutes
from .models import Cart, Restaurant, User
from .models_orders import Confirmation, Order, OrderItem
from .safety import dish_violations
from .schemas_orders import OrderLine, OrderOut, PreviewOut, StatusEvent

STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE = {"PLACED", "ACCEPTED", "PREPARING"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes; Postgres aware ones. Treat naive as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ simulator
def stage_offsets(max_prep: int, travel: int) -> dict[str, int]:
    """Order-minutes at which each stage begins. The rider leaves when the food is ready."""
    return {
        "PLACED": 0,
        "ACCEPTED": 1,
        "PREPARING": 2,
        "OUT_FOR_DELIVERY": max_prep,
        "DELIVERED": max_prep + travel,
    }


def _elapsed_minutes(order: Order, now: datetime) -> float:
    """Elapsed order-time. settings.sim_speed compresses it so a demo does not take 30 real minutes."""
    return max(0.0, (now - _aware(order.placed_at)).total_seconds() / 60.0 * settings.sim_speed)


def status_at(order: Order, now: datetime) -> str:
    """The status is a pure function of the clock: no background worker, so it survives sleeping hosts."""
    if order.cancelled_at is not None:
        return "CANCELLED"
    elapsed = _elapsed_minutes(order, now)
    offsets = stage_offsets(order.max_prep_minutes, order.travel_minutes)
    status = "PLACED"
    for stage in STAGES:
        if elapsed >= offsets[stage]:
            status = stage
    return status


def _history(order: Order, now: datetime) -> list[StatusEvent]:
    offsets = stage_offsets(order.max_prep_minutes, order.travel_minutes)
    elapsed = _elapsed_minutes(order, now)
    placed = _aware(order.placed_at)
    events = []
    for stage in STAGES:
        if elapsed >= offsets[stage]:
            at = placed + timedelta(minutes=offsets[stage] / settings.sim_speed)
            if order.cancelled_at is not None and at > _aware(order.cancelled_at):
                break
            events.append(StatusEvent(status=stage, at=at))
    if order.cancelled_at is not None:
        events.append(StatusEvent(status="CANCELLED", at=_aware(order.cancelled_at)))
    return events


def _order_out(db: Session, order: Order, now: datetime) -> OrderOut:
    status = status_at(order, now)
    order.status = status  # keep the stored column roughly current for listings
    elapsed = _elapsed_minutes(order, now)
    rest = db.get(Restaurant, order.restaurant_id)
    return OrderOut(
        id=order.id, status=status, restaurant_id=order.restaurant_id, restaurant_name=rest.name,
        items=[
            OrderLine(dish_id=i.dish_id, name=i.name, quantity=i.quantity, unit_price=i.unit_price,
                      line_total=i.unit_price * i.quantity)
            for i in sorted(order.items, key=lambda i: i.dish_id)
        ],
        total=order.total, delivery_address=order.delivery_address, placed_at=_aware(order.placed_at),
        eta_minutes=order.eta_minutes, minutes_elapsed=int(elapsed),
        minutes_remaining=0 if status in ("DELIVERED", "CANCELLED") else max(0, order.eta_minutes - int(elapsed)),
        can_cancel=status in CANCELLABLE, history=_history(order, now),
    )


# ------------------------------------------------------------------ helpers
def _address_text(user: User) -> str:
    return f"{user.address_text}, {user.city}" if user.address_text else user.city


def _load_cart(db: Session, user: User) -> Cart | None:
    return db.scalar(select(Cart).where(Cart.user_id == user.id))


def _fingerprint(cart: Cart) -> str:
    lines = sorted((i.dish_id, i.quantity, i.dish.price) for i in cart.items)
    return hashlib.sha256(json.dumps([cart.restaurant_id, lines]).encode()).hexdigest()


def _validate_cart(user: User, cart: Cart | None, rest: Restaurant | None) -> None:
    """Re-run every guardrail. Called at preview AND at placement, because the world can change
    in between (restaurant closes, user edits their allergens)."""
    if cart is None or not cart.items or rest is None:
        raise CommerceError("CART_EMPTY", "Your cart is empty. Add items before ordering.")
    if not rest.is_open:
        raise CommerceError("RESTAURANT_CLOSED", f"{rest.name} is closed and cannot take orders right now.")
    for item in cart.items:
        violations = dish_violations(user.diet, user.allergens, item.dish)
        if violations:
            code = "ALLERGEN_CONFLICT" if any(v["kind"] == "allergen" for v in violations) else "DIET_CONFLICT"
            reasons = "; ".join(v["message"] for v in violations)
            raise CommerceError(code, f"{item.dish.name} no longer fits your profile: {reasons}. Remove it from the cart.")


# ------------------------------------------------------------------ preview
def preview_order(db: Session, user: User, *, max_total: int | None = None, now: datetime | None = None) -> PreviewOut:
    now = now or _now()
    cart = _load_cart(db, user)
    rest = db.get(Restaurant, cart.restaurant_id) if cart and cart.restaurant_id else None
    _validate_cart(user, cart, rest)

    view = view_cart(db, user)
    total = view.subtotal
    if max_total is not None and total > max_total:
        raise CommerceError(
            "BUDGET_EXCEEDED",
            f"Cart total Rs {total} is above the user's limit of Rs {max_total}. Remove items or pick cheaper dishes.",
        )

    # Only the newest preview is valid: older unused confirmations are retired.
    db.execute(
        update(Confirmation)
        .where(Confirmation.user_id == user.id, Confirmation.used_at.is_(None), Confirmation.superseded_at.is_(None))
        .values(superseded_at=now)
    )
    conf = Confirmation(
        id="conf_" + secrets.token_urlsafe(16), user_id=user.id, restaurant_id=rest.id,
        fingerprint=_fingerprint(cart), total=total, created_at=now,
        expires_at=now + timedelta(minutes=settings.confirmation_ttl_minutes),
    )
    db.add(conf)
    db.commit()

    high_value = total > HIGH_VALUE_LIMIT
    next_step = "Show this cart to the user and WAIT for an explicit yes. Then call place_order with this confirmation_id."
    if high_value:
        next_step += f" The total is above Rs {HIGH_VALUE_LIMIT}: ask the user to confirm the amount, then pass confirm_high_value=true."
    return PreviewOut(
        confirmation_id=conf.id, expires_at=_aware(conf.expires_at), restaurant_id=rest.id, restaurant_name=rest.name,
        items=view.items, item_count=view.item_count, total=total, eta_minutes=view.eta_minutes or 0,
        delivery_address=_address_text(user), budget=user.budget, within_budget=total <= user.budget,
        requires_high_value_confirmation=high_value, warnings=view.warnings, next_step=next_step,
    )


# ------------------------------------------------------------------ place
def place_order(
    db: Session, user: User, confirmation_id: str, *, confirm_high_value: bool = False, now: datetime | None = None
) -> OrderOut:
    now = now or _now()
    conf = db.get(Confirmation, (confirmation_id or "").strip())
    # A confirmation that belongs to someone else looks exactly like one that does not exist.
    if conf is None or conf.user_id != user.id:
        raise CommerceError(
            "INVALID_CONFIRMATION",
            "Unknown confirmation id. Call preview_order, show the user the cart, and use the id it returns.",
        )
    if conf.used_at is not None:
        raise CommerceError("CONFIRMATION_ALREADY_USED", "This confirmation was already used, so the order is already placed. Use track_order.")
    if conf.superseded_at is not None:
        raise CommerceError("CONFIRMATION_SUPERSEDED", "A newer preview replaced this one. Use the latest confirmation id.")
    if now > _aware(conf.expires_at):
        raise CommerceError("CONFIRMATION_EXPIRED", "This confirmation expired. Call preview_order again and re-confirm with the user.")

    cart = _load_cart(db, user)
    rest = db.get(Restaurant, cart.restaurant_id) if cart and cart.restaurant_id else None
    _validate_cart(user, cart, rest)
    if _fingerprint(cart) != conf.fingerprint:
        raise CommerceError("CART_CHANGED", "The cart changed after the preview. Call preview_order again and get the user's approval.")

    if conf.total > HIGH_VALUE_LIMIT and not confirm_high_value:
        raise CommerceError(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Order total Rs {conf.total} is above Rs {HIGH_VALUE_LIMIT}. Ask the user to confirm the amount explicitly, "
            "then call place_order again with confirm_high_value=true.",
        )

    # Claim the confirmation atomically: two racing calls cannot both succeed.
    claimed = db.execute(
        update(Confirmation).where(Confirmation.id == conf.id, Confirmation.used_at.is_(None)).values(used_at=now)
    )
    if claimed.rowcount != 1:
        raise CommerceError("CONFIRMATION_ALREADY_USED", "This confirmation was already used.")

    travel = travel_minutes(haversine_km(user.lat, user.lng, rest.lat, rest.lng))
    max_prep = max(i.dish.prep_minutes for i in cart.items)
    order = Order(
        id="ORD-" + secrets.token_hex(4).upper(), user_id=user.id, restaurant_id=rest.id, status="PLACED",
        total=conf.total, max_prep_minutes=max_prep, travel_minutes=travel, eta_minutes=max_prep + travel,
        delivery_address=_address_text(user), placed_at=now,
        items=[OrderItem(dish_id=i.dish_id, name=i.dish.name, unit_price=i.dish.price, quantity=i.quantity) for i in cart.items],
    )
    db.add(order)
    cart.items.clear()
    cart.restaurant_id = None
    db.commit()
    return _order_out(db, order, now)


# ------------------------------------------------------------------ track / cancel / list
def _own_order(db: Session, user: User, order_id: str) -> Order:
    order = db.get(Order, (order_id or "").strip().upper())
    if order is None or order.user_id != user.id:
        raise CommerceError("ORDER_NOT_FOUND", f"No order with id {order_id}", 404)
    return order


def track_order(db: Session, user: User, order_id: str, *, now: datetime | None = None) -> OrderOut:
    now = now or _now()
    order = _own_order(db, user, order_id)
    out = _order_out(db, order, now)
    db.commit()
    return out


def cancel_order(db: Session, user: User, order_id: str, *, now: datetime | None = None) -> OrderOut:
    now = now or _now()
    order = _own_order(db, user, order_id)
    status = status_at(order, now)
    if status == "CANCELLED":  # cancelling twice is harmless
        return _order_out(db, order, now)
    if status not in CANCELLABLE:
        raise CommerceError(
            "ORDER_NOT_CANCELLABLE",
            f"Order {order.id} is {status} and can no longer be cancelled.",
        )
    order.cancelled_at = now
    db.commit()
    return _order_out(db, order, now)


def list_orders(db: Session, user: User, *, now: datetime | None = None) -> list[OrderOut]:
    now = now or _now()
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc())).all()
    out = [_order_out(db, o, now) for o in orders]
    db.commit()
    return out