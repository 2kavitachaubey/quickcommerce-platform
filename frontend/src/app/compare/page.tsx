import type { Metadata } from "next";
import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { CompareClient } from "./compare-client";

export const metadata: Metadata = { title: "Compare prices - QuickCompare" };

export default function ComparePage() {
  // CompareClient reads ?q= from the URL, so it renders inside Suspense.
  return (
    <Suspense fallback={<Spinner />}>
      <CompareClient />
    </Suspense>
  );
}
