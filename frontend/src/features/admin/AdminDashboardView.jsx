"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Building2,
  ClipboardCheck,
  DollarSign,
  Package,
  ShoppingBag,
  Users,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { buttonVariants } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Label } from "@/components/ui/Label";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState, Skeleton } from "@/components/ui/StateViews";
import { useAuth } from "@/features/auth/AuthProvider";
import { fetchAdminDashboard } from "@/lib/adminApi";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatStatusLabel } from "@/lib/utils";

/**
 * Super Admin platform KPI overview (`/superadmin`) strictly gated by domain permissions.
 */
export function AdminDashboardView() {
  const { hasAdminPermission } = useAuth();
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const canViewDashboard = [
    "platform.customers.view",
    "platform.vendors.review",
    "platform.vendors.manage",
    "platform.catalog.manage",
    "platform.catalog.moderate",
    "platform.orders.view",
    "platform.finance.view",
  ].some((p) => hasAdminPermission(p));

  const dashQuery = useQuery({
    queryKey: [...queryKeys.admin, "dashboard", { startDate, endDate }],
    queryFn: ({ signal }) =>
      fetchAdminDashboard(
        {
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        },
        { signal },
      ),
    enabled: canViewDashboard,
  });

  const data = dashQuery.data;
  const currency = data?.currency || "INR";

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Overview"
        title="ClickBuy Super Admin Console"
        description="Domain-scoped platform KPIs, onboarding moderation queues, and marketplace operational health."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {hasAdminPermission("platform.vendors.review") ? (
              <Link
                href="/superadmin/vendors"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                Vendor Applications
              </Link>
            ) : null}
            {hasAdminPermission("platform.catalog.moderate") ? (
              <Link
                href="/superadmin/catalogue"
                className={buttonVariants({ variant: "primary", size: "sm" })}
              >
                Moderation Queue
              </Link>
            ) : null}
          </div>
        }
      />

      {!canViewDashboard ? (
        <ErrorState
          title="No dashboard metrics permitted"
          message="Your platform role does not currently include any dashboard metric permissions."
        />
      ) : (
        <>
          <Card>
            <CardContent className="flex flex-wrap items-end gap-4 py-4">
              <div className="space-y-1">
                <Label htmlFor="adm-start">Start Date</Label>
                <Input
                  id="adm-start"
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="adm-end">End Date</Label>
                <Input
                  id="adm-end"
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                />
              </div>
            </CardContent>
          </Card>

          {dashQuery.isLoading ? (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-28 w-full" />
              ))}
            </div>
          ) : dashQuery.isError ? (
            <ErrorState
              title="Unable to load platform KPIs"
              message={getErrorMessage(dashQuery.error)}
              onRetry={() => dashQuery.refetch()}
            />
          ) : (
            <div className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {data?.sales ? (
                  <Card>
                    <CardHeader className="pb-2">
                      <CardDescription className="flex items-center justify-between">
                        <span>Net Operational Sales</span>
                        <DollarSign className="h-4 w-4 text-primary" aria-hidden="true" />
                      </CardDescription>
                      <CardTitle className="text-2xl">
                        {formatCurrency(data.sales.net_operational_sales, currency)}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="text-xs text-fg-muted">
                      Gross {formatCurrency(data.sales.gross_paid_sales, currency)} ·{" "}
                      Refunded {formatCurrency(data.sales.refunded_amount, currency)}
                    </CardContent>
                  </Card>
                ) : null}

                {data?.orders ? (
                  <Card>
                    <CardHeader className="pb-2">
                      <CardDescription className="flex items-center justify-between">
                        <span>Marketplace Orders</span>
                        <ShoppingBag className="h-4 w-4 text-info" aria-hidden="true" />
                      </CardDescription>
                      <CardTitle className="text-2xl">{data.orders.total_orders}</CardTitle>
                    </CardHeader>
                    <CardContent className="text-xs text-fg-muted">
                      {data.orders.paid_orders_count} paid orders recorded
                    </CardContent>
                  </Card>
                ) : null}

                {data?.vendors ? (
                  <Card>
                    <CardHeader className="pb-2">
                      <CardDescription className="flex items-center justify-between">
                        <span>Approved Vendors</span>
                        <Building2 className="h-4 w-4 text-success" aria-hidden="true" />
                      </CardDescription>
                      <CardTitle className="text-2xl">
                        {data.vendors.approved_vendors} / {data.vendors.total_vendors}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="text-xs text-fg-muted">
                      {data.vendors.pending_vendor_applications} pending applications ·{" "}
                      {data.vendors.suspended_vendors} suspended
                    </CardContent>
                  </Card>
                ) : null}

                {data?.customers ? (
                  <Card>
                    <CardHeader className="pb-2">
                      <CardDescription className="flex items-center justify-between">
                        <span>Registered Customers</span>
                        <Users className="h-4 w-4 text-primary" aria-hidden="true" />
                      </CardDescription>
                      <CardTitle className="text-2xl">
                        {data.customers.total_registered_customers}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="text-xs text-fg-muted">
                      {data.customers.active_customers} active ·{" "}
                      {data.customers.verified_customers} verified
                    </CardContent>
                  </Card>
                ) : null}
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                {data?.catalogue ? (
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        <Package className="h-4 w-4 text-primary" aria-hidden="true" />
                        Canonical Catalogue Health
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="grid grid-cols-2 gap-3 text-sm">
                      <div className="rounded border border-border p-3">
                        <div className="text-xs text-fg-muted">Total Canonical Products</div>
                        <div className="text-lg font-semibold">
                          {data.catalogue.total_products}
                        </div>
                      </div>
                      <div className="rounded border border-border p-3">
                        <div className="text-xs text-fg-muted">Approved Products</div>
                        <div className="text-lg font-semibold text-success">
                          {data.catalogue.approved_products}
                        </div>
                      </div>
                      <div className="rounded border border-border p-3">
                        <div className="text-xs text-fg-muted">Pending Moderation</div>
                        <div className="text-lg font-semibold text-warning">
                          {data.catalogue.pending_product_proposals}
                        </div>
                      </div>
                      <div className="rounded border border-border p-3">
                        <div className="text-xs text-fg-muted">Active Vendor Offers</div>
                        <div className="text-lg font-semibold">
                          {data.catalogue.active_vendor_offers}
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                ) : null}

                {data?.orders?.status_summary ? (
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        <ClipboardCheck className="h-4 w-4 text-primary" aria-hidden="true" />
                        Order Status Distribution
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="flex flex-wrap gap-2">
                      {Object.entries(data.orders.status_summary).length === 0 ? (
                        <p className="text-sm text-fg-muted">
                          No orders recorded in this range.
                        </p>
                      ) : (
                        Object.entries(data.orders.status_summary).map(([st, cnt]) => (
                          <div
                            key={st}
                            className="flex items-center gap-2 rounded-md border border-border px-3 py-2 text-xs"
                          >
                            <Badge variant="neutral">{formatStatusLabel(st)}</Badge>
                            <span className="font-semibold text-fg">{cnt}</span>
                          </div>
                        ))
                      )}
                    </CardContent>
                  </Card>
                ) : null}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
