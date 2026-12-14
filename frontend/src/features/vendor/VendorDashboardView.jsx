"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BarChart3,
  Boxes,
  ClipboardList,
  DollarSign,
  Package,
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
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatStatusLabel } from "@/lib/utils";
import {
  fetchVendorInventoryOverview,
  fetchVendorNotifications,
  fetchVendorOrdersReport,
  fetchVendorReportSummary,
} from "@/lib/vendorApi";

/**
 * Vendor operational dashboard (`/vendor`) scoped strictly to `activeVendorId`
 * and filtered per verified RBAC permissions.
 */
export function VendorDashboardView() {
  const { activeVendor, activeVendorId, hasVendorPermission } = useAuth();
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const canViewFinance = hasVendorPermission("vendor.finance.view");
  const canManageInventory = hasVendorPermission("vendor.inventory.manage");
  const canManageOrders = hasVendorPermission("vendor.orders.manage");

  const summaryQuery = useQuery({
    queryKey: [
      ...queryKeys.vendor(activeVendorId),
      "report-summary",
      { startDate, endDate },
    ],
    queryFn: ({ signal }) =>
      fetchVendorReportSummary(
        activeVendorId,
        {
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        },
        { signal },
      ),
    enabled: Boolean(activeVendorId && canViewFinance),
  });

  const inventoryQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "inventory-overview"],
    queryFn: ({ signal }) =>
      fetchVendorInventoryOverview(activeVendorId, { signal }),
    enabled: Boolean(activeVendorId && canManageInventory),
  });

  const ordersReportQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "orders-report"],
    queryFn: ({ signal }) =>
      fetchVendorOrdersReport(activeVendorId, { limit: 5 }, { signal }),
    enabled: Boolean(activeVendorId && canManageOrders),
  });

  const notificationsQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "notifications"],
    queryFn: ({ signal }) =>
      fetchVendorNotifications(activeVendorId, { page: 1 }, { signal }),
    enabled: Boolean(activeVendorId),
  });

  const summary = summaryQuery.data || null;
  const inv = inventoryQuery.data || null;
  const recentOrders = ordersReportQuery.data?.recent_orders || [];
  const notifications = Array.isArray(notificationsQuery.data?.results)
    ? notificationsQuery.data.results.slice(0, 5)
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="R-08 Vendor Workspace"
        title={activeVendor?.name || "Vendor Dashboard"}
        description={`Slug: ${activeVendor?.slug || "—"} · Role: ${activeVendor?.role?.name || "Member"}`}
        actions={
          canViewFinance && (
            <div className="flex flex-wrap items-end gap-2">
              <div className="space-y-1">
                <Label htmlFor="vd-start" className="text-xs">
                  From
                </Label>
                <Input
                  id="vd-start"
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="h-9 w-36 text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="vd-end" className="text-xs">
                  To
                </Label>
                <Input
                  id="vd-end"
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="h-9 w-36 text-xs"
                />
              </div>
            </div>
          )
        }
      />

      {canViewFinance && (
        <section aria-label="Operational financial KPIs" className="space-y-3">
          {summaryQuery.isPending ? (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
            </div>
          ) : summaryQuery.error ? (
            <ErrorState
              title="Could not load vendor KPI summary"
              error={summaryQuery.error}
              onRetry={() => summaryQuery.refetch()}
            />
          ) : (
            summary && (
              <>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <Card>
                    <CardHeader className="pb-2">
                      <CardDescription>Gross Paid Sales</CardDescription>
                      <CardTitle className="text-2xl">
                        {formatCurrency(summary.gross_sales, summary.currency)}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="text-xs text-fg-muted">
                      {summary.paid_order_count} paid sub-orders
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader className="pb-2">
                      <CardDescription>Net Operational Sales</CardDescription>
                      <CardTitle className="text-2xl text-accent-text">
                        {formatCurrency(summary.net_sales, summary.currency)}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="text-xs text-fg-muted">
                      Refunds: {formatCurrency(summary.refund_totals, summary.currency)} ({summary.refund_count})
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader className="pb-2">
                      <CardDescription>Total Sub-Orders</CardDescription>
                      <CardTitle className="text-2xl">
                        {summary.total_sub_orders}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="text-xs text-fg-muted">
                      Pending: {summary.pending_orders} · Processing: {summary.processing_orders} · Shipped: {summary.shipped_orders}
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader className="pb-2">
                      <CardDescription>Offers &amp; Stock Alerts</CardDescription>
                      <CardTitle className="text-2xl">
                        {summary.active_offers} / {summary.total_offers}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="text-xs text-fg-muted">
                      Low stock: {summary.low_stock_offers} · Out of stock: {summary.out_of_stock_offers}
                    </CardContent>
                  </Card>
                </div>
                <p className="flex items-center gap-1.5 text-xs text-fg-muted">
                  <DollarSign className="h-3.5 w-3.5" aria-hidden="true" />
                  Figures reflect operational sub-order &amp; refund totals, not settled vendor payouts.
                </p>
              </>
            )
          )}
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {canManageInventory && (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div className="flex items-center gap-2">
                <Boxes className="h-4 w-4 text-accent-text" aria-hidden="true" />
                <CardTitle>Inventory Health</CardTitle>
              </div>
              <Link
                href="/vendor/inventory"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                Manage Inventory
              </Link>
            </CardHeader>
            <CardContent>
              {inventoryQuery.isPending ? (
                <Skeleton className="h-24 w-full" />
              ) : inventoryQuery.error ? (
                <ErrorState
                  error={inventoryQuery.error}
                  onRetry={() => inventoryQuery.refetch()}
                />
              ) : (
                inv && (
                  <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
                    <div className="rounded border border-border bg-surface p-3">
                      <p className="text-xs text-fg-muted">On Hand</p>
                      <p className="text-lg font-bold text-fg">
                        {inv.total_quantity_on_hand}
                      </p>
                    </div>
                    <div className="rounded border border-border bg-surface p-3">
                      <p className="text-xs text-fg-muted">Reserved</p>
                      <p className="text-lg font-bold text-fg">
                        {inv.total_quantity_reserved}
                      </p>
                    </div>
                    <div className="rounded border border-border bg-surface p-3">
                      <p className="text-xs text-fg-muted">Low / Out</p>
                      <p className="text-lg font-bold text-warning">
                        {inv.low_stock_count} / {inv.out_of_stock_count}
                      </p>
                    </div>
                  </div>
                )
              )}
            </CardContent>
          </Card>
        )}

        {canManageOrders && (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div className="flex items-center gap-2">
                <ClipboardList className="h-4 w-4 text-primary" aria-hidden="true" />
                <CardTitle>Recent Sub-Orders</CardTitle>
              </div>
              <Link
                href="/vendor/orders"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                All Orders
              </Link>
            </CardHeader>
            <CardContent>
              {ordersReportQuery.isPending ? (
                <Skeleton className="h-24 w-full" />
              ) : ordersReportQuery.error ? (
                <ErrorState
                  error={ordersReportQuery.error}
                  onRetry={() => ordersReportQuery.refetch()}
                />
              ) : recentOrders.length === 0 ? (
                <p className="text-sm text-fg-muted">
                  No vendor sub-orders recorded yet.
                </p>
              ) : (
                <div className="divide-y divide-border">
                  {recentOrders.map((vo) => (
                    <div
                      key={vo.public_id}
                      className="flex items-center justify-between gap-2 py-2.5 text-sm"
                    >
                      <div className="min-w-0">
                        <Link
                          href={`/vendor/orders/${vo.public_id}`}
                          className="font-semibold text-fg hover:text-primary"
                        >
                          {vo.sub_order_number}
                        </Link>
                        <p className="text-xs text-fg-muted">
                          {formatCurrency(vo.total_amount)} · Payment:{" "}
                          {formatStatusLabel(vo.payment_status)}
                        </p>
                      </div>
                      <Badge variant="primary">
                        {formatStatusLabel(vo.status)}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </div>

      {/* Low-stock & Moderation Alerts */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-warning" aria-hidden="true" />
            Recent Operational Notifications ({notifications.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {notificationsQuery.isPending ? (
            <Skeleton className="h-16 w-full" />
          ) : notifications.length === 0 ? (
            <p className="text-sm text-fg-muted">No vendor alerts at this time.</p>
          ) : (
            <ul className="divide-y divide-border text-sm">
              {notifications.map((n) => (
                <li key={n.public_id} className="py-2.5">
                  <p className="font-medium text-fg">{n.title}</p>
                  <p className="text-xs text-fg-secondary">{n.message}</p>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {!canViewFinance && !canManageInventory && !canManageOrders && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Package className="h-4 w-4 text-primary" aria-hidden="true" />
              Role-Scoped Shortcuts
            </CardTitle>
            <CardDescription>
              Use the sidebar navigation to access the modules permitted by your {activeVendor?.role?.name} role.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {hasVendorPermission("vendor.products.manage") && (
              <Link
                href="/vendor/catalogue"
                className={buttonVariants({ variant: "primary", size: "sm" })}
              >
                Open Catalogue &amp; Offers
              </Link>
            )}
            {hasVendorPermission("vendor.products.manage") && (
              <Link
                href="/vendor/reports"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                <BarChart3 className="h-4 w-4" aria-hidden="true" />
                Product Analytics
              </Link>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
