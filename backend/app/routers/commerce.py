from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import commerce
from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas_commerce import AddToCartIn, CartOut, MenuOut, SearchOut, SetQuantityIn

router = APIRouter(prefix="/api", tags=["commerce"])


@router.get("/restaurants", response_model=SearchOut)
def search_restaurants(
    q: str | None = Query(None, description="Dish or restaurant words, e.g. 'paneer biryani'"),
    city: str | None = None,
    cuisine: str | None = None,
    veg: bool = Query(False, description="Only vegetarian dishes count as a match"),
    max_price: int | None = Query(None, ge=1),
    min_rating: float | None = Query(None, ge=0, le=5),
    max_eta: int | None = Query(None, ge=1, description="Delivery minutes: prep + travel"),
    min_spice: int | None = Query(None, ge=0, le=5),
    max_spice: int | None = Query(None, ge=0, le=5),
    open_only: bool = True,
    safe_only: bool = Query(True, description="Hide dishes that break your diet or allergens"),
    limit: int = Query(8, ge=1, le=20),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return commerce.search_restaurants(
        db, user, q=q, city=city, cuisine=cuisine, veg_only=veg, max_price=max_price, min_rating=min_rating,
        max_eta_minutes=max_eta, min_spice=min_spice, max_spice=max_spice, open_only=open_only,
        safe_only=safe_only, limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
def get_menu(
    restaurant_id: str,
    veg: bool = False,
    safe_only: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return commerce.get_menu(db, user, restaurant_id, veg_only=veg, safe_only=safe_only)


@router.get("/cart", response_model=CartOut)
def view_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return commerce.view_cart(db, user)


@router.post("/cart/items", response_model=CartOut)
def add_to_cart(body: AddToCartIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return commerce.add_to_cart(db, user, body.dish_id, body.quantity)


@router.patch("/cart/items/{dish_id}", response_model=CartOut)
def set_quantity(dish_id: str, body: SetQuantityIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return commerce.set_quantity(db, user, dish_id, body.quantity)


@router.delete("/cart", response_model=CartOut)
def clear_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return commerce.clear_cart(db, user)