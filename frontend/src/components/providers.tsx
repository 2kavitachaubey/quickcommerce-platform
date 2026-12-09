"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { api, getToken, setToken } from "@/lib/api";
import { type CartLine, cartStore } from "@/lib/stores";
import type { Product, Role, TokenOut, User } from "@/lib/types";

export type { CartLine };

// ---------------------------------------------------------------- auth
interface AuthState {
  user: User | null;
  ready: boolean; // false until we've checked localStorage + /me
  login: (email: string, password: string) => Promise<User>;
  register: (body: {
    email: string;
    password: string;
    full_name: string;
    role: "customer" | "vendor";
    store_name?: string;
  }) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <Providers>");
  return ctx;
}

// ---------------------------------------------------------------- cart
// The cart lives in localStorage (see lib/stores.ts): no DB writes while browsing,
// survives refreshes. Only product ids + quantities go to the server at checkout;
// the product snapshot is just for display.

interface CartState {
  lines: CartLine[];
  count: number;
  add: (product: Product, quantity?: number) => void;
  setQuantity: (productId: number, quantity: number) => void;
  remove: (productId: number) => void;
  clear: () => void;
}

const CartContext = createContext<CartState | null>(null);

export function useCart() {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error("useCart must be used inside <Providers>");
  return ctx;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const lines = useSyncExternalStore(cartStore.subscribe, cartStore.getSnapshot, cartStore.getServerSnapshot);
  const setLines = cartStore.set;

  // Restore the session on first load: validate the stored token with /me.
  useEffect(() => {
    const restore = getToken()
      ? api<User>("/api/auth/me")
          .then(setUser)
          .catch(() => setToken(null))
      : Promise.resolve();
    restore.finally(() => setReady(true));
  }, []);

  // api.ts fires this when the server rejects our token (expired).
  useEffect(() => {
    const onLogout = () => setUser(null);
    window.addEventListener("qc:logout", onLogout);
    return () => window.removeEventListener("qc:logout", onLogout);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api<TokenOut>("/api/auth/login", { method: "POST", form: { username: email, password } });
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const register = useCallback<AuthState["register"]>(async (body) => {
    const res = await api<TokenOut>("/api/auth/register", { method: "POST", body });
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  const cart = useMemo<CartState>(
    () => ({
      lines,
      count: lines.reduce((n, l) => n + l.quantity, 0),
      add: (product, quantity = 1) =>
        setLines((prev) => {
          const existing = prev.find((l) => l.product.id === product.id);
          if (existing) {
            return prev.map((l) =>
              l.product.id === product.id
                ? { product, quantity: Math.min(l.quantity + quantity, product.stock, 50) }
                : l,
            );
          }
          return [...prev, { product, quantity: Math.min(quantity, product.stock, 50) }];
        }),
      setQuantity: (productId, quantity) =>
        setLines((prev) =>
          prev.map((l) => (l.product.id === productId ? { ...l, quantity: Math.max(1, Math.min(quantity, 50)) } : l)),
        ),
      remove: (productId) => setLines((prev) => prev.filter((l) => l.product.id !== productId)),
      clear: () => setLines(() => []),
    }),
    [lines, setLines],
  );

  const auth = useMemo(() => ({ user, ready, login, register, logout }), [user, ready, login, register, logout]);

  return (
    <AuthContext.Provider value={auth}>
      <CartContext.Provider value={cart}>{children}</CartContext.Provider>
    </AuthContext.Provider>
  );
}

export function homeFor(role: Role): string {
  return role === "admin" ? "/admin" : role === "vendor" ? "/vendor" : "/shop";
}
