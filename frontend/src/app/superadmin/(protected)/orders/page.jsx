"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { AdminOrdersView } from "@/features/admin/AdminOrdersView";
import { useAuth } from "@/features/auth/AuthProvider";

export default function SuperAdminOrdersPage() {
  const { hasAdminPermission } = useAuth();
  if (
    !hasAdminPermission("platform.orders.view") &&
    !hasAdminPermission("platform.orders.manage") &&
    !hasAdminPermission("platform.finance.view") &&
    !hasAdminPermission("platform.finance.refunds")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your platform role does not include order or refund oversight permissions."
      />
    );
  }
  return <AdminOrdersView />;
}
