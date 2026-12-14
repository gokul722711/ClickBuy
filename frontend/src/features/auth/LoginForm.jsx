"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, LogOut } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/Button";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PasswordInput } from "@/components/ui/PasswordInput";
import { useToast } from "@/components/ui/ToastProvider";
import { fetchAvailablePortals, loginWithPassword } from "@/lib/authApi";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";
import { getSafeRedirectPath } from "@/lib/redirects";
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

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useZodForm(loginSchema, {
    defaultValues: { email: "", password: "" },
  });

  const canRedirectImmediately =
    isAuthenticated &&
    !isInitializing &&
    (mode === "admin"
      ? Boolean(adminPortal)
      : !safeNext.startsWith("/vendor") || Boolean(vendorPortal));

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
      } else {
        await onAuthSuccess(loggedInUser);
      }

      toast({
        variant: "success",
        title: "Signed in",
        description: `Welcome back, ${loggedInUser.full_name || loggedInUser.email}.`,
      });
      router.replace(safeNext);
    } catch (err) {
      setFormBannerError(applyApiFieldErrors(err, setError));
    }
  }

  async function handleSwitchAccount() {
    setIsLoggingOut(true);
    try {
      await logout();
      setFormBannerError(null);
    } finally {
      setIsLoggingOut(false);
    }
  }

  if (isAuthenticated && !canRedirectImmediately && !isInitializing) {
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
              : "This account does not currently have an active approved vendor membership."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            variant="outline"
            onClick={handleSwitchAccount}
            isLoading={isLoggingOut}
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            Sign out to switch account
          </Button>
          <Link
            href="/"
            className={buttonVariants({ variant: "ghost", size: "md" })}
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
        <p className="pt-2 text-center text-sm text-fg-secondary">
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
    </form>
  );
}
