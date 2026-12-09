"""Task 2 - customer checkout and order history."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Order, User, UserRole
from ..orders_service import cancel_order, checkout, order_query
from ..schemas import CheckoutIn, OrderOut
from ..security import require_roles
from ..serializers import order_out

router = APIRouter(prefix="/api/orders", tags=["Orders (customer)"])

customer_only = require_roles(UserRole.customer)


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def place_order(body: CheckoutIn, user: User = Depends(customer_only), db: Session = Depends(get_db)):
    """Checkout. The order is split into one sub-order per vendor automatically."""
    return order_out(checkout(db, user, body))


@router.get("", response_model=list[OrderOut])
def my_orders(user: User = Depends(customer_only), db: Session = Depends(get_db)):
    stmt = order_query().where(Order.customer_id == user.id).order_by(Order.created_at.desc())
    return [order_out(o) for o in db.scalars(stmt)]


def _own_order(db: Session, user: User, order_id: int) -> Order:
    order = db.scalars(order_query().where(Order.id == order_id)).one_or_none()
    # 404 (not 403) for someone else's order, so order ids can't be probed.
    if order is None or order.customer_id != user.id:
        raise HTTPException(404, "Order not found")
    return order


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: User = Depends(customer_only), db: Session = Depends(get_db)):
    return order_out(_own_order(db, user, order_id))


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: int, user: User = Depends(customer_only), db: Session = Depends(get_db)):
    return order_out(cancel_order(db, _own_order(db, user, order_id)))
