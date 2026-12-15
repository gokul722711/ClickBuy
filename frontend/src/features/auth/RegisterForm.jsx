"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PasswordInput } from "@/components/ui/PasswordInput";
import { useToast } from "@/components/ui/ToastProvider";
import { loginWithPassword, registerCustomer } from "@/lib/authApi";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";
import { getSafeRedirectPath } from "@/lib/redirects";
import { useAuth } from "./AuthProvider";
import { registerSchema } from "./schemas";

/**
 * Customer registration form creating an account + CustomerProfile + active session.
 */
export function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { toast } = useToast();
  const { isAuthenticated, isInitializing, onAuthSuccess } = useAuth();
  const [formBannerError, setFormBannerError] = useState(null);

  const safeNext = getSafeRedirectPath(searchParams.get("next"), "/account");

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useZodForm(registerSchema, {
    defaultValues: {
      full_name: "",
      email: "",
      phone_number: "",
      password: "",
      confirm_password: "",
    },
  });

  useEffect(() => {
    if (!isInitializing && isAuthenticated) {
      router.replace(safeNext);
    }
  }, [isInitializing, isAuthenticated, router, safeNext]);

  async function onSubmit(values) {
    setFormBannerError(null);
    try {
      await registerCustomer({
        full_name: values.full_name,
        email: values.email,
        phone_number: values.phone_number || "",
        password: values.password,
      });
      // Django registration returns 201 without creating a session cookie;
      // authenticate immediately to establish the SessionAuthentication cookie.
      const loggedInUser = await loginWithPassword({
        email: values.email,
        password: values.password,
      });
      await onAuthSuccess(loggedInUser);
      toast({
        variant: "success",
        title: "Account created",
        description:
          "Please check your email inbox to verify your email address.",
      });
      router.replace(safeNext);
    } catch (err) {
      setFormBannerError(applyApiFieldErrors(err, setError));
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
      {safeNext.startsWith("/vendor") && (
        <div className="rounded-md border border-accent/35 bg-accent-soft p-3 text-xs text-fg">
          <p className="font-semibold text-accent-text">
            Applying to sell on ClickBuy?
          </p>
          <p className="mt-1 text-fg-secondary">
            Customer registration creates only a marketplace customer account.{" "}
            <Link
              href="/vendor/register"
              className="font-semibold text-primary underline"
            >
              Use Vendor Registration
            </Link>{" "}
            to create your account and vendor application together.
          </p>
        </div>
      )}

      {formBannerError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-danger/35 bg-danger-soft p-3 text-sm text-fg"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
          <span>{formBannerError}</span>
        </div>
      )}

      <FormField
        id="register-full-name"
        label="Full name"
        required
        error={errors.full_name?.message}
      >
        {({ id, invalid, "aria-describedby": describedBy }) => (
          <Input
            id={id}
            autoComplete="name"
            placeholder="Aarav Sharma"
            invalid={invalid}
            aria-describedby={describedBy}
            {...register("full_name")}
          />
        )}
      </FormField>

      <FormField
        id="register-email"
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
        id="register-phone"
        label="Phone number"
        hint="Optional — used for delivery coordination."
        error={errors.phone_number?.message}
      >
        {({ id, invalid, "aria-describedby": describedBy }) => (
          <Input
            id={id}
            type="tel"
            autoComplete="tel"
            placeholder="+91 9876543210"
            invalid={invalid}
            aria-describedby={describedBy}
            {...register("phone_number")}
          />
        )}
      </FormField>

      <FormField
        id="register-password"
        label="Password"
        required
        hint="At least 8 characters; avoid common passwords."
        error={errors.password?.message}
      >
        {({ id, invalid, "aria-describedby": describedBy }) => (
          <PasswordInput
            id={id}
            autoComplete="new-password"
            placeholder="Create a strong password"
            invalid={invalid}
            aria-describedby={describedBy}
            {...register("password")}
          />
        )}
      </FormField>

      <FormField
        id="register-confirm-password"
        label="Confirm password"
        required
        error={errors.confirm_password?.message}
      >
        {({ id, invalid, "aria-describedby": describedBy }) => (
          <PasswordInput
            id={id}
            autoComplete="new-password"
            placeholder="Re-enter your password"
            invalid={invalid}
            aria-describedby={describedBy}
            {...register("confirm_password")}
          />
        )}
      </FormField>

      <Button type="submit" className="w-full" isLoading={isSubmitting}>
        Create account
      </Button>

      <p className="pt-2 text-center text-sm text-fg-secondary">
        Already have an account?{" "}
        <Link
          href={
            searchParams.get("next")
              ? `/login?next=${encodeURIComponent(safeNext)}`
              : "/login"
          }
          className="font-medium text-primary hover:underline"
        >
          Sign in
        </Link>
      </p>
    </form>
  );
}
