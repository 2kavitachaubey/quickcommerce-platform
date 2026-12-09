import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { ProductDetail } from "./product-detail";

export default function ProductPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <ProductDetail />
    </Suspense>
  );
}
