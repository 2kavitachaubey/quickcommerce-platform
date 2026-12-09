"""Scraped products -> database.

For each ScrapedProduct:
  1. MATCH it to a canonical catalog_products row
       a. exact match_key  (brand | core words | quantity in base units)
       b. fuzzy: same brand AND same quantity, rapidfuzz token_set_ratio >= 90,
          and no "variant" word differs (toned vs full cream, masala vs plain...)
       c. otherwise create a new catalog product
     Quantity must ALWAYS match exactly: 500 ml and 1 L are different products
     even if the names are identical.
  2. SANITY-CHECK the price: a >60 % jump vs the last observed price is far more
     likely a parser bug (e.g. paise read as rupees) than a real change, so it is
     skipped and logged instead of shown to users.
  3. UPSERT product_prices (one row per catalog product + platform) and stamp
     scraped_at = the "last updated" time shown in the UI.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from decimal import Decimal

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.matching import name_words, make_match_key, parse_quantity
from app.models import CatalogProduct, Platform, ProductPrice

from .base import ScrapedProduct

log = logging.getLogger("scrapers")

FUZZY_THRESHOLD = 90
MAX_PRICE_JUMP = Decimal("0.60")
_VARIANT_WORDS = {
    "toned", "double", "full", "cream", "skimmed", "slim", "lite", "light", "low", "fat", "diet", "zero",
    "sugar", "free", "chocolate", "strawberry", "vanilla", "mango", "masala", "plain", "salted", "unsalted",
    "brown", "white", "multigrain", "organic", "spicy", "classic", "gold", "premium",
}


@dataclass
class IngestStats:
    platform: str
    received: int = 0
    matched_exact: int = 0
    matched_fuzzy: int = 0
    created: int = 0
    prices_updated: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


class CatalogMatcher:
    """Loads the catalogue once per run and matches many scraped items against it."""

    def __init__(self, db: Session):
        self.db = db
        self.products = list(db.scalars(select(CatalogProduct)))
        self.by_key = {p.match_key: p for p in self.products}
        self.brands = sorted({p.brand for p in self.products if p.brand}, key=len, reverse=True)

    def guess_brand(self, sp: ScrapedProduct) -> str:
        if sp.brand:
            return sp.brand
        lower = sp.name.lower()
        for brand in self.brands:  # a known brand at the start of the name
            if lower.startswith(brand.lower()):
                return brand
        return sp.name.split()[0]

    def match(self, sp: ScrapedProduct) -> tuple[CatalogProduct | None, str]:
        brand = self.guess_brand(sp)
        key = make_match_key(brand, sp.name, sp.quantity_label)
        if key in self.by_key:
            return self.by_key[key], "exact"

        qty = parse_quantity(sp.quantity_label or "") or parse_quantity(sp.name)
        if qty is None:
            return None, key
        brand_l = brand.lower()
        core = set(name_words(sp.name)) - set(name_words(brand))
        best, best_score = None, 0.0
        for cand in self.products:
            if (cand.brand or "").lower() != brand_l:
                continue
            if (parse_quantity(cand.quantity_label or "") or parse_quantity(cand.name)) != qty:
                continue
            cand_core = set(name_words(cand.name)) - set(name_words(cand.brand or ""))
            if (core ^ cand_core) & _VARIANT_WORDS:
                continue  # e.g. "toned" vs "full cream": different product
            score = fuzz.token_set_ratio(" ".join(sorted(core)), " ".join(sorted(cand_core)))
            if score > best_score:
                best, best_score = cand, score
        if best is not None and best_score >= FUZZY_THRESHOLD:
            return best, "fuzzy"
        return None, key

    def create(self, sp: ScrapedProduct, key: str) -> CatalogProduct:
        cp = CatalogProduct(
            name=sp.name, brand=self.guess_brand(sp), quantity_label=sp.quantity_label,
            match_key=key, image_url=sp.image_url,
        )
        self.db.add(cp)
        self.db.flush()
        self.products.append(cp)
        self.by_key[key] = cp
        return cp


def ingest(db: Session, platform_slug: str, scraped: list[ScrapedProduct]) -> IngestStats:
    stats = IngestStats(platform=platform_slug, received=len(scraped))
    platform = db.scalar(select(Platform).where(Platform.slug == platform_slug))
    if platform is None or not platform.is_active:
        stats.errors.append(f"platform '{platform_slug}' missing or disabled")
        return stats

    matcher = CatalogMatcher(db)
    existing = {
        pp.catalog_product_id: pp
        for pp in db.scalars(select(ProductPrice).where(ProductPrice.platform_id == platform.id))
    }

    for sp in scraped:
        cp, how = matcher.match(sp)
        if cp is None:
            cp = matcher.create(sp, how)
            stats.created += 1
        elif how == "exact":
            stats.matched_exact += 1
        else:
            stats.matched_fuzzy += 1

        row = existing.get(cp.id)
        if row is not None and row.price and abs(sp.price - row.price) / row.price > MAX_PRICE_JUMP:
            msg = f"{sp.name}: price {row.price} -> {sp.price} looks wrong, skipped"
            log.warning("%s: %s", platform_slug, msg)
            stats.errors.append(msg)
            stats.skipped += 1
            continue
        if row is None:
            row = ProductPrice(catalog_product_id=cp.id, platform_id=platform.id)
            db.add(row)
            existing[cp.id] = row
        row.platform_product_name = sp.name[:255]
        row.platform_sku = sp.platform_sku
        row.price = sp.price
        row.mrp = sp.mrp
        row.in_stock = sp.in_stock
        row.delivery_eta_minutes = sp.delivery_eta_minutes
        row.product_url = sp.product_url
        row.scraped_at = sp.scraped_at
        if cp.image_url is None and sp.image_url:
            cp.image_url = sp.image_url
        stats.prices_updated += 1

    db.commit()
    log.info("ingest %s: %s", platform_slug, stats)
    return stats
