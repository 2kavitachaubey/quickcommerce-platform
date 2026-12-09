"""Task 2 - vendor dashboard: own products, price & inventory, orders, earnings.

Every query here is scoped by `vendor_id == current vendor`, so a vendor can never
read or change another vendor's products or orders.
"""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import (
    Category,
    Commission,
    Inventory,
    Order,
    Product,
    SettlementStatus,
    User,
    UserRole,
    Vendor,
    VendorOrder,
    VendorOrderStatus,
)
from ..orders_service import change_vendor_order_status
from ..schemas import (
    CommissionOut,
    InventoryUpdate,
    ProductIn,
    ProductOut,
    ProductUpdate,
    VendorEarningsOut,
    VendorOrderOut,
    VendorOrderStatusUpdate,
    VendorOut,
    VendorProfileUpdate,
)
from ..security import get_approved_vendor, require_roles
from ..serializers import product_out, vendor_order_out, vendor_out
from .catalog import product_query

router = APIRouter(prefix="/api/vendor", tags=["Vendor"])


def _count_products(db: Session, vendor_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Product).where(Product.vendor_id == vendor_id)) or 0


# ---------------------------------------------------------------- profile
@router.get("/me", response_model=VendorOut)
def my_vendor_profile(user: User = Depends(require_roles(UserRole.vendor)), db: Session = Depends(get_db)):
    """Works for pending/rejected vendors too, so the UI can show 'awaiting approval'."""
    vendor = db.scalars(select(Vendor).where(Vendor.user_id == user.id)).one_or_none()
    if vendor is None:
        raise HTTPException(404, "Vendor profile not found")
    return vendor_out(vendor, _count_products(db, vendor.id))


@router.patch("/me", response_model=VendorOut)
def update_profile(
    body: VendorProfileUpdate,
    user: User = Depends(require_roles(UserRole.vendor)),
    db: Session = Depends(get_db),
):
    vendor = db.scalars(select(Vendor).where(Vendor.user_id == user.id)).one_or_none()
    if vendor is None:
        raise HTTPException(404, "Vendor profile not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(vendor, field, value.strip() if isinstance(value, str) else value)
    db.commit()
    return vendor_out(vendor, _count_products(db, vendor.id))


# ---------------------------------------------------------------- products
def _check_category(db: Session, category_id: int | None) -> None:
    if category_id is not None and db.get(Category, category_id) is None:
        raise HTTPException(422, "Category does not exist")


def _own_product(db: Session, vendor: Vendor, product_id: int) -> Product:
    product = db.scalars(product_query().where(Product.id == product_id)).unique().one_or_none()
    if product is None or product.vendor_id != vendor.id:
        raise HTTPException(404, "Product not found")
    return product


@router.get("/products", response_model=list[ProductOut])
def my_products(vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    stmt = product_query().where(Product.vendor_id == vendor.id).order_by(Product.created_at.desc())
    return [product_out(p) for p in db.scalars(stmt).unique()]


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(body: ProductIn, vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    _check_category(db, body.category_id)
    product = Product(
        vendor_id=vendor.id,
        category_id=body.category_id,
        name=body.name.strip(),
        description=body.description,
        price=body.price,
        mrp=body.mrp,
        image_url=str(body.image_url) if body.image_url else None,
        inventory=Inventory(quantity=body.stock),
    )
    db.add(product)
    db.commit()
    return product_out(_own_product(db, vendor, product.id))


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    body: ProductUpdate,
    vendor: Vendor = Depends(get_approved_vendor),
    db: Session = Depends(get_db),
):
    product = _own_product(db, vendor, product_id)
    changes = body.model_dump(exclude_unset=True)
    if "category_id" in changes:
        _check_category(db, changes["category_id"])
    if "image_url" in changes and changes["image_url"] is not None:
        changes["image_url"] = str(changes["image_url"])
    # Validate price/mrp against the values they will have AFTER the update.
    new_price = changes.get("price", product.price)
    new_mrp = changes.get("mrp", product.mrp)
    if new_mrp is not None and Decimal(new_mrp) < Decimal(new_price):
        raise HTTPException(422, "mrp cannot be lower than price")
    for field, value in changes.items():
        setattr(product, field, value)
    db.commit()
    return product_out(_own_product(db, vendor, product_id))


@router.put("/products/{product_id}/inventory", response_model=ProductOut)
def set_inventory(
    product_id: int,
    body: InventoryUpdate,
    vendor: Vendor = Depends(get_approved_vendor),
    db: Session = Depends(get_db),
):
    product = _own_product(db, vendor, product_id)
    if product.inventory is None:
        product.inventory = Inventory(quantity=0)
    product.inventory.quantity = body.quantity
    if body.low_stock_threshold is not None:
        product.inventory.low_stock_threshold = body.low_stock_threshold
    db.commit()
    return product_out(_own_product(db, vendor, product_id))


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    """Hard delete. Past orders are unaffected: order_items keep a snapshot of the
    name and price, and their product_id becomes NULL (ON DELETE SET NULL)."""
    db.delete(_own_product(db, vendor, product_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- orders
def _vendor_order_query():
    return select(VendorOrder).options(
        selectinload(VendorOrder.items),
        selectinload(VendorOrder.vendor),
        selectinload(VendorOrder.commission),
        selectinload(VendorOrder.order).selectinload(Order.customer),
        selectinload(VendorOrder.order).selectinload(Order.vendor_orders),
        selectinload(VendorOrder.order).selectinload(Order.payments),
    )


@router.get("/orders", response_model=list[VendorOrderOut])
def my_orders(
    status_filter: VendorOrderStatus | None = None,
    vendor: Vendor = Depends(get_approved_vendor),
    db: Session = Depends(get_db),
):
    stmt = _vendor_order_query().where(VendorOrder.vendor_id == vendor.id)
    if status_filter:
        stmt = stmt.where(VendorOrder.status == status_filter)
    stmt = stmt.order_by(VendorOrder.created_at.desc())
    return [vendor_order_out(vo, include_customer=True) for vo in db.scalars(stmt)]


@router.patch("/orders/{vendor_order_id}", response_model=VendorOrderOut)
def update_order_status(
    vendor_order_id: int,
    body: VendorOrderStatusUpdate,
    vendor: Vendor = Depends(get_approved_vendor),
    db: Session = Depends(get_db),
):
    vo = db.scalars(_vendor_order_query().where(VendorOrder.id == vendor_order_id)).one_or_none()
    if vo is None or vo.vendor_id != vendor.id:
        raise HTTPException(404, "Order not found")
    change_vendor_order_status(db, vo, body.status)
    return vendor_order_out(vo, include_customer=True)


# ---------------------------------------------------------------- money
@router.get("/earnings", response_model=VendorEarningsOut)
def earnings(vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Commission)
        .options(selectinload(Commission.vendor_order))
        .where(Commission.vendor_id == vendor.id)
        .order_by(Commission.id.desc())
    ).all()
    live = [c for c in rows if c.vendor_order.status != VendorOrderStatus.cancelled]
    settled = sum((c.vendor_payout for c in live if c.settlement_status == SettlementStatus.settled), Decimal(0))
    pending = sum((c.vendor_payout for c in live if c.settlement_status == SettlementStatus.pending), Decimal(0))
    return VendorEarningsOut(
        gross_sales=float(sum((c.gross_amount for c in live), Decimal(0))),
        commission_paid=float(sum((c.commission_amount for c in rows), Decimal(0))),
        payout_settled=float(settled),
        payout_pending=float(pending),
        commissions=[CommissionOut.model_validate(c) for c in rows],
    )
