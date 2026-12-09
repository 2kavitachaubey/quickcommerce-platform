import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { RegisterForm } from "./register-form";

export default function Page() {
  return (
    <Suspense fallback={<Spinner />}>
      <RegisterForm />
    </Suspense>
  );
}
