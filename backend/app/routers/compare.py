"""Task 1 - price comparison API (public, no login needed)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import get_db
from ..models import CatalogProduct, Platform, ProductPrice
from ..schemas import ComparisonResultOut, PlatformOut, PlatformPriceOut

router = APIRouter(prefix="/api/compare", tags=["Price comparison"])

SortOption = Literal["price_asc", "price_desc", "discount_desc", "name"]


def _build_result(product: CatalogProduct, prices: list[ProductPrice]) -> ComparisonResultOut:
    in_stock = [p for p in prices if p.in_stock]
    lowest = min((p.price for p in in_stock), default=None)
    highest = max((p.price for p in in_stock), default=None)
    cheapest = next((p for p in in_stock if p.price == lowest), None)

    return ComparisonResultOut(
        id=product.id,
        name=product.name,
        brand=product.brand,
        quantity_label=product.quantity_label,
        image_url=product.image_url,
        category=product.category.name if product.category else None,
        prices=[
            PlatformPriceOut(
                platform=p.platform.name,
                platform_slug=p.platform.slug,
                platform_product_name=p.platform_product_name,
                price=float(p.price),
                mrp=float(p.mrp) if p.mrp is not None else None,
                discount_percent=p.discount_percent,
                in_stock=p.in_stock,
                delivery_eta_minutes=p.delivery_eta_minutes,
                product_url=p.product_url,
                last_updated=p.scraped_at,
                # Ties are all highlighted; out-of-stock prices never count as "lowest".
                is_lowest=p.in_stock and p.price == lowest,
            )
            for p in sorted(prices, key=lambda p: (not p.in_stock, p.price))
        ],
        lowest_price=float(lowest) if lowest is not None else None,
        lowest_platform=cheapest.platform.name if cheapest else None,
        savings=float(highest - lowest) if lowest is not None and len(in_stock) > 1 else None,
    )


def _base_query():
    # Eager-load prices, platforms and category in a fixed number of queries (avoids N+1).
    return select(CatalogProduct).options(
        selectinload(CatalogProduct.prices).joinedload(ProductPrice.platform),
        joinedload(CatalogProduct.category),
    )


@router.get("/platforms", response_model=list[PlatformOut])
def list_platforms(db: Session = Depends(get_db)):
    return db.scalars(select(Platform).where(Platform.is_active).order_by(Platform.name)).all()


@router.get("/search", response_model=list[ComparisonResultOut])
def search(
    q: str = Query("", max_length=100, description="Product name or brand, e.g. 'amul milk'"),
    sort: SortOption = "price_asc",
    platforms: list[str] | None = Query(None, description="Platform slugs to include, e.g. blinkit"),
    in_stock_only: bool = False,
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    db: Session = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "min_price cannot be greater than max_price")

    stmt = _base_query()
    # Every word must appear in the name or brand: "amul milk" matches "Amul Taaza Milk".
    for token in q.split():
        like = f"%{token}%"
        stmt = stmt.where(or_(CatalogProduct.name.ilike(like), CatalogProduct.brand.ilike(like)))

    results: list[ComparisonResultOut] = []
    for product in db.scalars(stmt).unique():
        # Per-price filters run in Python: fine at this catalogue size. At scale this
        # moves into SQL (join + WHERE) with a full-text index on name.
        prices = [p for p in product.prices if p.platform.is_active]
        if platforms:
            prices = [p for p in prices if p.platform.slug in platforms]
        if in_stock_only:
            prices = [p for p in prices if p.in_stock]
        if min_price is not None:
            prices = [p for p in prices if p.price >= min_price]
        if max_price is not None:
            prices = [p for p in prices if p.price <= max_price]
        if prices:
            results.append(_build_result(product, prices))

    inf = float("inf")
    if sort == "price_asc":
        results.sort(key=lambda r: r.lowest_price if r.lowest_price is not None else inf)
    elif sort == "price_desc":
        results.sort(key=lambda r: r.lowest_price if r.lowest_price is not None else -inf, reverse=True)
    elif sort == "discount_desc":
        results.sort(key=lambda r: max((p.discount_percent or 0 for p in r.prices), default=0), reverse=True)
    else:
        results.sort(key=lambda r: r.name.lower())
    return results


@router.get("/products/{product_id}", response_model=ComparisonResultOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.scalars(_base_query().where(CatalogProduct.id == product_id)).unique().one_or_none()
    if product is None:
        raise HTTPException(404, "Product not found")
    return _build_result(product, [p for p in product.prices if p.platform.is_active])
