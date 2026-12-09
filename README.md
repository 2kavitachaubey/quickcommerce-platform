# QuickCommerce Aggregator & Multi-Vendor Marketplace

Two products on one backend:

1. **Price comparison**: search a grocery item and compare its price, discount, stock and delivery time across Blinkit, Zepto and Swiggy Instamart. The cheapest in-stock offer is highlighted.
2. **Multi-vendor marketplace**: customers, vendors and an admin, with vendor-wise order splitting and commission tracking.

| Layer | Tech |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2 |
| Database | PostgreSQL in Docker/production, SQLite for zero-setup local dev |
| Auth | JWT (PyJWT) + bcrypt, role-based access (customer / vendor / admin) |
| Frontend | Next.js *(coming next)* |
| Data pipeline | Playwright / requests + BeautifulSoup *(coming next)* |

## Quick start (backend)

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # then set JWT_SECRET
python -m app.seed --reset        # demo data
uvicorn app.main:app --reload
```

Open **http://localhost:8000/docs** for interactive API docs. Use the **Authorize** button there to log in.

### Using PostgreSQL instead of SQLite

```bash
docker compose up -d db
# in backend/.env:
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/quickcommerce
python -m app.seed --reset
```

### Tests

```bash
cd backend && pytest -q
```

## Demo accounts (seed data)

| Role | Email | Password |
|---|---|---|
| Admin | admin@example.com | Admin@123 |
| Customer | customer@example.com | Customer@123 |
| Vendor (approved) | freshmart@example.com | Vendor@123 |
| Vendor (approved) | dailyneeds@example.com | Vendor@123 |
| Vendor (pending) | organic@example.com | Vendor@123 |

## API (so far)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/health` | none | Liveness check |
| POST | `/api/auth/register` | none | Register a customer or vendor (vendors start as `pending`) |
| POST | `/api/auth/login` | none | Form login, returns a JWT |
| GET | `/api/auth/me` | any user | Current user |
| GET | `/api/compare/platforms` | none | Active platforms |
| GET | `/api/compare/search` | none | `q`, `sort` (price_asc, price_desc, discount_desc, name), `platforms`, `in_stock_only`, `min_price`, `max_price` |
| GET | `/api/compare/products/{id}` | none | One product across all platforms |

## Database design

```
users 1──0..1 vendors 1──* products *──1 categories
                                 │
                                 └─1 inventory

orders 1──* vendor_orders 1──* order_items
   │              └─1 commissions        (platform cut + vendor payout)
   └──* payments

platforms 1──* product_prices *──1 catalog_products   (price comparison)
```

Key decisions:
- **Vendor-wise order splitting**: one checkout creates one `orders` row, plus one `vendor_orders` row per vendor. Each vendor sees and updates only their own slice.
- **Commission and settlement**: every `vendor_order` gets one `commissions` row: `commission = subtotal × rate%`, `payout = subtotal − commission`. The rate is copied at order time, so changing a vendor's rate later doesn't rewrite history. `settlement_status` tracks payouts.
- **Price snapshots**: `order_items` stores the product name and price at purchase time.
- **Inventory as its own table**: frequent stock updates don't touch product rows. Stock is guarded by `CHECK (quantity >= 0)`.
- **Money as `NUMERIC`**, never float.
- **Cross-platform matching**: `catalog_products.match_key` = brand | core words | quantity in base units (see `backend/app/matching.py`). This puts "Amul Taaza Toned Fresh Milk (500 ml)" and "Amul Taaza Toned Milk 500ml Pouch" on the same row.
- **`product_prices`** has one row per (product, platform), with `UNIQUE` on that pair. The scraper upserts it, and `scraped_at` is the "last updated" timestamp.

## Data sources

The comparison data in the seed is **mock data** based on the assessment's sample prices. The real-data pipeline is described in `docs/` *(coming next)*. It is built to use only permitted, public data, to respect rate limits and robots.txt, and not to defeat CAPTCHAs or other access controls.

## Environment variables

See `backend/.env.example`. `.env` is git-ignored, so secrets are never committed.
