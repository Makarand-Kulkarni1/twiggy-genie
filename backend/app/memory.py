"""Preference memory (G2): a short, factual summary of what the user ordered before.

It is computed from real past orders on every conversation, so there is nothing to keep in sync, and
it is passed to the model as a HINT for suggestions, never as an instruction to order anything.
"""
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Restaurant, User
from .models_orders import Order, OrderItem


def preference_summary(db: Session, user: User) -> str:
    orders = db.scalars(
        select(Order).where(Order.user_id == user.id, Order.cancelled_at.is_(None)).order_by(Order.placed_at.desc())
    ).all()
    if not orders:
        return ""
    dishes: Counter = Counter()
    for o in orders:
        for i in db.scalars(select(OrderItem).where(OrderItem.order_id == o.id)):
            dishes[i.name] += i.quantity
    rest_ids = [o.restaurant_id for o in orders]
    cuisines = Counter(db.get(Restaurant, rid).cuisine for rid in rest_ids)
    usual_id, usual_count = Counter(rest_ids).most_common(1)[0]
    usual = db.get(Restaurant, usual_id)
    avg = round(sum(o.total for o in orders) / len(orders))
    lines = [
        f"- {len(orders)} past order(s); average total about Rs {avg}",
        "- Most ordered dishes: " + ", ".join(f"{n} (x{q})" for n, q in dishes.most_common(3)),
        "- Favourite cuisines: " + ", ".join(c for c, _ in cuisines.most_common(2)),
    ]
    if usual_count > 1:
        lines.append(f"- Usual restaurant: {usual.name} ({usual.id})")
    return "\n".join(lines)