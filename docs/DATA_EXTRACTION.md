# How price data is collected (Task 1)

Code: [`backend/scrapers/`](../backend/scrapers). Tests: [`backend/tests/test_scrapers.py`](../backend/tests/test_scrapers.py).

## The problem

Blinkit, Zepto and Instamart are client-rendered single-page apps:

- A plain `requests.get()` of the search page returns an empty HTML shell. The products are loaded afterwards by JavaScript calling the site's own JSON APIs.
- **Prices and stock depend on location.** Each pincode is served by a different "dark store", so every request needs a delivery location.
- Data changes by the minute, and delivery time (ETA) matters as much as price.
- The sites use bot protection (Cloudflare, challenges, rate limits).

## Approach, from most to least preferred

| # | Source | Tool | When |
|---|---|---|---|
| 1 | **Permitted API**: partner/affiliate feed, licensed data provider, or documented API | `requests`, via `JsonFeedScraper` ([feed.py](../backend/scrapers/feed.py)) | Always the first choice: cheap, stable and clearly allowed |
| 2 | **The site's own JSON**, captured from a real browser session | Playwright, via `BrowserScraper` ([browser.py](../backend/scrapers/browser.py)) | Public pages that robots.txt allows |
| 3 | **Embedded JSON-LD** (`<script type="application/ld+json">`, schema.org `Product`) | BeautifulSoup ([extract.py](../backend/scrapers/extract.py)) | Fallback when no JSON was captured |
| 4 | **CSS selectors** on product cards | BeautifulSoup | Last resort. Breaks whenever the site's frontend changes |

### Browser capture (Playwright)

```
robots.txt check -> open the search URL in headless Chromium with a geolocation
-> page.on("response") collects every JSON response whose URL matches the
   platform's api_pattern -> scroll to load the next page (infinite scroll is the pagination)
-> stop when a scroll brings no new responses, or at max_pages
-> parse the JSON -> fall back to JSON-LD, then CSS cards
```

Why capture responses instead of calling the private API directly with `requests`:
- The browser sends the cookies, location and headers the API expects. We don't have to reverse-engineer or forge them.
- When the site changes its API, the capture keeps working; usually only the field map needs updating.

### Finding the right data (API response analysis)

1. Open the site in Chrome, set a location, and search for "milk".
2. Go to DevTools > Network > Fetch/XHR and find the request whose response contains the product names.
3. Copy its URL path into `api_pattern`, and the keys for name, price, MRP and stock into a `FieldMap` in [platforms.py](../backend/scrapers/platforms.py).
4. Check the units: Zepto returns **paise** (`3200` = ₹32), so its field map has `price_divisor=100`.
5. Save a trimmed sample response to `tests/fixtures/` and write a test for it.

Field names differ between platforms and change over time. So instead of a fixed path like `data["response"]["snippets"][3]`, `find_product_dicts()` walks the whole JSON tree and picks every object that has a name-like key **and** a price-like key. Dotted paths handle nesting: Zepto keeps the price on the variant but the name in `product.name`.

> The endpoint patterns and field names in `platforms.py` are a starting point to verify in DevTools. They are not guaranteed: these sites change often, and the saved fixtures are trimmed samples in the observed shape, not live captures. When a site changes its format, the fixture tests catch it as a failing test rather than as silently wrong prices.

## Reliability

| Concern | Handling |
|---|---|
| Rate limits | `RateLimiter`: minimum gap per host plus random jitter (5–8 s in the browser, 1–1.5 s for feeds) |
| Transient errors | `requests` retries 429/5xx with exponential backoff and honours `Retry-After` |
| Blocks, CAPTCHAs | `looks_blocked()` checks for HTTP 403/429 or challenge markers. The scraper raises `BlockedError` and the platform goes into an **exponential cooldown** (1 h, 2 h … 24 h). We stop; we never try to solve or evade a challenge. |
| One bad query | It is logged and the run continues with the next query |
| Parser bugs | A price jump over 60% compared with the last value is skipped and logged, not shown to users (this catches e.g. paise read as rupees) |
| Duplicates | Items are de-duplicated by SKU within a run, and prices are upserted per (product, platform) |
| Pagination | Infinite scroll in the browser, and both `page=N` and `next` cursor styles in feeds |

## Compliance

- **robots.txt is checked before every fetch.** At the time of writing, **Blinkit's and Instamart's robots.txt disallow their search pages, and Zepto's allows them.** The live scrapers therefore refuse to fetch Blinkit and Instamart search pages. Real data for those two should come from a partner or licensed feed through `JsonFeedScraper`.
- The scrapers send an honest user agent, use low request rates, collect no personal data and do not log in.
- The demo uses `SCRAPER_SOURCE=mock` (default). `MockScraper` imitates realistic behaviour: different names on each platform, price drift and stock changes.

## Matching the same product across platforms

[`app/matching.py`](../backend/app/matching.py) and [`scrapers/pipeline.py`](../backend/scrapers/pipeline.py)

1. **Exact key:** `brand | sorted core words | quantity in base units`. Marketing words (fresh, pouch, pack…) are dropped, and `500 ml`, `0.5 L` and `500ml` all become `500ml`.
   `"Amul Taaza Toned Fresh Milk (500 ml)"` and `"Amul Taaza Toned Milk 500ml Pouch"` give the same key, `amul|milk-taaza-toned|500ml`.
2. **Fuzzy:** candidates must have the same brand and the **same quantity**. A rapidfuzz `token_set_ratio` of 90 or more counts as a match, unless a *variant word* differs (toned vs full cream, masala vs plain).
   `"Tata Salt Iodized (1 kg)"` matches `"Tata Salt 1 kg"`, but `"Tata Salt 2 kg"` does not.
3. Anything else creates a new catalogue product. A duplicate row is a cheaper mistake than merging two different products. At scale, low-confidence matches would go to a review queue.

## Scheduled refresh

- `python -m scrapers.scheduler` is an APScheduler worker with one job per platform (so a slow or blocked site never delays the others). Each job runs every `SCRAPE_INTERVAL_MINUTES` with jitter, `max_instances=1` and `coalesce=True`.
- It runs as a **separate process** from the API (the `scraper` service in docker-compose, a `worker` in render.yaml).
- `python -m scrapers.run --all` runs the same job once (for cron or GitHub Actions). The admin panel's **Refresh prices now** button calls it too.
- `product_prices.scraped_at` is the "last updated" time the UI shows.
