"""End-to-end marketplace flows: storefront, checkout with vendor splitting,
commission maths, vendor order status, admin approval and settlement."""
from decimal import Decimal

import pytest

from app.orders_service import calculate_commission

ADDRESS = "221B Baker Street, Bengaluru 560001"


def login(client, email, password):
    res = client.post("/api/auth/login", data={"username": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture(scope="module")
def customer(client):
    return login(client, "customer@example.com", "Customer@123")


@pytest.fixture(scope="module")
def admin(client):
    return login(client, "admin@example.com", "Admin@123")


@pytest.fixture(scope="module")
def freshmart(client):
    return login(client, "freshmart@example.com", "Vendor@123")


@pytest.fixture(scope="module")
def dailyneeds(client):
    return login(client, "dailyneeds@example.com", "Vendor@123")


def product_by_name(client, name):
    return next(p for p in client.get("/api/products", params={"q": name}).json() if p["name"] == name)


# ---------------------------------------------------------------- storefront
def test_storefront_lists_only_approved_vendor_products(client):
    products = client.get("/api/products").json()
    assert len(products) >= 5
    assert {p["vendor_name"] for p in products} == {"FreshMart Groceries", "Daily Needs Store"}


def test_category_filter_and_sort(client):
    dairy = client.get("/api/products", params={"category": "dairy", "sort": "price_asc"}).json()
    assert dairy and all(p["category"] == "Dairy" for p in dairy)
    prices = [p["price"] for p in dairy]
    assert prices == sorted(prices)


def test_in_stock_filter_hides_sold_out(client):
    names = [p["name"] for p in client.get("/api/products", params={"in_stock_only": True}).json()]
    assert "Greek Yogurt 400g" not in names


# ---------------------------------------------------------------- commission maths
def test_commission_rounds_half_up_and_never_loses_paise():
    commission, payout = calculate_commission(Decimal("149.95"), Decimal("10.00"))
    assert commission == Decimal("15.00")  # 14.995 -> 15.00
    assert commission + payout == Decimal("149.95")


# ---------------------------------------------------------------- checkout
def test_checkout_splits_order_by_vendor(client, customer):
    rice = product_by_name(client, "Organic Basmati Rice 1kg")      # FreshMart, 10 %
    bread = product_by_name(client, "Whole Wheat Bread 400g")       # Daily Needs, 8 %
    body = {
        "items": [
            {"product_id": rice["id"], "quantity": 2},
            {"product_id": bread["id"], "quantity": 1},
            {"product_id": rice["id"], "quantity": 1},  # duplicate line gets merged
        ],
        "shipping_address": ADDRESS,
        "payment_method": "upi",
    }
    res = client.post("/api/orders", json=body, headers=customer)
    assert res.status_code == 201, res.text
    order = res.json()

    assert order["status"] == "paid"
    assert order["total_amount"] == 3 * 149 + 45
    assert len(order["vendor_orders"]) == 2
    by_vendor = {vo["vendor_name"]: vo for vo in order["vendor_orders"]}
    fm = by_vendor["FreshMart Groceries"]
    assert fm["subtotal"] == 447 and fm["items"][0]["quantity"] == 3
    assert fm["commission"]["commission_amount"] == 44.7
    assert fm["commission"]["vendor_payout"] == 402.3
    assert by_vendor["Daily Needs Store"]["commission"]["commission_amount"] == 3.6

    # stock was reserved
    assert product_by_name(client, "Organic Basmati Rice 1kg")["stock"] == rice["stock"] - 3


def test_checkout_rejects_overselling_and_client_prices(client, customer):
    paneer = product_by_name(client, "Farm Fresh Paneer 200g")  # stock 3
    body = {"items": [{"product_id": paneer["id"], "quantity": 4}], "shipping_address": ADDRESS}
    res = client.post("/api/orders", json=body, headers=customer)
    assert res.status_code == 409
    assert "Only 3 left" in res.json()["detail"]["errors"][0]

    # A price sent by the client is simply ignored (not part of the schema)
    body = {"items": [{"product_id": paneer["id"], "quantity": 1, "price": 1}], "shipping_address": ADDRESS}
    order = client.post("/api/orders", json=body, headers=customer).json()
    assert order["total_amount"] == 95


def test_only_customers_can_checkout(client, admin):
    body = {"items": [{"product_id": 1, "quantity": 1}], "shipping_address": ADDRESS}
    assert client.post("/api/orders", json=body, headers=admin).status_code == 403
    assert client.post("/api/orders", json=body).status_code == 401


def test_order_history_and_cancel_restocks(client, customer):
    peanuts = product_by_name(client, "Masala Peanuts 200g")
    body = {"items": [{"product_id": peanuts["id"], "quantity": 5}], "shipping_address": ADDRESS}
    order = client.post("/api/orders", json=body, headers=customer).json()
    assert product_by_name(client, "Masala Peanuts 200g")["stock"] == peanuts["stock"] - 5

    history = client.get("/api/orders", headers=customer).json()
    assert history[0]["id"] == order["id"]

    cancelled = client.post(f"/api/orders/{order['id']}/cancel", headers=customer).json()
    assert cancelled["status"] == "cancelled"
    assert any(p["status"] == "refunded" for p in cancelled["payments"])
    assert product_by_name(client, "Masala Peanuts 200g")["stock"] == peanuts["stock"]


# ---------------------------------------------------------------- vendor
def test_vendor_product_crud_and_isolation(client, freshmart, dailyneeds):
    created = client.post(
        "/api/vendor/products",
        json={"name": "Desi Ghee 500ml", "price": "325.00", "mrp": "350.00", "stock": 12, "category_id": None},
        headers=freshmart,
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    assert created.json()["discount_percent"] == 7.1

    # mrp below price is rejected
    assert client.patch(f"/api/vendor/products/{pid}", json={"mrp": "300"}, headers=freshmart).status_code == 422

    updated = client.patch(f"/api/vendor/products/{pid}", json={"price": "319.00"}, headers=freshmart).json()
    assert updated["price"] == 319
    inv = client.put(f"/api/vendor/products/{pid}/inventory", json={"quantity": 2}, headers=freshmart).json()
    assert inv["stock"] == 2 and inv["low_stock"] is True

    # Another vendor cannot see or touch it
    assert client.patch(f"/api/vendor/products/{pid}", json={"price": "1"}, headers=dailyneeds).status_code == 404
    assert client.delete(f"/api/vendor/products/{pid}", headers=dailyneeds).status_code == 404

    assert client.delete(f"/api/vendor/products/{pid}", headers=freshmart).status_code == 204
    assert client.get(f"/api/products/{pid}").status_code == 404


def test_pending_vendor_cannot_sell(client):
    pending = login(client, "organic@example.com", "Vendor@123")
    assert client.get("/api/vendor/me", headers=pending).json()["status"] == "pending"
    res = client.post("/api/vendor/products", json={"name": "Honey", "price": "200"}, headers=pending)
    assert res.status_code == 403


def test_vendor_order_status_flow_and_settlement(client, customer, freshmart, admin):
    oil = product_by_name(client, "Cold Pressed Groundnut Oil 1L")
    body = {"items": [{"product_id": oil["id"], "quantity": 1}], "shipping_address": ADDRESS, "payment_method": "cod"}
    order = client.post("/api/orders", json=body, headers=customer).json()
    assert order["status"] == "pending"  # cash on delivery
    vo_id = order["vendor_orders"][0]["id"]

    vendor_orders = client.get("/api/vendor/orders", headers=freshmart).json()
    assert any(vo["id"] == vo_id and vo["customer_name"] == "Demo Customer" for vo in vendor_orders)

    # can't skip steps
    res = client.patch(f"/api/vendor/orders/{vo_id}", json={"status": "delivered"}, headers=freshmart)
    assert res.status_code == 400
    for step in ["confirmed", "packed", "shipped", "delivered"]:
        res = client.patch(f"/api/vendor/orders/{vo_id}", json={"status": step}, headers=freshmart)
        assert res.status_code == 200 and res.json()["status"] == step

    # delivery completes the COD payment
    assert client.get(f"/api/orders/{order['id']}", headers=customer).json()["status"] == "paid"

    before = client.get("/api/vendor/earnings", headers=freshmart).json()
    assert before["payout_pending"] > 0
    vendor_id = order["vendor_orders"][0]["vendor_id"]
    settled = client.post(f"/api/admin/vendors/{vendor_id}/settle", headers=admin).json()
    assert settled["settled_count"] == 1 and settled["amount"] == 289 - 28.9
    after = client.get("/api/vendor/earnings", headers=freshmart).json()
    assert after["payout_settled"] == before["payout_settled"] + settled["amount"]


# ---------------------------------------------------------------- admin
def test_admin_approves_vendor(client, admin):
    pending = client.get("/api/admin/vendors", params={"status_filter": "pending"}, headers=admin).json()
    organic = next(v for v in pending if v["store_name"] == "Organic Valley")
    res = client.patch(f"/api/admin/vendors/{organic['id']}", json={"status": "approved", "commission_rate": "12.5"},
                       headers=admin)
    assert res.json()["status"] == "approved" and res.json()["commission_rate"] == 12.5

    vendor = login(client, "organic@example.com", "Vendor@123")
    assert client.post("/api/vendor/products", json={"name": "Raw Honey 250g", "price": "199"},
                       headers=vendor).status_code == 201


def test_admin_moderates_products_and_categories(client, admin, customer):
    bread = product_by_name(client, "Whole Wheat Bread 400g")
    client.patch(f"/api/admin/products/{bread['id']}", json={"is_active": False}, headers=admin)
    assert client.get(f"/api/products/{bread['id']}").status_code == 404
    client.patch(f"/api/admin/products/{bread['id']}", json={"is_active": True}, headers=admin)

    res = client.post("/api/admin/categories", json={"name": "Frozen Foods"}, headers=admin)
    assert res.status_code == 201 and res.json()["slug"] == "frozen-foods"
    assert client.post("/api/admin/categories", json={"name": "Frozen Foods"}, headers=admin).status_code == 409

    # non-admins are blocked from every admin route
    assert client.get("/api/admin/orders", headers=customer).status_code == 403
    orders = client.get("/api/admin/orders", headers=admin).json()
    assert len(orders) >= 3
    assert client.get("/api/admin/stats", headers=admin).json()["commission_earned"] > 0
