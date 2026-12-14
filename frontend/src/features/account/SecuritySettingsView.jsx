"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, KeyRound, LogOut, ShieldCheck, Store } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { FormField } from "@/components/ui/FormField";
import { PasswordInput } from "@/components/ui/PasswordInput";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { changePasswordSchema } from "@/features/auth/schemas";
import { getErrorMessage } from "@/lib/apiClient";
import { changePassword } from "@/lib/authApi";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";

/**
 * Authenticated password change & active session management view (`/account/security`).
 */
export function SecuritySettingsView() {
  const router = useRouter();
  const { toast } = useToast();
  const { user, vendors, logout } = useAuth();
  const [bannerError, setBannerError] = useState(null);
  const [loggingOut, setLoggingOut] = useState(false);

  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useZodForm(changePasswordSchema, {
    defaultValues: {
      current_password: "",
      new_password: "",
      confirm_password: "",
    },
  });

  async function onSubmit(values) {
    setBannerError(null);
    try {
      const res = await changePassword({
        current_password: values.current_password,
        new_password: values.new_password,
      });
      reset();
      toast({
        variant: "success",
        title: "Password updated",
        description:
          res?.detail ||
          "Your password has been changed and your current session remains active.",
      });
    } catch (err) {
      setBannerError(applyApiFieldErrors(err, setError));
    }
  }

  async function handleSignOut() {
    setLoggingOut(true);
    try {
      await logout();
      toast({ variant: "info", title: "Signed out" });
      router.replace("/");
    } catch (err) {
      toast({
        variant: "error",
        title: "Sign out failed",
        description: getErrorMessage(err),
      });
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-primary" aria-hidden="true" />
              Change Password
            </CardTitle>
            <CardDescription>
              Your current authenticated session remains active after a password change.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {bannerError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-md border border-danger/35 bg-danger-soft p-3 text-xs text-fg"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
                <span>{bannerError}</span>
              </div>
            )}

            <FormField
              id="sec-current-password"
              label="Current password"
              required
              error={errors.current_password?.message}
            >
              {({ id, invalid, "aria-describedby": describedBy }) => (
                <PasswordInput
                  id={id}
                  autoComplete="current-password"
                  invalid={invalid}
                  aria-describedby={describedBy}
                  {...register("current_password")}
                />
              )}
            </FormField>

            <FormField
              id="sec-new-password"
              label="New password"
              required
              error={errors.new_password?.message}
            >
              {({ id, invalid, "aria-describedby": describedBy }) => (
                <PasswordInput
                  id={id}
                  autoComplete="new-password"
                  invalid={invalid}
                  aria-describedby={describedBy}
                  {...register("new_password")}
                />
              )}
            </FormField>

            <FormField
              id="sec-confirm-password"
              label="Confirm new password"
              required
              error={errors.confirm_password?.message}
            >
              {({ id, invalid, "aria-describedby": describedBy }) => (
                <PasswordInput
                  id={id}
                  autoComplete="new-password"
                  invalid={invalid}
                  aria-describedby={describedBy}
                  {...register("confirm_password")}
                />
              )}
            </FormField>
          </CardContent>
          <CardFooter>
            <Button type="submit" isLoading={isSubmitting}>
              Update password
            </Button>
          </CardFooter>
        </form>
      </Card>

      <Card className="flex flex-col justify-between">
        <div>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-accent-text" aria-hidden="true" />
              Current Session &amp; Access
            </CardTitle>
            <CardDescription>
              Cookie-backed Django session with CSRF protection.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <div className="rounded-md border border-border bg-surface p-3">
              <p className="text-xs text-fg-muted">Signed-in Identity</p>
              <p className="mt-0.5 font-medium text-fg">{user?.email}</p>
            </div>

            {vendors.length > 0 && (
              <div className="space-y-2 rounded-md border border-border bg-surface p-3">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-xs font-semibold text-fg">
                    <Store className="h-3.5 w-3.5 text-accent-text" aria-hidden="true" />
                    Approved Vendor Memberships
                  </span>
                  <Badge variant="accent">{vendors.length}</Badge>
                </div>
                <ul className="space-y-1 text-xs text-fg-secondary">
                  {vendors.map((v) => (
                    <li key={v.public_id}>
                      {v.name} ({v.role?.name})
                    </li>
                  ))}
                </ul>
                <Link
                  href="/vendor"
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  Open Vendor Portal
                </Link>
              </div>
            )}

            <p className="text-xs text-fg-muted">
              Note: Multi-device active session listing and remote session revocation are not yet exposed by the backend API; signing out invalidates this browser session on the server.
            </p>
          </CardContent>
        </div>

        <CardFooter>
          <Button
            variant="danger"
            onClick={handleSignOut}
            isLoading={loggingOut}
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            Sign out current session
          </Button>
        </CardFooter>
      </Card>
    </div>
  );
}
