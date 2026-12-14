"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { AdminSettingsView } from "@/features/admin/AdminSettingsView";
import { useAuth } from "@/features/auth/AuthProvider";

export default function SuperAdminSettingsPage() {
  const { hasAdminPermission } = useAuth();
  if (!hasAdminPermission("platform.settings.manage")) {
    return (
      <ErrorState
        title="Permission required"
        message="Your platform role does not include platform settings permissions."
      />
    );
  }
  return <AdminSettingsView />;
}
