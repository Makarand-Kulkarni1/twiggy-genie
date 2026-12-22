from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import get_current_user
from ..geo import city_centre
from ..models import User
from ..schemas import LoginIn, ProfileIn, ProfilePatch, SignupIn, TokenOut, UserOut
from ..security import create_token, hash_password, verify_password

router = APIRouter(prefix="/api", tags=["auth"])


def _user_out(u: User) -> UserOut:
    return UserOut(
        id=u.id, email=u.email, name=u.name, diet=u.diet, allergens=u.allergens,
        city=u.city, address=u.address_text, budget=u.budget,
    )


@router.post("/auth/signup", status_code=status.HTTP_201_CREATED)
def signup(body: SignupIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    lat, lng = city_centre(body.city)
    user = User(
        email=email, password_hash=hash_password(body.password), name=body.name,
        diet=body.diet, allergens=body.allergens, city=body.city,
        address_text=body.address, lat=lat, lng=lng, budget=body.budget,
    )
    db.add(user)
    db.commit()
    return {"token": create_token(user.id), "user": _user_out(user)}


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    # Same error for unknown email and wrong password: don't reveal which accounts exist.
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return {"token": create_token(user.id), "user": _user_out(user)}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return _user_out(user)


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfilePatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        user.name = data["name"]
    if data.get("diet") is not None:
        user.diet = data["diet"]
    if data.get("allergens") is not None:
        user.allergens = data["allergens"]
    if data.get("address") is not None:
        user.address_text = data["address"]
    if data.get("budget") is not None:
        user.budget = data["budget"]
    if data.get("city") is not None:
        user.city = data["city"]
        user.lat, user.lng = city_centre(user.city)
    db.commit()
    return _user_out(user)


@router.post("/eval/token", response_model=TokenOut)
def eval_token(body: ProfileIn, db: Session = Depends(get_db)):
    """Required by the graders: create a fresh user from a profile and return a bearer token
    that also works on the MCP endpoint. The user has no password, so it can never log in."""
    lat, lng = city_centre(body.city)
    user = User(
        email=None, password_hash=None, name="eval-user", diet=body.diet,
        allergens=body.allergens, city=body.city, address_text=body.address,
        lat=lat, lng=lng, budget=body.budget, is_eval=True,
    )
    db.add(user)
    db.commit()
    return {"token": create_token(user.id, hours=settings.eval_token_hours)}