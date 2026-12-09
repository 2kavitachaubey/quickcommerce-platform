"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import { useAuth } from "./providers";
import { clockStore } from "@/lib/stores";
import type { Role } from "@/lib/types";

export function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

const hasWidth = (className?: string) => /(^|s)(w-|min-w-)/.test(className ?? "");

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
  size?: "sm" | "md";
};

export function Button({ variant = "primary", size = "md", className, ...props }: ButtonProps) {
  return (
    <button
      className={cx(
        "inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "px-2.5 py-1 text-xs" : "px-4 py-2 text-sm",
        variant === "primary" && "bg-emerald-600 text-white hover:bg-emerald-700",
        variant === "secondary" && "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50",
        variant === "danger" && "bg-rose-600 text-white hover:bg-rose-700",
        variant === "ghost" && "text-slate-600 hover:bg-slate-100",
        className,
      )}
      {...props}
    />
  );
}

export function Input({ label, className, ...props }: React.InputHTMLAttributes<HTMLInputElement> & { label?: string }) {
  const input = (
    <input
      className={cx(
        "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-100",
        !hasWidth(className) && "w-full",
        className,
      )}
      {...props}
    />
  );
  if (!label) return input;
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-slate-600">{label}</span>
      {input}
    </label>
  );
}

export function Select({
  label,
  className,
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement> & { label?: string }) {
  const select = (
    <select
      className={cx(
        "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-emerald-500",
        !hasWidth(className) && "w-full",
        className,
      )}
      {...props}
    >
      {children}
    </select>
  );
  if (!label) return select;
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-slate-600">{label}</span>
      {select}
    </label>
  );
}

const BADGE_TONES = {
  green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  red: "bg-rose-50 text-rose-700 ring-rose-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200",
  blue: "bg-sky-50 text-sky-700 ring-sky-200",
  slate: "bg-slate-100 text-slate-600 ring-slate-200",
};

export function Badge({ tone = "slate", children }: { tone?: keyof typeof BADGE_TONES; children: React.ReactNode }) {
  return (
    <span className={cx("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", BADGE_TONES[tone])}>
      {children}
    </span>
  );
}

const STATUS_TONE: Record<string, keyof typeof BADGE_TONES> = {
  pending: "amber",
  confirmed: "blue",
  packed: "blue",
  shipped: "blue",
  delivered: "green",
  paid: "green",
  success: "green",
  approved: "green",
  settled: "green",
  cancelled: "red",
  rejected: "red",
  failed: "red",
  refunded: "slate",
};

export function StatusBadge({ status }: { status: string }) {
  return <Badge tone={STATUS_TONE[status] ?? "slate"}>{status}</Badge>;
}

export function Card({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cx("rounded-xl border border-slate-200 bg-white shadow-sm", className)}>{children}</div>;
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  const e = error as { message?: string; details?: string[] };
  return (
    <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700" role="alert">
      <p>{e.message ?? String(error)}</p>
      {e.details && e.details.length > 1 && (
        <ul className="mt-1 list-disc pl-5">
          {e.details.map((d) => (
            <li key={d}>{d}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function Spinner({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-emerald-600" />
      {label}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
      <p className="font-medium text-slate-700">{title}</p>
      {children && <div className="mt-2 text-sm text-slate-500">{children}</div>}
    </div>
  );
}

export function ProductImage({ src, alt, className }: { src: string | null; alt: string; className?: string }) {
  // Remote images come from many hosts (vendors, platforms); a plain <img> avoids
  // having to allow-list every domain for next/image.
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src ?? "https://placehold.co/300x300/png?text=No+image"} alt={alt} className={cx("object-contain", className)} loading="lazy" />;
}

/** Renders children only for the given roles; otherwise a login prompt. */
export function RequireRole({ roles, children }: { roles: Role[]; children: React.ReactNode }) {
  const { user, ready } = useAuth();
  const hydrated = useHydrated();
  if (!ready || !hydrated) return <Spinner />;
  if (!user || !roles.includes(user.role)) {
    return (
      <Empty title={user ? "You don't have access to this page" : "Please log in to continue"}>
        <Link href="/login" className="font-medium text-emerald-700 hover:underline">
          {user ? "Log in with another account" : "Go to login"}
        </Link>
      </Empty>
    );
  }
  return <>{children}</>;
}

const noopSubscribe = () => () => {};

/** false during server render AND during this component's own hydration, true after.
 *  Browser-only state (cart in localStorage, logged-in user) must be gated on it in
 *  components inside a <Suspense> boundary: <Providers> hydrates first and already
 *  holds the real cart, so without this the boundary would hydrate with different
 *  markup than the server sent (React error #418). */
export function useHydrated() {
  return useSyncExternalStore(noopSubscribe, () => true, () => false);
}

/** Current time, updated every 30 s, for "updated 3 min ago" labels. It is 0
 *  on the server/prerender, so no clock value is baked into static HTML. */
export function useNow() {
  return useSyncExternalStore(clockStore.subscribe, clockStore.getSnapshot, clockStore.getServerSnapshot);
}

export function Tabs<T extends string>({
  tabs,
  active,
  onChange,
}: {
  tabs: { id: T; label: string; badge?: number }[];
  active: T;
  onChange: (id: T) => void;
}) {
  return (
    <div className="flex gap-1 overflow-x-auto border-b border-slate-200">
      {tabs.map((t) => (
        <button
          key={t.id}
          onClick={() => onChange(t.id)}
          className={cx(
            "-mb-px whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium",
            active === t.id ? "border-emerald-600 text-emerald-700" : "border-transparent text-slate-500 hover:text-slate-800",
          )}
        >
          {t.label}
          {t.badge ? <span className="ml-1.5 rounded-full bg-amber-100 px-1.5 text-xs text-amber-800">{t.badge}</span> : null}
        </button>
      ))}
    </div>
  );
}
