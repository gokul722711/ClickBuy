"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { AdminAuditLogsView } from "@/features/admin/AdminAuditLogsView";
import { useAuth } from "@/features/auth/AuthProvider";

export default function SuperAdminAuditPage() {
  const { hasAdminPermission } = useAuth();
  if (!hasAdminPermission("platform.audit.view")) {
    return (
      <ErrorState
        title="Permission required"
        message="Your platform role does not include audit log inspection permissions."
      />
    );
  }
  return <AdminAuditLogsView />;
}
