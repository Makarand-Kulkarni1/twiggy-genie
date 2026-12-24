import asyncio
import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .. import orders
from ..db import SessionLocal, get_db
from ..deps import get_current_user
from ..errors import CommerceError
from ..models import User
from ..schemas_orders import OrderOut, PlaceIn, PreviewIn, PreviewOut

router = APIRouter(prefix="/api", tags=["orders"])

FINAL_STATUSES = {"DELIVERED", "CANCELLED"}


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


@router.get("/orders/{order_id}/stream")
async def stream_order(order_id: str, user: User = Depends(get_current_user)):
    """Live tracking (G3): Server-Sent Events that push the order whenever its status or ETA changes,
    and end once it is DELIVERED or CANCELLED. The status itself is a pure function of the clock, so
    this needs no background worker: we just look at it once a second."""
    user_id = user.id

    async def events():
        last = None
        while True:
            with SessionLocal() as db:
                try:
                    out = orders.track_order(db, db.get(User, user_id), order_id)
                except CommerceError as e:
                    yield f"data: {json.dumps({'type': 'error', 'message': e.message})}\n\n"
                    return
            key = (out.status, out.minutes_remaining)
            if key != last:
                last = key
                yield f"data: {json.dumps({'type': 'order', 'order': out.model_dump(mode='json')})}\n\n"
            if out.status in FINAL_STATUSES:
                return
            await asyncio.sleep(1.0)

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )