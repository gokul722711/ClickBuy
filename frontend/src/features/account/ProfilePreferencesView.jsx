"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { useToast } from "@/components/ui/ToastProvider";
import {
  preferencesSchema,
  profileUpdateSchema,
} from "@/features/auth/schemas";
import {
  fetchCustomerProfile,
  fetchUserPreferences,
  updateCustomerProfile,
  updateUserPreferences,
} from "@/lib/accountApi";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";
import { queryKeys } from "@/lib/queryClient";

/**
 * Customer profile (`PATCH /api/v1/me/profile/`) and independent regional preferences
 * (`PATCH /api/v1/me/preferences/`) management view.
 */
export function ProfilePreferencesView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [profileBannerError, setProfileBannerError] = useState(null);
  const [prefBannerError, setPrefBannerError] = useState(null);

  const profileQuery = useQuery({
    queryKey: queryKeys.accountProfile,
    queryFn: ({ signal }) => fetchCustomerProfile({ signal }),
  });

  const preferencesQuery = useQuery({
    queryKey: queryKeys.accountPreferences,
    queryFn: ({ signal }) => fetchUserPreferences({ signal }),
  });

  const profileForm = useZodForm(profileUpdateSchema, {
    defaultValues: { full_name: "", phone_number: "" },
  });

  const prefForm = useZodForm(preferencesSchema, {
    defaultValues: {
      language: "en",
      currency: "INR",
      country: "IN",
      time_zone: "Asia/Kolkata",
      tax_jurisdiction: "IN",
    },
  });

  useEffect(() => {
    if (profileQuery.data) {
      profileForm.reset({
        full_name: profileQuery.data.full_name || "",
        phone_number: profileQuery.data.customer_profile?.phone_number || "",
      });
    }
  }, [profileQuery.data, profileForm]);

  useEffect(() => {
    if (preferencesQuery.data) {
      prefForm.reset({
        language: preferencesQuery.data.language || "en",
        currency: preferencesQuery.data.currency || "INR",
        country: preferencesQuery.data.country || "IN",
        time_zone: preferencesQuery.data.time_zone || "Asia/Kolkata",
        tax_jurisdiction: preferencesQuery.data.tax_jurisdiction || "IN",
      });
    }
  }, [preferencesQuery.data, prefForm]);

  const profileMutation = useMutation({
    mutationFn: (payload) => updateCustomerProfile(payload),
    onSuccess: (updatedUser) => {
      setProfileBannerError(null);
      queryClient.setQueryData(queryKeys.accountProfile, updatedUser);
      queryClient.setQueryData(queryKeys.auth, updatedUser);
      toast({
        variant: "success",
        title: "Profile saved",
        description: "Your customer profile details have been updated.",
      });
    },
    onError: (err) => {
      setProfileBannerError(applyApiFieldErrors(err, profileForm.setError));
    },
  });

  const prefMutation = useMutation({
    mutationFn: (payload) => updateUserPreferences(payload),
    onSuccess: (updatedPref) => {
      setPrefBannerError(null);
      queryClient.setQueryData(queryKeys.accountPreferences, updatedPref);
      toast({
        variant: "success",
        title: "Preferences saved",
        description: "Language and regional preferences updated.",
      });
    },
    onError: (err) => {
      setPrefBannerError(applyApiFieldErrors(err, prefForm.setError));
    },
  });

  if (profileQuery.isPending || preferencesQuery.isPending) {
    return <PageLoadingState label="Loading account settings..." />;
  }

  if (profileQuery.error || preferencesQuery.error) {
    return (
      <ErrorState
        title="Unable to load profile details"
        error={profileQuery.error || preferencesQuery.error}
        onRetry={() => {
          profileQuery.refetch();
          preferencesQuery.refetch();
        }}
      />
    );
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <form
          onSubmit={profileForm.handleSubmit((vals) =>
            profileMutation.mutate({
              full_name: vals.full_name,
              phone_number: vals.phone_number || "",
            }),
          )}
          noValidate
        >
          <CardHeader>
            <CardTitle>Personal Information</CardTitle>
            <CardDescription>
              Update your marketplace display name and contact phone number.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {profileBannerError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-md border border-danger/35 bg-danger-soft p-3 text-xs text-fg"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
                <span>{profileBannerError}</span>
              </div>
            )}

            <FormField id="profile-email" label="Login email">
              {({ id }) => (
                <Input
                  id={id}
                  type="email"
                  value={profileQuery.data?.email || ""}
                  disabled
                  readOnly
                />
              )}
            </FormField>

            <FormField
              id="profile-full-name"
              label="Full name"
              required
              error={profileForm.formState.errors.full_name?.message}
            >
              {({ id, invalid, "aria-describedby": describedBy }) => (
                <Input
                  id={id}
                  invalid={invalid}
                  aria-describedby={describedBy}
                  {...profileForm.register("full_name")}
                />
              )}
            </FormField>

            <FormField
              id="profile-phone"
              label="Phone number"
              error={profileForm.formState.errors.phone_number?.message}
            >
              {({ id, invalid, "aria-describedby": describedBy }) => (
                <Input
                  id={id}
                  type="tel"
                  placeholder="+91 9876543210"
                  invalid={invalid}
                  aria-describedby={describedBy}
                  {...profileForm.register("phone_number")}
                />
              )}
            </FormField>
          </CardContent>
          <CardFooter>
            <Button
              type="submit"
              isLoading={profileMutation.isPending}
              disabled={!profileForm.formState.isDirty}
            >
              Save profile
            </Button>
          </CardFooter>
        </form>
      </Card>

      <Card>
        <form
          onSubmit={prefForm.handleSubmit((vals) => prefMutation.mutate(vals))}
          noValidate
        >
          <CardHeader>
            <CardTitle>Language &amp; Regional Preferences</CardTitle>
            <CardDescription>
              Saved independently per account. Launch configuration supports India (INR, English).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {prefBannerError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-md border border-danger/35 bg-danger-soft p-3 text-xs text-fg"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
                <span>{prefBannerError}</span>
              </div>
            )}

            <FormField
              id="pref-language"
              label="Preferred language"
              error={prefForm.formState.errors.language?.message}
            >
              {({ id, invalid, "aria-describedby": describedBy }) => (
                <Select
                  id={id}
                  invalid={invalid}
                  aria-describedby={describedBy}
                  {...prefForm.register("language")}
                >
                  <option value="en">English (en)</option>
                </Select>
              )}
            </FormField>

            <div className="grid gap-4 sm:grid-cols-2">
              <FormField
                id="pref-country"
                label="Country"
                error={prefForm.formState.errors.country?.message}
              >
                {({ id, invalid, "aria-describedby": describedBy }) => (
                  <Select
                    id={id}
                    invalid={invalid}
                    aria-describedby={describedBy}
                    {...prefForm.register("country")}
                  >
                    <option value="IN">India (IN)</option>
                  </Select>
                )}
              </FormField>

              <FormField
                id="pref-currency"
                label="Currency"
                error={prefForm.formState.errors.currency?.message}
              >
                {({ id, invalid, "aria-describedby": describedBy }) => (
                  <Select
                    id={id}
                    invalid={invalid}
                    aria-describedby={describedBy}
                    {...prefForm.register("currency")}
                  >
                    <option value="INR">Indian Rupee (INR)</option>
                  </Select>
                )}
              </FormField>
            </div>

            <FormField
              id="pref-timezone"
              label="Time zone"
              error={prefForm.formState.errors.time_zone?.message}
            >
              {({ id, invalid, "aria-describedby": describedBy }) => (
                <Select
                  id={id}
                  invalid={invalid}
                  aria-describedby={describedBy}
                  {...prefForm.register("time_zone")}
                >
                  <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                  <option value="UTC">UTC</option>
                </Select>
              )}
            </FormField>
          </CardContent>
          <CardFooter>
            <Button
              type="submit"
              isLoading={prefMutation.isPending}
              disabled={!prefForm.formState.isDirty}
            >
              Save preferences
            </Button>
          </CardFooter>
        </form>
      </Card>
    </div>
  );
}
