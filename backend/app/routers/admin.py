"""Task 2 - admin panel: vendors (approve/reject), products, categories, orders,
commissions and settlement. Every route requires the admin role."""
import re
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import (
    Category,
    Commission,
    Order,
    OrderStatus,
    Product,
    SettlementStatus,
    User,
    UserRole,
    Vendor,
    VendorOrder,
    VendorOrderStatus,
    VendorStatus,
)
from ..orders_service import order_query, settle_vendor
from ..schemas import (
    AdminStatsOut,
    CategoryIn,
    CategoryOut,
    CommissionOut,
    OrderOut,
    ProductModeration,
    ProductOut,
    SettlementOut,
    VendorOut,
    VendorReview,
)
from ..security import require_roles
from ..serializers import order_out, product_out, vendor_out
from .catalog import product_query

router = APIRouter(
    prefix="/api/admin", tags=["Admin"], dependencies=[Depends(require_roles(UserRole.admin))]
)


def _product_counts(db: Session) -> dict[int, int]:
    return dict(db.execute(select(Product.vendor_id, func.count()).group_by(Product.vendor_id)).all())


# ---------------------------------------------------------------- dashboard
@router.get("/stats", response_model=AdminStatsOut)
def stats(db: Session = Depends(get_db)):
    def count(model, *where) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    gmv = db.scalar(
        select(func.coalesce(func.sum(VendorOrder.subtotal), 0)).where(VendorOrder.status != VendorOrderStatus.cancelled)
    )
    commission = db.scalar(select(func.coalesce(func.sum(Commission.commission_amount), 0)))
    return AdminStatsOut(
        users=count(User),
        vendors=count(Vendor),
        pending_vendors=count(Vendor, Vendor.status == VendorStatus.pending),
        products=count(Product),
        orders=count(Order),
        gross_merchandise_value=float(gmv or 0),
        commission_earned=float(commission or 0),
    )


# ---------------------------------------------------------------- vendors
@router.get("/vendors", response_model=list[VendorOut])
def list_vendors(status_filter: VendorStatus | None = None, db: Session = Depends(get_db)):
    stmt = select(Vendor).options(selectinload(Vendor.user)).order_by(Vendor.created_at.desc())
    if status_filter:
        stmt = stmt.where(Vendor.status == status_filter)
    counts = _product_counts(db)
    return [vendor_out(v, counts.get(v.id, 0)) for v in db.scalars(stmt)]


@router.patch("/vendors/{vendor_id}", response_model=VendorOut)
def review_vendor(vendor_id: int, body: VendorReview, db: Session = Depends(get_db)):
    """Approve or reject a vendor registration (and optionally set their commission rate).
    A rejected vendor's products disappear from the storefront automatically,
    because the storefront only shows products of approved vendors."""
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(404, "Vendor not found")
    vendor.status = VendorStatus(body.status)
    if body.commission_rate is not None:
        vendor.commission_rate = body.commission_rate
    db.commit()
    return vendor_out(vendor, _product_counts(db).get(vendor.id, 0))


# ---------------------------------------------------------------- products
@router.get("/products", response_model=list[ProductOut])
def list_all_products(db: Session = Depends(get_db)):
    """Every product, including inactive ones and those of unapproved vendors."""
    return [product_out(p) for p in db.scalars(product_query().order_by(Product.id)).unique()]


@router.patch("/products/{product_id}", response_model=ProductOut)
def moderate_product(product_id: int, body: ProductModeration, db: Session = Depends(get_db)):
    """Take a product down (or restore it) without deleting the vendor's data."""
    product = db.scalars(product_query().where(Product.id == product_id)).unique().one_or_none()
    if product is None:
        raise HTTPException(404, "Product not found")
    product.is_active = body.is_active
    db.commit()
    return product_out(product)


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "Product not found")
    db.delete(product)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- categories
def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(body: CategoryIn, db: Session = Depends(get_db)):
    name, slug = body.name.strip(), _slugify(body.name)
    if db.scalar(select(Category).where((Category.name == name) | (Category.slug == slug))):
        raise HTTPException(409, "Category already exists")
    category = Category(name=name, slug=slug)
    db.add(category)
    db.commit()
    return category


@router.put("/categories/{category_id}", response_model=CategoryOut)
def rename_category(category_id: int, body: CategoryIn, db: Session = Depends(get_db)):
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(404, "Category not found")
    category.name, category.slug = body.name.strip(), _slugify(body.name)
    db.commit()  # a duplicate name hits the UNIQUE constraint -> 409 via the global handler
    return category


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    """Products in this category are kept and become uncategorised (ON DELETE SET NULL)."""
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(404, "Category not found")
    db.delete(category)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- orders & money
@router.get("/orders", response_model=list[OrderOut])
def list_orders(status_filter: OrderStatus | None = None, db: Session = Depends(get_db)):
    stmt = order_query().order_by(Order.created_at.desc())
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    return [order_out(o) for o in db.scalars(stmt)]


@router.get("/commissions", response_model=list[CommissionOut])
def list_commissions(settlement_status: SettlementStatus | None = None, db: Session = Depends(get_db)):
    stmt = select(Commission).order_by(Commission.id.desc())
    if settlement_status:
        stmt = stmt.where(Commission.settlement_status == settlement_status)
    return db.scalars(stmt).all()


@router.post("/vendors/{vendor_id}/settle", response_model=SettlementOut)
def settle(vendor_id: int, db: Session = Depends(get_db)):
    """Pay out everything owed to a vendor for delivered orders."""
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(404, "Vendor not found")
    count, amount = settle_vendor(db, vendor)
    return SettlementOut(vendor_id=vendor_id, settled_count=count, amount=float(amount or Decimal(0)))


# ---------------------------------------------------------------- price comparison data
@router.post("/refresh-prices")
def refresh_prices(platform: Literal["blinkit", "zepto", "instamart"] | None = None):
    """Run the scraper pipeline now (source from SCRAPER_SOURCE, default: mock).
    Synchronous for the demo; in production the API would enqueue a job for the
    worker process and return 202 immediately."""
    from scrapers.jobs import refresh_all

    return refresh_all([platform] if platform else None)
