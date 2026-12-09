// Mirrors the FastAPI response models in backend/app/schemas.py

export type Role = "customer" | "vendor" | "admin";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
}

export interface TokenOut {
  access_token: string;
  token_type: string;
  user: User;
}

// ---- price comparison
export interface Platform {
  id: number;
  name: string;
  slug: string;
}

export interface PlatformPrice {
  platform: string;
  platform_slug: string;
  platform_product_name: string;
  price: number;
  mrp: number | null;
  discount_percent: number | null;
  in_stock: boolean;
  delivery_eta_minutes: number | null;
  product_url: string | null;
  last_updated: string;
  is_lowest: boolean;
}

export interface ComparisonResult {
  id: number;
  name: string;
  brand: string | null;
  quantity_label: string | null;
  image_url: string | null;
  category: string | null;
  prices: PlatformPrice[];
  lowest_price: number | null;
  lowest_platform: string | null;
  savings: number | null;
}

// ---- marketplace
export interface Category {
  id: number;
  name: string;
  slug: string;
}

export interface Product {
  id: number;
  name: string;
  description: string | null;
  price: number;
  mrp: number | null;
  discount_percent: number | null;
  image_url: string | null;
  category_id: number | null;
  category: string | null;
  vendor_id: number;
  vendor_name: string;
  stock: number;
  low_stock: boolean;
  is_active: boolean;
  updated_at: string;
}

export type VendorOrderStatus = "pending" | "confirmed" | "packed" | "shipped" | "delivered" | "cancelled";
export type OrderStatus = "pending" | "paid" | "cancelled";
export type VendorStatus = "pending" | "approved" | "rejected";

export interface OrderItem {
  product_id: number | null;
  product_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
}

export interface Commission {
  id: number;
  vendor_order_id: number;
  vendor_id: number;
  gross_amount: number;
  rate: number;
  commission_amount: number;
  vendor_payout: number;
  settlement_status: "pending" | "settled";
  settled_at: string | null;
}

export interface VendorOrder {
  id: number;
  order_id: number;
  vendor_id: number;
  vendor_name: string;
  subtotal: number;
  status: VendorOrderStatus;
  items: OrderItem[];
  created_at: string;
  updated_at: string;
  customer_name: string | null;
  shipping_address: string | null;
  commission: Commission | null;
}

export interface Payment {
  id: number;
  amount: number;
  method: string;
  status: "pending" | "success" | "failed" | "refunded";
  provider_ref: string | null;
  created_at: string;
}

export interface Order {
  id: number;
  customer_id: number;
  customer_name: string;
  total_amount: number;
  status: OrderStatus;
  shipping_address: string;
  created_at: string;
  vendor_orders: VendorOrder[];
  payments: Payment[];
}

export interface Vendor {
  id: number;
  store_name: string;
  description: string | null;
  status: VendorStatus;
  commission_rate: number;
  owner_name: string;
  owner_email: string;
  product_count: number;
  created_at: string;
}

export interface VendorEarnings {
  gross_sales: number;
  commission_paid: number;
  payout_settled: number;
  payout_pending: number;
  commissions: Commission[];
}

export interface AdminStats {
  users: number;
  vendors: number;
  pending_vendors: number;
  products: number;
  orders: number;
  gross_merchandise_value: number;
  commission_earned: number;
}

export interface IngestStats {
  platform: string;
  received: number;
  matched_exact: number;
  matched_fuzzy: number;
  created: number;
  prices_updated: number;
  skipped: number;
  errors: string[];
}
