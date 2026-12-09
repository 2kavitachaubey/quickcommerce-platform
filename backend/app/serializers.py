"""ORM -> response model conversion, kept in one place so every router returns
the same shape for the same object."""
from .models import Order, Product, Vendor, VendorOrder
from .schemas import CommissionOut, OrderItemOut, OrderOut, PaymentOut, ProductOut, VendorOrderOut, VendorOut


def product_out(p: Product) -> ProductOut:
    stock = p.inventory.quantity if p.inventory else 0
    threshold = p.inventory.low_stock_threshold if p.inventory else 0
    discount = None
    if p.mrp and p.mrp > p.price:
        discount = round(float((p.mrp - p.price) / p.mrp * 100), 1)
    return ProductOut(
        id=p.id,
        name=p.name,
        description=p.description,
        price=float(p.price),
        mrp=float(p.mrp) if p.mrp is not None else None,
        discount_percent=discount,
        image_url=p.image_url,
        category_id=p.category_id,
        category=p.category.name if p.category else None,
        vendor_id=p.vendor_id,
        vendor_name=p.vendor.store_name,
        stock=stock,
        low_stock=stock <= threshold,
        is_active=p.is_active,
        updated_at=p.updated_at,
    )


def vendor_order_out(vo: VendorOrder, include_customer: bool = False) -> VendorOrderOut:
    out = VendorOrderOut(
        id=vo.id,
        order_id=vo.order_id,
        vendor_id=vo.vendor_id,
        vendor_name=vo.vendor.store_name,
        subtotal=float(vo.subtotal),
        status=vo.status,
        items=[OrderItemOut.model_validate(i) for i in vo.items],
        created_at=vo.created_at,
        updated_at=vo.updated_at,
        commission=CommissionOut.model_validate(vo.commission) if vo.commission else None,
    )
    if include_customer:
        out.customer_name = vo.order.customer.full_name
        out.shipping_address = vo.order.shipping_address
    return out


def order_out(o: Order) -> OrderOut:
    return OrderOut(
        id=o.id,
        customer_id=o.customer_id,
        customer_name=o.customer.full_name,
        total_amount=float(o.total_amount),
        status=o.status,
        shipping_address=o.shipping_address,
        created_at=o.created_at,
        vendor_orders=[vendor_order_out(vo) for vo in o.vendor_orders],
        payments=[PaymentOut.model_validate(p) for p in o.payments],
    )


def vendor_out(v: Vendor, product_count: int) -> VendorOut:
    return VendorOut(
        id=v.id,
        store_name=v.store_name,
        description=v.description,
        status=v.status,
        commission_rate=float(v.commission_rate),
        owner_name=v.user.full_name,
        owner_email=v.user.email,
        product_count=product_count,
        created_at=v.created_at,
    )
