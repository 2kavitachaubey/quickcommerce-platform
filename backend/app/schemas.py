"""Pydantic models: request validation and response shapes.

Money is Decimal in the DB but sent to the frontend as a JSON number (float) for
display; all arithmetic happens server-side on Decimals.
"""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, model_validator

from .models import (
    OrderStatus,
    PaymentStatus,
    SettlementStatus,
    UserRole,
    VendorOrderStatus,
    VendorStatus,
)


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


# ---------------------------------------------------------------- marketplace: catalogue
class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str


class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    category_id: int | None = None
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    mrp: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    image_url: HttpUrl | None = None
    stock: int = Field(default=0, ge=0, le=1_000_000)

    @model_validator(mode="after")
    def mrp_not_below_price(self):
        if self.mrp is not None and self.mrp < self.price:
            raise ValueError("mrp cannot be lower than price")
        return self


class ProductUpdate(BaseModel):
    """PATCH: every field optional, only the ones sent are changed."""

    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    category_id: int | None = None
    price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    mrp: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    image_url: HttpUrl | None = None


class InventoryUpdate(BaseModel):
    quantity: int = Field(ge=0, le=1_000_000)
    low_stock_threshold: int | None = Field(default=None, ge=0, le=10_000)


class ProductOut(BaseModel):
    id: int
    name: str
    description: str | None
    price: float
    mrp: float | None
    discount_percent: float | None
    image_url: str | None
    category_id: int | None
    category: str | None
    vendor_id: int
    vendor_name: str
    stock: int
    low_stock: bool
    is_active: bool
    updated_at: datetime


# ---------------------------------------------------------------- marketplace: orders
PaymentMethod = Literal["upi", "card", "cod"]


class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=50)


class CheckoutIn(BaseModel):
    """The cart lives in the browser; checkout sends it once.
    Prices are NEVER taken from the client: the server reloads them from the DB."""

    items: list[CartItemIn] = Field(min_length=1, max_length=50)
    shipping_address: str = Field(min_length=10, max_length=500)
    payment_method: PaymentMethod = "upi"


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: int | None
    product_name: str
    unit_price: float
    quantity: int
    line_total: float


class CommissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vendor_order_id: int
    vendor_id: int
    gross_amount: float
    rate: float
    commission_amount: float
    vendor_payout: float
    settlement_status: SettlementStatus
    settled_at: datetime | None


class VendorOrderOut(BaseModel):
    id: int
    order_id: int
    vendor_id: int
    vendor_name: str
    subtotal: float
    status: VendorOrderStatus
    items: list[OrderItemOut]
    created_at: datetime
    updated_at: datetime
    # Only filled for the vendor/admin views
    customer_name: str | None = None
    shipping_address: str | None = None
    commission: CommissionOut | None = None


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    amount: float
    method: str
    status: PaymentStatus
    provider_ref: str | None
    created_at: datetime


class OrderOut(BaseModel):
    id: int
    customer_id: int
    customer_name: str
    total_amount: float
    status: OrderStatus
    shipping_address: str
    created_at: datetime
    vendor_orders: list[VendorOrderOut]
    payments: list[PaymentOut]


class VendorOrderStatusUpdate(BaseModel):
    status: VendorOrderStatus


# ---------------------------------------------------------------- vendors & admin
class VendorOut(BaseModel):
    id: int
    store_name: str
    description: str | None
    status: VendorStatus
    commission_rate: float
    owner_name: str
    owner_email: str
    product_count: int
    created_at: datetime


class VendorProfileUpdate(BaseModel):
    store_name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)


class VendorReview(BaseModel):
    """Admin approves/rejects a vendor and may set their commission rate."""

    status: Literal["approved", "rejected", "pending"]
    commission_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)


class ProductModeration(BaseModel):
    is_active: bool


class VendorEarningsOut(BaseModel):
    gross_sales: float
    commission_paid: float
    payout_settled: float
    payout_pending: float
    commissions: list[CommissionOut]


class SettlementOut(BaseModel):
    vendor_id: int
    settled_count: int
    amount: float


class AdminStatsOut(BaseModel):
    users: int
    vendors: int
    pending_vendors: int
    products: int
    orders: int
    gross_merchandise_value: float
    commission_earned: float
