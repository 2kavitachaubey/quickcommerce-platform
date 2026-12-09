"""Pydantic models: request validation and response shapes.

Money is Decimal in the DB but sent to the frontend as a JSON number (float) for
display; all arithmetic happens server-side on Decimals.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from .models import UserRole


# ---------------------------------------------------------------- auth
class RegisterRequest(BaseModel):
    email: EmailStr
    # bcrypt only uses the first 72 bytes, so cap it explicitly.
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=120)
    role: Literal["customer", "vendor"] = "customer"  # admins are never self-registered
    store_name: str | None = Field(default=None, min_length=2, max_length=150)

    @model_validator(mode="after")
    def vendor_needs_store_name(self):
        if self.role == "vendor" and not self.store_name:
            raise ValueError("store_name is required when registering as a vendor")
        return self


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: UserRole


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------------------------------------------------------------- price comparison
class PlatformOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str


class PlatformPriceOut(BaseModel):
    platform: str
    platform_slug: str
    platform_product_name: str
    price: float
    mrp: float | None
    discount_percent: float | None
    in_stock: bool
    delivery_eta_minutes: int | None
    product_url: str | None
    last_updated: datetime
    is_lowest: bool


class ComparisonResultOut(BaseModel):
    id: int
    name: str
    brand: str | None
    quantity_label: str | None
    image_url: str | None
    category: str | None
    prices: list[PlatformPriceOut]
    lowest_price: float | None  # among in-stock platforms
    lowest_platform: str | None
    savings: float | None  # most expensive in-stock price minus cheapest
