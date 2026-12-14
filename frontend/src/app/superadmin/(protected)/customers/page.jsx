"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { AdminCustomersView } from "@/features/admin/AdminCustomersView";
import { useAuth } from "@/features/auth/AuthProvider";

export default function SuperAdminCustomersPage() {
  const { hasAdminPermission } = useAuth();
  if (
    !hasAdminPermission("platform.customers.view") &&
    !hasAdminPermission("platform.customers.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your platform role does not include customer governance permissions."
      />
    );
  }
  return <AdminCustomersView />;
}
