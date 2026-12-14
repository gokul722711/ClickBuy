import { Suspense } from "react";
import { AuthLayout } from "@/components/layouts/AuthLayout";
import { PageLoadingState } from "@/components/ui/StateViews";
import { LoginForm } from "@/features/auth/LoginForm";

export const metadata = {
  title: "Administrator Sign in — ClickBuy",
  description: "Restricted Super Admin authentication entry.",
};

export default function SuperAdminLoginPage() {
  return (
    <AuthLayout
      title="Platform Administrator Sign in"
      subtitle="Authorized ClickBuy platform RBAC credentials required. Customer and staff flags alone do not grant access."
    >
      <Suspense fallback={<PageLoadingState label="Loading administrator sign-in..." />}>
        <LoginForm mode="admin" />
      </Suspense>
    </AuthLayout>
  );
}
