"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { AdminCatalogueView } from "@/features/admin/AdminCatalogueView";
import { useAuth } from "@/features/auth/AuthProvider";

export default function SuperAdminCataloguePage() {
  const { hasAdminPermission } = useAuth();
  if (
    !hasAdminPermission("platform.catalog.moderate") &&
    !hasAdminPermission("platform.catalog.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your platform role does not include catalogue moderation or schema management permissions."
      />
    );
  }
  return <AdminCatalogueView />;
}
