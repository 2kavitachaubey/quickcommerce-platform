"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Input,
  ProductImage,
  RequireRole,
  Spinner,
  StatusBadge,
  Tabs,
} from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime, inr } from "@/lib/format";
import type { AdminStats, Category, Commission, IngestStats, Order, Product, Vendor } from "@/lib/types";

export default function AdminPage() {
  return (
    <RequireRole roles={["admin"]}>
      <AdminDashboard />
    </RequireRole>
  );
}

type Tab = "overview" | "vendors" | "products" | "categories" | "orders" | "payouts";

function AdminDashboard() {
  const [tab, setTab] = useState<Tab>("overview");
  const [stats, setStats] = useState<AdminStats | null>(null);
  const loadStats = useCallback(() => {
    api<AdminStats>("/api/admin/stats").then(setStats).catch(() => {});
  }, []);
  useEffect(loadStats, [loadStats, tab]);

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-slate-900">Admin panel</h1>
      <Tabs
        tabs={[
          { id: "overview", label: "Overview" },
          { id: "vendors", label: "Vendors", badge: stats?.pending_vendors },
          { id: "products", label: "Products" },
          { id: "categories", label: "Categories" },
          { id: "orders", label: "Orders" },
          { id: "payouts", label: "Commissions & payouts" },
        ]}
        active={tab}
        onChange={setTab}
      />
      {tab === "overview" && <Overview stats={stats} />}
      {tab === "vendors" && <VendorsTab onChange={loadStats} />}
      {tab === "products" && <ProductsTab />}
      {tab === "categories" && <CategoriesTab />}
      {tab === "orders" && <OrdersTab />}
      {tab === "payouts" && <PayoutsTab />}
    </div>
  );
}

// ---------------------------------------------------------------- overview
function Overview({ stats }: { stats: AdminStats | null }) {
  const [refreshing, setRefreshing] = useState(false);
  const [result, setResult] = useState<IngestStats[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  async function refresh() {
    setRefreshing(true);
    setError(null);
    try {
      setResult(await api<IngestStats[]>("/api/admin/refresh-prices", { method: "POST" }));
    } catch (err) {
      setError(err);
    } finally {
      setRefreshing(false);
    }
  }

  if (!stats) return <Spinner />;
  const tiles: [string, string | number][] = [
    ["Users", stats.users],
    ["Vendors", `${stats.vendors} (${stats.pending_vendors} pending)`],
    ["Products", stats.products],
    ["Orders", stats.orders],
    ["GMV", inr(stats.gross_merchandise_value)],
    ["Commission earned", inr(stats.commission_earned)],
  ];

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        {tiles.map(([label, value]) => (
          <Card key={label} className="p-4">
            <p className="text-xs text-slate-500">{label}</p>
            <p className="mt-1 text-xl font-bold tabular-nums">{value}</p>
          </Card>
        ))}
      </div>

      <Card className="space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <h2 className="font-semibold">Price comparison data</h2>
            <p className="text-sm text-slate-500">
              Run the scraper pipeline now (scrape → match to catalogue → upsert prices). It also runs on a schedule.
            </p>
          </div>
          <Button className="ml-auto" onClick={refresh} disabled={refreshing}>
            {refreshing ? "Refreshing..." : "Refresh prices now"}
          </Button>
        </div>
        <ErrorBox error={error} />
        {result && (
          <table className="w-full text-left text-sm [&_td]:px-2 [&_th]:px-2">
            <thead className="text-xs uppercase text-slate-500">
              <tr>
                <th className="py-1">Platform</th>
                <th className="py-1 text-right">Scraped</th>
                <th className="py-1 text-right">Exact match</th>
                <th className="py-1 text-right">Fuzzy match</th>
                <th className="py-1 text-right">New products</th>
                <th className="py-1 text-right">Prices updated</th>
                <th className="py-1">Issues</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {result.map((r) => (
                <tr key={r.platform} className="border-t border-slate-100">
                  <td className="py-1.5 font-medium capitalize">{r.platform}</td>
                  <td className="py-1.5 text-right">{r.received}</td>
                  <td className="py-1.5 text-right">{r.matched_exact}</td>
                  <td className="py-1.5 text-right">{r.matched_fuzzy}</td>
                  <td className="py-1.5 text-right">{r.created}</td>
                  <td className="py-1.5 text-right">{r.prices_updated}</td>
                  <td className="py-1.5 text-xs text-rose-600">{r.errors.join("; ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------- vendors
function VendorsTab({ onChange }: { onChange: () => void }) {
  const [vendors, setVendors] = useState<Vendor[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(() => {
    api<Vendor[]>("/api/admin/vendors").then(setVendors).catch(setError);
  }, []);
  useEffect(load, [load]);

  async function review(v: Vendor, status: Vendor["status"], commission_rate?: string) {
    setError(null);
    try {
      await api(`/api/admin/vendors/${v.id}`, {
        method: "PATCH",
        body: { status, ...(commission_rate ? { commission_rate } : {}) },
      });
      load();
      onChange();
    } catch (err) {
      setError(err);
    }
  }

  if (!vendors) return error ? <ErrorBox error={error} /> : <Spinner />;
  // Pending applications first.
  const sorted = [...vendors].sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending"));

  return (
    <div className="space-y-3">
      <ErrorBox error={error} />
      <Card className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Store</th>
              <th className="px-3 py-2">Owner</th>
              <th className="px-3 py-2">Products</th>
              <th className="px-3 py-2">Commission %</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {sorted.map((v) => (
              <VendorRow key={`${v.id}-${v.status}-${v.commission_rate}`} vendor={v} onReview={review} />
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

function VendorRow({
  vendor: v,
  onReview,
}: {
  vendor: Vendor;
  onReview: (v: Vendor, status: Vendor["status"], rate?: string) => void;
}) {
  const [rate, setRate] = useState(String(v.commission_rate));
  return (
    <tr className="border-t border-slate-100">
      <td className="px-3 py-2">
        <p className="font-medium">{v.store_name}</p>
        <p className="text-xs text-slate-500">since {dateTime(v.created_at)}</p>
      </td>
      <td className="px-3 py-2">
        <p>{v.owner_name}</p>
        <p className="text-xs text-slate-500">{v.owner_email}</p>
      </td>
      <td className="px-3 py-2">{v.product_count}</td>
      <td className="px-3 py-2">
        <div className="flex items-center gap-1">
          <Input type="number" min="0" max="100" step="0.5" value={rate} onChange={(e) => setRate(e.target.value)} className="w-20" />
          {rate !== String(v.commission_rate) && (
            <Button size="sm" variant="secondary" onClick={() => onReview(v, v.status, rate)}>
              Save
            </Button>
          )}
        </div>
      </td>
      <td className="px-3 py-2">
        <StatusBadge status={v.status} />
      </td>
      <td className="space-x-1 whitespace-nowrap px-3 py-2 text-right">
        {v.status !== "approved" && (
          <Button size="sm" onClick={() => onReview(v, "approved", rate)}>
            Approve
          </Button>
        )}
        {v.status !== "rejected" && (
          <Button size="sm" variant="danger" onClick={() => onReview(v, "rejected")}>
            Reject
          </Button>
        )}
      </td>
    </tr>
  );
}

// ---------------------------------------------------------------- products
function ProductsTab() {
  const [products, setProducts] = useState<Product[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [q, setQ] = useState("");
  const load = useCallback(() => {
    api<Product[]>("/api/admin/products").then(setProducts).catch(setError);
  }, []);
  useEffect(load, [load]);

  const filtered = useMemo(
    () => products?.filter((p) => `${p.name} ${p.vendor_name}`.toLowerCase().includes(q.toLowerCase())) ?? [],
    [products, q],
  );

  async function act(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
      load();
    } catch (err) {
      setError(err);
    }
  }

  if (!products) return error ? <ErrorBox error={error} /> : <Spinner />;
  return (
    <div className="space-y-3">
      <Input placeholder="Filter by product or vendor..." value={q} onChange={(e) => setQ(e.target.value)} className="max-w-sm" />
      <ErrorBox error={error} />
      <Card className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Product</th>
              <th className="px-3 py-2">Vendor</th>
              <th className="px-3 py-2 text-right">Price</th>
              <th className="px-3 py-2 text-right">Stock</th>
              <th className="px-3 py-2">Visibility</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {filtered.map((p) => (
              <tr key={p.id} className="border-t border-slate-100">
                <td className="px-3 py-2">
                  <div className="flex items-center gap-2">
                    <ProductImage src={p.image_url} alt={p.name} className="h-9 w-9 rounded bg-slate-50" />
                    <div>
                      <p className="font-medium">{p.name}</p>
                      <p className="text-xs text-slate-500">{p.category ?? "Uncategorised"}</p>
                    </div>
                  </div>
                </td>
                <td className="px-3 py-2">{p.vendor_name}</td>
                <td className="px-3 py-2 text-right tabular-nums">{inr(p.price)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{p.stock}</td>
                <td className="px-3 py-2">{p.is_active ? <Badge tone="green">live</Badge> : <Badge tone="red">hidden</Badge>}</td>
                <td className="space-x-1 whitespace-nowrap px-3 py-2 text-right">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      act(() => api(`/api/admin/products/${p.id}`, { method: "PATCH", body: { is_active: !p.is_active } }))
                    }
                  >
                    {p.is_active ? "Hide" : "Restore"}
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() =>
                      confirm(`Permanently delete "${p.name}"?`) &&
                      act(() => api(`/api/admin/products/${p.id}`, { method: "DELETE" }))
                    }
                  >
                    Delete
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------- categories
function CategoriesTab() {
  const [categories, setCategories] = useState<Category[] | null>(null);
  const [name, setName] = useState("");
  const [editing, setEditing] = useState<{ id: number; name: string } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(() => {
    api<Category[]>("/api/categories").then(setCategories).catch(setError);
  }, []);
  useEffect(load, [load]);

  async function act(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
      load();
      return true;
    } catch (err) {
      setError(err);
      return false;
    }
  }

  if (!categories) return error ? <ErrorBox error={error} /> : <Spinner />;
  return (
    <div className="max-w-xl space-y-3">
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (await act(() => api("/api/admin/categories", { method: "POST", body: { name } }))) setName("");
        }}
        className="flex gap-2"
      >
        <Input placeholder="New category name" required minLength={2} value={name} onChange={(e) => setName(e.target.value)} />
        <Button type="submit">Add</Button>
      </form>
      <ErrorBox error={error} />
      <Card>
        <ul className="divide-y divide-slate-100">
          {categories.map((c) => (
            <li key={c.id} className="flex items-center gap-2 px-4 py-2">
              {editing?.id === c.id ? (
                <>
                  <Input value={editing.name} onChange={(e) => setEditing({ id: c.id, name: e.target.value })} />
                  <Button
                    size="sm"
                    onClick={async () => {
                      if (await act(() => api(`/api/admin/categories/${c.id}`, { method: "PUT", body: { name: editing.name } })))
                        setEditing(null);
                    }}
                  >
                    Save
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>
                    Cancel
                  </Button>
                </>
              ) : (
                <>
                  <span className="flex-1 font-medium">{c.name}</span>
                  <span className="text-xs text-slate-400">/{c.slug}</span>
                  <Button size="sm" variant="secondary" onClick={() => setEditing({ id: c.id, name: c.name })}>
                    Rename
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() =>
                      confirm(`Delete "${c.name}"? Its products become uncategorised.`) &&
                      act(() => api(`/api/admin/categories/${c.id}`, { method: "DELETE" }))
                    }
                  >
                    Delete
                  </Button>
                </>
              )}
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------- orders
function OrdersTab() {
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    api<Order[]>("/api/admin/orders").then(setOrders).catch(setError);
  }, []);
  if (!orders) return error ? <ErrorBox error={error} /> : <Spinner />;
  if (orders.length === 0) return <Empty title="No orders yet" />;

  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase text-slate-500">
          <tr>
            <th className="px-3 py-2">Order</th>
            <th className="px-3 py-2">Customer</th>
            <th className="px-3 py-2">Vendor shipments</th>
            <th className="px-3 py-2 text-right">Total</th>
            <th className="px-3 py-2">Payment</th>
            <th className="px-3 py-2">Status</th>
          </tr>
        </thead>
        <tbody>
          {orders.map((o) => (
            <tr key={o.id} className="border-t border-slate-100 align-top">
              <td className="px-3 py-2">
                <p className="font-medium">#{o.id}</p>
                <p className="text-xs text-slate-500">{dateTime(o.created_at)}</p>
              </td>
              <td className="px-3 py-2">{o.customer_name}</td>
              <td className="space-y-1 px-3 py-2">
                {o.vendor_orders.map((vo) => (
                  <div key={vo.id} className="flex items-center gap-2 text-xs">
                    <span>{vo.vendor_name}</span>
                    <span className="tabular-nums text-slate-500">{inr(vo.subtotal)}</span>
                    <StatusBadge status={vo.status} />
                  </div>
                ))}
              </td>
              <td className="px-3 py-2 text-right font-medium tabular-nums">{inr(o.total_amount)}</td>
              <td className="px-3 py-2 text-xs">
                {o.payments.map((p) => (
                  <div key={p.id}>
                    {p.method.toUpperCase()} {inr(p.amount)} <StatusBadge status={p.status} />
                  </div>
                ))}
              </td>
              <td className="px-3 py-2">
                <StatusBadge status={o.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

// ---------------------------------------------------------------- commissions & settlement
function PayoutsTab() {
  const [commissions, setCommissions] = useState<Commission[] | null>(null);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(() => {
    api<Commission[]>("/api/admin/commissions").then(setCommissions).catch(setError);
    api<Vendor[]>("/api/admin/vendors").then(setVendors).catch(setError);
  }, []);
  useEffect(load, [load]);

  async function settle(v: Vendor) {
    setError(null);
    try {
      const res = await api<{ settled_count: number; amount: number }>(`/api/admin/vendors/${v.id}/settle`, { method: "POST" });
      setMessage(
        res.settled_count
          ? `Settled ${res.settled_count} payout(s) worth ${inr(res.amount)} to ${v.store_name}.`
          : `${v.store_name} has no delivered orders awaiting settlement.`,
      );
      load();
    } catch (err) {
      setError(err);
    }
  }

  if (!commissions) return error ? <ErrorBox error={error} /> : <Spinner />;
  const name = (id: number) => vendors.find((v) => v.id === id)?.store_name ?? `Vendor ${id}`;
  const perVendor = vendors
    .map((v) => {
      const rows = commissions.filter((c) => c.vendor_id === v.id);
      return {
        vendor: v,
        commission: rows.reduce((s, c) => s + c.commission_amount, 0),
        pending: rows.filter((c) => c.settlement_status === "pending").reduce((s, c) => s + c.vendor_payout, 0),
        settled: rows.filter((c) => c.settlement_status === "settled").reduce((s, c) => s + c.vendor_payout, 0),
      };
    })
    .filter((r) => r.commission || r.pending || r.settled);

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-500">
        Commission = sub-order subtotal × vendor rate. Settling pays out every delivered sub-order&apos;s payout to the vendor.
      </p>
      <ErrorBox error={error} />
      {message && <div className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{message}</div>}
      <Card className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Vendor</th>
              <th className="px-3 py-2 text-right">Platform commission</th>
              <th className="px-3 py-2 text-right">Payout pending</th>
              <th className="px-3 py-2 text-right">Payout settled</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {perVendor.map((r) => (
              <tr key={r.vendor.id} className="border-t border-slate-100">
                <td className="px-3 py-2 font-medium">{r.vendor.store_name}</td>
                <td className="px-3 py-2 text-right">{inr(r.commission)}</td>
                <td className="px-3 py-2 text-right">{inr(r.pending)}</td>
                <td className="px-3 py-2 text-right">{inr(r.settled)}</td>
                <td className="px-3 py-2 text-right">
                  <Button size="sm" onClick={() => settle(r.vendor)}>
                    Settle delivered
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <details className="text-sm">
        <summary className="cursor-pointer text-slate-500">All commission records ({commissions.length})</summary>
        <Card className="mt-2 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">Sub-order</th>
                <th className="px-3 py-2">Vendor</th>
                <th className="px-3 py-2 text-right">Gross</th>
                <th className="px-3 py-2 text-right">Rate</th>
                <th className="px-3 py-2 text-right">Commission</th>
                <th className="px-3 py-2 text-right">Payout</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {commissions.map((c) => (
                <tr key={c.id} className="border-t border-slate-100">
                  <td className="px-3 py-1.5">#{c.vendor_order_id}</td>
                  <td className="px-3 py-1.5">{name(c.vendor_id)}</td>
                  <td className="px-3 py-1.5 text-right">{inr(c.gross_amount)}</td>
                  <td className="px-3 py-1.5 text-right">{c.rate}%</td>
                  <td className="px-3 py-1.5 text-right">{inr(c.commission_amount)}</td>
                  <td className="px-3 py-1.5 text-right">{inr(c.vendor_payout)}</td>
                  <td className="px-3 py-1.5">
                    <StatusBadge status={c.settlement_status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </details>
    </div>
  );
}
