"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { AdminVendorsView } from "@/features/admin/AdminVendorsView";
import { useAuth } from "@/features/auth/AuthProvider";

export default function SuperAdminVendorsPage() {
  const { hasAdminPermission } = useAuth();
  if (
    !hasAdminPermission("platform.vendors.review") &&
    !hasAdminPermission("platform.vendors.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your platform role does not include vendor review or management permissions."
      />
    );
  }
  return <AdminVendorsView />;
}
