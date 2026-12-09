import type { Metadata } from "next";
import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { ShopClient } from "./shop-client";

export const metadata: Metadata = { title: "Marketplace - QuickCompare" };

export default function ShopPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <ShopClient />
    </Suspense>
  );
}
