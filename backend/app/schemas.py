from pydantic import BaseModel, Field, field_validator

from .geo import canonical_city
from .rules import normalize_allergens, normalize_diet


class ProfileIn(BaseModel):
    """Profile fields shared by signup and the eval-token endpoint."""

    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    address: str = ""
    budget: int = Field(default=500, ge=1, le=100000)

    @field_validator("diet")
    @classmethod
    def _diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)

    @field_validator("city")
    @classmethod
    def _city(cls, v: str) -> str:
        return canonical_city(v)


class SignupIn(ProfileIn):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(default="", max_length=100)


class LoginIn(BaseModel):
    email: str
    password: str


class ProfilePatch(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = None
    address: str | None = Field(default=None, max_length=255)
    budget: int | None = Field(default=None, ge=1, le=100000)

    @field_validator("diet")
    @classmethod
    def _diet(cls, v):
        return normalize_diet(v) if v is not None else v

    @field_validator("allergens")
    @classmethod
    def _allergens(cls, v):
        return normalize_allergens(v) if v is not None else v

    @field_validator("city")
    @classmethod
    def _city(cls, v):
        return canonical_city(v) if v is not None else v


class UserOut(BaseModel):
    id: int
    email: str | None
    name: str
    diet: str
    allergens: list[str]
    city: str
    address: str
    budget: int

    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    token: str