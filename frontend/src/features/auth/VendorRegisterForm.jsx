"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowRight, Store } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/Button";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PasswordInput } from "@/components/ui/PasswordInput";
import { Select } from "@/components/ui/Select";
import { Textarea } from "@/components/ui/Textarea";
import { useToast } from "@/components/ui/ToastProvider";
import { loginWithPassword, registerVendor } from "@/lib/authApi";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";
import { useAuth } from "./AuthProvider";
import { vendorRegisterSchema } from "./schemas";

/**
 * Atomic vendor registration form creating the shared User account together
 * with an initial DRAFT VendorApplication (never auto-approving a Vendor).
 */
export function VendorRegisterForm() {
  const router = useRouter();
  const { toast } = useToast();
  const { user, isAuthenticated, isInitializing, onAuthSuccess } = useAuth();
  const [formBannerError, setFormBannerError] = useState(null);
  const [isRedirecting, setIsRedirecting] = useState(false);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useZodForm(vendorRegisterSchema, {
    defaultValues: {
      full_name: "",
      email: "",
      phone_number: "",
      password: "",
      confirm_password: "",
      legal_name: "",
      store_name: "",
      desired_slug: "",
      business_type: "private_limited",
      registration_number: "",
      applicant_designation: "",
      business_email: "",
      business_phone: "",
      address_line: "",
      city: "",
      state: "",
      postal_code: "",
      country: "India",
      business_description: "",
    },
  });

  if (!isInitializing && isAuthenticated && !isRedirecting) {
    return (
      <div className="space-y-4">
        <div className="rounded-md border border-info/35 bg-info-soft p-4 text-sm text-fg">
          <p className="font-semibold">Already signed in as {user?.email}</p>
          <p className="mt-1 text-xs text-fg-secondary">
            ClickBuy uses one shared account identity for shopping and vendor onboarding.
            Submit or track your vendor application from your onboarding workspace.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link
            href="/vendor/onboarding"
            className={buttonVariants({ variant: "primary", size: "md" })}
          >
            <Store className="h-4 w-4" aria-hidden="true" />
            Go to Vendor Onboarding
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
          <Link
            href="/"
            className={buttonVariants({ variant: "outline", size: "md" })}
          >
            Back to Marketplace
          </Link>
        </div>
      </div>
    );
  }

  async function onSubmit(values) {
    setFormBannerError(null);
    try {
      await registerVendor({
        full_name: values.full_name,
        email: values.email,
        phone_number: values.phone_number || "",
        password: values.password,
        legal_name: values.legal_name,
        store_name: values.store_name,
        desired_slug: values.desired_slug || "",
        business_type: values.business_type,
        registration_number: values.registration_number || "",
        applicant_designation: values.applicant_designation,
        business_email: values.business_email,
        business_phone: values.business_phone,
        address_line: values.address_line,
        city: values.city,
        state: values.state,
        postal_code: values.postal_code,
        country: values.country,
        business_description: values.business_description || "",
      });

      const loggedInUser = await loginWithPassword({
        email: values.email,
        password: values.password,
      });
      setIsRedirecting(true);
      await onAuthSuccess(loggedInUser);

      toast({
        variant: "success",
        title: "Vendor account & application created",
        description:
          "Verify your email, upload supporting documents, and submit your application for review.",
      });
      router.replace("/vendor/onboarding");
    } catch (err) {
      setIsRedirecting(false);
      setFormBannerError(applyApiFieldErrors(err, setError));
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-6">
      {formBannerError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-danger/35 bg-danger-soft p-3 text-sm text-fg"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
          <span>{formBannerError}</span>
        </div>
      )}

      <div className="space-y-4">
        <div className="border-b border-border pb-2">
          <h2 className="text-sm font-semibold text-fg">1. Account Owner Details</h2>
          <p className="text-xs text-fg-muted">
            Shared ClickBuy login credentials for your account and vendor team.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <FormField
            id="vr-full-name"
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
            id="vr-email"
            label="Login email address"
            required
            error={errors.email?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                type="email"
                autoComplete="email"
                placeholder="owner@company.com"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("email")}
              />
            )}
          </FormField>

          <FormField
            id="vr-phone"
            label="Personal phone"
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
            id="vr-designation"
            label="Your designation"
            required
            error={errors.applicant_designation?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="Founder / Director"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("applicant_designation")}
              />
            )}
          </FormField>

          <FormField
            id="vr-password"
            label="Password"
            required
            hint="At least 8 characters."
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
            id="vr-confirm-password"
            label="Confirm password"
            required
            error={errors.confirm_password?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <PasswordInput
                id={id}
                autoComplete="new-password"
                placeholder="Re-enter password"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("confirm_password")}
              />
            )}
          </FormField>
        </div>
      </div>

      <div className="space-y-4">
        <div className="border-b border-border pb-2">
          <h2 className="text-sm font-semibold text-fg">2. Business Onboarding Details</h2>
          <p className="text-xs text-fg-muted">
            Creates your VendorApplication for administrator review. Workspace access unlocks upon approval.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <FormField
            id="vr-legal-name"
            label="Legal business name"
            required
            error={errors.legal_name?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="Kaveri Electronics Pvt Ltd"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("legal_name")}
              />
            )}
          </FormField>

          <FormField
            id="vr-store-name"
            label="Store / display name"
            required
            error={errors.store_name?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="Kaveri Tech"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("store_name")}
              />
            )}
          </FormField>

          <FormField
            id="vr-slug"
            label="Preferred vendor slug"
            hint="Optional — lowercase letters, numbers, hyphens."
            error={errors.desired_slug?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="kaveri-tech"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("desired_slug")}
              />
            )}
          </FormField>

          <FormField
            id="vr-business-type"
            label="Business type"
            required
            error={errors.business_type?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Select
                id={id}
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("business_type")}
              >
                <option value="individual">Individual / Sole Trader</option>
                <option value="sole_proprietorship">Sole Proprietorship</option>
                <option value="partnership">Partnership</option>
                <option value="llp">Limited Liability Partnership (LLP)</option>
                <option value="private_limited">Private Limited Company</option>
                <option value="public_limited">Public Limited Company</option>
                <option value="other">Other</option>
              </Select>
            )}
          </FormField>

          <FormField
            id="vr-business-email"
            label="Business contact email"
            required
            error={errors.business_email?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                type="email"
                placeholder="ops@company.com"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("business_email")}
              />
            )}
          </FormField>

          <FormField
            id="vr-business-phone"
            label="Business phone"
            required
            error={errors.business_phone?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                type="tel"
                placeholder="+91 8040001234"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("business_phone")}
              />
            )}
          </FormField>

          <FormField
            id="vr-reg-number"
            label="Registration / GSTIN number"
            error={errors.registration_number?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="Optional"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("registration_number")}
              />
            )}
          </FormField>

          <FormField
            id="vr-country"
            label="Country"
            required
            error={errors.country?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("country")}
              />
            )}
          </FormField>

          <FormField
            id="vr-address"
            label="Business address"
            required
            className="sm:col-span-2"
            error={errors.address_line?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="42 MG Road"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("address_line")}
              />
            )}
          </FormField>

          <FormField
            id="vr-city"
            label="City"
            required
            error={errors.city?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="Bengaluru"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("city")}
              />
            )}
          </FormField>

          <FormField
            id="vr-state"
            label="State"
            required
            error={errors.state?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="Karnataka"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("state")}
              />
            )}
          </FormField>

          <FormField
            id="vr-postal"
            label="Postal code"
            required
            error={errors.postal_code?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="560001"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("postal_code")}
              />
            )}
          </FormField>

          <FormField
            id="vr-description"
            label="Business description"
            className="sm:col-span-2"
            error={errors.business_description?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Textarea
                id={id}
                rows={2}
                placeholder="Describe your product categories and fulfillment capabilities"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("business_description")}
              />
            )}
          </FormField>
        </div>
      </div>

      <Button type="submit" className="w-full" isLoading={isSubmitting}>
        Create Vendor Account &amp; Application
      </Button>

      <p className="text-center text-sm text-fg-secondary">
        Already have a ClickBuy account?{" "}
        <Link href="/login?next=%2Fvendor" className="font-medium text-primary hover:underline">
          Vendor Sign in
        </Link>
        {" · "}
        <Link href="/register" className="font-medium text-primary hover:underline">
          Customer Registration
        </Link>
      </p>
    </form>
  );
}
