# QuickCommerce Aggregator & Multi-Vendor Marketplace

Two products on one backend:

1. **Price comparison (Task 1):** search a grocery item and compare its price, discount, stock and delivery time across Blinkit, Zepto and Swiggy Instamart. The cheapest in-stock offer is highlighted. A scraper pipeline keeps the prices fresh.
2. **Multi-vendor marketplace (Task 2):** customers, vendors and an admin. Orders are split by vendor, with commission calculation and payout settlement.

| Layer | Tech |
|---|---|
| Frontend | React 19 + Next.js 16 (App Router), TypeScript, Tailwind CSS |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2 |
| Database | PostgreSQL (Docker / production), SQLite for zero-setup local dev |
| Auth | JWT (PyJWT) + bcrypt, role-based access (customer / vendor / admin) |
| Data pipeline | Playwright, requests, BeautifulSoup, rapidfuzz, APScheduler |
| Tests / CI | pytest (39 tests), ESLint, GitHub Actions |

```
quickcommerce-platform/
├── backend/
│   ├── app/            FastAPI app: models, schemas, routers, orders_service (checkout/commission)
│   ├── scrapers/       data pipeline: browser + feed scrapers, extraction, matching, scheduler
│   └── tests/          API, marketplace and scraper tests (+ fixtures)
├── frontend/           Next.js app (src/app = pages, src/lib = API client/types)
├── docs/               DATA_EXTRACTION.md, AI_WORKFLOW.md
├── docker-compose.yml  Postgres + API + scraper worker
└── render.yaml         deployment blueprint
```

## Quick start

**Backend** (terminal 1):

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # then set JWT_SECRET
python -m app.seed --reset        # demo data
uvicorn app.main:app --reload     # http://localhost:8000/docs
```

**Frontend** (terminal 2):

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev                       # http://localhost:3000
```

**Everything in Docker** (Postgres + API + scraper worker): `docker compose up --build`, then `docker compose exec api python -m app.seed`.

**Tests:** `cd backend && pytest -q`, and `cd frontend && npm run lint && npm run build`.

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Admin | admin@example.com | Admin@123 |
| Customer | customer@example.com | Customer@123 |
| Vendor (approved) | freshmart@example.com | Vendor@123 |
| Vendor (approved) | dailyneeds@example.com | Vendor@123 |
| Vendor (pending) | organic@example.com | Vendor@123 |

The seed includes 2 approved vendors, 6 marketplace products, 3 platforms and 5 comparison products (the assessment's sample table).

## Features

**Price comparison** (`/compare`)
- Search by name. Each word must match, so "amul milk" finds "Amul Taaza Toned Milk".
- Each product shows its image and the price on every platform, with MRP, discount %, stock, delivery ETA and a "last updated" time.
- The lowest **in-stock** price is highlighted. Ties are all highlighted, and out-of-stock prices never count as lowest.
- Filter by platform, price range and in-stock only. Sort by lowest or highest price, biggest discount or name. Choose between card and table views.

**Marketplace**
- *Customer:* product listing and detail, search, category filters, cart, checkout (UPI, card or cash on delivery via a mock gateway), order history with tracking for each vendor's shipment, and cancellation.
- *Vendor:* registration (starts as pending), add, edit and delete products, set price and stock, view their own orders, move order status through `pending → confirmed → packed → shipped → delivered` (or cancel), and see earnings.
- *Admin:* view all vendors, approve or reject them and set commission rates, hide or delete products, manage categories, see all orders, settle payouts, and trigger a price refresh.

## Bonus: order splitting, commission and settlement

All of this is in [`backend/app/orders_service.py`](backend/app/orders_service.py) and runs in **one database transaction**.

1. The server reloads every product from the DB. **Prices sent by the client are never trusted.**
2. It validates everything at once (product active, vendor approved, enough stock) and returns all problems together.
3. **Split:** one `orders` row, plus one `vendor_orders` row for each vendor in the cart. Each vendor sees and updates only their own part.
4. **Stock reservation:** `UPDATE inventory SET quantity = quantity - n WHERE product_id = ? AND quantity >= n`. The database applies concurrent updates one at a time, so two buyers can never both get the last unit.
5. **Commission** for each vendor order: `commission = round_half_up(subtotal × rate / 100)` and `payout = subtotal − commission`, so the two always add up exactly. The rate is copied at order time.
6. **Settlement:** the admin settles a vendor, which marks every pending commission whose vendor order is *delivered* as `settled`. In production this would trigger a bank payout (e.g. RazorpayX).
7. **Cancellation** returns the stock, zeroes the commission and records a refund for prepaid orders. Cash-on-delivery payments are marked collected once every shipment is delivered.

## Database design

```
users 1──0..1 vendors 1──* products *──1 categories
                                 └─1 inventory

orders 1──* vendor_orders 1──* order_items
   │              └─1 commissions        (platform cut + vendor payout)
   └──* payments

platforms 1──* product_prices *──1 catalog_products   (price comparison)
```

All 11 required entities are covered: Users, Vendors, Products, Categories, Inventory, Orders, Order_Items, Payments, Commissions, Product_Prices and Platforms. There is also `vendor_orders` for splitting, and `catalog_products`, the canonical product that prices from different platforms are matched to.

Key decisions:
- **Money is `NUMERIC`**, never float. API responses send it as a number for display only.
- **Price snapshots:** `order_items` stores the name and price at purchase time, so editing or deleting a product never changes a past order (`ON DELETE SET NULL`).
- **Inventory is a separate table**, so frequent stock writes don't touch product rows. `CHECK (quantity >= 0)` guards it.
- **Constraints in the database:** `UNIQUE(order_id, vendor_id)`, `UNIQUE(catalog_product_id, platform_id)`, `CHECK price > 0` and `CHECK mrp >= price`. A violation returns a 409, not a 500.
- **Enums are stored as VARCHAR + CHECK**, so they work on SQLite and Postgres, and adding a status needs no `ALTER TYPE`.
- In production, schema changes would go through Alembic migrations (`create_all` is for development).

## API

Interactive docs: **http://localhost:8000/docs**. Use the Authorize button there to log in.

| Area | Endpoints |
|---|---|
| Auth | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` |
| Comparison (public) | `GET /api/compare/platforms`, `GET /api/compare/search?q&sort&platforms&in_stock_only&min_price&max_price`, `GET /api/compare/products/{id}` |
| Storefront (public) | `GET /api/categories`, `GET /api/products?q&category&min_price&max_price&in_stock_only&sort&limit&offset`, `GET /api/products/{id}` |
| Customer | `POST /api/orders` (checkout), `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel` |
| Vendor | `GET/PATCH /api/vendor/me`, `GET/POST /api/vendor/products`, `PATCH/DELETE /api/vendor/products/{id}`, `PUT /api/vendor/products/{id}/inventory`, `GET /api/vendor/orders`, `PATCH /api/vendor/orders/{id}`, `GET /api/vendor/earnings` |
| Admin | `GET /api/admin/stats`, `GET /api/admin/vendors`, `PATCH /api/admin/vendors/{id}`, `POST /api/admin/vendors/{id}/settle`, `GET /api/admin/products`, `PATCH/DELETE /api/admin/products/{id}`, `POST /api/admin/categories`, `PUT/DELETE /api/admin/categories/{id}`, `GET /api/admin/orders`, `GET /api/admin/commissions`, `POST /api/admin/refresh-prices` |

**Security and validation:**
- Role checks are FastAPI dependencies (`require_roles`, `get_approved_vendor`). The role is re-read from the DB on every request, so a change applies immediately.
- Vendors only ever query their own `vendor_id`. Another vendor's resources return 404, not 403, so their ids can't be probed.
- Pydantic validates every input: lengths, `price > 0`, `mrp >= price`, email format, quantity 1–50.
- Login gives the same error for an unknown email and a wrong password, so accounts can't be enumerated.
- A global handler turns unexpected errors into a generic 500 (details are logged, never returned) and constraint violations into a 409.

## Data extraction

Full write-up: **[docs/DATA_EXTRACTION.md](docs/DATA_EXTRACTION.md)**. In short:
- **Playwright** opens the real search page with a delivery location, and **captures the site's own JSON API responses** (found via DevTools). It paginates by scrolling. **BeautifulSoup** parses JSON-LD or product cards as a fallback.
- **`requests`** with retry and backoff, rate limiting and page or cursor pagination is used for permitted APIs and partner feeds.
- Platform differences (API URL pattern, JSON field paths, paise vs rupees) live as config in `scrapers/platforms.py`.
- **Matching** uses an exact `brand|core words|quantity` key, then rapidfuzz within the same brand and quantity, with a guard against variant words.
- **Compliance:** robots.txt is checked before every fetch, and a CAPTCHA or block triggers an exponential cooldown, never evasion. Blinkit's and Instamart's robots.txt disallow their search pages, so for those the design uses partner or licensed feeds.
- **Scheduled refresh:** an APScheduler worker process, plus a CLI (`python -m scrapers.run --all`) and an admin button.

```bash
python -m scrapers.run --all                                   # mock source -> DB
python -m scrapers.run --platform zepto --query milk --dry-run # print parsed products
SCRAPER_SOURCE=live python -m scrapers.run --platform zepto --query milk   # needs requirements-scraper.txt + `playwright install chromium`
```

## Environment variables, AI workflow and deployment

See **[docs/AI_WORKFLOW.md](docs/AI_WORKFLOW.md)**: how the AI agent was used, the bugs it introduced and how they were caught, env var management, and deployment (Render for the API, worker and Postgres; Vercel for the frontend; GitHub Actions CI).

| Variable | Where | Purpose |
|---|---|---|
| `DATABASE_URL` | backend | SQLite (default) or Postgres |
| `JWT_SECRET` | backend | Signing key, **required in production** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | backend | Token lifetime (default 60) |
| `CORS_ORIGINS` | backend | Allowed frontend origins |
| `SCRAPER_SOURCE` | backend | `mock` (default) or `live` |
| `SCRAPE_INTERVAL_MINUTES`, `SCRAPER_LAT`, `SCRAPER_LON` | backend | Refresh interval and delivery location |
| `NEXT_PUBLIC_API_URL` | frontend | Backend URL |

## Known limitations

- Payments use a mock gateway. The real flow would be: create a Razorpay order, verify its webhook signature, and only then mark the order paid.
- The cart lives in the browser. A server-side cart would be needed for cross-device carts.
- Live scraper selectors and endpoints must be re-checked in DevTools before use, because the sites change often.
- No refresh tokens: the JWT expires after 60 minutes and the user logs in again.
