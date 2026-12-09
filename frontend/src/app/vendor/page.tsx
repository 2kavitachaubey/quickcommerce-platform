"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Input,
  ProductImage,
  RequireRole,
  Select,
  Spinner,
  StatusBadge,
  Tabs,
} from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime, inr } from "@/lib/format";
import type { Category, Product, Vendor, VendorEarnings, VendorOrder, VendorOrderStatus } from "@/lib/types";

export default function VendorPage() {
  return (
    <RequireRole roles={["vendor"]}>
      <VendorDashboard />
    </RequireRole>
  );
}

type Tab = "products" | "orders" | "earnings";

function VendorDashboard() {
  const [vendor, setVendor] = useState<Vendor | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [tab, setTab] = useState<Tab>("products");

  useEffect(() => {
    api<Vendor>("/api/vendor/me").then(setVendor).catch(setError);
  }, []);

  if (error) return <ErrorBox error={error} />;
  if (!vendor) return <Spinner />;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold text-slate-900">{vendor.store_name}</h1>
        <StatusBadge status={vendor.status} />
        <p className="text-sm text-slate-500">Platform commission: {vendor.commission_rate}%</p>
      </div>

      {vendor.status !== "approved" ? (
        <Empty title={vendor.status === "pending" ? "Your seller account is awaiting admin approval" : "Your seller application was rejected"}>
          {vendor.status === "pending"
            ? "You can add products as soon as an admin approves your store."
            : "Please contact support for details."}
        </Empty>
      ) : (
        <>
          <Tabs
            tabs={[
              { id: "products", label: "Products" },
              { id: "orders", label: "Orders" },
              { id: "earnings", label: "Earnings" },
            ]}
            active={tab}
            onChange={setTab}
          />
          {tab === "products" && <ProductsTab />}
          {tab === "orders" && <OrdersTab />}
          {tab === "earnings" && <EarningsTab />}
        </>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- products
const EMPTY_FORM = { name: "", category_id: "", price: "", mrp: "", stock: "10", image_url: "", description: "" };

function ProductsTab() {
  const [products, setProducts] = useState<Product[] | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [form, setForm] = useState(EMPTY_FORM);
  const [showForm, setShowForm] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    api<Product[]>("/api/vendor/products").then(setProducts).catch(setError);
  }, []);
  useEffect(() => {
    load();
    api<Category[]>("/api/categories").then(setCategories).catch(setError);
  }, [load]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api("/api/vendor/products", {
        method: "POST",
        body: {
          name: form.name,
          description: form.description || null,
          category_id: form.category_id ? Number(form.category_id) : null,
          price: form.price,
          mrp: form.mrp || null,
          stock: Number(form.stock || 0),
          image_url: form.image_url || null,
        },
      });
      setForm(EMPTY_FORM);
      setShowForm(false);
      load();
    } catch (err) {
      setError(err);
    }
  }

  const set = (key: keyof typeof EMPTY_FORM) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  if (!products) return error ? <ErrorBox error={error} /> : <Spinner />;

  return (
    <div className="space-y-4">
      <div className="flex justify-between">
        <p className="text-sm text-slate-500">{products.length} products</p>
        <Button onClick={() => setShowForm((s) => !s)}>{showForm ? "Close" : "+ Add product"}</Button>
      </div>
      <ErrorBox error={error} />

      {showForm && (
        <Card className="p-4">
          <form onSubmit={create} className="grid gap-3 md:grid-cols-3">
            <Input label="Name" required minLength={2} value={form.name} onChange={set("name")} className="md:col-span-2" />
            <Select label="Category" value={form.category_id} onChange={set("category_id")}>
              <option value="">Uncategorised</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
            <Input label="Selling price ₹" required type="number" min="0.01" step="0.01" value={form.price} onChange={set("price")} />
            <Input label="MRP ₹ (optional)" type="number" min="0.01" step="0.01" value={form.mrp} onChange={set("mrp")} />
            <Input label="Stock" required type="number" min="0" value={form.stock} onChange={set("stock")} />
            <Input label="Image URL (optional)" type="url" value={form.image_url} onChange={set("image_url")} className="md:col-span-3" />
            <Input label="Description" value={form.description} onChange={set("description")} className="md:col-span-3" />
            <div className="md:col-span-3">
              <Button type="submit">Save product</Button>
            </div>
          </form>
        </Card>
      )}

      {products.length === 0 ? (
        <Empty title="No products yet">Add your first product to start selling.</Empty>
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">Product</th>
                <th className="px-3 py-2">Price ₹</th>
                <th className="px-3 py-2">MRP ₹</th>
                <th className="px-3 py-2">Stock</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {products.map((p) => (
                <ProductRow key={`${p.id}-${p.updated_at}`} product={p} onChange={load} onError={setError} />
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

function ProductRow({ product: p, onChange, onError }: { product: Product; onChange: () => void; onError: (e: unknown) => void }) {
  const [price, setPrice] = useState(String(p.price));
  const [mrp, setMrp] = useState(p.mrp != null ? String(p.mrp) : "");
  const [stock, setStock] = useState(String(p.stock));
  const [saving, setSaving] = useState(false);
  const dirty = price !== String(p.price) || mrp !== (p.mrp != null ? String(p.mrp) : "") || stock !== String(p.stock);

  async function save() {
    setSaving(true);
    onError(null);
    try {
      // Price and inventory are separate resources on the API.
      await api(`/api/vendor/products/${p.id}`, { method: "PATCH", body: { price, mrp: mrp || null } });
      if (stock !== String(p.stock)) {
        await api(`/api/vendor/products/${p.id}/inventory`, { method: "PUT", body: { quantity: Number(stock) } });
      }
      onChange();
    } catch (err) {
      onError(err);
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    if (!confirm(`Delete "${p.name}"? Past orders keep their copy of it.`)) return;
    try {
      await api(`/api/vendor/products/${p.id}`, { method: "DELETE" });
      onChange();
    } catch (err) {
      onError(err);
    }
  }

  return (
    <tr className="border-t border-slate-100">
      <td className="px-3 py-2">
        <div className="flex items-center gap-2">
          <ProductImage src={p.image_url} alt={p.name} className="h-10 w-10 rounded bg-slate-50" />
          <div>
            <p className="font-medium">{p.name}</p>
            <p className="text-xs text-slate-500">
              {p.category ?? "Uncategorised"} {!p.is_active && <Badge tone="red">hidden by admin</Badge>}
              {p.low_stock && <Badge tone="amber">low stock</Badge>}
            </p>
          </div>
        </div>
      </td>
      <td className="px-3 py-2">
        <Input type="number" min="0.01" step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} className="w-24" />
      </td>
      <td className="px-3 py-2">
        <Input type="number" min="0.01" step="0.01" value={mrp} onChange={(e) => setMrp(e.target.value)} className="w-24" />
      </td>
      <td className="px-3 py-2">
        <Input type="number" min="0" value={stock} onChange={(e) => setStock(e.target.value)} className="w-20" />
      </td>
      <td className="space-x-1 whitespace-nowrap px-3 py-2 text-right">
        <Button size="sm" disabled={!dirty || saving} onClick={save}>
          {saving ? "Saving" : "Save"}
        </Button>
        <Button size="sm" variant="secondary" onClick={remove}>
          Delete
        </Button>
      </td>
    </tr>
  );
}

// ---------------------------------------------------------------- orders
const NEXT_STATUS: Partial<Record<VendorOrderStatus, VendorOrderStatus>> = {
  pending: "confirmed",
  confirmed: "packed",
  packed: "shipped",
  shipped: "delivered",
};

function OrdersTab() {
  const [orders, setOrders] = useState<VendorOrder[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    api<VendorOrder[]>("/api/vendor/orders").then(setOrders).catch(setError);
  }, []);
  useEffect(load, [load]);

  async function setStatus(id: number, status: VendorOrderStatus) {
    if (status === "cancelled" && !confirm("Cancel this order? Stock will be returned and the customer refunded.")) return;
    setError(null);
    try {
      await api(`/api/vendor/orders/${id}`, { method: "PATCH", body: { status } });
      load();
    } catch (err) {
      setError(err);
    }
  }

  if (!orders) return error ? <ErrorBox error={error} /> : <Spinner />;
  if (orders.length === 0) return <Empty title="No orders yet" />;

  return (
    <div className="space-y-3">
      <ErrorBox error={error} />
      {orders.map((vo) => {
        const next = NEXT_STATUS[vo.status];
        return (
          <Card key={vo.id} className="p-4">
            <div className="flex flex-wrap items-center gap-3">
              <p className="font-semibold">Order #{vo.order_id}</p>
              <StatusBadge status={vo.status} />
              <p className="text-xs text-slate-500">{dateTime(vo.created_at)}</p>
              <div className="ml-auto flex gap-2">
                {next && (
                  <Button size="sm" onClick={() => setStatus(vo.id, next)}>
                    Mark {next}
                  </Button>
                )}
                {(vo.status === "pending" || vo.status === "confirmed") && (
                  <Button size="sm" variant="secondary" onClick={() => setStatus(vo.id, "cancelled")}>
                    Cancel
                  </Button>
                )}
              </div>
            </div>
            <p className="mt-1 text-sm text-slate-600">
              {vo.customer_name} · {vo.shipping_address}
            </p>
            <ul className="mt-2 text-sm">
              {vo.items.map((it, i) => (
                <li key={i} className="flex justify-between text-slate-700">
                  <span>
                    {it.product_name} × {it.quantity}
                  </span>
                  <span>{inr(it.line_total)}</span>
                </li>
              ))}
            </ul>
            <div className="mt-2 flex justify-between border-t border-slate-100 pt-2 text-sm">
              <span className="text-slate-500">
                Subtotal {inr(vo.subtotal)}
                {vo.commission && <> · commission {inr(vo.commission.commission_amount)} ({vo.commission.rate}%)</>}
              </span>
              {vo.commission && <span className="font-medium">You earn {inr(vo.commission.vendor_payout)}</span>}
            </div>
          </Card>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------- earnings
function EarningsTab() {
  const [data, setData] = useState<VendorEarnings | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    api<VendorEarnings>("/api/vendor/earnings").then(setData).catch(setError);
  }, []);
  if (!data) return error ? <ErrorBox error={error} /> : <Spinner />;

  const tiles = [
    ["Gross sales", data.gross_sales],
    ["Commission paid", data.commission_paid],
    ["Payout pending", data.payout_pending],
    ["Payout settled", data.payout_settled],
  ] as const;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {tiles.map(([label, value]) => (
          <Card key={label} className="p-4">
            <p className="text-xs text-slate-500">{label}</p>
            <p className="mt-1 text-xl font-bold tabular-nums">{inr(value)}</p>
          </Card>
        ))}
      </div>
      <p className="text-xs text-slate-500">
        Payouts for delivered orders are settled by the platform admin. Pending payouts include orders not yet delivered.
      </p>
      <Card className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Sub-order</th>
              <th className="px-3 py-2 text-right">Gross</th>
              <th className="px-3 py-2 text-right">Rate</th>
              <th className="px-3 py-2 text-right">Commission</th>
              <th className="px-3 py-2 text-right">Payout</th>
              <th className="px-3 py-2">Settlement</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {data.commissions.map((c) => (
              <tr key={c.id} className="border-t border-slate-100">
                <td className="px-3 py-2">#{c.vendor_order_id}</td>
                <td className="px-3 py-2 text-right">{inr(c.gross_amount)}</td>
                <td className="px-3 py-2 text-right">{c.rate}%</td>
                <td className="px-3 py-2 text-right">{inr(c.commission_amount)}</td>
                <td className="px-3 py-2 text-right font-medium">{inr(c.vendor_payout)}</td>
                <td className="px-3 py-2">
                  <StatusBadge status={c.settlement_status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
