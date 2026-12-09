"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth, useCart } from "@/components/providers";
import { Badge, Button, Card, ErrorBox, Input, ProductImage, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { inr } from "@/lib/format";
import type { Product } from "@/lib/types";

export function ProductDetail() {
  const { id } = useParams<{ id: string }>();
  const { add } = useCart();
  const { user } = useAuth();
  const [product, setProduct] = useState<Product | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [qty, setQty] = useState(1);
  const [added, setAdded] = useState(false);

  useEffect(() => {
    api<Product>(`/api/products/${id}`).then(setProduct).catch(setError);
  }, [id]);

  if (error) return <ErrorBox error={error} />;
  if (!product) return <Spinner />;
  const p = product;
  const canBuy = !user || user.role === "customer";

  return (
    <div className="space-y-4">
      <Link href="/shop" className="text-sm text-slate-500 hover:underline">
        ← Back to marketplace
      </Link>
      <Card className="grid gap-6 p-6 md:grid-cols-2">
        <div className="rounded-xl bg-slate-50 p-6">
          <ProductImage src={p.image_url} alt={p.name} className="mx-auto h-72 w-full" />
        </div>
        <div className="space-y-4">
          <div>
            {p.category && <Badge>{p.category}</Badge>}
            <h1 className="mt-2 text-2xl font-bold text-slate-900">{p.name}</h1>
            <p className="text-sm text-slate-500">
              Sold by <span className="font-medium text-slate-700">{p.vendor_name}</span>
            </p>
          </div>
          <div className="flex items-baseline gap-3">
            <span className="text-3xl font-bold">{inr(p.price)}</span>
            {p.mrp != null && p.mrp > p.price && <span className="text-slate-400 line-through">MRP {inr(p.mrp)}</span>}
            {p.discount_percent != null && <Badge tone="green">{p.discount_percent}% off</Badge>}
          </div>
          <p>
            {p.stock === 0 ? (
              <Badge tone="red">Out of stock</Badge>
            ) : p.low_stock ? (
              <Badge tone="amber">Only {p.stock} left</Badge>
            ) : (
              <Badge tone="blue">In stock</Badge>
            )}
          </p>
          {p.description && <p className="text-sm leading-relaxed text-slate-600">{p.description}</p>}
          {p.stock > 0 && canBuy && (
            <div className="flex items-end gap-3">
              <Input
                label="Quantity"
                type="number"
                min={1}
                max={Math.min(p.stock, 50)}
                value={qty}
                onChange={(e) => setQty(Math.max(1, Math.min(Number(e.target.value) || 1, p.stock, 50)))}
                className="w-24"
              />
              <Button
                onClick={() => {
                  add(p, qty);
                  setAdded(true);
                }}
              >
                Add to cart
              </Button>
              {added && (
                <Link href="/cart" className="pb-2 text-sm font-medium text-emerald-700 hover:underline">
                  Added. View cart →
                </Link>
              )}
            </div>
          )}
        </div>
      </Card>
    </div>
  );
}
