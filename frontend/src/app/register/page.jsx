import { Suspense } from "react";
import { AuthLayout } from "@/components/layouts/AuthLayout";
import { PageLoadingState } from "@/components/ui/StateViews";
import { RegisterForm } from "@/features/auth/RegisterForm";

export const metadata = {
  title: "Create account — ClickBuy",
  description: "Register a ClickBuy customer marketplace account.",
};

export default function RegisterPage() {
  return (
    <AuthLayout
      title="Create your ClickBuy account"
      subtitle="Shop across multiple vendors with one centralized marketplace account."
    >
      <Suspense fallback={<PageLoadingState label="Loading registration..." />}>
        <RegisterForm />
      </Suspense>
    </AuthLayout>
  );
}
