from app.matching import make_match_key, parse_quantity


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_search_highlights_lowest_in_stock_price(client):
    res = client.get("/api/compare/search", params={"q": "salt"})
    assert res.status_code == 200
    [salt] = res.json()
    assert salt["lowest_price"] == 26 and salt["lowest_platform"] == "Zepto"
    lowest = [p for p in salt["prices"] if p["is_lowest"]]
    assert [p["platform_slug"] for p in lowest] == ["zepto"]
    # Instamart is out of stock and must never be marked lowest
    insta = next(p for p in salt["prices"] if p["platform_slug"] == "instamart")
    assert insta["in_stock"] is False and insta["is_lowest"] is False


def test_search_multiword_and_sort(client):
    assert len(client.get("/api/compare/search", params={"q": "amul milk"}).json()) == 1
    prices = [r["lowest_price"] for r in client.get("/api/compare/search", params={"sort": "price_desc"}).json()]
    assert prices == sorted(prices, reverse=True)


def test_platform_filter(client):
    res = client.get("/api/compare/search", params={"platforms": ["blinkit"]}).json()
    assert all(p["platform_slug"] == "blinkit" for r in res for p in r["prices"])


def test_invalid_price_range_rejected(client):
    assert client.get("/api/compare/search", params={"min_price": 100, "max_price": 10}).status_code == 422


def test_login_and_me(client):
    res = client.post("/api/auth/login", data={"username": "admin@example.com", "password": "Admin@123"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["role"] == "admin"


def test_wrong_password_and_no_token(client):
    assert client.post("/api/auth/login", data={"username": "admin@example.com", "password": "nope"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_vendor_registration_requires_store_name(client):
    body = {"email": "v2@example.com", "password": "Secret@123", "full_name": "New Vendor", "role": "vendor"}
    assert client.post("/api/auth/register", json=body).status_code == 422
    assert client.post("/api/auth/register", json={**body, "store_name": "New Store"}).status_code == 201


def test_match_key_unifies_platform_names():
    assert parse_quantity("Aashirvaad Atta 5kg") == "5000g"
    a = make_match_key("Amul", "Amul Taaza Toned Fresh Milk (500 ml)")
    b = make_match_key("Amul", "Amul Taaza Toned Milk 500ml Pouch")
    assert a == b
