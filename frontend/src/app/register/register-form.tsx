"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { homeFor, useAuth } from "@/components/providers";
import { Button, Card, ErrorBox, Input, cx } from "@/components/ui";

export function RegisterForm() {
  const { register } = useAuth();
  const router = useRouter();
  const [role, setRole] = useState<"customer" | "vendor">(
    useSearchParams().get("role") === "vendor" ? "vendor" : "customer",
  );
  const [form, setForm] = useState({ full_name: "", email: "", password: "", store_name: "" });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await register({
        ...form,
        role,
        store_name: role === "vendor" ? form.store_name : undefined,
      });
      router.push(homeFor(user.role));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="mx-auto max-w-sm space-y-4 p-6">
      <h1 className="text-xl font-bold">{role === "vendor" ? "Become a seller" : "Create an account"}</h1>
      <div className="grid grid-cols-2 rounded-lg bg-slate-100 p-1 text-sm">
        {(["customer", "vendor"] as const).map((r) => (
          <button
            key={r}
            type="button"
            onClick={() => setRole(r)}
            className={cx("rounded-md py-1.5 capitalize", role === r ? "bg-white font-medium shadow-sm" : "text-slate-500")}
          >
            {r === "vendor" ? "Seller" : "Customer"}
          </button>
        ))}
      </div>
      <form onSubmit={submit} className="space-y-3">
        <Input label="Full name" required minLength={2} value={form.full_name} onChange={set("full_name")} />
        <Input label="Email" type="email" required value={form.email} onChange={set("email")} autoComplete="email" />
        <Input
          label="Password (min 8 characters)"
          type="password"
          required
          minLength={8}
          maxLength={72}
          value={form.password}
          onChange={set("password")}
          autoComplete="new-password"
        />
        {role === "vendor" && (
          <>
            <Input label="Store name" required minLength={2} value={form.store_name} onChange={set("store_name")} />
            <p className="text-xs text-slate-500">
              Seller accounts are reviewed by an admin before your products go live.
            </p>
          </>
        )}
        <ErrorBox error={error} />
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Creating account..." : "Create account"}
        </Button>
      </form>
      <p className="text-center text-sm text-slate-500">
        Already registered?{" "}
        <Link href="/login" className="font-medium text-emerald-700 hover:underline">
          Log in
        </Link>
      </p>
    </Card>
  );
}
