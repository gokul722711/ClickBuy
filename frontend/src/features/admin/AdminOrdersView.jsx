"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CreditCard, Eye, RotateCcw, ShoppingBag, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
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
import {
  cancelAdminVendorOrder,
  createAdminRefund,
  decideAdminReturn,
  fetchAdminOrderDetail,
  fetchAdminOrders,
  fetchAdminRefunds,
  fetchAdminReturns,
} from "@/lib/adminApi";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatDateTime, formatStatusLabel } from "@/lib/utils";

function badgeForStatus(status) {
  if (status === "delivered" || status === "succeeded" || status === "approved") {
    return "success";
  }
  if (status === "cancelled" || status === "rejected" || status === "failed") {
    return "danger";
  }
  if (status === "shipped" || status === "processing") return "info";
  return "warning";
}

/**
 * Super Admin orders, returns override, and simulated refunds console (`/superadmin/orders`).
 */
export function AdminOrdersView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { hasAdminPermission } = useAuth();
  const canManageOrders = hasAdminPermission("platform.orders.manage");
  const canViewFinance = hasAdminPermission("platform.finance.view");
  const canManageRefunds = hasAdminPermission("platform.finance.refunds");

  const [tab, setTab] = useState("orders");
  const [searchText, setSearchText] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [paymentFilter, setPaymentFilter] = useState("");
  const [page, setPage] = useState(1);

  const [detailOrderUuid, setDetailOrderUuid] = useState(null);

  const [cancelVo, setCancelVo] = useState(null);
  const [cancelReason, setCancelReason] = useState("");

  const [refundVo, setRefundVo] = useState(null);
  const [refundForm, setRefundForm] = useState({
    amount: "",
    reason: "",
    simulate_outcome: "succeed",
  });

  const [returnTarget, setReturnTarget] = useState(null);
  const [returnDecision, setReturnDecision] = useState("approve");
  const [returnNote, setReturnNote] = useState("");
  const [returnRestock, setReturnRestock] = useState(true);

  const ordersQuery = useQuery({
    queryKey: [
      ...queryKeys.admin,
      "orders",
      { searchText, statusFilter, paymentFilter, page },
    ],
    queryFn: ({ signal }) =>
      fetchAdminOrders(
        {
          q: searchText.trim() || undefined,
          status: statusFilter || undefined,
          payment_status: paymentFilter || undefined,
          page,
        },
        { signal },
      ),
    enabled: tab === "orders",
  });

  const orderDetailQuery = useQuery({
    queryKey: [...queryKeys.admin, "order-detail", detailOrderUuid],
    queryFn: ({ signal }) => fetchAdminOrderDetail(detailOrderUuid, { signal }),
    enabled: Boolean(detailOrderUuid),
  });

  const returnsQuery = useQuery({
    queryKey: [...queryKeys.admin, "returns"],
    queryFn: ({ signal }) => fetchAdminReturns({}, { signal }),
    enabled: tab === "returns",
  });

  const refundsQuery = useQuery({
    queryKey: [...queryKeys.admin, "refunds"],
    queryFn: ({ signal }) => fetchAdminRefunds({}, { signal }),
    enabled: tab === "refunds" && canViewFinance,
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelAdminVendorOrder(cancelVo.public_id, cancelReason.trim()),
    onSuccess: () => {
      setCancelVo(null);
      setCancelReason("");
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Sub-order cancelled" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Cancellation blocked",
        description: getErrorMessage(err),
      });
    },
  });

  const refundMutation = useMutation({
    mutationFn: () =>
      createAdminRefund(refundVo.public_id, {
        idempotency_key: `admin-refund-${refundVo.public_id}-${Date.now()}`,
        amount: refundForm.amount,
        reason: refundForm.reason.trim(),
        simulate_outcome: refundForm.simulate_outcome,
      }),
    onSuccess: () => {
      setRefundVo(null);
      setRefundForm({ amount: "", reason: "", simulate_outcome: "succeed" });
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Simulated refund recorded" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Refund failed",
        description: getErrorMessage(err),
      });
    },
  });

  const returnMutation = useMutation({
    mutationFn: () =>
      decideAdminReturn(returnTarget.public_id, {
        decision: returnDecision,
        note: returnNote.trim(),
        restock_on_receive: returnRestock,
      }),
    onSuccess: () => {
      setReturnTarget(null);
      setReturnNote("");
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Return decision saved" });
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
  const returns = Array.isArray(returnsQuery.data?.results) ? returnsQuery.data.results : [];
  const refunds = Array.isArray(refundsQuery.data?.results) ? refundsQuery.data.results : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Order Oversight"
        title="Orders, Returns & Simulated Refunds"
        description="Inspect multi-vendor parent orders and sub-orders, handle cancellations, override returns, and issue simulated refunds."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant={tab === "orders" ? "primary" : "outline"}
              onClick={() => setTab("orders")}
            >
              <ShoppingBag className="h-4 w-4" aria-hidden="true" />
              Orders
            </Button>
            <Button
              size="sm"
              variant={tab === "returns" ? "primary" : "outline"}
              onClick={() => setTab("returns")}
            >
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
              Returns
            </Button>
            {canViewFinance ? (
              <Button
                size="sm"
                variant={tab === "refunds" ? "primary" : "outline"}
                onClick={() => setTab("refunds")}
              >
                <CreditCard className="h-4 w-4" aria-hidden="true" />
                Refunds
              </Button>
            ) : null}
          </div>
        }
      />

      {tab === "orders" ? (
        <>
          <Card>
            <CardContent className="grid gap-3 py-4 sm:grid-cols-3">
              <Input
                value={searchText}
                onChange={(e) => {
                  setSearchText(e.target.value);
                  setPage(1);
                }}
                placeholder="Order #, sub-order #, or customer email..."
                aria-label="Search platform orders"
              />
              <Select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                aria-label="Filter orders by status"
              >
                <option value="">All order statuses</option>
                <option value="pending_payment">Pending Payment</option>
                <option value="confirmed">Confirmed</option>
                <option value="processing">Processing</option>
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
                aria-label="Filter orders by payment status"
              >
                <option value="">All payment statuses</option>
                <option value="succeeded">Succeeded / Paid</option>
                <option value="pending">Pending</option>
                <option value="failed">Failed</option>
                <option value="refunded">Refunded</option>
              </Select>
            </CardContent>
          </Card>

          {ordersQuery.isLoading ? (
            <PageLoadingState label="Loading platform orders..." />
          ) : ordersQuery.isError ? (
            <ErrorState
              title="Unable to load orders"
              message={getErrorMessage(ordersQuery.error)}
            />
          ) : orders.length === 0 ? (
            <EmptyState title="No platform orders found" />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>
                  Parent Orders ({ordersQuery.data?.count ?? orders.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto p-0">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                    <tr>
                      <th className="px-4 py-3">Order #</th>
                      <th className="px-4 py-3">Date</th>
                      <th className="px-4 py-3">Payment</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Total</th>
                      <th className="px-4 py-3 text-right">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {orders.map((ord) => (
                      <tr key={ord.public_id}>
                        <td className="px-4 py-3 font-mono text-xs font-semibold text-fg">
                          {ord.order_number}
                        </td>
                        <td className="px-4 py-3 text-xs text-fg-muted">
                          {formatDateTime(ord.created_at)}
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={badgeForStatus(ord.payment_status)}>
                            {formatStatusLabel(ord.payment_status)}
                          </Badge>
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={badgeForStatus(ord.status)}>
                            {formatStatusLabel(ord.status)}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 font-medium">
                          {formatCurrency(ord.total_amount, ord.currency)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Button
                            size="xs"
                            variant="outline"
                            onClick={() => setDetailOrderUuid(ord.public_id)}
                          >
                            <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                            Inspect
                          </Button>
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
        returnsQuery.isLoading ? (
          <PageLoadingState label="Loading returns..." />
        ) : returnsQuery.isError ? (
          <ErrorState
            title="Unable to load returns"
            message={getErrorMessage(returnsQuery.error)}
          />
        ) : returns.length === 0 ? (
          <EmptyState title="No return requests found" />
        ) : (
          <div className="space-y-3">
            {returns.map((r) => (
              <Card key={r.public_id}>
                <CardContent className="flex flex-wrap items-center justify-between gap-3 py-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-semibold">
                        {r.return_number}
                      </span>
                      <Badge variant={badgeForStatus(r.status)}>
                        {formatStatusLabel(r.status)}
                      </Badge>
                    </div>
                    <p className="text-xs text-fg-muted">
                      Sub-Order: {r.sub_order_number} · Reason: {r.reason}
                    </p>
                  </div>
                  {canManageOrders && r.status === "requested" ? (
                    <Button
                      size="xs"
                      onClick={() => {
                        setReturnTarget(r);
                        setReturnDecision("approve");
                        setReturnNote("");
                        setReturnRestock(true);
                      }}
                    >
                      Decide Return
                    </Button>
                  ) : null}
                </CardContent>
              </Card>
            ))}
          </div>
        )
      ) : null}

      {tab === "refunds" && canViewFinance ? (
        refundsQuery.isLoading ? (
          <PageLoadingState label="Loading refund records..." />
        ) : refundsQuery.isError ? (
          <ErrorState
            title="Unable to load refunds"
            message={getErrorMessage(refundsQuery.error)}
          />
        ) : refunds.length === 0 ? (
          <EmptyState title="No simulated refunds issued yet" />
        ) : (
          <Card>
            <CardContent className="overflow-x-auto p-0">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                  <tr>
                    <th className="px-4 py-3">Order / Sub-Order</th>
                    <th className="px-4 py-3">Amount</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Transaction Ref</th>
                    <th className="px-4 py-3">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {refunds.map((rf) => (
                    <tr key={rf.public_id}>
                      <td className="px-4 py-3 font-mono text-xs">
                        {rf.order_number} / {rf.sub_order_number}
                      </td>
                      <td className="px-4 py-3 font-medium">
                        {formatCurrency(rf.amount, rf.currency)}
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={badgeForStatus(rf.status)}>
                          {formatStatusLabel(rf.status)}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-fg-muted">
                        {rf.transaction_reference || "—"}
                      </td>
                      <td className="px-4 py-3 text-xs">{rf.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        )
      ) : null}

      {/* Parent Order Detail Modal (Sub-orders + Cancel + Refund) */}
      <Dialog
        open={Boolean(detailOrderUuid)}
        onClose={() => setDetailOrderUuid(null)}
        title="Parent Order Inspection"
        className="max-w-3xl"
      >
        {orderDetailQuery.isLoading ? (
          <PageLoadingState label="Loading order breakdown..." />
        ) : orderDetailQuery.data ? (
          <div className="max-h-[70vh] space-y-4 overflow-y-auto text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
              <div>
                <div className="font-mono font-semibold text-fg">
                  {orderDetailQuery.data.order_number}
                </div>
                <div className="text-xs text-fg-muted">
                  Total: {formatCurrency(orderDetailQuery.data.total_amount)} · Payment:{" "}
                  {formatStatusLabel(orderDetailQuery.data.payment_status)}
                </div>
              </div>
              <Badge variant={badgeForStatus(orderDetailQuery.data.status)}>
                {formatStatusLabel(orderDetailQuery.data.status)}
              </Badge>
            </div>
            {(orderDetailQuery.data.vendor_orders || []).map((vo) => (
              <div key={vo.public_id} className="space-y-2 rounded border border-border p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-mono text-xs font-semibold">
                      {vo.sub_order_number}
                    </span>{" "}
                    · <span className="text-xs text-fg-muted">{vo.vendor_name_snapshot}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={badgeForStatus(vo.status)}>
                      {formatStatusLabel(vo.status)}
                    </Badge>
                    {canManageOrders &&
                    ["pending_payment", "confirmed", "processing", "packed"].includes(
                      vo.status,
                    ) ? (
                      <Button
                        size="xs"
                        variant="danger"
                        onClick={() => {
                          setCancelVo(vo);
                          setCancelReason("");
                        }}
                      >
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        Cancel Sub-Order
                      </Button>
                    ) : null}
                    {canManageRefunds && orderDetailQuery.data.payment_status === "succeeded" ? (
                      <Button
                        size="xs"
                        variant="outline"
                        onClick={() => {
                          setRefundVo(vo);
                          setRefundForm({
                            amount: vo.total_amount || "",
                            reason: "",
                            simulate_outcome: "succeed",
                          });
                        }}
                      >
                        Issue Refund
                      </Button>
                    ) : null}
                  </div>
                </div>
                <div className="text-xs text-fg-muted">
                  Total: {formatCurrency(vo.total_amount)} · Refunded:{" "}
                  {formatCurrency(vo.refunded_amount)}
                </div>
              </div>
            ))}
          </div>
        ) : null}
      </Dialog>

      {/* Cancel Sub-order Dialog */}
      <Dialog
        open={Boolean(cancelVo)}
        onClose={() => setCancelVo(null)}
        title={`Admin Cancel · ${cancelVo?.sub_order_number || ""}`}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setCancelVo(null)}>
              Back
            </Button>
            <Button
              variant="danger"
              loading={cancelMutation.isPending}
              onClick={() => cancelMutation.mutate()}
            >
              Confirm Cancel
            </Button>
          </div>
        }
      >
        <FormField label="Cancellation Reason" htmlFor="adm-cancel-reason" required>
          <Textarea
            id="adm-cancel-reason"
            rows={3}
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
          />
        </FormField>
      </Dialog>

      {/* Simulated Refund Dialog */}
      <Dialog
        open={Boolean(refundVo)}
        onClose={() => setRefundVo(null)}
        title={`Simulated Refund · ${refundVo?.sub_order_number || ""}`}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setRefundVo(null)}>
              Cancel
            </Button>
            <Button
              loading={refundMutation.isPending}
              onClick={() => refundMutation.mutate()}
            >
              Process Simulated Refund
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Refund Amount (INR)" htmlFor="rf-amt" required>
            <Input
              id="rf-amt"
              type="number"
              min="0.01"
              step="0.01"
              value={refundForm.amount}
              onChange={(e) =>
                setRefundForm((f) => ({ ...f, amount: e.target.value }))
              }
            />
          </FormField>
          <FormField label="Simulated Outcome" htmlFor="rf-out">
            <Select
              id="rf-out"
              value={refundForm.simulate_outcome}
              onChange={(e) =>
                setRefundForm((f) => ({ ...f, simulate_outcome: e.target.value }))
              }
            >
              <option value="succeed">Succeed</option>
              <option value="fail">Simulate Failure</option>
            </Select>
          </FormField>
          <FormField label="Reason" htmlFor="rf-reason" required>
            <Textarea
              id="rf-reason"
              rows={2}
              value={refundForm.reason}
              onChange={(e) =>
                setRefundForm((f) => ({ ...f, reason: e.target.value }))
              }
            />
          </FormField>
        </div>
      </Dialog>

      {/* Return Override Decision Dialog */}
      <Dialog
        open={Boolean(returnTarget)}
        onClose={() => setReturnTarget(null)}
        title={`Decide Return · ${returnTarget?.return_number || ""}`}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setReturnTarget(null)}>
              Cancel
            </Button>
            <Button
              loading={returnMutation.isPending}
              onClick={() => returnMutation.mutate()}
            >
              Submit Decision
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Decision" htmlFor="adm-ret-dec">
            <Select
              id="adm-ret-dec"
              value={returnDecision}
              onChange={(e) => setReturnDecision(e.target.value)}
            >
              <option value="approve">Approve</option>
              <option value="reject">Reject</option>
            </Select>
          </FormField>
          <FormField label="Note" htmlFor="adm-ret-note">
            <Textarea
              id="adm-ret-note"
              rows={2}
              value={returnNote}
              onChange={(e) => setReturnNote(e.target.value)}
            />
          </FormField>
          <Checkbox
            id="adm-ret-restock"
            label="Restock items when received"
            checked={returnRestock}
            onChange={(e) => setReturnRestock(e.target.checked)}
          />
        </div>
      </Dialog>
    </div>
  );
}
