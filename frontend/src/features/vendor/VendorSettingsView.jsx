"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, ShieldCheck, Truck } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Checkbox } from "@/components/ui/Checkbox";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { Textarea } from "@/components/ui/Textarea";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatDateTime, formatStatusLabel } from "@/lib/utils";
import {
  fetchVendorProfile,
  fetchVendorShippingProfile,
  fetchVendorStatus,
  updateVendorProfile,
  updateVendorShippingProfile,
} from "@/lib/vendorApi";

/**
 * Vendor organization profile, operational lifecycle status, and shipping profile settings (`/vendor/settings`).
 */
export function VendorSettingsView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { activeVendorId, hasVendorPermission } = useAuth();
  const canEditProfile = hasVendorPermission("vendor.profile.manage");
  const canEditShipping = hasVendorPermission("vendor.shipping.manage");

  const [profileDraft, setProfileDraft] = useState(null);
  const [shippingDraft, setShippingDraft] = useState(null);

  const profileQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "profile"],
    queryFn: ({ signal }) => fetchVendorProfile(activeVendorId, { signal }),
    enabled: Boolean(activeVendorId),
  });

  const statusQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "status"],
    queryFn: ({ signal }) => fetchVendorStatus(activeVendorId, { signal }),
    enabled: Boolean(activeVendorId),
  });

  const shippingQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "shipping-profile"],
    queryFn: ({ signal }) => fetchVendorShippingProfile(activeVendorId, { signal }),
    enabled: Boolean(activeVendorId),
  });

  const pData = profileQuery.data || {};
  const profileForm = {
    name: profileDraft?.name ?? pData.name ?? "",
    legal_name: profileDraft?.legal_name ?? pData.legal_name ?? "",
    business_email: profileDraft?.business_email ?? pData.business_email ?? "",
    business_phone: profileDraft?.business_phone ?? pData.business_phone ?? "",
    country: profileDraft?.country ?? pData.country ?? "India",
    state: profileDraft?.state ?? pData.state ?? "",
    city: profileDraft?.city ?? pData.city ?? "",
    address_line: profileDraft?.address_line ?? pData.address_line ?? "",
    postal_code: profileDraft?.postal_code ?? pData.postal_code ?? "",
    description: profileDraft?.description ?? pData.description ?? "",
  };

  const sData = shippingQuery.data || {};
  const shippingForm = {
    default_carrier_name:
      shippingDraft?.default_carrier_name ?? sData.default_carrier_name ?? "",
    handling_time_days: String(
      shippingDraft?.handling_time_days ?? sData.handling_time_days ?? 2,
    ),
    estimated_delivery_min_days: String(
      shippingDraft?.estimated_delivery_min_days ?? sData.estimated_delivery_min_days ?? 3,
    ),
    estimated_delivery_max_days: String(
      shippingDraft?.estimated_delivery_max_days ?? sData.estimated_delivery_max_days ?? 7,
    ),
    shipping_origin_city:
      shippingDraft?.shipping_origin_city ?? sData.shipping_origin_city ?? "",
    shipping_origin_state:
      shippingDraft?.shipping_origin_state ?? sData.shipping_origin_state ?? "",
    shipping_origin_postal_code:
      shippingDraft?.shipping_origin_postal_code ?? sData.shipping_origin_postal_code ?? "",
    shipping_origin_country:
      shippingDraft?.shipping_origin_country ?? sData.shipping_origin_country ?? "India",
    support_email: shippingDraft?.support_email ?? sData.support_email ?? "",
    support_phone: shippingDraft?.support_phone ?? sData.support_phone ?? "",
    shipping_instructions:
      shippingDraft?.shipping_instructions ?? sData.shipping_instructions ?? "",
    is_active: shippingDraft?.is_active ?? sData.is_active ?? true,
  };

  const saveProfileMutation = useMutation({
    mutationFn: () => updateVendorProfile(activeVendorId, profileForm),
    onSuccess: () => {
      setProfileDraft(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.portals });
      toast({ variant: "success", title: "Vendor business profile saved" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Profile update failed",
        description: getErrorMessage(err),
      });
    },
  });

  const saveShippingMutation = useMutation({
    mutationFn: () =>
      updateVendorShippingProfile(activeVendorId, {
        ...shippingForm,
        handling_time_days: Number(shippingForm.handling_time_days || 2),
        estimated_delivery_min_days: Number(shippingForm.estimated_delivery_min_days || 3),
        estimated_delivery_max_days: Number(shippingForm.estimated_delivery_max_days || 7),
      }),
    onSuccess: () => {
      setShippingDraft(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Shipping profile updated" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Shipping profile update failed",
        description: getErrorMessage(err),
      });
    },
  });

  if (profileQuery.isLoading) {
    return <PageLoadingState label="Loading vendor settings..." />;
  }

  if (profileQuery.isError) {
    return (
      <ErrorState
        title="Unable to load vendor settings"
        message={getErrorMessage(profileQuery.error)}
        onRetry={() => profileQuery.refetch()}
      />
    );
  }

  const opStatus = statusQuery.data;
  const history = Array.isArray(opStatus?.history) ? opStatus.history : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Vendor Settings"
        title="Business Profile & Shipping Defaults"
        description="Manage vendor business identity, operational status visibility, and default dispatch configuration."
      />

      {/* Operational Status */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
            Operational Status
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <div className="flex flex-wrap items-center gap-3">
            <Badge variant={pData.status === "approved" ? "success" : "warning"}>
              {formatStatusLabel(pData.status)}
            </Badge>
            <span className="text-xs text-fg-muted">
              Slug: <span className="font-mono">{pData.slug}</span>
            </span>
            {pData.approval_info?.approved_at ? (
              <span className="text-xs text-fg-muted">
                Approved: {formatDateTime(pData.approval_info.approved_at)}
              </span>
            ) : null}
          </div>
          {history.length > 0 ? (
            <ul className="space-y-1 border-t border-border pt-3 text-xs text-fg-muted">
              {history.slice(0, 5).map((entry) => (
                <li key={entry.public_id || entry.created_at} className="flex justify-between">
                  <span>
                    {formatStatusLabel(entry.to_status || entry.action)}
                    {entry.note ? ` — ${entry.note}` : ""}
                  </span>
                  <span>{formatDateTime(entry.created_at)}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </CardContent>
      </Card>

      {/* Business Profile Form */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
            Business Information
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label="Display Name" htmlFor="vp-name" required>
              <Input
                id="vp-name"
                disabled={!canEditProfile}
                value={profileForm.name}
                onChange={(e) =>
                  setProfileDraft((d) => ({ ...(d || profileForm), name: e.target.value }))
                }
              />
            </FormField>
            <FormField label="Legal Name" htmlFor="vp-legal">
              <Input
                id="vp-legal"
                disabled={!canEditProfile}
                value={profileForm.legal_name}
                onChange={(e) =>
                  setProfileDraft((d) => ({
                    ...(d || profileForm),
                    legal_name: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Business Email" htmlFor="vp-email">
              <Input
                id="vp-email"
                type="email"
                disabled={!canEditProfile}
                value={profileForm.business_email}
                onChange={(e) =>
                  setProfileDraft((d) => ({
                    ...(d || profileForm),
                    business_email: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Business Phone" htmlFor="vp-phone">
              <Input
                id="vp-phone"
                disabled={!canEditProfile}
                value={profileForm.business_phone}
                onChange={(e) =>
                  setProfileDraft((d) => ({
                    ...(d || profileForm),
                    business_phone: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Address Line" htmlFor="vp-addr" className="sm:col-span-2">
              <Input
                id="vp-addr"
                disabled={!canEditProfile}
                value={profileForm.address_line}
                onChange={(e) =>
                  setProfileDraft((d) => ({
                    ...(d || profileForm),
                    address_line: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="City" htmlFor="vp-city">
              <Input
                id="vp-city"
                disabled={!canEditProfile}
                value={profileForm.city}
                onChange={(e) =>
                  setProfileDraft((d) => ({ ...(d || profileForm), city: e.target.value }))
                }
              />
            </FormField>
            <FormField label="State" htmlFor="vp-state">
              <Input
                id="vp-state"
                disabled={!canEditProfile}
                value={profileForm.state}
                onChange={(e) =>
                  setProfileDraft((d) => ({ ...(d || profileForm), state: e.target.value }))
                }
              />
            </FormField>
            <FormField label="Postal Code" htmlFor="vp-postal">
              <Input
                id="vp-postal"
                disabled={!canEditProfile}
                value={profileForm.postal_code}
                onChange={(e) =>
                  setProfileDraft((d) => ({
                    ...(d || profileForm),
                    postal_code: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Country" htmlFor="vp-country">
              <Input
                id="vp-country"
                disabled={!canEditProfile}
                value={profileForm.country}
                onChange={(e) =>
                  setProfileDraft((d) => ({
                    ...(d || profileForm),
                    country: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Description" htmlFor="vp-desc" className="sm:col-span-2">
              <Textarea
                id="vp-desc"
                rows={3}
                disabled={!canEditProfile}
                value={profileForm.description}
                onChange={(e) =>
                  setProfileDraft((d) => ({
                    ...(d || profileForm),
                    description: e.target.value,
                  }))
                }
              />
            </FormField>
          </div>
          {canEditProfile ? (
            <div className="flex justify-end">
              <Button
                loading={saveProfileMutation.isPending}
                onClick={() => saveProfileMutation.mutate()}
              >
                Save Business Profile
              </Button>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Shipping Profile Form */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Truck className="h-4 w-4 text-primary" aria-hidden="true" />
            Default Shipping Profile
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label="Default Carrier" htmlFor="sp-carrier">
              <Input
                id="sp-carrier"
                disabled={!canEditShipping}
                value={shippingForm.default_carrier_name}
                onChange={(e) =>
                  setShippingDraft((d) => ({
                    ...(d || shippingForm),
                    default_carrier_name: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Handling Time (days)" htmlFor="sp-handling">
              <Input
                id="sp-handling"
                type="number"
                min="0"
                disabled={!canEditShipping}
                value={shippingForm.handling_time_days}
                onChange={(e) =>
                  setShippingDraft((d) => ({
                    ...(d || shippingForm),
                    handling_time_days: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Est. Delivery Min (days)" htmlFor="sp-min">
              <Input
                id="sp-min"
                type="number"
                min="0"
                disabled={!canEditShipping}
                value={shippingForm.estimated_delivery_min_days}
                onChange={(e) =>
                  setShippingDraft((d) => ({
                    ...(d || shippingForm),
                    estimated_delivery_min_days: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Est. Delivery Max (days)" htmlFor="sp-max">
              <Input
                id="sp-max"
                type="number"
                min="0"
                disabled={!canEditShipping}
                value={shippingForm.estimated_delivery_max_days}
                onChange={(e) =>
                  setShippingDraft((d) => ({
                    ...(d || shippingForm),
                    estimated_delivery_max_days: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Origin City" htmlFor="sp-city">
              <Input
                id="sp-city"
                disabled={!canEditShipping}
                value={shippingForm.shipping_origin_city}
                onChange={(e) =>
                  setShippingDraft((d) => ({
                    ...(d || shippingForm),
                    shipping_origin_city: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Origin State" htmlFor="sp-state">
              <Input
                id="sp-state"
                disabled={!canEditShipping}
                value={shippingForm.shipping_origin_state}
                onChange={(e) =>
                  setShippingDraft((d) => ({
                    ...(d || shippingForm),
                    shipping_origin_state: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Support Email" htmlFor="sp-email">
              <Input
                id="sp-email"
                type="email"
                disabled={!canEditShipping}
                value={shippingForm.support_email}
                onChange={(e) =>
                  setShippingDraft((d) => ({
                    ...(d || shippingForm),
                    support_email: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField label="Support Phone" htmlFor="sp-phone">
              <Input
                id="sp-phone"
                disabled={!canEditShipping}
                value={shippingForm.support_phone}
                onChange={(e) =>
                  setShippingDraft((d) => ({
                    ...(d || shippingForm),
                    support_phone: e.target.value,
                  }))
                }
              />
            </FormField>
            <FormField
              label="Shipping Instructions"
              htmlFor="sp-instr"
              className="sm:col-span-2"
            >
              <Textarea
                id="sp-instr"
                rows={2}
                disabled={!canEditShipping}
                value={shippingForm.shipping_instructions}
                onChange={(e) =>
                  setShippingDraft((d) => ({
                    ...(d || shippingForm),
                    shipping_instructions: e.target.value,
                  }))
                }
              />
            </FormField>
          </div>
          <Checkbox
            id="sp-active"
            label="Shipping profile active"
            disabled={!canEditShipping}
            checked={Boolean(shippingForm.is_active)}
            onChange={(e) =>
              setShippingDraft((d) => ({
                ...(d || shippingForm),
                is_active: e.target.checked,
              }))
            }
          />
          {canEditShipping ? (
            <div className="flex justify-end">
              <Button
                loading={saveShippingMutation.isPending}
                onClick={() => saveShippingMutation.mutate()}
              >
                Save Shipping Profile
              </Button>
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
