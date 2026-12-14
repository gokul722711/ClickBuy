"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ShieldAlert } from "lucide-react";
import { buttonVariants } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { buildLoginRedirectUrl } from "@/lib/redirects";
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
    const copy = PORTAL_DENIED_COPY[requirePortal] || {
      title: "Access denied",
      description: "You do not have permission to view this area.",
    };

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
