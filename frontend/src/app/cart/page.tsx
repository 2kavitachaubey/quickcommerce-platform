"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { type CartLine, useAuth, useCart } from "@/components/providers";
import { Button, Card, Empty, ErrorBox, Input, ProductImage, Spinner, cx, useHydrated } from "@/components/ui";
import { api } from "@/lib/api";
import { inr } from "@/lib/format";
import type { Order } from "@/lib/types";

const PAYMENT_METHODS = [
  { id: "upi", label: "UPI" },
  { id: "card", label: "Card" },
  { id: "cod", label: "Cash on delivery" },
] as const;

export default function CartPage() {
  const { lines, setQuantity, remove, clear } = useCart();
  const { user } = useAuth();
  const router = useRouter();
  const [address, setAddress] = useState("");
  const [method, setMethod] = useState<"upi" | "card" | "cod">("upi");
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const hydrated = useHydrated();

  // Preview of the vendor-wise split the server will do at checkout.
  const byVendor = useMemo(() => {
    const groups = new Map<string, CartLine[]>();
    for (const line of lines) {
      const key = line.product.vendor_name;
      groups.set(key, [...(groups.get(key) ?? []), line]);
    }
    return [...groups.entries()];
  }, [lines]);
  const total = lines.reduce((sum, l) => sum + l.product.price * l.quantity, 0);

  async function placeOrder(e: React.FormEvent) {
    e.preventDefault();
    setPlacing(true);
    setError(null);
    try {
      const order = await api<Order>("/api/orders", {
        method: "POST",
        body: {
          items: lines.map((l) => ({ product_id: l.product.id, quantity: l.quantity })),
          shipping_address: address,
          payment_method: method,
        },
      });
      clear();
      router.push(`/orders?placed=${order.id}`);
    } catch (err) {
      setError(err);
    } finally {
      setPlacing(false);
    }
  }

  if (!hydrated) return <Spinner />;
  if (lines.length === 0) {
    return (
      <Empty title="Your cart is empty">
        <Link href="/shop" className="font-medium text-emerald-700 hover:underline">
          Browse the marketplace
        </Link>
      </Empty>
    );
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">Cart</h1>
        {byVendor.map(([vendor, vendorLines]) => (
          <Card key={vendor}>
            <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2">
              <p className="text-sm font-semibold text-slate-700">Shipped by {vendor}</p>
              <p className="text-xs text-slate-500">
                Subtotal {inr(vendorLines.reduce((s, l) => s + l.product.price * l.quantity, 0))}
              </p>
            </div>
            <ul className="divide-y divide-slate-100">
              {vendorLines.map(({ product: p, quantity }) => (
                <li key={p.id} className="flex items-center gap-3 px-4 py-3">
                  <ProductImage src={p.image_url} alt={p.name} className="h-14 w-14 rounded bg-slate-50" />
                  <div className="min-w-0 flex-1">
                    <Link href={`/shop/${p.id}`} className="text-sm font-medium hover:underline">
                      {p.name}
                    </Link>
                    <p className="text-xs text-slate-500">{inr(p.price)} each</p>
                  </div>
                  <Input
                    type="number"
                    min={1}
                    max={50}
                    value={quantity}
                    onChange={(e) => setQuantity(p.id, Number(e.target.value) || 1)}
                    className="w-16"
                    aria-label={`Quantity of ${p.name}`}
                  />
                  <p className="w-20 text-right text-sm font-medium">{inr(p.price * quantity)}</p>
                  <Button variant="ghost" size="sm" onClick={() => remove(p.id)} aria-label={`Remove ${p.name}`}>
                    ✕
                  </Button>
                </li>
              ))}
            </ul>
          </Card>
        ))}
        {byVendor.length > 1 && (
          <p className="text-xs text-slate-500">
            Your order contains items from {byVendor.length} vendors. It will be split into {byVendor.length} shipments,
            each tracked separately.
          </p>
        )}
      </div>

      <Card className="h-fit space-y-4 p-4 lg:sticky lg:top-20">
        <h2 className="font-semibold">Checkout</h2>
        <div className="flex justify-between text-sm">
          <span className="text-slate-500">Total</span>
          <span className="text-lg font-bold">{inr(total)}</span>
        </div>
        {!user ? (
          <Link href="/login?next=/cart" className="block rounded-lg bg-emerald-600 py-2 text-center text-sm font-medium text-white">
            Log in to check out
          </Link>
        ) : user.role !== "customer" ? (
          <p className="text-sm text-slate-500">Only customer accounts can place orders.</p>
        ) : (
          <form onSubmit={placeOrder} className="space-y-3">
            <label className="block space-y-1">
              <span className="text-xs font-medium text-slate-600">Delivery address</span>
              <textarea
                required
                minLength={10}
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                rows={3}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-emerald-500"
                placeholder="Flat, street, area, city, pincode"
              />
            </label>
            <fieldset className="space-y-1">
              <legend className="text-xs font-medium text-slate-600">Payment</legend>
              <div className="grid grid-cols-3 gap-2">
                {PAYMENT_METHODS.map((m) => (
                  <button
                    type="button"
                    key={m.id}
                    onClick={() => setMethod(m.id)}
                    className={cx(
                      "rounded-lg border px-2 py-2 text-xs",
                      method === m.id ? "border-emerald-600 bg-emerald-50 text-emerald-800" : "border-slate-300",
                    )}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
              <p className="text-xs text-slate-400">Demo payment: UPI/card succeed instantly (mock gateway).</p>
            </fieldset>
            <ErrorBox error={error} />
            <Button type="submit" disabled={placing} className="w-full">
              {placing ? "Placing order..." : `Place order · ${inr(total)}`}
            </Button>
          </form>
        )}
      </Card>
    </div>
  );
}
