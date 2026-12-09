"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { homeFor, useAuth } from "@/components/providers";
import { Button, Card, ErrorBox, Input } from "@/components/ui";

const DEMO = [
  ["Customer", "customer@example.com", "Customer@123"],
  ["Vendor", "freshmart@example.com", "Vendor@123"],
  ["Admin", "admin@example.com", "Admin@123"],
];

export function LoginForm() {
  const { login } = useAuth();
  const router = useRouter();
  const next = useSearchParams().get("next");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await login(email, password);
      // Only follow same-site relative paths (prevents open redirects via ?next=).
      router.push(next && next.startsWith("/") && !next.startsWith("//") ? next : homeFor(user.role));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="mx-auto max-w-sm space-y-4 p-6">
      <h1 className="text-xl font-bold">Log in</h1>
      <form onSubmit={submit} className="space-y-3">
        <Input label="Email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
        <Input
          label="Password"
          type="password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
        />
        <ErrorBox error={error} />
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Logging in..." : "Log in"}
        </Button>
      </form>
      <p className="text-center text-sm text-slate-500">
        New here?{" "}
        <Link href="/register" className="font-medium text-emerald-700 hover:underline">
          Create an account
        </Link>{" "}
        or{" "}
        <Link href="/register?role=vendor" className="font-medium text-emerald-700 hover:underline">
          become a seller
        </Link>
      </p>
      <div className="space-y-1 border-t border-slate-100 pt-3">
        <p className="text-xs font-medium text-slate-500">Demo accounts (click to fill)</p>
        {DEMO.map(([role, demoEmail, pw]) => (
          <button
            key={demoEmail}
            type="button"
            onClick={() => {
              setEmail(demoEmail);
              setPassword(pw);
            }}
            className="block w-full rounded px-2 py-1 text-left text-xs text-slate-600 hover:bg-slate-50"
          >
            <span className="font-medium">{role}:</span> {demoEmail}
          </button>
        ))}
      </div>
    </Card>
  );
}
