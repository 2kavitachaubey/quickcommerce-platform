"""Shared scraper building blocks.

    ScrapedProduct   - the one shape every platform scraper returns
    RateLimiter      - minimum gap between requests to the same host (+ jitter)
    build_session    - requests.Session with retries + exponential backoff on 429/5xx
    robots_allowed   - honour robots.txt before fetching a URL
    BlockedError     - raised when the site answers with a bot challenge / CAPTCHA.
                       We STOP and back off; we never try to solve or evade it.
    BaseScraper      - interface: search(query, max_pages) -> list[ScrapedProduct]
"""
from __future__ import annotations

import logging
import random
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger("scrapers")

USER_AGENT = "QuickCompareBot/0.1 (+price-comparison research; contact via repo README)"


@dataclass
class ScrapedProduct:
    platform: str                      # platform slug: blinkit / zepto / instamart / mock
    name: str                          # exactly as the platform shows it
    price: Decimal                     # selling price in rupees
    mrp: Decimal | None = None
    brand: str | None = None
    quantity_label: str | None = None  # "500 ml"
    in_stock: bool = True
    image_url: str | None = None
    platform_sku: str | None = None
    product_url: str | None = None
    delivery_eta_minutes: int | None = None
    scraped_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def discount_percent(self) -> float | None:
        if self.mrp and self.mrp > self.price:
            return round(float((self.mrp - self.price) / self.mrp * 100), 1)
        return None


class ScraperError(Exception):
    pass


class BlockedError(ScraperError):
    """Bot challenge, CAPTCHA, or 403. The pipeline backs off this platform."""


class RateLimiter:
    """At most one request per `min_interval` seconds per host, plus random jitter so
    requests don't arrive on an exact beat. Thread-safe (the scheduler may run jobs
    for different platforms in parallel)."""

    def __init__(self, min_interval: float = 2.0, jitter: float = 1.0):
        self.min_interval = min_interval
        self.jitter = jitter
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, url: str) -> None:
        host = urlparse(url).netloc
        with self._lock:
            now = time.monotonic()
            gap = self.min_interval + random.uniform(0, self.jitter)
            sleep_for = self._last.get(host, 0) + gap - now
            self._last[host] = now + max(sleep_for, 0)
        if sleep_for > 0:
            time.sleep(sleep_for)


def build_session(total_retries: int = 3, backoff: float = 1.5) -> requests.Session:
    """Retries 429/5xx with exponential backoff (1.5s, 3s, 6s), honouring Retry-After."""
    retry = Retry(
        total=total_retries,
        backoff_factor=backoff,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET", "POST"),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.mount("http://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json, text/html;q=0.9"})
    return session


_robots_cache: dict[str, RobotFileParser] = {}


def robots_allowed(url: str, user_agent: str = USER_AGENT) -> bool:
    parts = urlparse(url)
    root = f"{parts.scheme}://{parts.netloc}"
    parser = _robots_cache.get(root)
    if parser is None:
        parser = RobotFileParser(f"{root}/robots.txt")
        try:
            parser.read()
        except OSError:
            log.warning("Could not read robots.txt for %s; treating as disallowed", root)
            return False
        _robots_cache[root] = parser
    return parser.can_fetch(user_agent, url)


_CHALLENGE_MARKERS = ("cf-chl", "challenge-platform", "captcha", "verify you are human", "access denied")


def looks_blocked(status_code: int, body: str) -> bool:
    if status_code in (403, 429):
        return True
    head = body[:5000].lower()
    return any(marker in head for marker in _CHALLENGE_MARKERS)


class BaseScraper(ABC):
    slug: str = ""

    @abstractmethod
    def search(self, query: str, max_pages: int = 3) -> list[ScrapedProduct]:
        """Return products for one search query, following pagination up to max_pages."""
