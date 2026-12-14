"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { useAuth } from "@/features/auth/AuthProvider";
import { VendorSettingsView } from "@/features/vendor/VendorSettingsView";

export default function VendorSettingsPage() {
  const { hasVendorPermission } = useAuth();
  if (
    !hasVendorPermission("vendor.profile.view") &&
    !hasVendorPermission("vendor.profile.manage") &&
    !hasVendorPermission("vendor.shipping.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your current vendor role does not include profile or shipping settings permissions."
      />
    );
  }
  return <VendorSettingsView />;
}
