"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Badge, Card, Empty, ErrorBox, Input, ProductImage, Select, Spinner, cx, useNow } from "@/components/ui";
import { api } from "@/lib/api";
import { inr, timeAgo } from "@/lib/format";
import type { ComparisonResult, Platform, PlatformPrice } from "@/lib/types";

const PLATFORM_COLORS: Record<string, string> = {
  blinkit: "bg-yellow-400 text-slate-900",
  zepto: "bg-purple-700 text-white",
  instamart: "bg-orange-500 text-white",
};

type Sort = "price_asc" | "price_desc" | "discount_desc" | "name";

export function CompareClient() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const now = useNow();

  const [q, setQ] = useState(params.get("q") ?? "");
  const [sort, setSort] = useState<Sort>((params.get("sort") as Sort) ?? "price_asc");
  const [selected, setSelected] = useState<string[]>([]);
  const [inStockOnly, setInStockOnly] = useState(false);
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [view, setView] = useState<"cards" | "table">("cards");

  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [results, setResults] = useState<ComparisonResult[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api<Platform[]>("/api/compare/platforms").then(setPlatforms).catch(setError);
  }, []);

  // Debounced search: waits 300 ms after the last keystroke / filter change.
  useEffect(() => {
    const handle = setTimeout(() => {
      setLoading(true);
      setError(null);
      api<ComparisonResult[]>("/api/compare/search", {
        query: {
          q,
          sort,
          platforms: selected,
          in_stock_only: inStockOnly || undefined,
          min_price: minPrice,
          max_price: maxPrice,
        },
      })
        .then(setResults)
        .catch(setError)
        .finally(() => setLoading(false));
      // Keep the search shareable/bookmarkable in the URL.
      const qs = new URLSearchParams();
      if (q) qs.set("q", q);
      if (sort !== "price_asc") qs.set("sort", sort);
      router.replace(`${pathname}${qs.size ? `?${qs}` : ""}`, { scroll: false });
    }, 300);
    return () => clearTimeout(handle);
  }, [q, sort, selected, inStockOnly, minPrice, maxPrice, router, pathname]);

  const togglePlatform = (slug: string) =>
    setSelected((prev) => (prev.includes(slug) ? prev.filter((s) => s !== slug) : [...prev, slug]));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Compare grocery prices</h1>
        <p className="text-sm text-slate-500">Blinkit vs Zepto vs Instamart: price, discount, stock and delivery time.</p>
      </div>

      <Card className="space-y-3 p-4">
        <Input
          placeholder="Search a product, e.g. amul milk, atta, maggi..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
          className="py-3 text-base"
          autoFocus
        />
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-wrap gap-2">
            {platforms.map((p) => (
              <button
                key={p.slug}
                onClick={() => togglePlatform(p.slug)}
                className={cx(
                  "rounded-full border px-3 py-1 text-sm",
                  selected.includes(p.slug)
                    ? "border-emerald-600 bg-emerald-50 text-emerald-800"
                    : "border-slate-300 text-slate-600 hover:bg-slate-50",
                )}
              >
                {p.name}
              </button>
            ))}
            {selected.length > 0 && (
              <button onClick={() => setSelected([])} className="text-xs text-slate-500 underline">
                all platforms
              </button>
            )}
          </div>
          <div className="ml-auto flex flex-wrap items-end gap-2">
            <Input label="Min ₹" type="number" min={0} value={minPrice} onChange={(e) => setMinPrice(e.target.value)} className="w-24" />
            <Input label="Max ₹" type="number" min={0} value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} className="w-24" />
            <Select label="Sort by" value={sort} onChange={(e) => setSort(e.target.value as Sort)} className="w-44">
              <option value="price_asc">Lowest price</option>
              <option value="price_desc">Highest price</option>
              <option value="discount_desc">Biggest discount</option>
              <option value="name">Name</option>
            </Select>
            <label className="flex items-center gap-2 pb-2 text-sm text-slate-600">
              <input type="checkbox" checked={inStockOnly} onChange={(e) => setInStockOnly(e.target.checked)} />
              In stock only
            </label>
          </div>
        </div>
      </Card>

      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-500">{results ? `${results.length} product${results.length === 1 ? "" : "s"}` : ""}</p>
        <div className="flex rounded-lg border border-slate-300 bg-white p-0.5 text-sm">
          {(["cards", "table"] as const).map((v) => (
            <button
              key={v}
              onClick={() => setView(v)}
              className={cx("rounded-md px-3 py-1 capitalize", view === v ? "bg-slate-900 text-white" : "text-slate-600")}
            >
              {v}
            </button>
          ))}
        </div>
      </div>

      <ErrorBox error={error} />
      {loading && !results && <Spinner label="Fetching prices..." />}
      {results && results.length === 0 && <Empty title="No products found">Try another search or clear the filters.</Empty>}
      {results && results.length > 0 && (
        <div className={cx(loading && "opacity-60 transition")}>
          {view === "cards" ? (
            <div className="grid gap-4 lg:grid-cols-2">
              {results.map((r) => (
                <ResultCard key={r.id} result={r} now={now} />
              ))}
            </div>
          ) : (
            <ComparisonTable results={results} platforms={platforms} />
          )}
        </div>
      )}
    </div>
  );
}

function ResultCard({ result: r, now }: { result: ComparisonResult; now: number }) {
  return (
    <Card className="overflow-hidden">
      <div className="flex gap-4 p-4">
        <ProductImage src={r.image_url} alt={r.name} className="h-20 w-20 shrink-0 rounded-lg bg-slate-50" />
        <div className="min-w-0 flex-1">
          <h2 className="font-semibold text-slate-900">{r.name}</h2>
          <p className="text-xs text-slate-500">
            {[r.brand, r.quantity_label, r.category].filter(Boolean).join(" · ")}
          </p>
          {r.lowest_price != null ? (
            <p className="mt-2 text-sm">
              Cheapest on <span className="font-semibold text-emerald-700">{r.lowest_platform}</span> at{" "}
              <span className="font-semibold">{inr(r.lowest_price)}</span>
              {r.savings ? <span className="text-slate-500"> · save up to {inr(r.savings)}</span> : null}
            </p>
          ) : (
            <p className="mt-2 text-sm text-rose-600">Out of stock everywhere</p>
          )}
        </div>
      </div>
      <ul className="divide-y divide-slate-100 border-t border-slate-100">
        {r.prices.map((p) => (
          <PriceRow key={p.platform_slug} price={p} now={now} />
        ))}
      </ul>
    </Card>
  );
}

function PriceRow({ price: p, now }: { price: PlatformPrice; now: number }) {
  return (
    <li className={cx("flex items-center gap-3 px-4 py-2.5", p.is_lowest && "bg-emerald-50", !p.in_stock && "opacity-60")}>
      <span className={cx("w-24 shrink-0 rounded-md px-2 py-1 text-center text-xs font-semibold", PLATFORM_COLORS[p.platform_slug] ?? "bg-slate-200")}>
        {p.platform}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <span className={cx("font-semibold", p.is_lowest ? "text-emerald-700" : "text-slate-900")}>{inr(p.price)}</span>
          {p.mrp != null && p.mrp > p.price && <span className="text-xs text-slate-400 line-through">{inr(p.mrp)}</span>}
          {p.discount_percent != null && <Badge tone="green">{p.discount_percent}% off</Badge>}
          {p.is_lowest && <Badge tone="green">Lowest</Badge>}
        </div>
        <p className="truncate text-xs text-slate-500" title={p.platform_product_name}>
          {p.platform_product_name}
        </p>
      </div>
      <div className="shrink-0 text-right text-xs text-slate-500">
        {p.in_stock ? <Badge tone="blue">In stock</Badge> : <Badge tone="red">Out of stock</Badge>}
        <p className="mt-1">
          {p.delivery_eta_minutes != null && <>{p.delivery_eta_minutes} min · </>}
          <span title={new Date(p.last_updated).toLocaleString("en-IN")}>{now ? timeAgo(p.last_updated, now) : ""}</span>
        </p>
      </div>
    </li>
  );
}

function ComparisonTable({ results, platforms }: { results: ComparisonResult[]; platforms: Platform[] }) {
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase text-slate-500">
          <tr>
            <th className="px-4 py-2">Product</th>
            {platforms.map((p) => (
              <th key={p.slug} className="px-4 py-2 text-right">
                {p.name}
              </th>
            ))}
            <th className="px-4 py-2 text-right">Best</th>
          </tr>
        </thead>
        <tbody>
          {results.map((r) => (
            <tr key={r.id} className="border-t border-slate-100">
              <td className="px-4 py-2 font-medium text-slate-800">{r.name}</td>
              {platforms.map((pl) => {
                const p = r.prices.find((x) => x.platform_slug === pl.slug);
                return (
                  <td
                    key={pl.slug}
                    className={cx(
                      "px-4 py-2 text-right tabular-nums",
                      p?.is_lowest && "bg-emerald-50 font-semibold text-emerald-700",
                      p && !p.in_stock && "text-slate-400 line-through",
                    )}
                    title={p && !p.in_stock ? "Out of stock" : undefined}
                  >
                    {p ? inr(p.price) : "-"}
                  </td>
                );
              })}
              <td className="px-4 py-2 text-right text-xs text-slate-500">{r.lowest_platform ?? "-"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
