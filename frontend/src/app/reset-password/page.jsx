import { Suspense } from "react";
import { AuthLayout } from "@/components/layouts/AuthLayout";
import { PageLoadingState } from "@/components/ui/StateViews";
import { ResetPasswordForm } from "@/features/auth/ResetPasswordForm";

export const metadata = {
  title: "Reset password — ClickBuy",
  description: "Set a new password for your ClickBuy account.",
};

export default function ResetPasswordPage() {
  return (
    <AuthLayout
      title="Set a new password"
      subtitle="Choose a strong password for your ClickBuy account."
    >
      <Suspense fallback={<PageLoadingState label="Loading reset form..." />}>
        <ResetPasswordForm />
      </Suspense>
    </AuthLayout>
  );
}
