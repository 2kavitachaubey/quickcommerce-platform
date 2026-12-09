"""Platform-specific configuration.

Everything that is specific to one site lives here as DATA (URLs, the API URL
pattern, which JSON keys hold which field), so when a site changes its frontend
only this file changes, not the scraping logic.

How these values were found (and how to re-check them when a scraper breaks):
  1. Open the site in Chrome, set a delivery location, search "milk".
  2. DevTools > Network > Fetch/XHR, search again, find the request whose JSON
     response contains the product names.
  3. Its URL path goes into `api_pattern`; the keys holding name/price/mrp/stock
     go into `FieldMap`; check whether prices are rupees or paise (3200 = ₹32).
These sites change often; treat the values below as a starting point to verify,
not a guarantee. tests/test_scrapers.py parses saved sample responses, so a
format change is caught by a failing test, not by silently wrong prices.
"""
import os
import re

from .browser import BrowserScraper
from .extract import CardSelectors, FieldMap


class BlinkitScraper(BrowserScraper):
    slug = "blinkit"
    search_url = os.getenv("BLINKIT_SEARCH_URL", "https://blinkit.com/s/?q={query}")
    api_pattern = re.compile(r"/v\d+/layout/search|/v\d+/search")
    fields = FieldMap(
        name=("name", "product_name", "display_name"),
        price=("price", "selling_price", "offer_price"),
        mrp=("mrp",),
        quantity=("unit", "weight", "variant"),
        sku=("product_id", "id"),
        in_stock=("in_stock", "is_available"),
        inventory=("inventory",),
        price_divisor=1,
    )
    product_url_template = "https://blinkit.com/prn/x/prid/{sku}"
    default_eta_minutes = 10


class ZeptoScraper(BrowserScraper):
    slug = "zepto"
    search_url = os.getenv("ZEPTO_SEARCH_URL", "https://www.zeptonow.com/search?query={query}")
    api_pattern = re.compile(r"search", re.I)
    fields = FieldMap(
        # price/stock sit on the variant response, name/brand one level down
        name=("product.name", "name"),
        price=("discountedSellingPrice", "sellingPrice"),
        mrp=("mrp",),
        brand=("product.brand", "brand"),
        quantity=("productVariant.formattedPacksize", "formattedPacksize", "packsize"),
        sku=("id", "productVariantId"),
        out_of_stock=("outOfStock",),
        inventory=("availableQuantity",),
        price_divisor=100,  # Zepto's API returns prices in paise
    )
    product_url_template = "https://www.zeptonow.com/pn/x/pvid/{sku}"
    default_eta_minutes = 10
    card_selectors = CardSelectors(
        card="[data-testid='product-card']",
        name="[data-testid='product-card-name']",
        price="[data-testid='product-card-price']",
    )


class InstamartScraper(BrowserScraper):
    slug = "instamart"
    search_url = os.getenv("INSTAMART_SEARCH_URL", "https://www.swiggy.com/instamart/search?custom_back=true&query={query}")
    api_pattern = re.compile(r"/api/instamart/search")
    fields = FieldMap(
        name=("display_name", "name"),
        price=("offer_price", "price"),
        mrp=("mrp", "store_price"),
        brand=("brand",),
        quantity=("sku_quantity_with_combo", "quantity"),
        sku=("product_id", "id"),
        in_stock=("in_stock",),
        price_divisor=1,
    )
    default_eta_minutes = 15
