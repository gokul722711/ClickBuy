"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { AdminRbacView } from "@/features/admin/AdminRbacView";
import { useAuth } from "@/features/auth/AuthProvider";

export default function SuperAdminRbacPage() {
  const { hasAdminPermission } = useAuth();
  if (!hasAdminPermission("platform.rbac.manage")) {
    return (
      <ErrorState
        title="Permission required"
        message="Your platform role does not include RBAC role and permission governance."
      />
    );
  }
  return <AdminRbacView />;
}
