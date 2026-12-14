"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { useAuth } from "@/features/auth/AuthProvider";
import { VendorCatalogueView } from "@/features/vendor/VendorCatalogueView";

export default function VendorCataloguePage() {
  const { hasVendorPermission } = useAuth();
  if (
    !hasVendorPermission("vendor.products.view") &&
    !hasVendorPermission("vendor.products.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your current vendor role does not include catalogue viewing or management permissions."
      />
    );
  }
  return <VendorCatalogueView />;
}
