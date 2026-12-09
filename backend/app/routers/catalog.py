"""Task 2 - public storefront: product listing, details, search and category filters."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Category, Inventory, Product, Vendor, VendorStatus
from ..schemas import CategoryOut, ProductOut
from ..serializers import product_out

router = APIRouter(prefix="/api", tags=["Storefront"])


def product_query():
    return select(Product).options(
        joinedload(Product.vendor), joinedload(Product.category), joinedload(Product.inventory)
    )


def visible_products():
    """What customers may see: active products of approved vendors."""
    return (
        product_query()
        .join(Vendor, Product.vendor_id == Vendor.id)
        .where(Product.is_active, Vendor.status == VendorStatus.approved)
    )


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.name)).all()


@router.get("/products", response_model=list[ProductOut])
def list_products(
    q: str = Query("", max_length=100),
    category: str | None = Query(None, description="Category slug"),
    vendor_id: int | None = None,
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    in_stock_only: bool = False,
    sort: Literal["newest", "price_asc", "price_desc", "name"] = "newest",
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = visible_products()
    for token in q.split():
        like = f"%{token}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.description.ilike(like)))
    if category:
        stmt = stmt.join(Category, Product.category_id == Category.id).where(Category.slug == category)
    if vendor_id is not None:
        stmt = stmt.where(Product.vendor_id == vendor_id)
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    if in_stock_only:
        stmt = stmt.join(Inventory, Inventory.product_id == Product.id).where(Inventory.quantity > 0)

    order = {
        "newest": Product.created_at.desc(),
        "price_asc": Product.price.asc(),
        "price_desc": Product.price.desc(),
        "name": Product.name.asc(),
    }[sort]
    stmt = stmt.order_by(order, Product.id).limit(limit).offset(offset)
    return [product_out(p) for p in db.scalars(stmt).unique()]


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.scalars(visible_products().where(Product.id == product_id)).unique().one_or_none()
    if product is None:
        raise HTTPException(404, "Product not found")
    return product_out(product)
