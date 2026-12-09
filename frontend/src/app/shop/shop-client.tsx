"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth, useCart } from "@/components/providers";
import { Badge, Button, Card, Empty, ErrorBox, Input, ProductImage, Select, Spinner, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { inr } from "@/lib/format";
import type { Category, Product } from "@/lib/types";

type Sort = "newest" | "price_asc" | "price_desc" | "name";

export function ShopClient() {
  const params = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const [category, setCategory] = useState(params.get("category") ?? "");
  const [sort, setSort] = useState<Sort>("newest");
  const [inStockOnly, setInStockOnly] = useState(false);
  const [categories, setCategories] = useState<Category[]>([]);
  const [products, setProducts] = useState<Product[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api<Category[]>("/api/categories").then(setCategories).catch(setError);
  }, []);

  useEffect(() => {
    const handle = setTimeout(() => {
      api<Product[]>("/api/products", { query: { q, category, sort, in_stock_only: inStockOnly || undefined } })
        .then((p) => {
          setProducts(p);
          setError(null);
        })
        .catch(setError);
    }, 250);
    return () => clearTimeout(handle);
  }, [q, category, sort, inStockOnly]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Marketplace</h1>
        <p className="text-sm text-slate-500">Products from independent vendors. One cart, split per vendor at checkout.</p>
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <Input placeholder="Search products..." value={q} onChange={(e) => setQ(e.target.value)} className="min-w-64" />
        <Select value={sort} onChange={(e) => setSort(e.target.value as Sort)} className="w-44">
          <option value="newest">Newest</option>
          <option value="price_asc">Price: low to high</option>
          <option value="price_desc">Price: high to low</option>
          <option value="name">Name</option>
        </Select>
        <label className="flex items-center gap-2 pb-2 text-sm text-slate-600">
          <input type="checkbox" checked={inStockOnly} onChange={(e) => setInStockOnly(e.target.checked)} />
          In stock only
        </label>
      </div>

      <div className="flex flex-wrap gap-2">
        {[{ slug: "", name: "All" }, ...categories].map((c) => (
          <button
            key={c.slug}
            onClick={() => setCategory(c.slug)}
            className={cx(
              "rounded-full border px-3 py-1 text-sm",
              category === c.slug ? "border-emerald-600 bg-emerald-600 text-white" : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50",
            )}
          >
            {c.name}
          </button>
        ))}
      </div>

      <ErrorBox error={error} />
      {!products && !error && <Spinner />}
      {products && products.length === 0 && <Empty title="No products match your filters" />}
      {products && products.length > 0 && (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4">
          {products.map((p) => (
            <ProductCard key={p.id} product={p} />
          ))}
        </div>
      )}
    </div>
  );
}

function ProductCard({ product: p }: { product: Product }) {
  const { add } = useCart();
  const { user } = useAuth();
  const [added, setAdded] = useState(false);
  const canBuy = !user || user.role === "customer";

  return (
    <Card className="flex flex-col overflow-hidden">
      <Link href={`/shop/${p.id}`} className="block bg-slate-50 p-3">
        <ProductImage src={p.image_url} alt={p.name} className="mx-auto h-36 w-full" />
      </Link>
      <div className="flex flex-1 flex-col gap-1 p-3">
        <Link href={`/shop/${p.id}`} className="line-clamp-2 text-sm font-medium text-slate-900 hover:underline">
          {p.name}
        </Link>
        <p className="text-xs text-slate-500">by {p.vendor_name}</p>
        <div className="mt-auto flex items-baseline gap-2 pt-2">
          <span className="font-semibold">{inr(p.price)}</span>
          {p.mrp != null && p.mrp > p.price && <span className="text-xs text-slate-400 line-through">{inr(p.mrp)}</span>}
          {p.discount_percent != null && <span className="text-xs font-medium text-emerald-700">{p.discount_percent}% off</span>}
        </div>
        {p.stock === 0 ? (
          <Badge tone="red">Out of stock</Badge>
        ) : (
          canBuy && (
            <Button
              size="sm"
              variant={added ? "secondary" : "primary"}
              onClick={() => {
                add(p);
                setAdded(true);
                setTimeout(() => setAdded(false), 1200);
              }}
            >
              {added ? "Added ✓" : "Add to cart"}
            </Button>
          )
        )}
        {p.stock > 0 && p.low_stock && <p className="text-xs text-amber-700">Only {p.stock} left</p>}
      </div>
    </Card>
  );
}
