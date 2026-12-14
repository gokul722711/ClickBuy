"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, DollarSign, Package, ShoppingBag } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Label } from "@/components/ui/Label";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { useAuth } from "@/features/auth/AuthProvider";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatStatusLabel } from "@/lib/utils";
import {
  fetchVendorFinanceReport,
  fetchVendorOrdersReport,
  fetchVendorProductsReport,
  fetchVendorSalesReport,
} from "@/lib/vendorApi";

/**
 * Domain-permission-scoped Vendor Analytics & Finance view (`/vendor/reports`).
 */
export function VendorReportsView() {
  const { activeVendorId, hasVendorPermission } = useAuth();
  const canFinance = hasVendorPermission("vendor.finance.view");
  const canOrders = hasVendorPermission("vendor.orders.manage");
  const canProducts = hasVendorPermission("vendor.products.manage");

  const [granularity, setGranularity] = useState("daily");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const dateParams = {
    start_date: startDate || undefined,
    end_date: endDate || undefined,
  };

  const salesQuery = useQuery({
    queryKey: [
      ...queryKeys.vendor(activeVendorId),
      "reports-sales",
      { granularity, ...dateParams },
    ],
    queryFn: ({ signal }) =>
      fetchVendorSalesReport(
        activeVendorId,
        { granularity, ...dateParams },
        { signal },
      ),
    enabled: Boolean(activeVendorId && canFinance),
  });

  const financeQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "reports-finance", dateParams],
    queryFn: ({ signal }) =>
      fetchVendorFinanceReport(activeVendorId, dateParams, { signal }),
    enabled: Boolean(activeVendorId && canFinance),
  });

  const ordersReportQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "reports-orders", dateParams],
    queryFn: ({ signal }) =>
      fetchVendorOrdersReport(activeVendorId, dateParams, { signal }),
    enabled: Boolean(activeVendorId && canOrders),
  });

  const productsReportQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "reports-products", dateParams],
    queryFn: ({ signal }) =>
      fetchVendorProductsReport(activeVendorId, dateParams, { signal }),
    enabled: Boolean(activeVendorId && canProducts),
  });

  const sales = salesQuery.data;
  const finance = financeQuery.data;
  const orderAnalytics = ordersReportQuery.data;
  const productAnalytics = productsReportQuery.data;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Vendor Reporting"
        title="Analytics & Operational Finance"
        description="Server-aggregated vendor sub-order analytics strictly scoped to your active vendor organization."
        actions={
          <div className="flex flex-wrap items-end gap-2">
            {canFinance && (
              <div className="space-y-1">
                <Label htmlFor="rpt-granularity" className="text-xs">
                  Granularity
                </Label>
                <Select
                  id="rpt-granularity"
                  value={granularity}
                  onChange={(e) => setGranularity(e.target.value)}
                  className="h-9 w-32 text-xs"
                >
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </Select>
              </div>
            )}
            <div className="space-y-1">
              <Label htmlFor="rpt-start" className="text-xs">
                From
              </Label>
              <Input
                id="rpt-start"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="h-9 w-36 text-xs"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="rpt-end" className="text-xs">
                To
              </Label>
              <Input
                id="rpt-end"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="h-9 w-36 text-xs"
              />
            </div>
          </div>
        }
      />

      {canFinance && (
        <div className="space-y-4">
          {salesQuery.isPending || financeQuery.isPending ? (
            <PageLoadingState label="Loading sales and financial summaries..." />
          ) : salesQuery.error || financeQuery.error ? (
            <ErrorState
              error={salesQuery.error || financeQuery.error}
              onRetry={() => {
                salesQuery.refetch();
                financeQuery.refetch();
              }}
            />
          ) : (
            <>
              {finance && (
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <DollarSign className="h-4 w-4 text-primary" aria-hidden="true" />
                      Operational Payment &amp; Refund Summary
                    </CardTitle>
                    <CardDescription>
                      Non-commission operational summary. Order totals shown are not equivalent to settled payouts.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid gap-3 sm:grid-cols-4">
                      <div className="rounded border border-border bg-surface p-3">
                        <p className="text-xs text-fg-muted">Total Order Value</p>
                        <p className="text-lg font-bold text-fg">
                          {formatCurrency(finance.total_order_value, finance.currency)}
                        </p>
                      </div>
                      <div className="rounded border border-border bg-surface p-3">
                        <p className="text-xs text-fg-muted">Gross Paid</p>
                        <p className="text-lg font-bold text-fg">
                          {formatCurrency(finance.gross_paid_amount, finance.currency)}
                        </p>
                      </div>
                      <div className="rounded border border-border bg-surface p-3">
                        <p className="text-xs text-fg-muted">Refunded</p>
                        <p className="text-lg font-bold text-danger">
                          {formatCurrency(finance.refunded_amount, finance.currency)}
                        </p>
                      </div>
                      <div className="rounded border border-border bg-surface p-3">
                        <p className="text-xs text-fg-muted">Net Operational Sales</p>
                        <p className="text-lg font-bold text-accent-text">
                          {formatCurrency(finance.net_sales, finance.currency)}
                        </p>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              )}

              {sales && (
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <BarChart3 className="h-4 w-4 text-accent-text" aria-hidden="true" />
                      Sales Time Series ({formatStatusLabel(sales.granularity)})
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    {sales.series?.length === 0 ? (
                      <EmptyState
                        title="No sales buckets in range"
                        description="Adjust the date window to inspect historical sub-order trends."
                      />
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs">
                          <thead className="border-b border-border bg-surface text-fg-muted uppercase">
                            <tr>
                              <th className="px-3 py-2.5">Period</th>
                              <th className="px-3 py-2.5">Orders (Paid)</th>
                              <th className="px-3 py-2.5">Gross Sales</th>
                              <th className="px-3 py-2.5">Refunds</th>
                              <th className="px-3 py-2.5">Net Sales</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border">
                            {sales.series.map((row) => (
                              <tr key={row.period}>
                                <td className="px-3 py-2.5 font-medium text-fg">
                                  {row.period}
                                </td>
                                <td className="px-3 py-2.5 text-fg-secondary">
                                  {row.order_count} ({row.paid_order_count})
                                </td>
                                <td className="px-3 py-2.5 text-fg">
                                  {formatCurrency(row.gross_sales, sales.currency)}
                                </td>
                                <td className="px-3 py-2.5 text-fg-secondary">
                                  {formatCurrency(row.refunded_amount, sales.currency)} ({row.refund_count})
                                </td>
                                <td className="px-3 py-2.5 font-semibold text-accent-text">
                                  {formatCurrency(row.net_sales, sales.currency)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}
            </>
          )}
        </div>
      )}

      {canOrders && orderAnalytics && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShoppingBag className="h-4 w-4 text-primary" aria-hidden="true" />
              Order &amp; Delivery Status Distribution
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <div>
              <p className="mb-2 text-xs font-semibold text-fg-muted uppercase">
                Sub-Order Statuses
              </p>
              <div className="flex flex-wrap gap-2">
                {Object.entries(orderAnalytics.order_status_distribution || {}).map(
                  ([k, count]) => (
                    <Badge key={k} variant="outline">
                      {formatStatusLabel(k)}: {count}
                    </Badge>
                  ),
                )}
              </div>
            </div>
            <div>
              <p className="mb-2 text-xs font-semibold text-fg-muted uppercase">
                Shipment Statuses
              </p>
              <div className="flex flex-wrap gap-2">
                {Object.entries(orderAnalytics.delivery_status_distribution || {}).map(
                  ([k, count]) => (
                    <Badge key={k} variant="accent">
                      {formatStatusLabel(k)}: {count}
                    </Badge>
                  ),
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {canProducts && productAnalytics && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Package className="h-4 w-4 text-primary" aria-hidden="true" />
              Best-Selling Offers &amp; SKUs
            </CardTitle>
          </CardHeader>
          <CardContent>
            {(productAnalytics.best_selling_items || []).length === 0 ? (
              <p className="text-sm text-fg-muted">
                No paid non-cancelled order items recorded in this range.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-surface text-fg-muted uppercase">
                    <tr>
                      <th className="px-3 py-2.5">Product</th>
                      <th className="px-3 py-2.5">SKU</th>
                      <th className="px-3 py-2.5">Units Sold</th>
                      <th className="px-3 py-2.5">Refunded</th>
                      <th className="px-3 py-2.5">Gross Revenue</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {productAnalytics.best_selling_items.map((item) => (
                      <tr key={item.vendor_sku}>
                        <td className="px-3 py-2.5 font-medium text-fg">
                          {item.product_title}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-fg-secondary">
                          {item.vendor_sku}
                        </td>
                        <td className="px-3 py-2.5 text-fg">{item.units_sold}</td>
                        <td className="px-3 py-2.5 text-fg-muted">
                          {item.refunded_units}
                        </td>
                        <td className="px-3 py-2.5 font-semibold text-fg">
                          {formatCurrency(item.gross_revenue, productAnalytics.currency)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
