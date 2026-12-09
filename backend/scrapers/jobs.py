"""One refresh job = scrape a list of queries on one platform and ingest the results.
Used by the CLI (scrapers.run), the scheduler (scrapers.scheduler) and the admin
"Refresh prices" endpoint.

Source selection (env SCRAPER_SOURCE):
    mock  (default) - offline MockScraper; safe for demos and CI
    live            - real BrowserScraper for that platform (Playwright)
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import asdict

from app.database import SessionLocal

from .base import BaseScraper, BlockedError, ScrapedProduct, ScraperError
from .mock import MockScraper
from .pipeline import IngestStats, ingest

log = logging.getLogger("scrapers")

DEFAULT_QUERIES = ["amul milk", "tata salt", "aashirvaad atta", "fortune oil", "maggi", "bread"]
PLATFORMS = ["blinkit", "zepto", "instamart"]

# Circuit breaker: after a block, leave the platform alone for a while, doubling each time.
_cooldown_until: dict[str, float] = {}
_strikes: dict[str, int] = {}
BASE_COOLDOWN_S = 3600
MAX_COOLDOWN_S = 24 * 3600


def get_scraper(platform: str, source: str | None = None) -> BaseScraper:
    source = source or os.getenv("SCRAPER_SOURCE", "mock")
    if source == "mock":
        return MockScraper(platform)
    from .platforms import BlinkitScraper, InstamartScraper, ZeptoScraper

    live = {"blinkit": BlinkitScraper, "zepto": ZeptoScraper, "instamart": InstamartScraper}
    if platform not in live:
        raise ValueError(f"No live scraper for '{platform}'")
    return live[platform]()


def refresh_platform(platform: str, queries: list[str] | None = None, source: str | None = None,
                     max_pages: int = 2) -> IngestStats:
    if time.time() < _cooldown_until.get(platform, 0):
        stats = IngestStats(platform=platform)
        stats.errors.append("platform in cooldown after being blocked; skipped")
        return stats

    scraper = get_scraper(platform, source)
    scraped: list[ScrapedProduct] = []
    errors: list[str] = []
    for q in queries or DEFAULT_QUERIES:
        try:
            scraped += scraper.search(q, max_pages=max_pages)
        except BlockedError as exc:
            strikes = _strikes[platform] = _strikes.get(platform, 0) + 1
            wait = min(BASE_COOLDOWN_S * 2 ** (strikes - 1), MAX_COOLDOWN_S)
            _cooldown_until[platform] = time.time() + wait
            log.error("%s blocked; cooling down %ds: %s", platform, wait, exc)
            errors.append(str(exc))
            break  # stop hitting a site that is pushing back
        except ScraperError as exc:  # one bad query shouldn't kill the run
            log.warning("%s query %r failed: %s", platform, q, exc)
            errors.append(str(exc))
    else:
        _strikes.pop(platform, None)

    with SessionLocal() as db:
        stats = ingest(db, platform, scraped)
    stats.errors = errors + stats.errors
    return stats


def refresh_all(platforms: list[str] | None = None, source: str | None = None) -> list[dict]:
    return [asdict(refresh_platform(p, source=source)) for p in platforms or PLATFORMS]
