from datetime import datetime

from pydantic import BaseModel, Field

from .schemas_commerce import CartLine


class PreviewIn(BaseModel):
    max_total: int | None = Field(
        default=None, ge=1,
        description="The user's spending limit for THIS order, if they stated one. The server refuses to preview a bigger cart.",
    )


class PlaceIn(BaseModel):
    confirmation_id: str = Field(min_length=1, description="The id returned by preview_order")
    confirm_high_value: bool = Field(
        default=False,
        description="Only set after the user explicitly approved an order total above Rs 2000",
    )


class PreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]
    item_count: int
    total: int
    eta_minutes: int
    delivery_address: str
    budget: int
    within_budget: bool
    requires_high_value_confirmation: bool
    warnings: list[str]
    next_step: str


class OrderLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class StatusEvent(BaseModel):
    status: str
    at: datetime


class OrderOut(BaseModel):
    id: str
    status: str
    restaurant_id: str
    restaurant_name: str
    items: list[OrderLine]
    total: int
    delivery_address: str
    placed_at: datetime
    eta_minutes: int
    minutes_elapsed: int
    minutes_remaining: int
    can_cancel: bool
    history: list[StatusEvent]