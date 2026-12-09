// Small external stores read with React's useSyncExternalStore.
// They avoid "setState inside useEffect" and give a stable server snapshot
// (empty cart / time 0) so prerendered HTML never contains browser-only data.

import type { Product } from "./types";

// ---------------------------------------------------------------- cart (localStorage)
export interface CartLine {
  product: Product;
  quantity: number;
}

const CART_KEY = "qc_cart";
const EMPTY: CartLine[] = [];
let cart: CartLine[] | null = null; // null = not read from localStorage yet
const cartListeners = new Set<() => void>();

function readCart(): CartLine[] {
  if (cart === null) {
    try {
      cart = JSON.parse(window.localStorage.getItem(CART_KEY) ?? "[]") as CartLine[];
    } catch {
      cart = [];
    }
  }
  return cart;
}

export const cartStore = {
  subscribe(listener: () => void) {
    cartListeners.add(listener);
    // Keep tabs in sync: another tab changed the cart.
    const onStorage = (e: StorageEvent) => {
      if (e.key === CART_KEY) {
        cart = null;
        listener();
      }
    };
    window.addEventListener("storage", onStorage);
    return () => {
      cartListeners.delete(listener);
      window.removeEventListener("storage", onStorage);
    };
  },
  getSnapshot: readCart,
  getServerSnapshot: () => EMPTY,
  set(update: (prev: CartLine[]) => CartLine[]) {
    cart = update(readCart());
    window.localStorage.setItem(CART_KEY, JSON.stringify(cart));
    cartListeners.forEach((l) => l());
  },
};

// ---------------------------------------------------------------- clock
let now = 0;
let timer: ReturnType<typeof setInterval> | null = null;
const clockListeners = new Set<() => void>();

export const clockStore = {
  subscribe(listener: () => void) {
    clockListeners.add(listener);
    if (timer === null) {
      now = Date.now();
      timer = setInterval(() => {
        now = Date.now();
        clockListeners.forEach((l) => l());
      }, 30_000);
    }
    return () => {
      clockListeners.delete(listener);
      if (clockListeners.size === 0 && timer !== null) {
        clearInterval(timer);
        timer = null;
      }
    };
  },
  getSnapshot: () => now,
  getServerSnapshot: () => 0,
};
