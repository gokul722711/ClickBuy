"use client";

import { use } from "react";
import { ErrorState } from "@/components/ui/StateViews";
import { useAuth } from "@/features/auth/AuthProvider";
import { VendorOrderDetailView } from "@/features/vendor/VendorOrderDetailView";

export default function VendorOrderDetailPage({ params }) {
  const { vendorOrderUuid } = use(params);
  const { hasVendorPermission } = useAuth();
  if (
    !hasVendorPermission("vendor.orders.view") &&
    !hasVendorPermission("vendor.orders.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your current vendor role does not include order detail access."
      />
    );
  }
  return <VendorOrderDetailView vendorOrderUuid={vendorOrderUuid} />;
}
