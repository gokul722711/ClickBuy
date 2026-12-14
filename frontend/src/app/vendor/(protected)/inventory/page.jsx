"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { useAuth } from "@/features/auth/AuthProvider";
import { VendorInventoryView } from "@/features/vendor/VendorInventoryView";

export default function VendorInventoryPage() {
  const { hasVendorPermission } = useAuth();
  if (
    !hasVendorPermission("vendor.inventory.view") &&
    !hasVendorPermission("vendor.inventory.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your current vendor role does not include inventory permissions."
      />
    );
  }
  return <VendorInventoryView />;
}
