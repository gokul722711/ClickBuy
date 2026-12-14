"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { AdminShipmentsView } from "@/features/admin/AdminShipmentsView";
import { useAuth } from "@/features/auth/AuthProvider";

export default function SuperAdminShipmentsPage() {
  const { hasAdminPermission } = useAuth();
  if (!hasAdminPermission("platform.orders.view")) {
    return (
      <ErrorState
        title="Permission required"
        message="Your platform role does not include shipment oversight permissions."
      />
    );
  }
  return <AdminShipmentsView />;
}
