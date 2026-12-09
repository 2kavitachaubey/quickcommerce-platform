"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Button, Card, Empty, ErrorBox, RequireRole, Spinner, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime, inr } from "@/lib/format";
import type { Order } from "@/lib/types";

export function OrdersClient() {
  return (
    <RequireRole roles={["customer"]}>
      <OrderHistory />
    </RequireRole>
  );
}

const STEPS = ["pending", "confirmed", "packed", "shipped", "delivered"];

function OrderHistory() {
  const placed = useSearchParams().get("placed");
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    api<Order[]>("/api/orders").then(setOrders).catch(setError);
  }, []);
  useEffect(load, [load]);

  async function cancel(id: number) {
    if (!confirm("Cancel this order?")) return;
    try {
      await api(`/api/orders/${id}/cancel`, { method: "POST" });
      load();
    } catch (err) {
      setError(err);
    }
  }

  if (!orders) return error ? <ErrorBox error={error} /> : <Spinner />;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold text-slate-900">My orders</h1>
      {placed && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Order #{placed} placed successfully.
        </div>
      )}
      <ErrorBox error={error} />
      {orders.length === 0 && <Empty title="No orders yet" />}
      {orders.map((o) => {
        const cancellable =
          o.status !== "cancelled" && o.vendor_orders.every((v) => ["pending", "confirmed", "cancelled"].includes(v.status));
        return (
          <Card key={o.id}>
            <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-4 py-3">
              <p className="font-semibold">Order #{o.id}</p>
              <StatusBadge status={o.status} />
              <p className="text-xs text-slate-500">{dateTime(o.created_at)}</p>
              <p className="ml-auto font-semibold">{inr(o.total_amount)}</p>
              {cancellable && (
                <Button variant="secondary" size="sm" onClick={() => cancel(o.id)}>
                  Cancel
                </Button>
              )}
            </div>
            <div className="divide-y divide-slate-100">
              {o.vendor_orders.map((vo) => (
                <div key={vo.id} className="space-y-2 px-4 py-3">
                  <div className="flex items-center gap-2">
                    <p className="text-sm font-medium">Shipment from {vo.vendor_name}</p>
                    <StatusBadge status={vo.status} />
                    <p className="ml-auto text-sm text-slate-600">{inr(vo.subtotal)}</p>
                  </div>
                  {vo.status !== "cancelled" && (
                    <div className="flex gap-1">
                      {STEPS.map((s, i) => (
                        <div
                          key={s}
                          title={s}
                          className={`h-1.5 flex-1 rounded-full ${i <= STEPS.indexOf(vo.status) ? "bg-emerald-500" : "bg-slate-200"}`}
                        />
                      ))}
                    </div>
                  )}
                  <ul className="text-sm text-slate-600">
                    {vo.items.map((it, i) => (
                      <li key={i} className="flex justify-between">
                        <span>
                          {it.product_name} × {it.quantity}
                        </span>
                        <span>{inr(it.line_total)}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-3 border-t border-slate-100 px-4 py-2 text-xs text-slate-500">
              {o.payments.map((p) => (
                <span key={p.id}>
                  {p.method.toUpperCase()} {inr(p.amount)} · <StatusBadge status={p.status} />
                </span>
              ))}
              <span className="ml-auto truncate">Deliver to: {o.shipping_address}</span>
            </div>
          </Card>
        );
      })}
    </div>
  );
}
