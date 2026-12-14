"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  CreditCard,
  RotateCcw,
  Store,
  Truck,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Dialog } from "@/components/ui/Dialog";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { Textarea } from "@/components/ui/Textarea";
import { useToast } from "@/components/ui/ToastProvider";
import { getErrorMessage } from "@/lib/apiClient";
import {
  cancelCustomerOrder,
  cancelVendorSubOrder,
  createReturnRequest,
  fetchOrderDetail,
  fetchOrderShipments,
  fetchReturns,
  retryOrderPayment,
} from "@/lib/orderApi";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatDateTime, formatStatusLabel } from "@/lib/utils";

const PRE_DISPATCH_VO_STATUSES = new Set([
  "pending_confirmation",
  "confirmed",
  "processing",
  "packed",
]);

function badgeVariantForStatus(status) {
  if (
    status === "delivered" ||
    status === "succeeded" ||
    status === "approved" ||
    status === "received"
  ) {
    return "success";
  }
  if (status === "cancelled" || status === "failed" || status === "rejected") {
    return "danger";
  }
  if (
    status === "pending_confirmation" ||
    status === "pending" ||
    status === "requested"
  ) {
    return "warning";
  }
  return "primary";
}

function CancelOrderDialog({ target, onClose, onConfirm, isPending }) {
  const [reason, setReason] = useState("");
  const [errorMsg, setErrorMsg] = useState(null);

  function handleSubmit(e) {
    e.preventDefault();
    const cleaned = reason.trim();
    if (!cleaned) {
      setErrorMsg("Please enter a cancellation reason.");
      return;
    }
    setErrorMsg(null);
    onConfirm(cleaned);
  }

  return (
    <Dialog
      open={Boolean(target)}
      onClose={onClose}
      title={
        target?.type === "parent"
          ? `Cancel order ${target?.label}?`
          : `Cancel vendor sub-order ${target?.label}?`
      }
      description="Pre-dispatch cancellations release reserved inventory automatically."
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <FormField
          id="cancel-reason-input"
          label="Cancellation reason"
          required
          error={errorMsg}
        >
          {({ id, invalid, "aria-describedby": describedBy }) => (
            <Textarea
              id={id}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Explain why you are cancelling..."
              invalid={invalid}
              aria-describedby={describedBy}
            />
          )}
        </FormField>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Keep Order
          </Button>
          <Button type="submit" variant="danger" isLoading={isPending}>
            Confirm Cancellation
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function ReturnRequestDialog({ vendorOrder, onClose, onSubmitted }) {
  const { toast } = useToast();
  const [reason, setReason] = useState("");
  const [description, setDescription] = useState("");
  const [quantities, setQuantities] = useState(() => {
    const init = {};
    for (const item of vendorOrder?.items || []) {
      const remaining = Math.max(0, Number(item.quantity) - Number(item.refunded_quantity || 0));
      if (remaining > 0) init[item.public_id] = remaining;
    }
    return init;
  });
  const [errorMsg, setErrorMsg] = useState(null);

  const mutation = useMutation({
    mutationFn: (payload) => createReturnRequest(vendorOrder.public_id, payload),
    onSuccess: () => {
      toast({ variant: "success", title: "Return request submitted" });
      onSubmitted();
      onClose();
    },
    onError: (err) => setErrorMsg(getErrorMessage(err)),
  });

  function handleSubmit(e) {
    e.preventDefault();
    const cleanedReason = reason.trim();
    if (!cleanedReason) {
      setErrorMsg("Return reason is required.");
      return;
    }
    const items = Object.entries(quantities)
      .map(([order_item_public_id, qty]) => ({
        order_item_public_id,
        quantity: Number(qty || 0),
      }))
      .filter((entry) => entry.quantity > 0);
    if (items.length === 0) {
      setErrorMsg("Select at least 1 item quantity to return.");
      return;
    }
    setErrorMsg(null);
    mutation.mutate({
      reason: cleanedReason,
      description: description.trim(),
      items,
    });
  }

  return (
    <Dialog
      open={Boolean(vendorOrder)}
      onClose={onClose}
      title={`Request Return · ${vendorOrder?.sub_order_number}`}
      description="Select item quantities to return from this delivered vendor shipment."
      className="max-w-xl"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {errorMsg && (
          <p role="alert" className="text-xs font-medium text-danger">
            {errorMsg}
          </p>
        )}

        <div className="space-y-2 rounded-md border border-border bg-surface p-3">
          {(vendorOrder?.items || []).map((item) => {
            const remaining = Math.max(
              0,
              Number(item.quantity) - Number(item.refunded_quantity || 0),
            );
            if (remaining <= 0) return null;
            return (
              <div
                key={item.public_id}
                className="flex items-center justify-between gap-3 text-sm"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-fg">
                    {item.product_title_snapshot}
                  </p>
                  <p className="text-xs text-fg-muted">
                    Max returnable: {remaining}
                  </p>
                </div>
                <Input
                  type="number"
                  min={0}
                  max={remaining}
                  aria-label={`Return quantity for ${item.product_title_snapshot}`}
                  value={quantities[item.public_id] ?? 0}
                  onChange={(e) =>
                    setQuantities((prev) => ({
                      ...prev,
                      [item.public_id]: Math.min(
                        remaining,
                        Math.max(0, Number(e.target.value || 0)),
                      ),
                    }))
                  }
                  className="w-20"
                />
              </div>
            );
          })}
        </div>

        <FormField id="ret-reason" label="Return reason" required>
          {({ id }) => (
            <Input
              id={id}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Defective unit, wrong size"
            />
          )}
        </FormField>

        <FormField id="ret-desc" label="Additional details">
          {({ id }) => (
            <Textarea
              id={id}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional description..."
            />
          )}
        </FormField>

        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={mutation.isPending}>
            Submit Return Request
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/**
 * Full customer order detail, shipment tracking, payment retry, cancellation & returns (`/orders/[orderUuid]`).
 *
 * @param {{ orderUuid: string }} props
 */
export function OrderDetailView({ orderUuid }) {
  const searchParams = useSearchParams();
  const confirmed = searchParams.get("confirmed") === "1";
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [cancelTarget, setCancelTarget] = useState(null);
  const [returnTargetVo, setReturnTargetVo] = useState(null);
  const [retryMethod, setRetryMethod] = useState("simulated_card");
  const [retryOutcome, setRetryOutcome] = useState("succeed");

  const orderQuery = useQuery({
    queryKey: [...queryKeys.orders, "detail", orderUuid],
    queryFn: ({ signal }) => fetchOrderDetail(orderUuid, { signal }),
    enabled: Boolean(orderUuid),
  });

  const shipmentsQuery = useQuery({
    queryKey: [...queryKeys.orders, "shipments", orderUuid],
    queryFn: ({ signal }) => fetchOrderShipments(orderUuid, { signal }),
    enabled: Boolean(orderUuid),
  });

  const returnsQuery = useQuery({
    queryKey: [...queryKeys.returns, "all"],
    queryFn: ({ signal }) => fetchReturns({ signal }),
  });

  const order = orderQuery.data || null;
  const shipmentsByVendorOrder = useMemo(() => {
    const map = {};
    const list = Array.isArray(shipmentsQuery.data?.shipments)
      ? shipmentsQuery.data.shipments
      : [];
    for (const s of list) {
      if (!map[s.vendor_order_public_id]) map[s.vendor_order_public_id] = [];
      map[s.vendor_order_public_id].push(s);
    }
    return map;
  }, [shipmentsQuery.data]);

  const returnsByVendorOrder = useMemo(() => {
    const map = {};
    const list = Array.isArray(returnsQuery.data?.results)
      ? returnsQuery.data.results
      : [];
    for (const rr of list) {
      if (!map[rr.vendor_order_public_id]) map[rr.vendor_order_public_id] = [];
      map[rr.vendor_order_public_id].push(rr);
    }
    return map;
  }, [returnsQuery.data]);

  function refreshAllOrderQueries() {
    queryClient.invalidateQueries({ queryKey: queryKeys.orders });
    queryClient.invalidateQueries({ queryKey: queryKeys.returns });
  }

  const cancelMutation = useMutation({
    mutationFn: ({ type, id, reason }) =>
      type === "parent"
        ? cancelCustomerOrder(id, { reason })
        : cancelVendorSubOrder(id, { reason }),
    onSuccess: () => {
      setCancelTarget(null);
      refreshAllOrderQueries();
      toast({ variant: "success", title: "Cancellation processed" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Cancellation rejected",
        description: getErrorMessage(err),
      });
    },
  });

  const retryPaymentMutation = useMutation({
    mutationFn: () =>
      retryOrderPayment(orderUuid, {
        idempotency_key:
          typeof crypto !== "undefined" && crypto.randomUUID
            ? crypto.randomUUID()
            : `retry-${Date.now()}`,
        payment_method: retryMethod,
        simulate_outcome: retryOutcome,
      }),
    onSuccess: (res) => {
      refreshAllOrderQueries();
      toast({
        variant: res?.payment_status === "succeeded" ? "success" : "info",
        title: `Payment status: ${formatStatusLabel(res?.payment_status)}`,
      });
    },
    onError: (err) => {
      refreshAllOrderQueries();
      toast({
        variant: "error",
        title: "Simulated payment retry failed",
        description: getErrorMessage(err),
      });
    },
  });

  if (orderQuery.isPending) {
    return <PageLoadingState label="Loading order details..." />;
  }

  if (orderQuery.error) {
    return (
      <ErrorState
        title="Unable to load order"
        error={orderQuery.error}
        onRetry={() => orderQuery.refetch()}
      />
    );
  }

  if (!order) return null;

  const vendorOrders = Array.isArray(order.vendor_orders)
    ? order.vendor_orders
    : [];

  const canCancelWholeOrder =
    vendorOrders.some((vo) => vo.status !== "cancelled") &&
    vendorOrders.every(
      (vo) =>
        vo.status === "cancelled" ||
        (PRE_DISPATCH_VO_STATUSES.has(vo.status) &&
          (vo.shipments?.length || 0) === 0),
    );

  const canRetryPayment =
    order.payment_status !== "succeeded" && order.status !== "cancelled";

  const addr = order.shipping_address_snapshot || {};

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2">
        <Link
          href="/orders"
          className={buttonVariants({ variant: "ghost", size: "sm" })}
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to My Orders
        </Link>
      </div>

      {confirmed && (
        <div
          role="status"
          className="flex items-start gap-3 rounded-lg border border-success/35 bg-success-soft p-4 text-sm text-fg"
        >
          <CheckCircle2
            className="mt-0.5 h-5 w-5 shrink-0 text-success"
            aria-hidden="true"
          />
          <div>
            <p className="font-semibold">
              Order confirmed: {order.order_number}
            </p>
            <p className="mt-0.5 text-fg-secondary">
              {order.payment_status === "succeeded"
                ? "Simulated payment succeeded and vendor sub-orders are ready for fulfilment."
                : "Order created with pending simulated payment. Complete payment below before vendors can dispatch."}
            </p>
          </div>
        </div>
      )}

      <PageHeader
        eyebrow="Order Details"
        title={order.order_number}
        description={`Placed on ${formatDateTime(order.created_at)}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={badgeVariantForStatus(order.status)}>
              {formatStatusLabel(order.status)}
            </Badge>
            <Badge variant={badgeVariantForStatus(order.payment_status)}>
              Payment: {formatStatusLabel(order.payment_status)}
            </Badge>
            {canCancelWholeOrder && (
              <Button
                variant="danger"
                size="sm"
                onClick={() =>
                  setCancelTarget({
                    type: "parent",
                    id: order.public_id,
                    label: order.order_number,
                  })
                }
              >
                Cancel Order
              </Button>
            )}
          </div>
        }
      />

      {/* Order Summary, Address & Payment */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Shipping Address Snapshot</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-sm text-fg-secondary">
            <p className="font-semibold text-fg">{addr.recipient_name}</p>
            <p>{addr.phone_number}</p>
            <p>{addr.line1}</p>
            {addr.line2 && <p>{addr.line2}</p>}
            <p>
              {addr.city}, {addr.state} {addr.postal_code}
            </p>
            <p className="text-xs text-fg-muted">{addr.country}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Financial Summary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex justify-between text-fg-secondary">
              <span>Subtotal</span>
              <span className="text-fg">
                {formatCurrency(order.subtotal_amount, order.currency)}
              </span>
            </div>
            <div className="flex justify-between text-fg-secondary">
              <span>Shipping</span>
              <span className="text-fg">
                {formatCurrency(order.shipping_amount, order.currency)}
              </span>
            </div>
            <div className="flex justify-between text-fg-secondary">
              <span>Tax</span>
              <span className="text-fg">
                {formatCurrency(order.tax_amount, order.currency)}
              </span>
            </div>
            <div className="flex justify-between border-t border-border pt-2 font-bold text-fg">
              <span>Total</span>
              <span>{formatCurrency(order.total_amount, order.currency)}</span>
            </div>
            {Number(order.refunded_amount || 0) > 0 && (
              <div className="flex justify-between text-xs font-medium text-accent-text">
                <span>Simulated Refund Issued</span>
                <span>
                  {formatCurrency(order.refunded_amount, order.currency)}
                </span>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CreditCard className="h-4 w-4 text-primary" aria-hidden="true" />
              Payment Attempts ({order.payment_attempts?.length || 0})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {(order.payment_attempts || []).map((att) => (
              <div
                key={att.public_id}
                className="flex items-center justify-between rounded border border-border bg-surface p-2.5"
              >
                <div>
                  <p className="font-medium text-fg">
                    {formatStatusLabel(att.payment_method)}
                  </p>
                  <p className="text-fg-muted">{att.transaction_reference}</p>
                </div>
                <Badge variant={badgeVariantForStatus(att.status)}>
                  {formatStatusLabel(att.status)}
                </Badge>
              </div>
            ))}

            {canRetryPayment && (
              <div className="space-y-2 border-t border-border pt-3">
                <p className="font-semibold text-fg">
                  Retry Simulated Payment
                </p>
                <Select
                  aria-label="Retry payment method"
                  value={retryMethod}
                  onChange={(e) => setRetryMethod(e.target.value)}
                >
                  <option value="simulated_card">Simulated Card</option>
                  <option value="simulated_upi">Simulated UPI</option>
                  <option value="simulated_netbanking">Simulated NetBanking</option>
                </Select>
                <Select
                  aria-label="Retry outcome"
                  value={retryOutcome}
                  onChange={(e) => setRetryOutcome(e.target.value)}
                >
                  <option value="succeed">Simulate Payment Success</option>
                  <option value="pending">Simulate Pending</option>
                  <option value="fail">Simulate Failure</option>
                </Select>
                <Button
                  size="sm"
                  className="w-full"
                  isLoading={retryPaymentMutation.isPending}
                  onClick={() => retryPaymentMutation.mutate()}
                >
                  Retry Payment
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Vendor Sub-Orders, Shipments & Post-Purchase */}
      <div className="space-y-4">
        <h2 className="text-lg font-bold tracking-tight text-fg">
          Vendor Sub-Orders &amp; Shipments ({vendorOrders.length})
        </h2>

        {vendorOrders.map((vo) => {
          const voShipments =
            shipmentsByVendorOrder[vo.public_id] || vo.shipments || [];
          const voReturns = returnsByVendorOrder[vo.public_id] || [];
          const canCancelVo =
            PRE_DISPATCH_VO_STATUSES.has(vo.status) && voShipments.length === 0;
          const canRequestReturn =
            vo.status === "delivered" &&
            (vo.items || []).some(
              (item) =>
                Number(item.quantity) - Number(item.refunded_quantity || 0) > 0,
            );

          return (
            <Card key={vo.public_id}>
              <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Store
                      className="h-4 w-4 text-accent-text"
                      aria-hidden="true"
                    />
                    <CardTitle>{vo.vendor_name_snapshot}</CardTitle>
                    <Badge variant={badgeVariantForStatus(vo.status)}>
                      {formatStatusLabel(vo.status)}
                    </Badge>
                  </div>
                  <CardDescription>
                    Sub-order: {vo.sub_order_number} &middot; Total:{" "}
                    {formatCurrency(vo.total_amount, order.currency)}
                  </CardDescription>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {canCancelVo && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        setCancelTarget({
                          type: "vendor",
                          id: vo.public_id,
                          label: vo.sub_order_number,
                        })
                      }
                    >
                      Cancel Sub-Order
                    </Button>
                  )}
                  {canRequestReturn && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setReturnTargetVo(vo)}
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      Request Return
                    </Button>
                  )}
                </div>
              </CardHeader>

              <CardContent className="space-y-5">
                {/* Ordered Items Snapshot */}
                <div className="divide-y divide-border rounded-md border border-border">
                  {(vo.items || []).map((item) => (
                    <div
                      key={item.public_id}
                      className="flex flex-col justify-between gap-2 px-4 py-3 text-sm sm:flex-row sm:items-center"
                    >
                      <div>
                        <p className="font-medium text-fg">
                          {item.product_title_snapshot}
                        </p>
                        <p className="text-xs text-fg-muted">
                          SKU: {item.vendor_sku_snapshot} &middot; Qty:{" "}
                          {item.quantity} ×{" "}
                          {formatCurrency(item.unit_price, order.currency)}
                          {item.refunded_quantity > 0 &&
                            ` · Refunded qty: ${item.refunded_quantity}`}
                        </p>
                      </div>
                      <p className="font-semibold text-fg">
                        {formatCurrency(item.line_total, order.currency)}
                      </p>
                    </div>
                  ))}
                </div>

                {/* Shipment Tracking */}
                <div className="space-y-2.5">
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold tracking-wider text-fg-muted uppercase">
                    <Truck className="h-3.5 w-3.5" aria-hidden="true" />
                    Shipment &amp; Tracking
                  </h3>

                  {voShipments.length === 0 ? (
                    <p className="rounded-md border border-border bg-surface px-3.5 py-2.5 text-xs text-fg-muted">
                      No shipments dispatched yet. Tracking information will appear once {vo.vendor_name_snapshot} ships this sub-order.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      {voShipments.map((shipment) => (
                        <div
                          key={shipment.public_id}
                          className="rounded-md border border-border bg-surface p-3.5 text-xs"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <span className="font-semibold text-fg">
                                {shipment.carrier_name}
                              </span>{" "}
                              <span className="text-fg-secondary">
                                &middot; Tracking:{" "}
                                <code className="font-mono">
                                  {shipment.tracking_number}
                                </code>
                              </span>
                            </div>
                            <Badge variant={badgeVariantForStatus(shipment.status)}>
                              Shipment: {formatStatusLabel(shipment.status)}
                            </Badge>
                          </div>

                          {Array.isArray(shipment.events) &&
                            shipment.events.length > 0 && (
                              <ol className="mt-3 space-y-2 border-l-2 border-border pl-3">
                                {shipment.events.map((ev) => (
                                  <li key={ev.public_id} className="space-y-0.5">
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="font-semibold text-fg">
                                        {formatStatusLabel(ev.status)}
                                      </span>
                                      {ev.location && (
                                        <span className="text-fg-secondary">
                                          &middot; {ev.location}
                                        </span>
                                      )}
                                      <span className="text-fg-muted">
                                        ({formatDateTime(ev.occurred_at)})
                                      </span>
                                    </div>
                                    {ev.description && (
                                      <p className="text-fg-secondary">
                                        {ev.description}
                                      </p>
                                    )}
                                  </li>
                                ))}
                              </ol>
                            )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Returns & Refunds */}
                {(voReturns.length > 0 || (order.refunds || []).some((r) => r.vendor_order_public_id === vo.public_id)) && (
                  <div className="space-y-2 border-t border-border pt-3 text-xs">
                    {voReturns.map((rr) => (
                      <div
                        key={rr.public_id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-surface p-3"
                      >
                        <div>
                          <p className="font-semibold text-fg">
                            Return {rr.return_number}: {rr.reason}
                          </p>
                          {rr.decision_note && (
                            <p className="text-fg-secondary">
                              Note: {rr.decision_note}
                            </p>
                          )}
                        </div>
                        <Badge variant={badgeVariantForStatus(rr.status)}>
                          {formatStatusLabel(rr.status)}
                        </Badge>
                      </div>
                    ))}

                    {(order.refunds || [])
                      .filter((r) => r.vendor_order_public_id === vo.public_id)
                      .map((rf) => (
                        <div
                          key={rf.public_id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-success/30 bg-success-soft p-3"
                        >
                          <div>
                            <p className="font-semibold text-fg">
                              Simulated Refund:{" "}
                              {formatCurrency(rf.amount, rf.currency)}
                            </p>
                            <p className="text-fg-secondary">
                              Ref: {rf.transaction_reference} &middot;{" "}
                              {formatDateTime(rf.processed_at || rf.created_at)}
                            </p>
                          </div>
                          <Badge variant={badgeVariantForStatus(rf.status)}>
                            {formatStatusLabel(rf.status)}
                          </Badge>
                        </div>
                      ))}
                  </div>
                )}

                {vo.cancellation_reason && (
                  <div className="flex items-start gap-2 rounded-md border border-border bg-surface p-3 text-xs text-fg-secondary">
                    <AlertTriangle
                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning"
                      aria-hidden="true"
                    />
                    <span>Cancellation reason: {vo.cancellation_reason}</span>
                  </div>
                )}
              </CardContent>
            </Card>
          );
        })}
      </div>

      {cancelTarget && (
        <CancelOrderDialog
          target={cancelTarget}
          onClose={() => setCancelTarget(null)}
          isPending={cancelMutation.isPending}
          onConfirm={(reason) =>
            cancelMutation.mutate({
              type: cancelTarget.type,
              id: cancelTarget.id,
              reason,
            })
          }
        />
      )}

      {returnTargetVo && (
        <ReturnRequestDialog
          vendorOrder={returnTargetVo}
          onClose={() => setReturnTargetVo(null)}
          onSubmitted={refreshAllOrderQueries}
        />
      )}
    </div>
  );
}
