# Frontend (Next.js + React)

React 19 + Next.js (App Router) + Tailwind CSS. See the root README for the full project.

```bash
npm install
cp .env.example .env.local   # point NEXT_PUBLIC_API_URL at the backend
npm run dev                  # http://localhost:3000
```

| Route | Who | What |
|---|---|---|
| `/compare` | everyone | Price comparison across Blinkit / Zepto / Instamart |
| `/shop`, `/shop/[id]` | everyone | Marketplace listing (search, category, sort) and product detail |
| `/cart` | customer | Cart grouped by vendor + checkout |
| `/orders` | customer | Order history, per-vendor shipment tracking, cancel |
| `/vendor` | vendor | Products (CRUD, price, stock), orders (status flow), earnings |
| `/admin` | admin | Stats, price refresh, vendor approval, products, categories, orders, payouts |

Structure: `src/lib/api.ts` (fetch wrapper + JWT), `src/lib/stores.ts` (cart in
localStorage via `useSyncExternalStore`), `src/components/providers.tsx` (auth + cart
context), `src/components/ui.tsx` (shared UI). Pages fetch data client-side because
auth lives in the browser.
