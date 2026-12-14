"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/Button";
import { FormField } from "@/components/ui/FormField";
import { PasswordInput } from "@/components/ui/PasswordInput";
import { confirmPasswordReset } from "@/lib/authApi";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";
import { resetPasswordSchema } from "./schemas";

/**
 * Completes password reset via POST /api/v1/auth/password/reset/ using query params
 * generated in the recovery email (`uid` & `token`). Never logs or persists tokens.
 */
export function ResetPasswordForm() {
  const searchParams = useSearchParams();
  const uid = searchParams.get("uid") || "";
  const token = searchParams.get("token") || "";

  const [bannerError, setBannerError] = useState(null);
  const [completed, setCompleted] = useState(false);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useZodForm(resetPasswordSchema, {
    defaultValues: { new_password: "", confirm_password: "" },
  });

  if (!uid || !token) {
    return (
      <div className="space-y-4">
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-danger/35 bg-danger-soft p-4 text-sm text-fg"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
          <div>
            <p className="font-semibold">Reset link incomplete</p>
            <p className="mt-1 text-fg-secondary">
              Open the full password reset link from your email or request a new reset link.
            </p>
          </div>
        </div>
        <Link
          href="/forgot-password"
          className={buttonVariants({
            variant: "primary",
            className: "w-full",
          })}
        >
          Request new reset link
        </Link>
      </div>
    );
  }

  if (completed) {
    return (
      <div className="space-y-4">
        <div
          role="status"
          className="flex items-start gap-3 rounded-md border border-success/35 bg-success-soft p-4 text-sm text-fg"
        >
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-success" aria-hidden="true" />
          <div>
            <p className="font-semibold">Password updated</p>
            <p className="mt-1 text-fg-secondary">
              Your password has been reset. You can now sign in with your new credentials.
            </p>
          </div>
        </div>
        <Link
          href="/login"
          className={buttonVariants({
            variant: "primary",
            className: "w-full",
          })}
        >
          Continue to Sign in
        </Link>
      </div>
    );
  }

  async function onSubmit(values) {
    setBannerError(null);
    try {
      await confirmPasswordReset({
        uid,
        token,
        new_password: values.new_password,
      });
      setCompleted(true);
    } catch (err) {
      setBannerError(applyApiFieldErrors(err, setError));
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
      {bannerError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-danger/35 bg-danger-soft p-3 text-sm text-fg"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
          <span>{bannerError}</span>
        </div>
      )}

      <FormField
        id="reset-new-password"
        label="New password"
        required
        error={errors.new_password?.message}
      >
        {({ id, invalid, "aria-describedby": describedBy }) => (
          <PasswordInput
            id={id}
            autoComplete="new-password"
            placeholder="Enter a strong new password"
            invalid={invalid}
            aria-describedby={describedBy}
            {...register("new_password")}
          />
        )}
      </FormField>

      <FormField
        id="reset-confirm-password"
        label="Confirm new password"
        required
        error={errors.confirm_password?.message}
      >
        {({ id, invalid, "aria-describedby": describedBy }) => (
          <PasswordInput
            id={id}
            autoComplete="new-password"
            placeholder="Confirm new password"
            invalid={invalid}
            aria-describedby={describedBy}
            {...register("confirm_password")}
          />
        )}
      </FormField>

      <Button type="submit" className="w-full" isLoading={isSubmitting}>
        Reset password
      </Button>
    </form>
  );
}
