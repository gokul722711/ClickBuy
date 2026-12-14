"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Plus, Truck, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Dialog } from "@/components/ui/Dialog";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { Textarea } from "@/components/ui/Textarea";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatDateTime, formatStatusLabel } from "@/lib/utils";
import {
  cancelVendorOrder,
  createVendorOrderShipment,
  createVendorShipmentEvent,
  fetchVendorOrderDetail,
  transitionVendorOrder,
} from "@/lib/vendorApi";

/**
 * Vendor sub-order detail, transition, cancellation, and shipment tracking console.
 * @param {object} props
 * @param {string} props.vendorOrderUuid
 */
export function VendorOrderDetailView({ vendorOrderUuid }) {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { activeVendorId, hasVendorPermission } = useAuth();
  const canManageOrders = hasVendorPermission("vendor.orders.manage");

  const [shipModalOpen, setShipModalOpen] = useState(false);
  const [shipForm, setShipForm] = useState({
    carrier_name: "",
    tracking_number: "",
    service_level: "",
    tracking_url: "",
    notes: "",
  });

  const [eventShipment, setEventShipment] = useState(null);
  const [eventForm, setEventForm] = useState({
    status: "in_transit",
    location: "",
    description: "",
  });

  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");

  const orderQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "order-detail", vendorOrderUuid],
    queryFn: ({ signal }) =>
      fetchVendorOrderDetail(activeVendorId, vendorOrderUuid, { signal }),
    enabled: Boolean(activeVendorId && vendorOrderUuid),
  });

  const transitionMutation = useMutation({
    mutationFn: (nextStatus) =>
      transitionVendorOrder(activeVendorId, vendorOrderUuid, {
        status: nextStatus,
        note: `Marked ${nextStatus} by vendor`,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Sub-order status updated" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Transition blocked",
        description: getErrorMessage(err),
      });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () =>
      cancelVendorOrder(activeVendorId, vendorOrderUuid, {
        reason: cancelReason.trim(),
      }),
    onSuccess: () => {
      setCancelOpen(false);
      setCancelReason("");
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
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

  const createShipmentMutation = useMutation({
    mutationFn: () =>
      createVendorOrderShipment(activeVendorId, vendorOrderUuid, {
        carrier_name: shipForm.carrier_name.trim(),
        tracking_number: shipForm.tracking_number.trim(),
        service_level: shipForm.service_level.trim(),
        tracking_url: shipForm.tracking_url.trim(),
        notes: shipForm.notes.trim(),
      }),
    onSuccess: () => {
      setShipModalOpen(false);
      setShipForm({
        carrier_name: "",
        tracking_number: "",
        service_level: "",
        tracking_url: "",
        notes: "",
      });
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Shipment dispatched" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Shipment dispatch failed",
        description: getErrorMessage(err),
      });
    },
  });

  const createEventMutation = useMutation({
    mutationFn: () =>
      createVendorShipmentEvent(activeVendorId, eventShipment.public_id, {
        status: eventForm.status,
        location: eventForm.location.trim(),
        description: eventForm.description.trim(),
      }),
    onSuccess: () => {
      setEventShipment(null);
      setEventForm({ status: "in_transit", location: "", description: "" });
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Tracking milestone recorded" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not add tracking event",
        description: getErrorMessage(err),
      });
    },
  });

  if (orderQuery.isLoading) {
    return <PageLoadingState label="Loading sub-order details..." />;
  }

  if (orderQuery.isError) {
    return (
      <ErrorState
        title="Unable to load sub-order"
        message={getErrorMessage(orderQuery.error)}
        onRetry={() => orderQuery.refetch()}
      />
    );
  }

  const vo = orderQuery.data;
  if (!vo) return null;

  const isPaid = vo.payment_status === "paid";
  const addr = vo.shipping_address_snapshot || {};

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2">
        <Link
          href="/vendor/orders"
          className={buttonVariants({ variant: "ghost", size: "sm" })}
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to Sub-Orders
        </Link>
      </div>

      <PageHeader
        eyebrow={`Parent Order ${vo.parent_order_number}`}
        title={vo.sub_order_number}
        description={`Created ${formatDateTime(vo.created_at)} · Payment: ${formatStatusLabel(vo.payment_status)} · Status: ${formatStatusLabel(vo.status)}`}
        actions={
          canManageOrders ? (
            <div className="flex flex-wrap gap-2">
              {isPaid && vo.status === "confirmed" ? (
                <Button
                  size="sm"
                  loading={transitionMutation.isPending}
                  onClick={() => transitionMutation.mutate("processing")}
                >
                  Mark Processing
                </Button>
              ) : null}
              {isPaid && ["confirmed", "processing"].includes(vo.status) ? (
                <Button
                  size="sm"
                  variant="outline"
                  loading={transitionMutation.isPending}
                  onClick={() => transitionMutation.mutate("packed")}
                >
                  Mark Packed
                </Button>
              ) : null}
              {isPaid &&
              ["confirmed", "processing", "packed", "partially_shipped"].includes(
                vo.status,
              ) ? (
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => setShipModalOpen(true)}
                >
                  <Truck className="h-4 w-4" aria-hidden="true" />
                  Create Shipment
                </Button>
              ) : null}
              {["pending_payment", "confirmed", "processing", "packed"].includes(
                vo.status,
              ) ? (
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() => setCancelOpen(true)}
                >
                  <XCircle className="h-4 w-4" aria-hidden="true" />
                  Cancel
                </Button>
              ) : null}
            </div>
          ) : null
        }
      />

      {!isPaid ? (
        <Card className="border-warning/40 bg-warning/5">
          <CardContent className="py-3 text-sm text-fg">
            Fulfilment actions remain locked by the backend until simulated payment succeeds.
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Order Items</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                <tr>
                  <th className="px-4 py-2.5">Product</th>
                  <th className="px-4 py-2.5">SKU</th>
                  <th className="px-4 py-2.5">Qty</th>
                  <th className="px-4 py-2.5">Unit Price</th>
                  <th className="px-4 py-2.5 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {(vo.items || []).map((item) => (
                  <tr key={item.public_id}>
                    <td className="px-4 py-2.5 font-medium text-fg">
                      {item.product_title_snapshot}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-fg-muted">
                      {item.vendor_sku_snapshot}
                    </td>
                    <td className="px-4 py-2.5">{item.quantity}</td>
                    <td className="px-4 py-2.5">{formatCurrency(item.unit_price)}</td>
                    <td className="px-4 py-2.5 text-right font-medium text-fg">
                      {formatCurrency(item.line_total)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Shipping Address & Summary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div>
              <div className="font-medium text-fg">{addr.recipient_name || "Customer"}</div>
              <div className="text-xs text-fg-muted">
                {addr.address_line_1}
                {addr.address_line_2 ? `, ${addr.address_line_2}` : ""}
              </div>
              <div className="text-xs text-fg-muted">
                {[addr.city, addr.state, addr.postal_code].filter(Boolean).join(", ")}
              </div>
              <div className="text-xs text-fg-muted">{addr.country}</div>
              {addr.phone ? <div className="text-xs text-fg-muted">{addr.phone}</div> : null}
            </div>
            <div className="space-y-1 border-t border-border pt-3 text-xs">
              <div className="flex justify-between">
                <span className="text-fg-muted">Subtotal</span>
                <span>{formatCurrency(vo.subtotal_amount)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-fg-muted">Shipping</span>
                <span>{formatCurrency(vo.shipping_amount)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-fg-muted">Tax</span>
                <span>{formatCurrency(vo.tax_amount)}</span>
              </div>
              <div className="flex justify-between font-semibold text-fg">
                <span>Sub-Order Total</span>
                <span>{formatCurrency(vo.total_amount)}</span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Shipments & Tracking Events</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {Array.isArray(vo.shipments) && vo.shipments.length > 0 ? (
            vo.shipments.map((sh) => (
              <div
                key={sh.public_id}
                className="space-y-3 rounded-md border border-border p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-semibold text-fg">
                        {sh.shipment_number}
                      </span>
                      <Badge variant="info">{formatStatusLabel(sh.status)}</Badge>
                    </div>
                    <p className="text-xs text-fg-muted">
                      {sh.carrier_name} · Tracking: {sh.tracking_number}
                    </p>
                  </div>
                  {canManageOrders ? (
                    <Button
                      size="xs"
                      variant="outline"
                      onClick={() => {
                        setEventShipment(sh);
                        setEventForm({
                          status: "in_transit",
                          location: "",
                          description: "",
                        });
                      }}
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      Add Tracking Event
                    </Button>
                  ) : null}
                </div>
                {Array.isArray(sh.events) && sh.events.length > 0 ? (
                  <ul className="space-y-1.5 border-t border-border pt-2 text-xs">
                    {sh.events.map((ev) => (
                      <li key={ev.public_id} className="flex justify-between gap-2">
                        <span>
                          <strong>{formatStatusLabel(ev.status)}</strong>
                          {ev.location ? ` (${ev.location})` : ""}
                          {ev.description ? ` — ${ev.description}` : ""}
                        </span>
                        <span className="text-fg-muted">
                          {formatDateTime(ev.occurred_at)}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ))
          ) : (
            <p className="text-sm text-fg-muted">No shipments dispatched yet.</p>
          )}
        </CardContent>
      </Card>

      {/* Create Shipment Dialog */}
      <Dialog
        open={shipModalOpen}
        onClose={() => setShipModalOpen(false)}
        title="Dispatch Shipment"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setShipModalOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={createShipmentMutation.isPending}
              onClick={() => createShipmentMutation.mutate()}
            >
              Dispatch
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Carrier Name" htmlFor="ship-carrier" required>
            <Input
              id="ship-carrier"
              value={shipForm.carrier_name}
              onChange={(e) =>
                setShipForm((f) => ({ ...f, carrier_name: e.target.value }))
              }
              placeholder="e.g. BlueDart, Delhivery"
            />
          </FormField>
          <FormField label="Tracking Number" htmlFor="ship-tracking" required>
            <Input
              id="ship-tracking"
              value={shipForm.tracking_number}
              onChange={(e) =>
                setShipForm((f) => ({ ...f, tracking_number: e.target.value }))
              }
            />
          </FormField>
          <FormField label="Service Level" htmlFor="ship-service">
            <Input
              id="ship-service"
              value={shipForm.service_level}
              onChange={(e) =>
                setShipForm((f) => ({ ...f, service_level: e.target.value }))
              }
              placeholder="Standard / Express"
            />
          </FormField>
          <FormField label="Tracking URL" htmlFor="ship-url">
            <Input
              id="ship-url"
              type="url"
              value={shipForm.tracking_url}
              onChange={(e) =>
                setShipForm((f) => ({ ...f, tracking_url: e.target.value }))
              }
            />
          </FormField>
          <FormField label="Notes" htmlFor="ship-notes">
            <Textarea
              id="ship-notes"
              rows={2}
              value={shipForm.notes}
              onChange={(e) => setShipForm((f) => ({ ...f, notes: e.target.value }))}
            />
          </FormField>
        </div>
      </Dialog>

      {/* Add Tracking Event Dialog */}
      <Dialog
        open={Boolean(eventShipment)}
        onClose={() => setEventShipment(null)}
        title={`Add Tracking Event · ${eventShipment?.shipment_number || ""}`}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setEventShipment(null)}>
              Cancel
            </Button>
            <Button
              loading={createEventMutation.isPending}
              onClick={() => createEventMutation.mutate()}
            >
              Record Event
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Milestone Status" htmlFor="ev-status" required>
            <Select
              id="ev-status"
              value={eventForm.status}
              onChange={(e) => setEventForm((f) => ({ ...f, status: e.target.value }))}
            >
              <option value="label_created">Label Created</option>
              <option value="dispatched">Dispatched</option>
              <option value="in_transit">In Transit</option>
              <option value="out_for_delivery">Out For Delivery</option>
              <option value="delivered">Delivered</option>
              <option value="failed_attempt">Failed Attempt</option>
              <option value="returned_to_sender">Returned to Sender</option>
            </Select>
          </FormField>
          <FormField label="Location" htmlFor="ev-loc">
            <Input
              id="ev-loc"
              value={eventForm.location}
              onChange={(e) => setEventForm((f) => ({ ...f, location: e.target.value }))}
              placeholder="Hub / City"
            />
          </FormField>
          <FormField label="Description" htmlFor="ev-desc">
            <Textarea
              id="ev-desc"
              rows={2}
              value={eventForm.description}
              onChange={(e) =>
                setEventForm((f) => ({ ...f, description: e.target.value }))
              }
            />
          </FormField>
        </div>
      </Dialog>

      {/* Cancel Sub-order Dialog */}
      <Dialog
        open={cancelOpen}
        onClose={() => setCancelOpen(false)}
        title="Cancel Vendor Sub-Order"
        description="Cancelling before dispatch releases reserved inventory back to your offer."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setCancelOpen(false)}>
              Back
            </Button>
            <Button
              variant="danger"
              loading={cancelMutation.isPending}
              onClick={() => cancelMutation.mutate()}
            >
              Confirm Cancellation
            </Button>
          </div>
        }
      >
        <FormField label="Cancellation Reason" htmlFor="cancel-reason" required>
          <Textarea
            id="cancel-reason"
            rows={3}
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
          />
        </FormField>
      </Dialog>
    </div>
  );
}
