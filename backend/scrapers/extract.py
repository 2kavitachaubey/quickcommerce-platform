"""Turning raw responses into ScrapedProduct objects.

Two strategies, tried in this order:

1. JSON API responses (preferred). Quick-commerce web apps render product grids
   from JSON returned by their own search APIs. That JSON is far more stable and
   complete than the HTML (it has SKU ids, MRP, stock flags, ETA). We find it in
   the browser's DevTools > Network tab, then capture it with Playwright.
   Field names differ per platform and change over time, so instead of hard-coding
   one path like data["response"]["snippets"][3]["data"], `find_product_dicts`
   walks the whole JSON tree and picks out every dict that LOOKS like a product
   (has a name-like key AND a price-like key). A `FieldMap` per platform says
   which keys to read.

2. HTML (fallback) with BeautifulSoup: first schema.org JSON-LD
   (<script type="application/ld+json">), which many sites embed for SEO,
   then CSS selectors as a last resort.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from bs4 import BeautifulSoup

from app.matching import parse_quantity

from .base import ScrapedProduct

_PRICE_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)")


def parse_price(value: Any, divisor: int = 1) -> Decimal | None:
    """'₹1,234.50' -> 1234.50 ; 3200 with divisor=100 (price in paise) -> 32.00"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        number = Decimal(str(value))
    else:
        m = _PRICE_RE.search(str(value))
        if not m:
            return None
        try:
            number = Decimal(m.group(1).replace(",", ""))
        except InvalidOperation:
            return None
    if number <= 0:
        return None
    return (number / divisor).quantize(Decimal("0.01"))


@dataclass(frozen=True)
class FieldMap:
    """Which JSON keys hold which field, for one platform. First key found wins.
    Keys may be dotted paths when a platform nests data: "product.name"."""

    name: tuple[str, ...] = ("name", "product_name", "display_name", "title")
    price: tuple[str, ...] = ("selling_price", "sellingPrice", "discountedSellingPrice", "offer_price", "price", "sp")
    mrp: tuple[str, ...] = ("mrp", "MRP", "max_retail_price", "original_price")
    brand: tuple[str, ...] = ("brand", "brand_name", "brandName")
    quantity: tuple[str, ...] = ("unit", "quantity", "pack_size", "packsize", "weight", "variant")
    image: tuple[str, ...] = ("image_url", "imageUrl", "image", "images", "thumbnail")
    sku: tuple[str, ...] = ("product_id", "productId", "id", "sku", "skuId")
    in_stock: tuple[str, ...] = ("in_stock", "inStock", "available", "is_available")
    out_of_stock: tuple[str, ...] = ("out_of_stock", "outOfStock", "is_sold_out", "soldOut")
    inventory: tuple[str, ...] = ("inventory", "available_quantity", "availableQuantity")
    price_divisor: int = 1  # some APIs return paise: set 100


def _get_path(d: Any, path: str) -> Any:
    """'product.name' -> d['product']['name'] (None if any step is missing)."""
    for part in path.split("."):
        if not isinstance(d, dict) or part not in d:
            return None
        d = d[part]
    return d


def _first(d: dict, keys: tuple[str, ...]) -> Any:
    """First non-empty value among the keys; a key may be a dotted path."""
    for k in keys:
        value = _get_path(d, k)
        if value not in (None, "", []):
            return value
    return None


def _as_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, dict):  # e.g. {"name": "Amul"} or {"text": "500 ml"}
        value = _first(value, ("name", "text", "value", "label"))
    if isinstance(value, list):
        value = value[0] if value else None
        return _as_text(value)
    return str(value).strip() or None


def find_product_dicts(node: Any, fields: FieldMap) -> Iterator[dict]:
    """Depth-first walk yielding every dict that has a name AND a price.
    Does not descend into a product once found (its variants are separate dicts)."""
    if isinstance(node, dict):
        if _first(node, fields.name) is not None and _first(node, fields.price) is not None:
            yield node
            return
        for value in node.values():
            yield from find_product_dicts(value, fields)
    elif isinstance(node, list):
        for item in node:
            yield from find_product_dicts(item, fields)


def _stock(d: dict, fields: FieldMap) -> bool:
    oos = _first(d, fields.out_of_stock)
    if isinstance(oos, bool):
        return not oos
    flag = _first(d, fields.in_stock)
    if isinstance(flag, bool):
        return flag
    qty = _first(d, fields.inventory)
    if isinstance(qty, (int, float)):
        return qty > 0
    return True


def products_from_json(payload: Any, platform: str, fields: FieldMap = FieldMap(),
                       url_template: str | None = None, eta_minutes: int | None = None) -> list[ScrapedProduct]:
    out: list[ScrapedProduct] = []
    seen: set[str] = set()
    for d in find_product_dicts(payload, fields):
        name = _as_text(_first(d, fields.name))
        price = parse_price(_first(d, fields.price), fields.price_divisor)
        if not name or price is None:
            continue
        mrp = parse_price(_first(d, fields.mrp), fields.price_divisor)
        sku = _as_text(_first(d, fields.sku))
        key = sku or name
        if key in seen:  # the same product often appears in several widgets
            continue
        seen.add(key)
        qty = _as_text(_first(d, fields.quantity))
        out.append(ScrapedProduct(
            platform=platform,
            name=name,
            price=price,
            mrp=mrp if mrp and mrp >= price else None,
            brand=_as_text(_first(d, fields.brand)),
            quantity_label=qty if qty and parse_quantity(qty) else None,
            in_stock=_stock(d, fields),
            image_url=_as_text(_first(d, fields.image)),
            platform_sku=sku,
            product_url=url_template.format(sku=sku) if url_template and sku else None,
            delivery_eta_minutes=eta_minutes,
        ))
    return out


# ---------------------------------------------------------------- HTML fallback
def products_from_jsonld(html: str, platform: str) -> list[ScrapedProduct]:
    """schema.org Product / ItemList embedded as JSON-LD."""
    soup = BeautifulSoup(html, "html.parser")
    out: list[ScrapedProduct] = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except json.JSONDecodeError:
            continue
        for item in _jsonld_products(data):
            offers = item.get("offers") or {}
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            price = parse_price(offers.get("price") or offers.get("lowPrice"))
            if not item.get("name") or price is None:
                continue
            brand = item.get("brand")
            out.append(ScrapedProduct(
                platform=platform,
                name=str(item["name"]).strip(),
                price=price,
                brand=_as_text(brand),
                in_stock="InStock" in str(offers.get("availability", "InStock")),
                image_url=_as_text(item.get("image")),
                platform_sku=_as_text(item.get("sku") or item.get("productID")),
                product_url=item.get("url") or offers.get("url"),
            ))
    return out


def _jsonld_products(data: Any) -> Iterator[dict]:
    if isinstance(data, list):
        for d in data:
            yield from _jsonld_products(d)
    elif isinstance(data, dict):
        kind = data.get("@type")
        if kind == "Product":
            yield data
        elif kind == "ItemList":
            for el in data.get("itemListElement", []):
                yield from _jsonld_products(el.get("item", el) if isinstance(el, dict) else el)
        elif "@graph" in data:
            yield from _jsonld_products(data["@graph"])


@dataclass(frozen=True)
class CardSelectors:
    """CSS selectors for product cards when neither JSON nor JSON-LD is available.
    The most brittle option: class names change with every frontend deploy."""

    card: str
    name: str
    price: str
    mrp: str | None = None
    image: str | None = "img"
    out_of_stock: str | None = None


def products_from_html_cards(html: str, platform: str, sel: CardSelectors) -> list[ScrapedProduct]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[ScrapedProduct] = []
    for card in soup.select(sel.card):
        name_el, price_el = card.select_one(sel.name), card.select_one(sel.price)
        price = parse_price(price_el.get_text()) if price_el else None
        if not name_el or price is None:
            continue
        mrp_el = card.select_one(sel.mrp) if sel.mrp else None
        img = card.select_one(sel.image) if sel.image else None
        out.append(ScrapedProduct(
            platform=platform,
            name=name_el.get_text(strip=True),
            price=price,
            mrp=parse_price(mrp_el.get_text()) if mrp_el else None,
            image_url=img.get("src") if img else None,
            in_stock=not (sel.out_of_stock and card.select_one(sel.out_of_stock)),
        ))
    return out
