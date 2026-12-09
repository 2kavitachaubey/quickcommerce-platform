"""Data pipeline: parsing saved platform responses, pagination/error handling,
cross-platform matching and the ingest upsert. No network access needed."""
import json
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import CatalogProduct, Platform, ProductPrice
from scrapers.base import BlockedError, RateLimiter, ScrapedProduct, ScraperError, looks_blocked
from scrapers.extract import parse_price, products_from_json, products_from_jsonld
from scrapers.feed import JsonFeedScraper
from scrapers.mock import MockScraper
from scrapers.pipeline import CatalogMatcher, ingest
from scrapers.platforms import BlinkitScraper, ZeptoScraper

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- parsing
@pytest.mark.parametrize("raw, divisor, expected", [
    ("₹1,234.50", 1, Decimal("1234.50")),
    (3200, 100, Decimal("32.00")),
    ("MRP ₹34", 1, Decimal("34.00")),
    (0, 1, None),
    ("free", 1, None),
    (None, 1, None),
])
def test_parse_price(raw, divisor, expected):
    assert parse_price(raw, divisor) == expected


def test_zepto_sample_nested_fields_and_paise():
    items = products_from_json(load("zepto_search_sample.json"), "zepto", ZeptoScraper.fields)
    assert [i.name for i in items] == ["Amul Taaza Toned Milk", "Tata Salt"]
    milk, salt = items
    assert milk.price == Decimal("32.00") and milk.mrp == Decimal("34.00")
    assert milk.brand == "Amul" and milk.quantity_label == "500 ml" and milk.platform_sku == "pv-1001"
    assert milk.discount_percent == 5.9
    assert salt.in_stock is False


def test_blinkit_sample_dedupes_and_reads_stock():
    items = products_from_json(load("blinkit_search_sample.json"), "blinkit", BlinkitScraper.fields,
                               BlinkitScraper.product_url_template)
    assert len(items) == 2  # product 556 appeared twice
    milk, oil = items
    assert milk.in_stock and milk.product_url.endswith("/556")
    assert oil.price == Decimal("145.00") and oil.mrp == Decimal("165.00") and oil.in_stock is False


def test_jsonld_fallback_skips_broken_blocks():
    items = products_from_jsonld((FIXTURES / "jsonld_page.html").read_text(encoding="utf-8"), "instamart")
    assert [(i.name, i.brand, i.in_stock) for i in items] == [
        ("Maggi 2-Minute Masala Noodles 70 g", "Maggi", True),
        ("Tata Salt 1 kg", "Tata", False),
    ]


def test_block_detection():
    assert looks_blocked(403, "")
    assert looks_blocked(200, "<html><div id='cf-chl-widget'></div>")
    assert not looks_blocked(200, "<html>products</html>")


# ---------------------------------------------------------------- requests feed: pagination & errors
class FakeResponse:
    def __init__(self, status, payload):
        self.status_code, self._payload = status, payload
        self.text = json.dumps(payload) if isinstance(payload, dict) else str(payload)

    def json(self):
        if not isinstance(self._payload, dict):
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls, self.headers = list(responses), [], {}

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        return self.responses.pop(0)


def feed(session):
    return JsonFeedScraper("zepto", "https://feed.example/products", session=session,
                           rate_limiter=RateLimiter(min_interval=0, jitter=0))


def test_feed_follows_page_numbers_until_last_page():
    page = lambda n, total: FakeResponse(200, {"items": [{"name": f"Item {n}", "price": n * 10}], "total_pages": total})  # noqa: E731
    session = FakeSession([page(1, 3), page(2, 3), page(3, 3)])
    items = feed(session).search("milk", max_pages=5)
    assert [i.name for i in items] == ["Item 1", "Item 2", "Item 3"]
    assert [c[1]["page"] for c in session.calls] == [1, 2, 3]


def test_feed_follows_next_cursor_and_respects_max_pages():
    nxt = FakeResponse(200, {"items": [{"name": "A", "price": 1}], "next": "https://feed.example/p?cursor=x"})
    session = FakeSession([nxt, nxt, nxt])
    assert len(feed(session).search("milk", max_pages=2)) == 2
    assert session.calls[1] == ("https://feed.example/p?cursor=x", None)


def test_feed_errors():
    with pytest.raises(BlockedError):
        feed(FakeSession([FakeResponse(429, {"error": "slow down"})])).search("x")
    with pytest.raises(ScraperError):
        feed(FakeSession([FakeResponse(500, {"error": "boom"})])).search("x")
    with pytest.raises(ScraperError):
        feed(FakeSession([FakeResponse(200, "<html>maintenance</html>")])).search("x")


# ---------------------------------------------------------------- matching & ingest (uses seeded DB)
def sp(name, price, platform="blinkit", **kw):
    return ScrapedProduct(platform=platform, name=name, price=Decimal(price), **kw)


def test_matcher_exact_fuzzy_and_quantity_guard(client):
    with SessionLocal() as db:
        m = CatalogMatcher(db)
        cp, how = m.match(sp("Amul Taaza Toned Fresh Milk (500 ml)", 34, brand="Amul"))
        assert how == "exact" and cp.brand == "Amul"
        cp, how = m.match(sp("Tata Salt Iodized (1 kg)", 28))  # brand guessed from name
        assert how == "fuzzy" and cp.name.startswith("Tata Salt")
        assert m.match(sp("Tata Salt 2 kg", 50))[0] is None            # different size
        assert m.match(sp("Amul Full Cream Milk 500 ml", 35))[0] is None  # different variant


def test_ingest_upserts_prices_and_creates_new_products(client):
    with SessionLocal() as db:
        zepto = db.scalar(select(Platform).where(Platform.slug == "zepto"))
        before = db.scalar(select(ProductPrice).join(CatalogProduct).where(
            ProductPrice.platform_id == zepto.id, CatalogProduct.brand == "Amul"))
        old_time = before.scraped_at

        stats = ingest(db, "zepto", MockScraper("zepto", seed=1).search("") )
        assert stats.received == 6 and stats.created == 1 and stats.prices_updated == 6
        assert stats.matched_exact + stats.matched_fuzzy == 5

        db.expire_all()
        after = db.get(ProductPrice, before.id)
        assert after.scraped_at > old_time.replace(tzinfo=after.scraped_at.tzinfo)
        assert db.scalar(select(CatalogProduct).where(CatalogProduct.brand == "Britannia")) is not None

        # running again matches the newly created product instead of duplicating it
        again = ingest(db, "zepto", MockScraper("zepto", seed=2).search(""))
        assert again.created == 0


def test_ingest_skips_implausible_price_jump(client):
    with SessionLocal() as db:
        stats = ingest(db, "blinkit", [sp("Tata Salt 1 kg", 2800, brand="Tata")])  # paise read as rupees
        assert stats.skipped == 1 and stats.prices_updated == 0


def test_admin_refresh_endpoint(client):
    token = client.post("/api/auth/login", data={"username": "admin@example.com", "password": "Admin@123"}).json()
    res = client.post("/api/admin/refresh-prices", params={"platform": "instamart"},
                      headers={"Authorization": f"Bearer {token['access_token']}"})
    assert res.status_code == 200
    assert res.json()[0]["platform"] == "instamart" and res.json()[0]["prices_updated"] > 0
