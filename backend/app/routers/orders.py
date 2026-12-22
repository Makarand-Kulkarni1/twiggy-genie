from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import orders
from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas_orders import OrderOut, PlaceIn, PreviewIn, PreviewOut

router = APIRouter(prefix="/api", tags=["orders"])


@router.post("/orders/preview", response_model=PreviewOut)
def preview_order(body: PreviewIn | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return orders.preview_order(db, user, max_total=body.max_total if body else None)


@router.post("/orders", response_model=OrderOut, status_code=201)
def place_order(body: PlaceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return orders.place_order(db, user, body.confirmation_id, confirm_high_value=body.confirm_high_value)


@router.get("/orders", response_model=list[OrderOut])
def list_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return orders.list_orders(db, user)


@router.get("/orders/{order_id}", response_model=OrderOut)
def track_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return orders.track_order(db, user, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return orders.cancel_order(db, user, order_id)