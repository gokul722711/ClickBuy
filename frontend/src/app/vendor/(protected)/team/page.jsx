"use client";

import { ErrorState } from "@/components/ui/StateViews";
import { useAuth } from "@/features/auth/AuthProvider";
import { VendorTeamView } from "@/features/vendor/VendorTeamView";

export default function VendorTeamPage() {
  const { hasVendorPermission } = useAuth();
  if (
    !hasVendorPermission("vendor.members.view") &&
    !hasVendorPermission("vendor.members.manage")
  ) {
    return (
      <ErrorState
        title="Permission required"
        message="Your current vendor role does not include team membership permissions."
      />
    );
  }
  return <VendorTeamView />;
}
