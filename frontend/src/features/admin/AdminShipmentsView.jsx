"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Eye, Truck } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Dialog } from "@/components/ui/Dialog";
import { Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { fetchAdminShipments } from "@/lib/adminApi";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatDateTime, formatStatusLabel } from "@/lib/utils";

/**
 * Super Admin shipment oversight across all vendors (`/superadmin/shipments`).
 * Note: the backend exposes read-only shipment listing (`GET /api/v1/admin/shipments/`);
 * courier correction mutations live in the vendor fulfillment workflow.
 */
export function AdminShipmentsView() {
  const [searchText, setSearchText] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [carrierFilter, setCarrierFilter] = useState("");
  const [page, setPage] = useState(1);
  const [selectedShipment, setSelectedShipment] = useState(null);

  const shipmentsQuery = useQuery({
    queryKey: [
      ...queryKeys.admin,
      "shipments",
      { searchText, statusFilter, carrierFilter, page },
    ],
    queryFn: ({ signal }) =>
      fetchAdminShipments(
        {
          q: searchText.trim() || undefined,
          status: statusFilter || undefined,
          carrier_name: carrierFilter.trim() || undefined,
          page,
        },
        { signal },
      ),
  });

  const shipments = Array.isArray(shipmentsQuery.data?.results)
    ? shipmentsQuery.data.results
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Logistics Oversight"
        title="Platform Shipments"
        description="Search shipments, tracking numbers, and milestone timelines across all marketplace vendor sub-orders."
      />

      <Card>
        <CardContent className="grid gap-3 py-4 sm:grid-cols-3">
          <Input
            value={searchText}
            onChange={(e) => {
              setSearchText(e.target.value);
              setPage(1);
            }}
            placeholder="Shipment #, tracking #, or sub-order #..."
            aria-label="Search shipments"
          />
          <Input
            value={carrierFilter}
            onChange={(e) => {
              setCarrierFilter(e.target.value);
              setPage(1);
            }}
            placeholder="Filter by carrier name..."
            aria-label="Filter by carrier"
          />
          <Select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by shipment status"
          >
            <option value="">All shipment statuses</option>
            <option value="label_created">Label Created</option>
            <option value="dispatched">Dispatched</option>
            <option value="in_transit">In Transit</option>
            <option value="out_for_delivery">Out For Delivery</option>
            <option value="delivered">Delivered</option>
            <option value="failed_attempt">Failed Attempt</option>
            <option value="returned_to_sender">Returned to Sender</option>
          </Select>
        </CardContent>
      </Card>

      {shipmentsQuery.isLoading ? (
        <PageLoadingState label="Loading shipments..." />
      ) : shipmentsQuery.isError ? (
        <ErrorState
          title="Unable to load shipments"
          message={getErrorMessage(shipmentsQuery.error)}
          onRetry={() => shipmentsQuery.refetch()}
        />
      ) : shipments.length === 0 ? (
        <EmptyState
          title="No shipments found"
          description="Shipments dispatched by vendors will appear here."
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Truck className="h-4 w-4 text-primary" aria-hidden="true" />
              Shipments ({shipmentsQuery.data?.count ?? shipments.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                <tr>
                  <th className="px-4 py-3">Shipment #</th>
                  <th className="px-4 py-3">Sub-Order #</th>
                  <th className="px-4 py-3">Carrier / Tracking</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Shipped</th>
                  <th className="px-4 py-3 text-right">Events</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {shipments.map((s) => (
                  <tr key={s.public_id}>
                    <td className="px-4 py-3 font-mono text-xs font-semibold">
                      {s.shipment_number}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-fg-muted">
                      {s.sub_order_number}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-medium text-fg">{s.carrier_name}</div>
                      <div className="font-mono text-fg-muted">{s.tracking_number}</div>
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={s.status === "delivered" ? "success" : "info"}>
                        {formatStatusLabel(s.status)}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-xs text-fg-muted">
                      {formatDateTime(s.shipped_at || s.created_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Button
                        size="xs"
                        variant="outline"
                        onClick={() => setSelectedShipment(s)}
                      >
                        <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                        Timeline ({s.events?.length ?? 0})
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      <Dialog
        open={Boolean(selectedShipment)}
        onClose={() => setSelectedShipment(null)}
        title={`Tracking Events · ${selectedShipment?.shipment_number || ""}`}
      >
        <div className="space-y-3 text-xs">
          <div className="text-fg-muted">
            {selectedShipment?.carrier_name} · Tracking:{" "}
            <span className="font-mono">{selectedShipment?.tracking_number}</span>
          </div>
          {(selectedShipment?.events || []).length === 0 ? (
            <p className="text-fg-muted">No tracking milestones recorded yet.</p>
          ) : (
            <ul className="space-y-2 border-t border-border pt-3">
              {selectedShipment.events.map((ev) => (
                <li
                  key={ev.public_id}
                  className="flex justify-between gap-2 rounded border border-border px-3 py-2"
                >
                  <div>
                    <div className="font-semibold text-fg">
                      {formatStatusLabel(ev.status)}
                    </div>
                    {ev.location ? <div className="text-fg-muted">{ev.location}</div> : null}
                    {ev.description ? <div>{ev.description}</div> : null}
                  </div>
                  <div className="text-fg-muted">{formatDateTime(ev.occurred_at)}</div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Dialog>
    </div>
  );
}
