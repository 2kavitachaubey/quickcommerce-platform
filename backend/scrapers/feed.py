"""Plain `requests` scraper for a paginated JSON API (no browser needed).

This is the preferred path whenever a permitted API exists: a partner/affiliate
product feed, a licensed data provider, or a platform's documented API. It is
~100x cheaper than a browser and far more stable.

Shows: session with retry/backoff, rate limiting, pagination (page numbers or a
`next` cursor/URL), HTTP error handling, block detection and JSON parsing.
"""
from __future__ import annotations

import logging

import requests

from .base import BaseScraper, BlockedError, RateLimiter, ScrapedProduct, ScraperError, build_session, looks_blocked
from .extract import FieldMap, products_from_json

log = logging.getLogger("scrapers")


class JsonFeedScraper(BaseScraper):
    def __init__(
        self,
        slug: str,
        endpoint: str,                    # e.g. https://partner.example.com/v1/products
        fields: FieldMap = FieldMap(),
        api_key: str | None = None,
        page_size: int = 50,
        session: requests.Session | None = None,
        rate_limiter: RateLimiter | None = None,
        eta_minutes: int | None = None,
    ):
        self.slug = slug
        self.endpoint = endpoint
        self.fields = fields
        self.page_size = page_size
        self.session = session or build_session()
        self.rate_limiter = rate_limiter or RateLimiter(min_interval=1.0, jitter=0.5)
        self.eta_minutes = eta_minutes
        if api_key:
            self.session.headers["Authorization"] = f"Bearer {api_key}"

    def _get(self, url: str, params: dict | None) -> dict:
        self.rate_limiter.wait(url)
        try:
            resp = self.session.get(url, params=params, timeout=20)
        except requests.RequestException as exc:  # DNS, timeout, connection reset (after retries)
            raise ScraperError(f"{self.slug}: request failed: {exc}") from exc
        if looks_blocked(resp.status_code, resp.text):
            raise BlockedError(f"{self.slug}: blocked (HTTP {resp.status_code})")
        if resp.status_code >= 400:
            raise ScraperError(f"{self.slug}: HTTP {resp.status_code} from {url}")
        try:
            return resp.json()
        except ValueError as exc:
            raise ScraperError(f"{self.slug}: response was not JSON") from exc

    def search(self, query: str, max_pages: int = 3) -> list[ScrapedProduct]:
        products: list[ScrapedProduct] = []
        url, params = self.endpoint, {"q": query, "page": 1, "page_size": self.page_size}
        for page in range(1, max_pages + 1):
            data = self._get(url, params)
            batch = products_from_json(data.get("items", data), self.slug, self.fields, eta_minutes=self.eta_minutes)
            products += batch
            log.debug("%s page %d: %d products", self.slug, page, len(batch))

            # Support both pagination styles.
            if data.get("next"):                 # cursor / next-URL style
                url, params = data["next"], None
            elif data.get("total_pages", 0) > page and batch:   # page-number style
                params = {**(params or {}), "page": page + 1}
            else:
                break
        return products
