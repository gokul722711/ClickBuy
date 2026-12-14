"use client";

import { useState } from "react";
import Link from "next/link";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/Button";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { requestPasswordReset } from "@/lib/authApi";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";
import { forgotPasswordSchema } from "./schemas";

/**
 * Initiates password recovery via POST /api/v1/auth/password/forgot/
 * without disclosing whether the submitted email is registered.
 */
export function ForgotPasswordForm() {
  const [bannerError, setBannerError] = useState(null);
  const [submittedDetail, setSubmittedDetail] = useState(null);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useZodForm(forgotPasswordSchema, {
    defaultValues: { email: "" },
  });

  async function onSubmit(values) {
    setBannerError(null);
    try {
      const res = await requestPasswordReset({ email: values.email });
      setSubmittedDetail(
        res?.detail ||
          "If an account exists for that email address, password reset instructions have been sent.",
      );
    } catch (err) {
      setBannerError(applyApiFieldErrors(err, setError));
    }
  }

  if (submittedDetail) {
    return (
      <div className="space-y-4">
        <div
          role="status"
          className="flex items-start gap-3 rounded-md border border-success/35 bg-success-soft p-4 text-sm text-fg"
        >
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-success" aria-hidden="true" />
          <div>
            <p className="font-semibold">Check your inbox</p>
            <p className="mt-1 text-fg-secondary">{submittedDetail}</p>
          </div>
        </div>
        <Link
          href="/login"
          className={buttonVariants({
            variant: "outline",
            className: "w-full",
          })}
        >
          Return to Sign in
        </Link>
      </div>
    );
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
        id="forgot-email"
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

      <Button type="submit" className="w-full" isLoading={isSubmitting}>
        Send reset instructions
      </Button>

      <p className="pt-1 text-center text-sm text-fg-secondary">
        Remembered your password?{" "}
        <Link href="/login" className="font-medium text-primary hover:underline">
          Back to Sign in
        </Link>
      </p>
    </form>
  );
}
