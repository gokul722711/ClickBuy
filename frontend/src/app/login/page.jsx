import { Suspense } from "react";
import { AuthLayout } from "@/components/layouts/AuthLayout";
import { PageLoadingState } from "@/components/ui/StateViews";
import { LoginForm } from "@/features/auth/LoginForm";

export const metadata = {
  title: "Sign in — ClickBuy",
  description: "Sign in to your ClickBuy customer or vendor account.",
};

export default function LoginPage() {
  return (
    <AuthLayout
      title="Sign in to ClickBuy"
      subtitle="Use your shared ClickBuy email and password for customer shopping or authorized vendor access."
    >
      <Suspense fallback={<PageLoadingState label="Loading sign-in form..." />}>
        <LoginForm mode="customer" />
      </Suspense>
    </AuthLayout>
  );
}
