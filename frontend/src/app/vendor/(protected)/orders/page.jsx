"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { useAuth } from "@/features/auth/AuthProvider";
import { VendorOrdersView } from "@/features/vendor/VendorOrdersView";

export default function VendorOrdersPage() {
  const { hasVendorPermission } = useAuth();
  if (
    !hasVendorPermission("vendor.orders.view") &&
    !hasVendorPermission("vendor.orders.manage") &&
    !hasVendorPermission("vendor.returns.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your current vendor role does not include order management permissions."
      />
    );
  }
  return <VendorOrdersView />;
}
