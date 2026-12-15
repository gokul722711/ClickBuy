"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, ArrowRight, LogOut, Store } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/Button";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PasswordInput } from "@/components/ui/PasswordInput";
import { useToast } from "@/components/ui/ToastProvider";
import { fetchAvailablePortals, loginWithPassword } from "@/lib/authApi";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";
import { getSafeRedirectPath } from "@/lib/redirects";
import { formatStatusLabel } from "@/lib/utils";
import { fetchMyVendorInvitations, fetchVendorApplications } from "@/lib/vendorApi";
import { useAuth } from "./AuthProvider";
import { loginSchema } from "./schemas";

/**
 * Shared session login form supporting both customer/vendor (`/login`) and
 * restricted administrator (`/superadmin/login`) entry workflows.
 *
 * @param {{ mode?: "customer" | "admin" }} [props]
 */
export function LoginForm({ mode = "customer" }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { toast } = useToast();
  const {
    user,
    isAuthenticated,
    isInitializing,
    vendorPortal,
    adminPortal,
    onAuthSuccess,
    logout,
  } = useAuth();

  const defaultDestination = mode === "admin" ? "/superadmin" : "/";
  const safeNext = getSafeRedirectPath(
    searchParams.get("next"),
    defaultDestination,
  );

  const [formBannerError, setFormBannerError] = useState(null);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [isRedirectingAfterLogin, setIsRedirectingAfterLogin] = useState(false);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useZodForm(loginSchema, {
    defaultValues: { email: "", password: "" },
  });

  const isVendorLoginFlow = mode === "customer" && safeNext.startsWith("/vendor");

  const canRedirectImmediately =
    isAuthenticated &&
    !isInitializing &&
    (mode === "admin"
      ? Boolean(adminPortal)
      : !isVendorLoginFlow || Boolean(vendorPortal && vendorPortal.vendors?.length > 0));

  useEffect(() => {
    if (canRedirectImmediately) {
      router.replace(safeNext);
    }
  }, [canRedirectImmediately, router, safeNext]);

  async function onSubmit(values) {
    setFormBannerError(null);
    try {
      const loggedInUser = await loginWithPassword({
        email: values.email,
        password: values.password,
      });

      if (mode === "admin") {
        const portalData = await fetchAvailablePortals();
        const portals = Array.isArray(portalData?.portals)
          ? portalData.portals
          : [];
        const hasAdminAccess = portals.some((p) => p.portal === "admin");
        await onAuthSuccess(loggedInUser);
        if (!hasAdminAccess) {
          setFormBannerError(
            "Signed in, but this account does not hold active ClickBuy platform administrator RBAC permissions.",
          );
          return;
        }
        setIsRedirectingAfterLogin(true);
        toast({
          variant: "success",
          title: "Signed in",
          description: `Welcome back, ${loggedInUser.full_name || loggedInUser.email}.`,
        });
        router.replace(safeNext);
        return;
      }

      const latestPortals = await onAuthSuccess(loggedInUser);
      const latestVendorPortal = Array.isArray(latestPortals)
        ? latestPortals.find((p) => p.portal === "vendor")
        : null;
      const hasApprovedVendorAccess = Boolean(
        latestVendorPortal && latestVendorPortal.vendors?.length > 0,
      );

      if (!isVendorLoginFlow || hasApprovedVendorAccess) {
        setIsRedirectingAfterLogin(true);
        toast({
          variant: "success",
          title: "Signed in",
          description: `Welcome back, ${loggedInUser.full_name || loggedInUser.email}.`,
        });
        router.replace(safeNext);
        return;
      }

      // Vendor login without an approved active VendorMembership: route to onboarding/status.
      const [appsRes, invitesRes] = await Promise.all([
        fetchVendorApplications(),
        fetchMyVendorInvitations().catch(() => null),
      ]);
      const apps = Array.isArray(appsRes?.results)
        ? appsRes.results
        : Array.isArray(appsRes)
          ? appsRes
          : [];
      const invites = Array.isArray(invitesRes?.results)
        ? invitesRes.results
        : Array.isArray(invitesRes)
          ? invitesRes
          : [];
      const latestApp = apps[0] || null;

      if (latestApp?.status === "approved") {
        toast({
          variant: "warning",
          title: latestApp.approved_vendor
            ? "Vendor workspace unavailable"
            : "Vendor provisioning incomplete",
          description: !latestApp.approved_vendor
            ? "Your application is marked approved, but vendor organization provisioning has not completed yet. Please contact an administrator."
            : latestApp.approved_vendor.status === "suspended"
              ? "Your vendor organization is currently suspended."
              : "Your vendor membership is inactive or suspended.",
        });
      } else if (latestApp?.status === "rejected") {
        toast({
          variant: "warning",
          title: "Vendor application rejected",
          description:
            "Review the rejection reason or submit a new application in Vendor Onboarding.",
        });
      } else if (
        latestApp &&
        ["draft", "submitted", "under_review", "info_requested"].includes(latestApp.status)
      ) {
        toast({
          variant: "info",
          title: `Application ${formatStatusLabel(latestApp.status)}`,
          description:
            "Signed in. Redirecting to Vendor Onboarding to check your application status.",
        });
      } else if (invites.length > 0) {
        toast({
          variant: "info",
          title: "Pending vendor invitation",
          description: "Signed in. Accept your team invitation to access the Vendor Portal.",
        });
      } else {
        toast({
          variant: "info",
          title: "Vendor onboarding required",
          description: `Signed in as ${loggedInUser.email}. Submit a vendor application to request Vendor Portal access.`,
        });
      }

      setIsRedirectingAfterLogin(true);
      router.replace("/vendor/onboarding");
    } catch (err) {
      setIsRedirectingAfterLogin(false);
      setFormBannerError(applyApiFieldErrors(err, setError));
    }
  }

  async function handleSwitchAccount() {
    setIsLoggingOut(true);
    try {
      await logout();
      setFormBannerError(null);
      setIsRedirectingAfterLogin(false);
    } finally {
      setIsLoggingOut(false);
    }
  }

  if (
    isAuthenticated &&
    !canRedirectImmediately &&
    !isInitializing &&
    !isRedirectingAfterLogin
  ) {
    return (
      <div className="space-y-4">
        <div
          role="alert"
          className="rounded-md border border-warning/40 bg-warning-soft p-4 text-sm text-fg"
        >
          <p className="font-semibold">
            Currently signed in as {user?.email}
          </p>
          <p className="mt-1 text-xs text-fg-secondary">
            {mode === "admin"
              ? "This account does not have active ClickBuy platform administrator RBAC permissions."
              : "This account does not currently have an active approved vendor membership. Check your onboarding status or sign in with an approved vendor account."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {isVendorLoginFlow && (
            <Link
              href="/vendor/onboarding"
              className={buttonVariants({ variant: "primary", size: "sm" })}
            >
              <Store className="h-4 w-4" aria-hidden="true" />
              Vendor Onboarding &amp; Status
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={handleSwitchAccount}
            isLoading={isLoggingOut}
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            Sign out to switch account
          </Button>
          <Link
            href="/"
            className={buttonVariants({ variant: "ghost", size: "sm" })}
          >
            Back to Marketplace
          </Link>
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
      {formBannerError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-danger/35 bg-danger-soft p-3 text-sm text-fg"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
          <span>{formBannerError}</span>
        </div>
      )}

      {mode === "customer" && safeNext.startsWith("/vendor") && (
        <div className="rounded-md border border-accent/30 bg-accent-soft px-3 py-2 text-xs text-accent-text">
          Sign in with your ClickBuy account to continue to the Vendor Portal.
        </div>
      )}

      <FormField
        id="login-email"
        label="Email address"
        required
        error={errors.email?.message}
      >
        {({ id, invalid, "aria-describedby": describedBy }) => (
          <Input
            id={id}
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            invalid={invalid}
            aria-describedby={describedBy}
            {...register("email")}
          />
        )}
      </FormField>

      <FormField
        id="login-password"
        label="Password"
        required
        error={errors.password?.message}
      >
        {({ id, invalid, "aria-describedby": describedBy }) => (
          <PasswordInput
            id={id}
            autoComplete="current-password"
            placeholder="Enter your password"
            invalid={invalid}
            aria-describedby={describedBy}
            {...register("password")}
          />
        )}
      </FormField>

      {mode === "customer" && (
        <div className="flex items-center justify-end">
          <Link
            href="/forgot-password"
            className="text-xs font-medium text-primary hover:underline"
          >
            Forgot password?
          </Link>
        </div>
      )}

      <Button
        type="submit"
        className="w-full"
        isLoading={isSubmitting}
      >
        {mode === "admin" ? "Sign in to Super Admin" : "Sign in"}
      </Button>

      {mode === "customer" && (
        <div className="space-y-1.5 pt-2 text-center text-sm text-fg-secondary">
          {isVendorLoginFlow ? (
            <>
              <p>
                Want to sell on ClickBuy?{" "}
                <Link
                  href="/vendor/register"
                  className="font-medium text-primary hover:underline"
                >
                  Apply &amp; Register as Vendor
                </Link>
              </p>
              <p className="text-xs text-fg-muted">
                Or{" "}
                <Link href="/register" className="font-medium text-primary hover:underline">
                  create a customer account
                </Link>
              </p>
            </>
          ) : (
            <p>
              New to ClickBuy?{" "}
              <Link
                href={
                  searchParams.get("next")
                    ? `/register?next=${encodeURIComponent(safeNext)}`
                    : "/register"
                }
                className="font-medium text-primary hover:underline"
              >
                Create an account
              </Link>
            </p>
          )}
        </div>
      )}
    </form>
  );
}
