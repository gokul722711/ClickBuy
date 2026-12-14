import { Suspense } from "react";
import { AuthLayout } from "@/components/layouts/AuthLayout";
import { PageLoadingState } from "@/components/ui/StateViews";
import { VerifyEmailView } from "@/features/auth/VerifyEmailView";

export const metadata = {
  title: "Verify email — ClickBuy",
  description: "Confirm your ClickBuy account email address.",
};

export default function VerifyEmailPage() {
  return (
    <AuthLayout
      title="Email verification"
      subtitle="Verify your email address or request a fresh verification link."
    >
      <Suspense fallback={<PageLoadingState label="Checking verification..." />}>
        <VerifyEmailView />
      </Suspense>
    </AuthLayout>
  );
}
