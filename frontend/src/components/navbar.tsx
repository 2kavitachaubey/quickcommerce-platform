"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth, useCart } from "./providers";
import { cx, useHydrated } from "./ui";

export function Navbar() {
  const auth = useAuth();
  const cart = useCart();
  // Render signed-out / empty-cart markup until hydrated (matches the server HTML).
  const hydrated = useHydrated();
  const user = hydrated ? auth.user : null;
  const count = hydrated ? cart.count : 0;
  const logout = auth.logout;
  const pathname = usePathname();
  const router = useRouter();

  const links = [
    { href: "/compare", label: "Compare prices" },
    { href: "/shop", label: "Marketplace" },
    ...(user?.role === "customer" ? [{ href: "/orders", label: "My orders" }] : []),
    ...(user?.role === "vendor" ? [{ href: "/vendor", label: "Vendor dashboard" }] : []),
    ...(user?.role === "admin" ? [{ href: "/admin", label: "Admin" }] : []),
  ];

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
      <nav className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-3">
        <Link href="/" className="flex items-center gap-2 font-bold text-slate-900">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-emerald-600 text-white">Q</span>
          <span className="hidden sm:inline">QuickCompare</span>
        </Link>
        <div className="flex flex-1 gap-1 overflow-x-auto">
          {links.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={cx(
                "whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium",
                pathname.startsWith(l.href) ? "bg-emerald-50 text-emerald-700" : "text-slate-600 hover:bg-slate-100",
              )}
            >
              {l.label}
            </Link>
          ))}
        </div>
        {(!user || user.role === "customer") && (
          <Link href="/cart" className="relative rounded-lg px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100">
            Cart
            {count > 0 && (
              <span className="absolute -right-1 -top-1 grid h-5 min-w-5 place-items-center rounded-full bg-emerald-600 px-1 text-xs text-white">
                {count}
              </span>
            )}
          </Link>
        )}
        {user ? (
          <div className="flex items-center gap-2">
            <span className="hidden text-sm text-slate-500 md:inline">
              {user.full_name} <span className="text-xs">({user.role})</span>
            </span>
            <button
              onClick={() => {
                logout();
                router.push("/");
              }}
              className="rounded-lg px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100"
            >
              Log out
            </button>
          </div>
        ) : (
          <Link href="/login" className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700">
            Log in
          </Link>
        )}
      </nav>
    </header>
  );
}
