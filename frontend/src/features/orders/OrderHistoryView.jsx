"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Package } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { Label } from "@/components/ui/Label";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { fetchOrders } from "@/lib/orderApi";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatDateTime, formatStatusLabel } from "@/lib/utils";

const ORDER_STATUS_FILTERS = [
  "",
  "pending_confirmation",
  "confirmed",
  "processing",
  "partially_shipped",
  "shipped",
  "partially_delivered",
  "delivered",
  "cancelled",
  "return_requested",
  "returned",
  "refunded",
];

function statusBadgeVariant(statusValue) {
  if (statusValue === "delivered" || statusValue === "succeeded") return "success";
  if (statusValue === "cancelled" || statusValue === "failed") return "danger";
  if (statusValue === "pending_confirmation" || statusValue === "pending") return "warning";
  return "primary";
}

/**
 * Authenticated customer parent order history list (`/orders`).
 */
export function OrderHistoryView() {
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);

  const ordersQuery = useQuery({
    queryKey: [...queryKeys.orders, "list", { statusFilter, page }],
    queryFn: ({ signal }) =>
      fetchOrders({ status: statusFilter || undefined, page, signal }),
  });

  const orders = Array.isArray(ordersQuery.data?.results)
    ? ordersQuery.data.results
    : [];
  const hasPrev = Boolean(ordersQuery.data?.previous);
  const hasNext = Boolean(ordersQuery.data?.next);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Customer Orders"
        title="My Orders"
        description="Track parent orders, multi-vendor sub-orders, shipments, cancellations, and returns."
        actions={
          <div className="flex items-center gap-2">
            <Label htmlFor="orders-status-filter" className="sr-only">
              Filter by status
            </Label>
            <Select
              id="orders-status-filter"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="w-52"
            >
              <option value="">All Order Statuses</option>
              {ORDER_STATUS_FILTERS.filter(Boolean).map((st) => (
                <option key={st} value={st}>
                  {formatStatusLabel(st)}
                </option>
              ))}
            </Select>
          </div>
        }
      />

      {ordersQuery.isPending ? (
        <PageLoadingState label="Loading your orders..." />
      ) : ordersQuery.error ? (
        <ErrorState
          title="Could not load orders"
          error={ordersQuery.error}
          onRetry={() => ordersQuery.refetch()}
        />
      ) : orders.length === 0 ? (
        <EmptyState
          icon={Package}
          title="No orders found"
          description={
            statusFilter
              ? "No orders matched the selected status filter."
              : "You have not placed any orders yet."
          }
          action={
            <Link
              href="/products"
              className={buttonVariants({ variant: "primary" })}
            >
              Start Shopping
            </Link>
          }
        />
      ) : (
        <div className="space-y-4">
          {orders.map((order) => (
            <Card key={order.public_id} className="hover:border-primary/45">
              <CardContent className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/orders/${order.public_id}`}
                      className="text-base font-bold text-fg hover:text-primary"
                    >
                      {order.order_number}
                    </Link>
                    <Badge variant={statusBadgeVariant(order.status)}>
                      {formatStatusLabel(order.status)}
                    </Badge>
                    <Badge variant={statusBadgeVariant(order.payment_status)}>
                      Payment: {formatStatusLabel(order.payment_status)}
                    </Badge>
                  </div>
                  <p className="text-xs text-fg-muted">
                    Placed {formatDateTime(order.created_at)} &middot;{" "}
                    {order.vendor_orders?.length || 0}{" "}
                    {order.vendor_orders?.length === 1 ? "vendor shipment" : "vendor shipments"}
                  </p>
                </div>

                <div className="flex items-center justify-between gap-4 sm:justify-end">
                  <div className="text-left sm:text-right">
                    <p className="text-xs text-fg-muted">Total</p>
                    <p className="text-base font-bold text-fg">
                      {formatCurrency(order.total_amount, order.currency)}
                    </p>
                  </div>
                  <Link
                    href={`/orders/${order.public_id}`}
                    className={buttonVariants({ variant: "outline", size: "sm" })}
                  >
                    View Details
                  </Link>
                </div>
              </CardContent>
            </Card>
          ))}

          {(hasPrev || hasNext) && (
            <div className="flex items-center justify-between pt-2">
              <Button
                variant="outline"
                size="sm"
                disabled={!hasPrev}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </Button>
              <span className="text-xs text-fg-secondary">Page {page}</span>
              <Button
                variant="outline"
                size="sm"
                disabled={!hasNext}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
