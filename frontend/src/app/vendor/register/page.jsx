import { Suspense } from "react";
import { AuthLayout } from "@/components/layouts/AuthLayout";
import { PageLoadingState } from "@/components/ui/StateViews";
import { VendorRegisterForm } from "@/features/auth/VendorRegisterForm";

export const metadata = {
  title: "Vendor Registration — ClickBuy",
  description: "Register a shared ClickBuy account with a vendor onboarding application.",
};

export default function VendorRegisterPage() {
  return (
    <AuthLayout
      title="Apply to Sell on ClickBuy"
      subtitle="Register your shared account and draft your vendor onboarding application in one step."
      maxWidthClass="max-w-2xl"
    >
      <Suspense fallback={<PageLoadingState label="Loading vendor registration..." />}>
        <VendorRegisterForm />
      </Suspense>
    </AuthLayout>
  );
}
