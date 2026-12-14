"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { useAuth } from "@/features/auth/AuthProvider";
import { VendorReportsView } from "@/features/vendor/VendorReportsView";

export default function VendorReportsPage() {
  const { hasVendorPermission } = useAuth();
  if (
    !hasVendorPermission("vendor.finance.view") &&
    !hasVendorPermission("vendor.orders.view") &&
    !hasVendorPermission("vendor.orders.manage") &&
    !hasVendorPermission("vendor.products.view") &&
    !hasVendorPermission("vendor.products.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your current vendor role does not include reporting permissions."
      />
    );
  }
  return <VendorReportsView />;
}
