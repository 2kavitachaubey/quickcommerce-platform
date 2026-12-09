# Building with an AI coding agent (Task 4)

This project was built with **Claude Code** (an AI coding agent working in the terminal and VS Code). The agent wrote code, ran tests, linted, built the app and drove it in a real browser. I reviewed the design decisions and the diffs.

## How the work was split

| Step | Commit |
|---|---|
| Schema (11 entities), auth, price comparison API | `Set up FastAPI backend...` |
| Marketplace APIs and 13 end-to-end tests | `Add marketplace APIs...` |
| Scrapers, matching, scheduler and fixture-based tests | `Add price data pipeline...` |
| React/Next.js UI, checked in a headless browser | `Add React/Next.js frontend...` |
| Docs, Docker, Render, CI | `Add docs and deployment...` |

The rule for each step: **write it, run tests/lint/build, fix, then commit.** Nothing was committed without passing tests.

## Bugs in AI-generated code caught during the build

These are real issues from this build and how they were found:

1. **Zepto parser found zero products.** The first JSON walker needed the name and price in the same object. Zepto keeps the price on the variant and the name under `product.name`. *Found by* the fixture test `test_zepto_sample_nested_fields_and_paise`. *Fix:* dotted field paths in `FieldMap`.
2. **Scheduler jobs would never run.** The generated code set `next_run_time=None` behind an env flag, which in APScheduler 3 means the job starts *paused*. *Found by* reviewing the diff against the APScheduler docs. *Fix:* always schedule the first run immediately.
3. **React hydration error #418**, only when the cart had items. The cart is read in `<Providers>`, which hydrates before the navbar's `<Suspense>` boundary. The navbar then rendered a cart badge the server HTML didn't have. *Found by* a Playwright run that collected `pageerror` events, then narrowed down page by page. *Fix:* a `useHydrated()` hook that gates browser-only state.
4. **`setState` inside `useEffect`** (React 19 lint rule `react-hooks/set-state-in-effect`) when loading the cart and clock. *Fix:* external stores read with `useSyncExternalStore`, which also gives a correct server snapshot.
5. **Layout bug:** quantity inputs stretched across the cart row, because the `Input` component always added `w-full`, which overrode the width passed in. *Found by* reviewing screenshots from the browser test.
6. **Earnings counted cancelled orders.** The first version used `vendor_payout > 0` as a proxy for "not cancelled". That's wrong when the commission rate is 100%. *Fix:* check the sub-order's status explicitly.
7. **CI failed with `ModuleNotFoundError: No module named 'app'`.** Tests passed locally only because they were run as `python -m pytest`, which adds the current directory to `sys.path`. GitHub Actions runs plain `pytest`, which does not. *Found by* the first CI run after pushing. *Reproduced* locally with plain `pytest`. *Fix:* `backend/pytest.ini` with `pythonpath = .`.
8. **Compliance:** the agent checked robots.txt and found that Blinkit and Instamart disallow search pages. The scrapers now refuse those URLs, and the docs recommend partner feeds for them.

## Environment variables

- `backend/.env.example` and `frontend/.env.example` are committed. The real `.env` / `.env.local` files are git-ignored.
- Secrets (`JWT_SECRET`, `DATABASE_URL`) are read from the environment in `app/config.py` and never hard-coded. Render generates `JWT_SECRET` (`generateValue: true`).
- `NEXT_PUBLIC_API_URL` is the only frontend variable. It is public by design, since it's embedded in the browser bundle.

## Deployment

| Part | Where | How |
|---|---|---|
| PostgreSQL | Render / Neon / Supabase | `DATABASE_URL` (`postgres://` URLs are normalised automatically) |
| API | Render (Docker) | `render.yaml`, health check `/api/health` |
| Scraper worker | Render worker | `python -m scrapers.scheduler` |
| Frontend | Vercel | root `frontend`, env `NEXT_PUBLIC_API_URL` |
| CI | GitHub Actions | backend `pytest`, frontend `lint` and `build` on every push and PR |

After the first deploy, seed once: `python -m app.seed` (Render shell). Then set `CORS_ORIGINS` to the Vercel URL.
