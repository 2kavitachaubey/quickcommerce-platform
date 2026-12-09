"""Playwright scraper base: load the platform's real search page in a headless
browser and CAPTURE the JSON its own frontend requests (network interception),
instead of reverse-engineering and replaying private API calls by hand.

Why a browser at all? Blinkit/Zepto are client-rendered SPAs: a plain
requests.get() returns an empty shell. Prices are also location-specific, so
the browser context is given a geolocation (a dark store serves each pincode).

Flow per query:
    robots.txt check  ->  open search URL  ->  collect JSON responses matching
    `api_pattern`  ->  scroll to trigger the next page (infinite scroll = pagination)
    until no new products or max_pages  ->  parse JSON  ->  fallback: JSON-LD, then
    CSS cards from the rendered HTML.

Compliance: one browser, low request rate, honest user agent, robots.txt respected.
On a challenge page / CAPTCHA we raise BlockedError and back off; we never
attempt to solve or evade access controls.
"""
from __future__ import annotations

import logging
import os
import re
from urllib.parse import quote_plus

from .base import BaseScraper, BlockedError, RateLimiter, ScrapedProduct, ScraperError, looks_blocked, robots_allowed
from .extract import CardSelectors, FieldMap, products_from_html_cards, products_from_json, products_from_jsonld

log = logging.getLogger("scrapers")

_ETA_RE = re.compile(r"(\d{1,3})\s*(?:mins?|minutes)\b", re.I)

# Default delivery location (Bengaluru). Override with SCRAPER_LAT / SCRAPER_LON.
DEFAULT_LAT = float(os.getenv("SCRAPER_LAT", "12.9716"))
DEFAULT_LON = float(os.getenv("SCRAPER_LON", "77.5946"))


class BrowserScraper(BaseScraper):
    search_url: str = ""               # with {query}
    api_pattern: re.Pattern[str]       # which network responses carry product JSON
    fields: FieldMap = FieldMap()
    product_url_template: str | None = None
    card_selectors: CardSelectors | None = None
    default_eta_minutes: int | None = None

    def __init__(self, headless: bool = True, rate_limiter: RateLimiter | None = None):
        self.headless = headless
        self.rate_limiter = rate_limiter or RateLimiter(min_interval=5.0, jitter=3.0)

    # ---- hooks a platform can override
    def prepare_context(self, context) -> None:
        """e.g. add location cookies the site expects."""

    def read_eta(self, page) -> int | None:
        try:
            text = page.locator("header").first.inner_text(timeout=2000)
        except Exception:  # noqa: BLE001  header missing / timeout -> use default
            return self.default_eta_minutes
        m = _ETA_RE.search(text)
        return int(m.group(1)) if m else self.default_eta_minutes

    # ---- main entry
    def search(self, query: str, max_pages: int = 3) -> list[ScrapedProduct]:
        try:
            from playwright.sync_api import TimeoutError as PWTimeout
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # optional dependency
            raise ScraperError("Install scraper extras: pip install -r requirements-scraper.txt "
                               "&& playwright install chromium") from exc

        url = self.search_url.format(query=quote_plus(query))
        if not robots_allowed(url):
            raise ScraperError(f"{self.slug}: robots.txt disallows {url}; not fetching")
        self.rate_limiter.wait(url)

        payloads: list[object] = []

        def on_response(response):
            if not self.api_pattern.search(response.url):
                return
            if "json" not in (response.headers.get("content-type") or ""):
                return
            try:
                payloads.append(response.json())
            except Exception:  # noqa: BLE001  body unavailable (redirect, aborted)
                log.debug("Could not read JSON from %s", response.url)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=self.headless)
            try:
                context = browser.new_context(
                    locale="en-IN",
                    geolocation={"latitude": DEFAULT_LAT, "longitude": DEFAULT_LON},
                    permissions=["geolocation"],
                    viewport={"width": 1366, "height": 900},
                )
                self.prepare_context(context)
                page = context.new_page()
                page.on("response", on_response)

                resp = page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                status = resp.status if resp else 0
                if looks_blocked(status, page.content()):
                    raise BlockedError(f"{self.slug}: challenge/blocked (HTTP {status})")
                try:
                    page.wait_for_load_state("networkidle", timeout=15_000)
                except PWTimeout:
                    pass

                # Pagination = infinite scroll: each scroll fires the next page request.
                for _ in range(max_pages - 1):
                    before = len(payloads)
                    page.mouse.wheel(0, 20_000)
                    page.wait_for_timeout(2_500)
                    if len(payloads) == before:
                        break

                eta = self.read_eta(page)
                html = page.content()
            finally:
                browser.close()

        products: list[ScrapedProduct] = []
        for payload in payloads:
            products += products_from_json(payload, self.slug, self.fields, self.product_url_template, eta)
        if not products:
            log.info("%s: no JSON captured for %r, falling back to HTML", self.slug, query)
            products = products_from_jsonld(html, self.slug)
        if not products and self.card_selectors:
            products = products_from_html_cards(html, self.slug, self.card_selectors)
        for p in products:
            p.delivery_eta_minutes = p.delivery_eta_minutes or eta
        log.info("%s: %d products for %r", self.slug, len(products), query)
        return _dedupe(products)


def _dedupe(products: list[ScrapedProduct]) -> list[ScrapedProduct]:
    seen, out = set(), []
    for p in products:
        key = p.platform_sku or p.name.lower()
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out
