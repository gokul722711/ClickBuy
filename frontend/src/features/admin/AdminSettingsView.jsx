"use client";

import { useQuery } from "@tanstack/react-query";
import { Info, Settings } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { fetchAdminSettings } from "@/lib/adminApi";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";

/**
 * Super Admin platform configuration baseline view (`/superadmin/settings`).
 * Reflects the read-only `GET /api/v1/admin/settings/` baseline implemented in Django.
 */
export function AdminSettingsView() {
  const settingsQuery = useQuery({
    queryKey: [...queryKeys.admin, "settings"],
    queryFn: ({ signal }) => fetchAdminSettings({ signal }),
  });

  if (settingsQuery.isLoading) {
    return <PageLoadingState label="Loading platform settings..." />;
  }

  if (settingsQuery.isError) {
    return (
      <ErrorState
        title="Unable to load platform settings"
        message={getErrorMessage(settingsQuery.error)}
        onRetry={() => settingsQuery.refetch()}
      />
    );
  }

  const s = settingsQuery.data || {};

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Configuration"
        title="Platform Settings & Baseline"
        description="Authoritative non-sensitive platform regional, checkout, payment adapter, and policy defaults."
      />

      <Card className="border-info/40 bg-info/5">
        <CardContent className="flex items-start gap-3 py-3 text-xs text-fg">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-info" aria-hidden="true" />
          <div>
            The Phase 5 backend exposes <code>GET /api/v1/admin/settings/</code> as a
            read-only baseline view (settings updates and homepage section management APIs
            are not yet implemented on the backend).
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Settings className="h-4 w-4 text-primary" aria-hidden="true" />
              Locale, Currency & Regional Defaults
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-fg-muted">Default Country</span>
              <span className="font-medium">{s.default_country}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-fg-muted">Default Currency</span>
              <span className="font-medium">{s.default_currency}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-fg-muted">Default Language</span>
              <span className="font-medium">{s.default_language}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-fg-muted">Time Zone</span>
              <span className="font-mono text-xs">{s.time_zone}</span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Checkout, Payment & Policy Baseline</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-fg-muted">Guest Checkout</span>
              <Badge variant={s.guest_checkout_enabled ? "warning" : "success"}>
                {s.guest_checkout_enabled ? "Enabled" : "Disabled (Auth Required)"}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-fg-muted">Payment Adapter</span>
              <Badge variant="info">{s.payment_adapter || "simulated"}</Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-fg-muted">Default Return Window</span>
              <span className="font-medium">{s.default_return_window_days} days</span>
            </div>
            <div className="pt-2">
              <div className="mb-1 text-xs text-fg-muted">Open Policy Decisions</div>
              <div className="flex flex-wrap gap-1.5">
                {(s.open_policy_decisions || []).map((code) => (
                  <Badge key={code} variant="neutral">
                    {code}
                  </Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
