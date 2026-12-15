"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";
import { buttonVariants } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { buildLoginRedirectUrl } from "@/lib/redirects";
import { queryKeys } from "@/lib/queryClient";
import { formatStatusLabel } from "@/lib/utils";
import { fetchVendorApplications } from "@/lib/vendorApi";
import { useAuth } from "./AuthProvider";

const PORTAL_DENIED_COPY = {
  customer: {
    title: "Customer account required",
    description:
      "This section requires an active ClickBuy customer profile.",
  },
  vendor: {
    title: "Vendor membership required",
    description:
      "Access to the Vendor Portal requires an approved vendor organization and active vendor membership. Customer accounts do not automatically grant vendor privileges.",
  },
  admin: {
    title: "Administrator access denied",
    description:
      "This workspace requires active ClickBuy platform administrator RBAC permissions. Django staff flags alone do not grant access.",
  },
};

/**
 * Client-side usability route guard that waits for backend session & portal
 * initialization before rendering protected layouts or redirecting unauthenticated users.
 * Backend authorization remains authoritative on all API calls.
 *
 * @param {{
 *   requirePortal?: "customer" | "vendor" | "admin",
 *   loginPath?: string,
 *   children: import("react").ReactNode,
 * }} props
 */
export function RouteGuard({
  requirePortal = "customer",
  loginPath,
  children,
}) {
  const router = useRouter();
  const pathname = usePathname();
  const {
    isAuthenticated,
    isInitializing,
    authError,
    customerPortal,
    vendorPortal,
    adminPortal,
    refreshSession,
  } = useAuth();

  const resolvedLoginPath =
    loginPath || (requirePortal === "admin" ? "/superadmin/login" : "/login");

  const hasPortalAccess =
    requirePortal === "customer"
      ? Boolean(customerPortal)
      : requirePortal === "vendor"
        ? Boolean(vendorPortal && vendorPortal.vendors?.length > 0)
        : requirePortal === "admin"
          ? Boolean(adminPortal)
          : true;

  const vendorAppsQuery = useQuery({
    queryKey: [...queryKeys.portals, "applications"],
    queryFn: ({ signal }) => fetchVendorApplications({ signal }),
    enabled: Boolean(
      requirePortal === "vendor" && !isInitializing && isAuthenticated && !hasPortalAccess,
    ),
    retry: false,
  });

  const deniedApps = Array.isArray(vendorAppsQuery.data?.results)
    ? vendorAppsQuery.data.results
    : Array.isArray(vendorAppsQuery.data)
      ? vendorAppsQuery.data
      : [];
  const latestVendorApp = deniedApps[0] || null;

  useEffect(() => {
    if (isInitializing || authError || isAuthenticated) {
      return;
    }
    const currentSearch =
      typeof window !== "undefined" ? window.location.search : "";
    const intended = `${pathname}${currentSearch}`;
    router.replace(buildLoginRedirectUrl(resolvedLoginPath, intended));
  }, [isInitializing, authError, isAuthenticated, pathname, resolvedLoginPath, router]);

  if (isInitializing) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-12">
        <PageLoadingState label="Verifying your session..." />
      </div>
    );
  }

  if (authError) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-12">
        <ErrorState
          title="Unable to verify session"
          error={authError}
          onRetry={() => refreshSession()}
        />
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-12">
        <PageLoadingState label="Redirecting to sign in..." />
      </div>
    );
  }

  if (!hasPortalAccess) {
    let copy = PORTAL_DENIED_COPY[requirePortal] || {
      title: "Access denied",
      description: "You do not have permission to view this area.",
    };

    if (requirePortal === "vendor" && latestVendorApp) {
      if (latestVendorApp.status === "approved") {
        copy = {
          title: !latestVendorApp.approved_vendor
            ? "Vendor provisioning incomplete"
            : latestVendorApp.approved_vendor.status === "suspended"
              ? "Vendor organization suspended"
              : "Vendor membership inactive",
          description: !latestVendorApp.approved_vendor
            ? "Your vendor application is marked approved, but the vendor organization and membership have not been provisioned yet. Please contact a ClickBuy administrator."
            : latestVendorApp.approved_vendor.status === "suspended"
              ? "Your vendor organization is currently suspended by ClickBuy administration and cannot access the Vendor Workspace."
              : "Your vendor membership is inactive or suspended. Contact your vendor owner or check Vendor Onboarding.",
        };
      } else if (latestVendorApp.status === "rejected") {
        copy = {
          title: "Vendor application rejected",
          description: latestVendorApp.rejection_reason
            ? `Your vendor application was rejected: ${latestVendorApp.rejection_reason}`
            : "Your vendor application was rejected. Review the details or submit a reapplication on Vendor Onboarding.",
        };
      } else {
        copy = {
          title: `Vendor onboarding: ${formatStatusLabel(latestVendorApp.status)}`,
          description:
            latestVendorApp.status === "draft"
              ? "Your vendor application is still in draft. Verify your email and submit it on Vendor Onboarding for administrator review."
              : "Your vendor application is awaiting administrator review. Vendor Workspace access unlocks only after approval.",
        };
      }
    }

    return (
      <div className="flex min-h-[70vh] items-center justify-center px-4 py-12">
        <Card className="w-full max-w-lg border-danger/35">
          <CardHeader>
            <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-full bg-danger-soft text-danger">
              <ShieldAlert className="h-5 w-5" aria-hidden="true" />
            </div>
            <CardTitle>{copy.title}</CardTitle>
            <CardDescription>{copy.description}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-3">
            <Link
              href="/"
              className={buttonVariants({ variant: "primary", size: "sm" })}
            >
              Return to Marketplace
            </Link>
            {requirePortal === "vendor" && (
              <Link
                href="/vendor/onboarding"
                className={buttonVariants({ variant: "accent", size: "sm" })}
              >
                Onboarding &amp; Invitations
              </Link>
            )}
            <Link
              href={resolvedLoginPath}
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              Switch Account
            </Link>
          </CardContent>
        </Card>
      </div>
    );
  }

  return children;
}
