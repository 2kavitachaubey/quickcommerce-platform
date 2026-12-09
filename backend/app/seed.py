"""Load demo data.

    python -m app.seed            # only if the database is empty
    python -m app.seed --reset    # DROP all tables and reseed (dev only!)

Price-comparison data is MOCK data based on the assessment's sample table
(Blinkit/Zepto); Instamart prices are illustrative. Real data replaces it via the
scraper pipeline, which upserts into the same product_prices table.
"""
import argparse
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .matching import make_match_key
from .models import (
    CatalogProduct,
    Category,
    Inventory,
    Platform,
    Product,
    ProductPrice,
    User,
    UserRole,
    Vendor,
    VendorStatus,
    utcnow,
)
from .security import hash_password

DEMO_PASSWORD = {"admin": "Admin@123", "vendor": "Vendor@123", "customer": "Customer@123"}


def _img(text: str) -> str:
    return f"https://placehold.co/300x300/png?text={text.replace(' ', '+')}"


# (name, brand, qty, category, {platform_slug: (price, mrp, in_stock, minutes_ago)})
COMPARISON_DATA = [
    ("Amul Taaza Toned Milk", "Amul", "500 ml", "Dairy",
     {"blinkit": (34, 34, True, 3), "zepto": (32, 34, True, 5), "instamart": (33, 34, True, 12)}),
    ("Tata Salt", "Tata", "1 kg", "Staples",
     {"blinkit": (28, 30, True, 4), "zepto": (26, 30, True, 2), "instamart": (27, 30, False, 20)}),
    ("Aashirvaad Whole Wheat Atta", "Aashirvaad", "5 kg", "Staples",
     {"blinkit": (265, 299, True, 6), "zepto": (259, 299, True, 1), "instamart": (262, 299, True, 9)}),
    ("Fortune Sunlite Refined Sunflower Oil", "Fortune", "1 L", "Staples",
     {"blinkit": (145, 165, True, 2), "zepto": (149, 165, True, 7), "instamart": (142, 165, True, 15)}),
    ("Maggi 2-Minute Masala Noodles", "Maggi", "70 g", "Snacks",
     {"blinkit": (14, 15, True, 3), "zepto": (15, 15, True, 4), "instamart": (14, 15, False, 30)}),
]

PLATFORMS = [
    # (name, slug, base_url, typical delivery minutes)
    ("Blinkit", "blinkit", "https://blinkit.com", 10),
    ("Zepto", "zepto", "https://www.zeptonow.com", 8),
    ("Swiggy Instamart", "instamart", "https://www.swiggy.com/instamart", 15),
]

# (vendor store, name, category, price, mrp, stock)
MARKETPLACE_PRODUCTS = [
    ("FreshMart Groceries", "Organic Basmati Rice 1kg", "Staples", "149.00", "180.00", 40),
    ("FreshMart Groceries", "Cold Pressed Groundnut Oil 1L", "Staples", "289.00", "320.00", 25),
    ("FreshMart Groceries", "Farm Fresh Paneer 200g", "Dairy", "95.00", "100.00", 3),
    ("Daily Needs Store", "Masala Peanuts 200g", "Snacks", "60.00", None, 60),
    ("Daily Needs Store", "Whole Wheat Bread 400g", "Bakery", "45.00", "50.00", 30),
    ("Daily Needs Store", "Greek Yogurt 400g", "Dairy", "120.00", "135.00", 0),
]


def seed(reset: bool = False) -> None:
    if reset:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        if db.scalar(select(User).limit(1)):
            print("Database already has data. Use --reset to wipe and reseed.")
            return

        categories = {
            name: Category(name=name, slug=name.lower()) for name in ["Dairy", "Staples", "Snacks", "Bakery"]
        }
        db.add_all(categories.values())

        # ---- users
        db.add(User(email="admin@example.com", full_name="Platform Admin", role=UserRole.admin,
                    password_hash=hash_password(DEMO_PASSWORD["admin"])))
        db.add(User(email="customer@example.com", full_name="Demo Customer", role=UserRole.customer,
                    password_hash=hash_password(DEMO_PASSWORD["customer"])))

        vendors: dict[str, Vendor] = {}
        for email, store, status, rate in [
            ("freshmart@example.com", "FreshMart Groceries", VendorStatus.approved, "10.00"),
            ("dailyneeds@example.com", "Daily Needs Store", VendorStatus.approved, "8.00"),
            ("organic@example.com", "Organic Valley", VendorStatus.pending, "10.00"),
        ]:
            user = User(email=email, full_name=f"{store} Owner", role=UserRole.vendor,
                        password_hash=hash_password(DEMO_PASSWORD["vendor"]))
            user.vendor = Vendor(store_name=store, status=status, commission_rate=Decimal(rate))
            db.add(user)
            vendors[store] = user.vendor

        # ---- marketplace products
        for store, name, cat, price, mrp, stock in MARKETPLACE_PRODUCTS:
            db.add(Product(
                vendor=vendors[store], category=categories[cat], name=name,
                description=f"{name} sold by {store}.",
                price=Decimal(price), mrp=Decimal(mrp) if mrp else None, image_url=_img(name),
                inventory=Inventory(quantity=stock),
            ))

        # ---- price comparison
        platforms = {}
        for name, slug, url, _eta in PLATFORMS:
            platforms[slug] = Platform(name=name, slug=slug, base_url=url)
        db.add_all(platforms.values())
        eta = {slug: e for _n, slug, _u, e in PLATFORMS}

        now = utcnow()
        for name, brand, qty, cat, per_platform in COMPARISON_DATA:
            cp = CatalogProduct(
                name=f"{name} {qty}", brand=brand, quantity_label=qty, category=categories[cat],
                match_key=make_match_key(brand, name, qty), image_url=_img(f"{brand} {qty}"),
            )
            for slug, (price, mrp, in_stock, minutes_ago) in per_platform.items():
                cp.prices.append(ProductPrice(
                    platform=platforms[slug],
                    platform_product_name=f"{name} ({qty})",
                    price=Decimal(price), mrp=Decimal(mrp), in_stock=in_stock,
                    delivery_eta_minutes=eta[slug],
                    product_url=f"{platforms[slug].base_url}/search?q={brand}",
                    scraped_at=now - timedelta(minutes=minutes_ago),
                ))
            db.add(cp)

        db.commit()
        print("Seeded: 5 users (1 admin, 3 vendors, 1 customer), 6 marketplace products, "
              "3 platforms, 5 comparison products.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop all tables before seeding")
    seed(reset=parser.parse_args().reset)
