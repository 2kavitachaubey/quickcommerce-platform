"""Checkout, vendor-wise order splitting, commission and settlement.

Checkout flow (all in ONE database transaction, so it either fully happens or not at all):

    cart [(product, qty), ...]
      1. reload every product from the DB (never trust client prices)
      2. validate: product active, vendor approved, enough stock
      3. group lines by vendor  ->  one VendorOrder per vendor   (order splitting)
      4. reserve stock with an atomic conditional UPDATE         (no overselling)
      5. one Commission row per VendorOrder:
             commission = subtotal * vendor.rate / 100   (rounded half-up to paise)
             payout     = subtotal - commission
      6. one Payment row for the whole order (mock gateway)

Settlement: an admin pays out a vendor's commissions whose VendorOrder is delivered.
"""
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from .models import (
    Commission,
    Inventory,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentStatus,
    Product,
    SettlementStatus,
    User,
    Vendor,
    VendorOrder,
    VendorOrderStatus,
    VendorStatus,
    utcnow,
)
from .schemas import CheckoutIn

PAISE = Decimal("0.01")

# Allowed status moves for a vendor's slice of an order. Anything else is rejected.
TRANSITIONS: dict[VendorOrderStatus, set[VendorOrderStatus]] = {
    VendorOrderStatus.pending: {VendorOrderStatus.confirmed, VendorOrderStatus.cancelled},
    VendorOrderStatus.confirmed: {VendorOrderStatus.packed, VendorOrderStatus.cancelled},
    VendorOrderStatus.packed: {VendorOrderStatus.shipped},
    VendorOrderStatus.shipped: {VendorOrderStatus.delivered},
    VendorOrderStatus.delivered: set(),
    VendorOrderStatus.cancelled: set(),
}


def money(value: Decimal) -> Decimal:
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


def calculate_commission(subtotal: Decimal, rate: Decimal) -> tuple[Decimal, Decimal]:
    """Returns (commission_amount, vendor_payout). Payout is derived by subtraction,
    so commission + payout always equals the subtotal exactly (no lost paise)."""
    commission = money(subtotal * rate / 100)
    return commission, subtotal - commission


def order_query():
    return select(Order).options(
        selectinload(Order.customer),
        selectinload(Order.payments),
        selectinload(Order.vendor_orders).selectinload(VendorOrder.items),
        selectinload(Order.vendor_orders).selectinload(VendorOrder.vendor),
        selectinload(Order.vendor_orders).selectinload(VendorOrder.commission),
    )


def _reserve_stock(db: Session, product_id: int, qty: int) -> bool:
    """Atomic check-and-decrement. Two customers buying the last item at the same
    time: the database serialises the two UPDATEs, only one matches `quantity >= qty`."""
    result = db.execute(
        update(Inventory)
        .where(Inventory.product_id == product_id, Inventory.quantity >= qty)
        .values(quantity=Inventory.quantity - qty, updated_at=utcnow())
    )
    return result.rowcount == 1


def _release_stock(db: Session, vendor_order: VendorOrder) -> None:
    for item in vendor_order.items:
        if item.product_id is not None:
            db.execute(
                update(Inventory)
                .where(Inventory.product_id == item.product_id)
                .values(quantity=Inventory.quantity + item.quantity, updated_at=utcnow())
            )


def _load_and_validate(db: Session, wanted: dict[int, int]) -> dict[int, Product]:
    """Reload products from the DB and report EVERY problem at once (better UX than one at a time)."""
    products = {
        p.id: p
        for p in db.scalars(
            select(Product)
            .where(Product.id.in_(wanted))
            .options(selectinload(Product.vendor), selectinload(Product.inventory))
        )
    }
    problems: list[str] = []
    for pid, qty in wanted.items():
        p = products.get(pid)
        if p is None or not p.is_active or p.vendor.status != VendorStatus.approved:
            problems.append(f"Product {pid} is not available")
        elif p.inventory is None or p.inventory.quantity < qty:
            have = p.inventory.quantity if p.inventory else 0
            problems.append(f"Only {have} left of '{p.name}'")
    if problems:
        raise HTTPException(status.HTTP_409_CONFLICT, {"message": "Cart cannot be checked out", "errors": problems})
    return products


def checkout(db: Session, customer: User, body: CheckoutIn) -> Order:
    # Merge duplicate lines: [{1, 2}, {1, 3}] -> {1: 5}
    wanted: dict[int, int] = defaultdict(int)
    for line in body.items:
        wanted[line.product_id] += line.quantity

    products = _load_and_validate(db, wanted)

    # ---- vendor-wise split
    by_vendor: dict[int, list[tuple[Product, int]]] = defaultdict(list)
    for pid, qty in wanted.items():
        by_vendor[products[pid].vendor_id].append((products[pid], qty))

    order = Order(customer_id=customer.id, shipping_address=body.shipping_address.strip(), total_amount=Decimal(0))
    db.add(order)

    total = Decimal(0)
    for vendor_id, lines in by_vendor.items():
        vendor = lines[0][0].vendor
        vo = VendorOrder(vendor_id=vendor_id, subtotal=Decimal(0))
        order.vendor_orders.append(vo)
        subtotal = Decimal(0)
        for product, qty in lines:
            if not _reserve_stock(db, product.id, qty):
                # Someone bought it between our check and now: undo everything.
                db.rollback()
                raise HTTPException(status.HTTP_409_CONFLICT, f"'{product.name}' just went out of stock")
            line_total = money(product.price * qty)
            vo.items.append(OrderItem(
                product_id=product.id, product_name=product.name,
                unit_price=product.price, quantity=qty, line_total=line_total,
            ))
            subtotal += line_total
        vo.subtotal = subtotal
        commission, payout = calculate_commission(subtotal, vendor.commission_rate)
        vo.commission = Commission(
            vendor_id=vendor_id, gross_amount=subtotal, rate=vendor.commission_rate,
            commission_amount=commission, vendor_payout=payout,
        )
        total += subtotal

    order.total_amount = total

    # ---- payment (mock gateway). In production: create a Razorpay/Stripe order here,
    # return its id to the frontend, and mark paid only from the verified webhook.
    payment = Payment(amount=total, method=body.payment_method)
    if body.payment_method == "cod":
        payment.status = PaymentStatus.pending  # collected on delivery
    else:
        payment.status = PaymentStatus.success
        payment.provider_ref = f"mock_{uuid4().hex[:12]}"
        order.status = OrderStatus.paid
    order.payments.append(payment)

    db.commit()
    return db.scalars(order_query().where(Order.id == order.id)).one()


def change_vendor_order_status(db: Session, vo: VendorOrder, new: VendorOrderStatus) -> VendorOrder:
    if new == vo.status:
        return vo
    if new not in TRANSITIONS[vo.status]:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Cannot move order from '{vo.status.value}' to '{new.value}'"
        )
    vo.status = new
    order = vo.order

    if new == VendorOrderStatus.cancelled:
        _release_stock(db, vo)
        _cancel_slice_money(vo)
        if all(v.status == VendorOrderStatus.cancelled for v in order.vendor_orders):
            order.status = OrderStatus.cancelled

    if new == VendorOrderStatus.delivered:
        active = [v for v in order.vendor_orders if v.status != VendorOrderStatus.cancelled]
        # Cash on delivery: the payment is collected once every slice is delivered.
        if all(v.status == VendorOrderStatus.delivered for v in active):
            for p in order.payments:
                if p.status == PaymentStatus.pending:
                    p.status = PaymentStatus.success
                    p.provider_ref = p.provider_ref or "cod_collected"
            order.status = OrderStatus.paid

    db.commit()
    return vo


def _cancel_slice_money(vo: VendorOrder) -> None:
    """A cancelled slice earns nothing: zero its commission and payout.
    For prepaid orders we record a refund (negative payment) for that slice; the
    order total stays as originally placed so history is preserved."""
    order = vo.order
    if vo.commission and vo.commission.settlement_status == SettlementStatus.pending:
        vo.commission.commission_amount = Decimal(0)
        vo.commission.vendor_payout = Decimal(0)
    paid = next((p for p in order.payments if p.status == PaymentStatus.success), None)
    if paid is not None:
        order.payments.append(Payment(
            amount=-vo.subtotal, method=paid.method, status=PaymentStatus.refunded,
            provider_ref=f"refund_{uuid4().hex[:12]}",
        ))


def cancel_order(db: Session, order: Order) -> Order:
    """Customer cancels: allowed only while no vendor has started packing."""
    cancellable = {VendorOrderStatus.pending, VendorOrderStatus.confirmed}
    if any(v.status not in cancellable | {VendorOrderStatus.cancelled} for v in order.vendor_orders):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Order is already being packed or shipped")
    for vo in order.vendor_orders:
        if vo.status != VendorOrderStatus.cancelled:
            vo.status = VendorOrderStatus.cancelled
            _release_stock(db, vo)
            _cancel_slice_money(vo)
    order.status = OrderStatus.cancelled
    db.commit()
    return db.scalars(order_query().where(Order.id == order.id)).one()


def settle_vendor(db: Session, vendor: Vendor) -> tuple[int, Decimal]:
    """Mark every pending commission of a delivered slice as settled (paid to the vendor).
    In production this triggers a bank payout (e.g. RazorpayX) and stores its reference."""
    rows = db.scalars(
        select(Commission)
        .join(VendorOrder, Commission.vendor_order_id == VendorOrder.id)
        .where(
            Commission.vendor_id == vendor.id,
            Commission.settlement_status == SettlementStatus.pending,
            VendorOrder.status == VendorOrderStatus.delivered,
        )
    ).all()
    now = utcnow()
    amount = Decimal(0)
    for c in rows:
        c.settlement_status = SettlementStatus.settled
        c.settled_at = now
        amount += c.vendor_payout
    db.commit()
    return len(rows), amount
