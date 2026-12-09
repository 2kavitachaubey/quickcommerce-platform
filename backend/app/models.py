"""Database schema.

Two domains share one database:

1. Marketplace (Task 2):  users -> vendors -> products (+ inventory, categories)
   orders -> vendor_orders -> order_items, payments, commissions
   A customer's checkout creates ONE order, split into one vendor_order per vendor
   (vendor-wise order splitting). Each vendor_order gets one commission row that
   records the platform's cut and the vendor's payout (settlement).

2. Price comparison (Task 1):  platforms, catalog_products, product_prices
   catalog_products is the canonical "Amul Milk 500ml"; product_prices holds the
   latest price of that item on each platform (Blinkit, Zepto, ...).

Money is stored as NUMERIC (Decimal), never float, to avoid rounding errors.
"""
import enum
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _enum(e: type[enum.Enum]) -> SAEnum:
    # Stored as VARCHAR + CHECK constraint, so it works on both SQLite and Postgres
    # and adding a new value doesn't need an ALTER TYPE migration.
    return SAEnum(e, native_enum=False, length=20, values_callable=lambda x: [m.value for m in x])


Money = Numeric(12, 2)


# ---------------------------------------------------------------- enums
class UserRole(str, enum.Enum):
    customer = "customer"
    vendor = "vendor"
    admin = "admin"


class VendorStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class OrderStatus(str, enum.Enum):
    pending = "pending"      # created, awaiting payment
    paid = "paid"
    cancelled = "cancelled"


class VendorOrderStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    packed = "packed"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"


class PaymentStatus(str, enum.Enum):
    pending = "pending"
    success = "success"
    failed = "failed"
    refunded = "refunded"


class SettlementStatus(str, enum.Enum):
    pending = "pending"
    settled = "settled"


# ---------------------------------------------------------------- users & vendors
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[UserRole] = mapped_column(_enum(UserRole), default=UserRole.customer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    vendor: Mapped["Vendor | None"] = relationship(back_populates="user", uselist=False)
    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Vendor(Base):
    __tablename__ = "vendors"
    __table_args__ = (
        CheckConstraint("commission_rate >= 0 AND commission_rate <= 100", name="ck_vendor_commission_rate"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    store_name: Mapped[str] = mapped_column(String(150), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[VendorStatus] = mapped_column(_enum(VendorStatus), default=VendorStatus.pending, index=True)
    # Percentage the platform keeps from each sale, e.g. 10.00 = 10 %
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("10.00"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="vendor")
    products: Mapped[list["Product"]] = relationship(back_populates="vendor")


# ---------------------------------------------------------------- catalogue
class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)


class Product(Base):
    """A product sold by a vendor on OUR marketplace."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price > 0", name="ck_product_price_positive"),
        CheckConstraint("mrp IS NULL OR mrp >= price", name="ck_product_mrp_gte_price"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Money)
    mrp: Mapped[Decimal | None] = mapped_column(Money)
    image_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)  # soft delete / admin takedown
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    vendor: Mapped[Vendor] = relationship(back_populates="products")
    category: Mapped[Category | None] = relationship()
    inventory: Mapped["Inventory | None"] = relationship(
        back_populates="product", uselist=False, cascade="all, delete-orphan"
    )


class Inventory(Base):
    """Stock is its own table so stock updates (very frequent) don't touch product rows,
    and so it can later grow per-warehouse rows without changing `products`."""

    __tablename__ = "inventory"
    __table_args__ = (CheckConstraint("quantity >= 0", name="ck_inventory_non_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), unique=True)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=5)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    product: Mapped[Product] = relationship(back_populates="inventory")


# ---------------------------------------------------------------- orders & money
class Order(Base):
    """What the customer sees: one checkout = one order."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    total_amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[OrderStatus] = mapped_column(_enum(OrderStatus), default=OrderStatus.pending)
    shipping_address: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    customer: Mapped[User] = relationship(back_populates="orders")
    vendor_orders: Mapped[list["VendorOrder"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    payments: Mapped[list["Payment"]] = relationship(back_populates="order")


class VendorOrder(Base):
    """The slice of an order that one vendor must fulfil (vendor-wise order splitting).
    Each vendor updates the status of only their own slice."""

    __tablename__ = "vendor_orders"
    __table_args__ = (UniqueConstraint("order_id", "vendor_id", name="uq_vendor_order"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    subtotal: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[VendorOrderStatus] = mapped_column(_enum(VendorOrderStatus), default=VendorOrderStatus.pending)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    order: Mapped[Order] = relationship(back_populates="vendor_orders")
    vendor: Mapped[Vendor] = relationship()
    items: Mapped[list["OrderItem"]] = relationship(back_populates="vendor_order", cascade="all, delete-orphan")
    commission: Mapped["Commission | None"] = relationship(back_populates="vendor_order", uselist=False)


class OrderItem(Base):
    """Name and price are copied at purchase time, so later product edits
    (or deletes) never change what a past order says."""

    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_order_item_qty_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_order_id: Mapped[int] = mapped_column(ForeignKey("vendor_orders.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
    product_name: Mapped[str] = mapped_column(String(200))
    unit_price: Mapped[Decimal] = mapped_column(Money)
    quantity: Mapped[int] = mapped_column(Integer)
    line_total: Mapped[Decimal] = mapped_column(Money)

    vendor_order: Mapped[VendorOrder] = relationship(back_populates="items")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    method: Mapped[str] = mapped_column(String(30))  # upi, card, cod, ...
    status: Mapped[PaymentStatus] = mapped_column(_enum(PaymentStatus), default=PaymentStatus.pending)
    provider_ref: Mapped[str | None] = mapped_column(String(100))  # e.g. Razorpay payment id
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    order: Mapped[Order] = relationship(back_populates="payments")


class Commission(Base):
    """Platform cut + vendor payout for one vendor_order.
    commission_amount = gross_amount * rate / 100 ; vendor_payout = gross_amount - commission_amount.
    The rate is copied from the vendor at order time, so changing a vendor's rate
    later does not rewrite history."""

    __tablename__ = "commissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_order_id: Mapped[int] = mapped_column(ForeignKey("vendor_orders.id", ondelete="CASCADE"), unique=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    gross_amount: Mapped[Decimal] = mapped_column(Money)
    rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    commission_amount: Mapped[Decimal] = mapped_column(Money)
    vendor_payout: Mapped[Decimal] = mapped_column(Money)
    settlement_status: Mapped[SettlementStatus] = mapped_column(
        _enum(SettlementStatus), default=SettlementStatus.pending, index=True
    )
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    vendor_order: Mapped[VendorOrder] = relationship(back_populates="commission")


# ---------------------------------------------------------------- price comparison
class Platform(Base):
    """An external quick-commerce app: Blinkit, Zepto, Instamart ..."""

    __tablename__ = "platforms"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    slug: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    base_url: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)  # switch off a broken scraper


class CatalogProduct(Base):
    """Canonical product used to match the same item across platforms.
    `match_key` (brand + core name + normalised quantity) is how a scraped
    "Amul Taaza Toned Milk 500 ml" and "Amul Milk (500ml)" end up on one row."""

    __tablename__ = "catalog_products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    brand: Mapped[str | None] = mapped_column(String(100), index=True)
    quantity_label: Mapped[str | None] = mapped_column(String(50))  # "500 ml", "1 kg"
    match_key: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    image_url: Mapped[str | None] = mapped_column(String(500))

    category: Mapped[Category | None] = relationship()
    prices: Mapped[list["ProductPrice"]] = relationship(back_populates="catalog_product", cascade="all, delete-orphan")


class ProductPrice(Base):
    """Latest observed price of a catalog product on one platform (upserted by the scraper)."""

    __tablename__ = "product_prices"
    __table_args__ = (
        UniqueConstraint("catalog_product_id", "platform_id", name="uq_price_product_platform"),
        CheckConstraint("price > 0", name="ck_price_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    catalog_product_id: Mapped[int] = mapped_column(ForeignKey("catalog_products.id", ondelete="CASCADE"), index=True)
    platform_id: Mapped[int] = mapped_column(ForeignKey("platforms.id", ondelete="CASCADE"), index=True)
    platform_sku: Mapped[str | None] = mapped_column(String(100))  # the platform's own product id
    platform_product_name: Mapped[str] = mapped_column(String(255))  # name exactly as the platform shows it
    price: Mapped[Decimal] = mapped_column(Money)
    mrp: Mapped[Decimal | None] = mapped_column(Money)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True)
    delivery_eta_minutes: Mapped[int | None] = mapped_column(Integer)  # "delivery time is part of the price"
    product_url: Mapped[str | None] = mapped_column(String(500))
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    catalog_product: Mapped[CatalogProduct] = relationship(back_populates="prices")
    platform: Mapped[Platform] = relationship()

    @property
    def discount_percent(self) -> float | None:
        if self.mrp and self.mrp > self.price:
            return round(float((self.mrp - self.price) / self.mrp * 100), 1)
        return None
