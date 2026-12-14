"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, RotateCcw, ShoppingBag } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Checkbox } from "@/components/ui/Checkbox";
import { Dialog } from "@/components/ui/Dialog";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { Textarea } from "@/components/ui/Textarea";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatDateTime, formatStatusLabel } from "@/lib/utils";
import {
  decideVendorReturn,
  fetchVendorOrders,
  fetchVendorReturns,
  receiveVendorReturn,
} from "@/lib/vendorApi";

function statusBadgeVariant(status) {
  if (status === "delivered" || status === "approved" || status === "received") return "success";
  if (status === "cancelled" || status === "rejected" || status === "failed") return "danger";
  if (status === "shipped" || status === "partially_shipped" || status === "processing") {
    return "info";
  }
  return "warning";
}

/**
 * Vendor orders and return-request workbench (`/vendor/orders`).
 */
export function VendorOrdersView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { activeVendorId, hasVendorPermission } = useAuth();
  const canManageOrders =
    hasVendorPermission("vendor.orders.manage") ||
    hasVendorPermission("vendor.orders.view");
  const canManageReturns = hasVendorPermission("vendor.returns.manage");

  const [tab, setTab] = useState(canManageOrders ? "orders" : "returns");
  const [searchText, setSearchText] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [paymentFilter, setPaymentFilter] = useState("");
  const [sortBy, setSortBy] = useState("-created_at");
  const [page, setPage] = useState(1);

  const [returnStatus, setReturnStatus] = useState("");
  const [returnAction, setReturnAction] = useState(null); // { mode: "decide" | "receive", item }
  const [decision, setDecision] = useState("approve");
  const [decisionNote, setDecisionNote] = useState("");
  const [restockFlag, setRestockFlag] = useState(true);

  const ordersQuery = useQuery({
    queryKey: [
      ...queryKeys.vendor(activeVendorId),
      "orders",
      { searchText, statusFilter, paymentFilter, sortBy, page },
    ],
    queryFn: ({ signal }) =>
      fetchVendorOrders(
        activeVendorId,
        {
          q: searchText.trim() || undefined,
          status: statusFilter || undefined,
          payment_status: paymentFilter || undefined,
          sort: sortBy,
          page,
        },
        { signal },
      ),
    enabled: Boolean(activeVendorId && tab === "orders" && canManageOrders),
  });

  const returnsQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "returns", { returnStatus }],
    queryFn: ({ signal }) =>
      fetchVendorReturns(
        activeVendorId,
        { status: returnStatus || undefined },
        { signal },
      ),
    enabled: Boolean(activeVendorId && tab === "returns" && canManageReturns),
  });

  const returnMutation = useMutation({
    mutationFn: () => {
      if (returnAction.mode === "decide") {
        return decideVendorReturn(activeVendorId, returnAction.item.public_id, {
          decision,
          note: decisionNote.trim(),
          restock_on_receive: restockFlag,
        });
      }
      return receiveVendorReturn(activeVendorId, returnAction.item.public_id, {
        note: decisionNote.trim(),
        restock: restockFlag,
      });
    },
    onSuccess: () => {
      setReturnAction(null);
      setDecisionNote("");
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Return request updated" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Return action failed",
        description: getErrorMessage(err),
      });
    },
  });

  const orders = Array.isArray(ordersQuery.data?.results) ? ordersQuery.data.results : [];
  const returns = Array.isArray(returnsQuery.data?.results)
    ? returnsQuery.data.results
    : Array.isArray(returnsQuery.data)
      ? returnsQuery.data
      : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Fulfilment Operations"
        title="Vendor Orders & Returns"
        description="Process sub-orders, dispatch shipments, record tracking events, and manage customer returns."
        actions={
          <div className="flex gap-2">
            {canManageOrders ? (
              <Button
                size="sm"
                variant={tab === "orders" ? "primary" : "outline"}
                onClick={() => setTab("orders")}
              >
                <ShoppingBag className="h-4 w-4" aria-hidden="true" />
                Sub-Orders
              </Button>
            ) : null}
            {canManageReturns ? (
              <Button
                size="sm"
                variant={tab === "returns" ? "primary" : "outline"}
                onClick={() => setTab("returns")}
              >
                <RotateCcw className="h-4 w-4" aria-hidden="true" />
                Returns
              </Button>
            ) : null}
          </div>
        }
      />

      {tab === "orders" ? (
        <>
          <Card>
            <CardContent className="grid gap-3 py-4 sm:grid-cols-4">
              <Input
                value={searchText}
                onChange={(e) => {
                  setSearchText(e.target.value);
                  setPage(1);
                }}
                placeholder="Order #, sub-order #, or SKU..."
                aria-label="Search sub-orders"
              />
              <Select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                aria-label="Filter by order status"
              >
                <option value="">All order statuses</option>
                <option value="pending_payment">Pending Payment</option>
                <option value="confirmed">Confirmed</option>
                <option value="processing">Processing</option>
                <option value="packed">Packed</option>
                <option value="shipped">Shipped</option>
                <option value="delivered">Delivered</option>
                <option value="cancelled">Cancelled</option>
              </Select>
              <Select
                value={paymentFilter}
                onChange={(e) => {
                  setPaymentFilter(e.target.value);
                  setPage(1);
                }}
                aria-label="Filter by payment status"
              >
                <option value="">All payment statuses</option>
                <option value="paid">Paid</option>
                <option value="pending">Pending</option>
                <option value="failed">Failed</option>
                <option value="refunded">Refunded</option>
              </Select>
              <Select
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value);
                  setPage(1);
                }}
                aria-label="Sort sub-orders"
              >
                <option value="-created_at">Newest first</option>
                <option value="created_at">Oldest first</option>
                <option value="-total_amount">Highest total</option>
              </Select>
            </CardContent>
          </Card>

          {ordersQuery.isLoading ? (
            <PageLoadingState label="Loading vendor sub-orders..." />
          ) : ordersQuery.isError ? (
            <ErrorState
              title="Unable to load orders"
              message={getErrorMessage(ordersQuery.error)}
              onRetry={() => ordersQuery.refetch()}
            />
          ) : orders.length === 0 ? (
            <EmptyState
              title="No matching vendor sub-orders"
              description="Customer orders assigned to your vendor organization will appear here."
            />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>
                  Sub-Orders ({ordersQuery.data?.count ?? orders.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto p-0">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                    <tr>
                      <th className="px-4 py-3">Sub-Order #</th>
                      <th className="px-4 py-3">Parent Order #</th>
                      <th className="px-4 py-3">Date</th>
                      <th className="px-4 py-3">Payment</th>
                      <th className="px-4 py-3">Fulfilment</th>
                      <th className="px-4 py-3">Total</th>
                      <th className="px-4 py-3 text-right">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {orders.map((vo) => (
                      <tr key={vo.public_id} className="hover:bg-surface-subtle/50">
                        <td className="px-4 py-3 font-mono text-xs font-semibold text-fg">
                          {vo.sub_order_number}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-fg-muted">
                          {vo.parent_order_number}
                        </td>
                        <td className="px-4 py-3 text-xs text-fg-muted">
                          {formatDateTime(vo.created_at)}
                        </td>
                        <td className="px-4 py-3">
                          <Badge
                            variant={vo.payment_status === "paid" ? "success" : "warning"}
                          >
                            {formatStatusLabel(vo.payment_status)}
                          </Badge>
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={statusBadgeVariant(vo.status)}>
                            {formatStatusLabel(vo.status)}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 font-medium text-fg">
                          {formatCurrency(vo.total_amount)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Link
                            href={`/vendor/orders/${vo.public_id}`}
                            className={buttonVariants({ size: "xs", variant: "outline" })}
                          >
                            Manage
                            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </>
      ) : null}

      {tab === "returns" ? (
        <div className="space-y-4">
          <div className="flex justify-end">
            <Select
              value={returnStatus}
              onChange={(e) => setReturnStatus(e.target.value)}
              className="w-56"
              aria-label="Filter returns by status"
            >
              <option value="">All return statuses</option>
              <option value="requested">Requested</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
              <option value="received">Received</option>
              <option value="refunded">Refunded</option>
            </Select>
          </div>

          {returnsQuery.isLoading ? (
            <PageLoadingState label="Loading vendor return requests..." />
          ) : returnsQuery.isError ? (
            <ErrorState
              title="Unable to load returns"
              message={getErrorMessage(returnsQuery.error)}
              onRetry={() => returnsQuery.refetch()}
            />
          ) : returns.length === 0 ? (
            <EmptyState
              title="No return requests"
              description="Customer return requests against your sub-orders will appear here."
            />
          ) : (
            <div className="space-y-3">
              {returns.map((ret) => (
                <Card key={ret.public_id}>
                  <CardContent className="flex flex-wrap items-start justify-between gap-4 py-4">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-sm font-semibold text-fg">
                          {ret.return_number}
                        </span>
                        <Badge variant={statusBadgeVariant(ret.status)}>
                          {formatStatusLabel(ret.status)}
                        </Badge>
                      </div>
                      <p className="text-xs text-fg-muted">
                        Sub-Order: {ret.sub_order_number} · Reason: {ret.reason}
                      </p>
                      {ret.description ? (
                        <p className="text-xs text-fg-muted">{ret.description}</p>
                      ) : null}
                    </div>
                    {canManageReturns ? (
                      <div className="flex gap-2">
                        {ret.status === "requested" ? (
                          <Button
                            size="xs"
                            variant="primary"
                            onClick={() => {
                              setReturnAction({ mode: "decide", item: ret });
                              setDecision("approve");
                              setDecisionNote("");
                              setRestockFlag(true);
                            }}
                          >
                            Decide Return
                          </Button>
                        ) : null}
                        {ret.status === "approved" ? (
                          <Button
                            size="xs"
                            variant="outline"
                            onClick={() => {
                              setReturnAction({ mode: "receive", item: ret });
                              setDecisionNote("");
                              setRestockFlag(Boolean(ret.restock_on_receive));
                            }}
                          >
                            Confirm Receipt
                          </Button>
                        ) : null}
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      ) : null}

      <Dialog
        open={Boolean(returnAction)}
        onClose={() => setReturnAction(null)}
        title={
          returnAction?.mode === "decide"
            ? `Review Return · ${returnAction?.item?.return_number}`
            : `Mark Return Received · ${returnAction?.item?.return_number}`
        }
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setReturnAction(null)}>
              Cancel
            </Button>
            <Button
              loading={returnMutation.isPending}
              onClick={() => returnMutation.mutate()}
            >
              Confirm
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          {returnAction?.mode === "decide" ? (
            <FormField label="Decision" htmlFor="ret-decision">
              <Select
                id="ret-decision"
                value={decision}
                onChange={(e) => setDecision(e.target.value)}
              >
                <option value="approve">Approve Return</option>
                <option value="reject">Reject Return</option>
              </Select>
            </FormField>
          ) : null}
          <FormField label="Note" htmlFor="ret-note">
            <Textarea
              id="ret-note"
              rows={3}
              value={decisionNote}
              onChange={(e) => setDecisionNote(e.target.value)}
            />
          </FormField>
          <Checkbox
            id="ret-restock"
            label={
              returnAction?.mode === "decide"
                ? "Restock returned items once received"
                : "Restock items into available inventory now"
            }
            checked={restockFlag}
            onChange={(e) => setRestockFlag(e.target.checked)}
          />
        </div>
      </Dialog>
    </div>
  );
}
