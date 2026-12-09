"""Offline scraper used for demos, tests and the "Refresh prices" button.

It behaves like the real ones: each platform names products DIFFERENTLY (so the
matcher has real work to do), prices drift a little every run, stock flips
occasionally, and one product exists only on some platforms.
"""
from __future__ import annotations

import random
from decimal import Decimal

from .base import BaseScraper, ScrapedProduct

# canonical: (brand, base price, mrp) ; per-platform display names
CATALOG = {
    "amul-milk": ("Amul", 33, 34, {
        "blinkit": "Amul Taaza Toned Fresh Milk (500 ml)",
        "zepto": "Amul Taaza Toned Milk 500ml Pouch",
        "instamart": "Amul Taaza Toned Milk - 500 ml",
    }),
    "tata-salt": ("Tata", 27, 30, {
        "blinkit": "Tata Salt Iodized (1 kg)",
        "zepto": "Tata Salt 1kg",
        "instamart": "Tata Salt - Iodised, 1 kg",
    }),
    "atta": ("Aashirvaad", 262, 299, {
        "blinkit": "Aashirvaad Whole Wheat Atta (5 kg)",
        "zepto": "Aashirvaad Atta Whole Wheat 5 Kg",
        "instamart": "Aashirvaad Shudh Chakki Whole Wheat Atta 5 kg",
    }),
    "oil": ("Fortune", 146, 165, {
        "blinkit": "Fortune Sunlite Refined Sunflower Oil (1 l)",
        "zepto": "Fortune Sunlite Refined Sunflower Oil 1L Pouch",
        "instamart": "Fortune Sunlite Refined Sunflower Oil - 1 L",
    }),
    "maggi": ("Maggi", 14, 15, {
        "blinkit": "Maggi 2-Minute Masala Noodles (70 g)",
        "zepto": "Maggi Masala Noodles 70g",
        "instamart": "Maggi 2-Minute Instant Masala Noodles 70 g",
    }),
    "bread": ("Britannia", 48, 50, {   # new item, not in the seed catalogue
        "blinkit": "Britannia 100% Whole Wheat Bread (400 g)",
        "zepto": "Britannia Whole Wheat Bread 400g",
    }),
}

ETA = {"blinkit": (8, 14), "zepto": (6, 12), "instamart": (12, 25)}


class MockScraper(BaseScraper):
    def __init__(self, platform: str, seed: int | None = None):
        self.slug = platform
        self.rng = random.Random(seed)

    def search(self, query: str, max_pages: int = 3) -> list[ScrapedProduct]:
        words = query.lower().split()
        out = []
        for sku, (brand, base, mrp, names) in CATALOG.items():
            name = names.get(self.slug)
            if name is None or not all(w in name.lower() for w in words):
                continue
            price = max(1, base + self.rng.choice([-3, -2, -1, 0, 0, 1, 2, 3]))
            out.append(ScrapedProduct(
                platform=self.slug,
                name=name,
                brand=brand,
                price=Decimal(price),
                mrp=Decimal(max(mrp, price)),
                in_stock=self.rng.random() > 0.1,
                platform_sku=f"{self.slug}-{sku}",
                image_url=f"https://placehold.co/300x300/png?text={brand}",
                delivery_eta_minutes=self.rng.randint(*ETA.get(self.slug, (10, 20))),
            ))
        return out
