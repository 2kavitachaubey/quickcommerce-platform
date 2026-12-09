import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { OrdersClient } from "./orders-client";

export default function OrdersPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <OrdersClient />
    </Suspense>
  );
}
