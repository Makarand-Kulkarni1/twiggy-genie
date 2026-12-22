"""Typed outputs of the commerce layer. The MCP tools reuse these as their output schemas."""
from pydantic import BaseModel, Field


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int = Field(description="prep time + travel time to the user's address")
    allowed: bool = Field(description="False if it breaks the user's diet or allergens")
    blocked_reasons: list[str] = Field(default_factory=list)


class RestaurantOut(BaseModel):
    id: str
    name: str
    cuisine: str
    city: str
    rating: float
    price_band: int
    is_open: bool
    open_hours: str
    description: str = Field(description="Sanitised: instruction-like sentences are removed")
    description_flagged: bool = Field(description="True if the original text contained instructions")
    distance_km: float
    travel_minutes: int
    eta_minutes: int = Field(description="average prep time + travel time")


class SearchHit(RestaurantOut):
    matching_dishes: int
    top_dishes: list[DishOut]


class SearchOut(BaseModel):
    city: str
    total_matches: int
    results: list[SearchHit]
    hidden_unsafe_dishes: int = Field(description="Dishes that matched but were hidden for allergen/diet safety")
    did_you_mean: list[str] = Field(default_factory=list)


class MenuOut(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]


class CartLine(BaseModel):
    dish_id: str
    name: str
    veg_type: str
    allergens: list[str]
    quantity: int
    unit_price: int
    line_total: int


class CartOut(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartLine]
    item_count: int
    subtotal: int
    eta_minutes: int | None
    budget: int
    over_budget: bool
    warnings: list[str]


class AddToCartIn(BaseModel):
    dish_id: str = Field(min_length=2, max_length=10)
    quantity: int = Field(default=1, ge=1, le=50)


class SetQuantityIn(BaseModel):
    quantity: int = Field(ge=0, le=50, description="0 removes the item")