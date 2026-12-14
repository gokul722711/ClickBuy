"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Boxes, History, Search, SlidersHorizontal } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Dialog } from "@/components/ui/Dialog";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatDateTime, formatStatusLabel } from "@/lib/utils";
import {
  adjustVendorInventory,
  fetchVendorInventory,
  fetchVendorInventoryOverview,
  fetchVendorStockMovements,
  updateVendorInventoryThreshold,
} from "@/lib/vendorApi";

/**
 * Vendor inventory management, stock adjustments, thresholds & movement ledger (`/vendor/inventory`).
 */
export function VendorInventoryView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { activeVendorId } = useAuth();

  const [tab, setTab] = useState("inventory");
  const [filterMode, setFilterMode] = useState("all");
  const [searchText, setSearchText] = useState("");
  const [page, setPage] = useState(1);

  const [adjustItem, setAdjustItem] = useState(null);
  const [operation, setOperation] = useState("restock");
  const [quantity, setQuantity] = useState("1");
  const [adjustNote, setAdjustNote] = useState("");

  const [thresholdItem, setThresholdItem] = useState(null);
  const [thresholdVal, setThresholdVal] = useState("5");
  const [thresholdNote, setThresholdNote] = useState("");

  const overviewQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "inventory-overview"],
    queryFn: ({ signal }) =>
      fetchVendorInventoryOverview(activeVendorId, { signal }),
    enabled: Boolean(activeVendorId),
  });

  const inventoryQuery = useQuery({
    queryKey: [
      ...queryKeys.vendor(activeVendorId),
      "inventory-list",
      { filterMode, searchText, page },
    ],
    queryFn: ({ signal }) =>
      fetchVendorInventory(
        activeVendorId,
        {
          q: searchText.trim() || undefined,
          low_stock: filterMode === "low" ? "true" : undefined,
          out_of_stock: filterMode === "out" ? "true" : undefined,
          in_stock: filterMode === "in" ? "true" : undefined,
          page,
        },
        { signal },
      ),
    enabled: Boolean(activeVendorId && tab === "inventory"),
  });

  const movementsQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "stock-movements", { page }],
    queryFn: ({ signal }) =>
      fetchVendorStockMovements(activeVendorId, { page }, { signal }),
    enabled: Boolean(activeVendorId && tab === "movements"),
  });

  const adjustMutation = useMutation({
    mutationFn: () =>
      adjustVendorInventory(activeVendorId, adjustItem.vendor_offer_public_id, {
        operation,
        quantity: Number(quantity),
        note: adjustNote.trim(),
      }),
    onSuccess: () => {
      setAdjustItem(null);
      setAdjustNote("");
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Inventory adjusted" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Stock adjustment rejected",
        description: getErrorMessage(err),
      });
    },
  });

  const thresholdMutation = useMutation({
    mutationFn: () =>
      updateVendorInventoryThreshold(
        activeVendorId,
        thresholdItem.vendor_offer_public_id,
        {
          low_stock_threshold: Number(thresholdVal),
          note: thresholdNote.trim(),
        },
      ),
    onSuccess: () => {
      setThresholdItem(null);
      setThresholdNote("");
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Low-stock threshold updated" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Threshold update failed",
        description: getErrorMessage(err),
      });
    },
  });

  const ov = overviewQuery.data;
  const items = Array.isArray(inventoryQuery.data?.results)
    ? inventoryQuery.data.results
    : [];
  const movements = Array.isArray(movementsQuery.data?.results)
    ? movementsQuery.data.results
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Inventory Control"
        title="Inventory & Stock Movements"
        description="Atomic stock adjustments, reserved quantities, low-stock thresholds, and immutable ledger."
        actions={
          <div className="flex gap-2">
            <Button
              variant={tab === "inventory" ? "primary" : "outline"}
              size="sm"
              onClick={() => {
                setTab("inventory");
                setPage(1);
              }}
            >
              <Boxes className="h-4 w-4" aria-hidden="true" />
              Stock Levels
            </Button>
            <Button
              variant={tab === "movements" ? "primary" : "outline"}
              size="sm"
              onClick={() => {
                setTab("movements");
                setPage(1);
              }}
            >
              <History className="h-4 w-4" aria-hidden="true" />
              Movement Ledger
            </Button>
          </div>
        }
      />

      {ov && (
        <div className="grid gap-3 sm:grid-cols-4">
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-fg-muted">Tracked Offers</p>
              <p className="text-xl font-bold text-fg">{ov.total_records}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-fg-muted">On Hand / Available</p>
              <p className="text-xl font-bold text-fg">
                {ov.total_quantity_on_hand} / {ov.total_quantity_available}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-fg-muted">Reserved (Checkout)</p>
              <p className="text-xl font-bold text-primary">
                {ov.total_quantity_reserved}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-fg-muted">Low / Out of Stock</p>
              <p className="text-xl font-bold text-warning">
                {ov.low_stock_count} / {ov.out_of_stock_count}
              </p>
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "inventory" ? (
        <div className="space-y-4">
          <div className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-3.5 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-fg-muted"
                aria-hidden="true"
              />
              <Input
                type="search"
                placeholder="Search by SKU or product..."
                value={searchText}
                onChange={(e) => {
                  setSearchText(e.target.value);
                  setPage(1);
                }}
                className="pl-9"
              />
            </div>
            <Select
              aria-label="Stock filter"
              value={filterMode}
              onChange={(e) => {
                setFilterMode(e.target.value);
                setPage(1);
              }}
              className="sm:w-52"
            >
              <option value="all">All Inventory</option>
              <option value="in">In Stock</option>
              <option value="low">Low Stock Only</option>
              <option value="out">Out of Stock Only</option>
            </Select>
          </div>

          {inventoryQuery.isPending ? (
            <PageLoadingState label="Loading inventory records..." />
          ) : inventoryQuery.error ? (
            <ErrorState
              error={inventoryQuery.error}
              onRetry={() => inventoryQuery.refetch()}
            />
          ) : items.length === 0 ? (
            <EmptyState
              icon={Boxes}
              title="No matching inventory records"
              description="Inventory rows are created automatically when you create vendor offers."
            />
          ) : (
            <div className="space-y-3">
              {items.map((item) => (
                <Card key={item.public_id}>
                  <CardContent className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-fg">
                          {item.product_title}
                        </span>
                        {item.is_out_of_stock ? (
                          <Badge variant="danger">Out of Stock</Badge>
                        ) : item.is_low_stock ? (
                          <Badge variant="warning">Low Stock</Badge>
                        ) : (
                          <Badge variant="success">Healthy</Badge>
                        )}
                      </div>
                      <p className="text-xs text-fg-muted">
                        SKU: <code className="font-mono">{item.vendor_sku}</code>{" "}
                        &middot; Threshold: {item.low_stock_threshold}
                      </p>
                      <div className="flex flex-wrap gap-4 pt-1 text-xs text-fg-secondary">
                        <span>
                          On hand: <strong className="text-fg">{item.quantity_on_hand}</strong>
                        </span>
                        <span>
                          Reserved: <strong className="text-fg">{item.quantity_reserved}</strong>
                        </span>
                        <span>
                          Available: <strong className="text-primary">{item.quantity_available}</strong>
                        </span>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        onClick={() => {
                          setAdjustItem(item);
                          setOperation("restock");
                          setQuantity("10");
                        }}
                      >
                        Adjust Stock
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setThresholdItem(item);
                          setThresholdVal(String(item.low_stock_threshold));
                        }}
                      >
                        <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                        Threshold
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      ) : movementsQuery.isPending ? (
        <PageLoadingState label="Loading stock movement ledger..." />
      ) : movementsQuery.error ? (
        <ErrorState
          error={movementsQuery.error}
          onRetry={() => movementsQuery.refetch()}
        />
      ) : movements.length === 0 ? (
        <EmptyState
          icon={History}
          title="No stock movements recorded"
          description="Every restock, order reservation, and adjustment is recorded immutably here."
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Immutable Stock Movement Ledger</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-surface text-fg-muted uppercase">
                <tr>
                  <th className="px-4 py-3">When</th>
                  <th className="px-4 py-3">SKU</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Delta</th>
                  <th className="px-4 py-3">After On-Hand / Reserved</th>
                  <th className="px-4 py-3">Note</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {movements.map((mv) => (
                  <tr key={mv.public_id}>
                    <td className="px-4 py-3 whitespace-nowrap text-fg-muted">
                      {formatDateTime(mv.created_at)}
                    </td>
                    <td className="px-4 py-3 font-mono text-fg">
                      {mv.vendor_sku}
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant="outline">
                        {formatStatusLabel(mv.movement_type)}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 font-semibold text-fg">
                      {mv.quantity_delta > 0
                        ? `+${mv.quantity_delta}`
                        : mv.quantity_delta}
                    </td>
                    <td className="px-4 py-3 text-fg-secondary">
                      {mv.quantity_after_on_hand} / {mv.quantity_after_reserved}
                    </td>
                    <td className="px-4 py-3 text-fg-secondary">
                      {mv.note || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      <Dialog
        open={Boolean(adjustItem)}
        onClose={() => setAdjustItem(null)}
        title={`Adjust Stock · ${adjustItem?.vendor_sku || ""}`}
        description={`Current on-hand: ${adjustItem?.quantity_on_hand ?? 0}, reserved: ${adjustItem?.quantity_reserved ?? 0}.`}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            adjustMutation.mutate();
          }}
          className="space-y-4"
        >
          <FormField id="inv-op" label="Operation">
            {({ id }) => (
              <Select
                id={id}
                value={operation}
                onChange={(e) => setOperation(e.target.value)}
              >
                <option value="restock">Restock (Add positive units)</option>
                <option value="adjustment">Adjustment (+/- signed delta)</option>
                <option value="set_on_hand">Set Exact On-Hand Quantity</option>
              </Select>
            )}
          </FormField>

          <FormField id="inv-qty" label="Quantity" required>
            {({ id }) => (
              <Input
                id={id}
                type="number"
                required
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
              />
            )}
          </FormField>

          <FormField id="inv-note" label="Reason / Reference note">
            {({ id }) => (
              <Input
                id={id}
                value={adjustNote}
                onChange={(e) => setAdjustNote(e.target.value)}
                placeholder="e.g. Supplier delivery batch #42"
              />
            )}
          </FormField>

          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setAdjustItem(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={adjustMutation.isPending}>
              Apply Stock Update
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={Boolean(thresholdItem)}
        onClose={() => setThresholdItem(null)}
        title={`Low-Stock Threshold · ${thresholdItem?.vendor_sku || ""}`}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            thresholdMutation.mutate();
          }}
          className="space-y-4"
        >
          <FormField id="thr-val" label="Low-stock alert threshold" required>
            {({ id }) => (
              <Input
                id={id}
                type="number"
                min="0"
                required
                value={thresholdVal}
                onChange={(e) => setThresholdVal(e.target.value)}
              />
            )}
          </FormField>
          <FormField id="thr-note" label="Note">
            {({ id }) => (
              <Input
                id={id}
                value={thresholdNote}
                onChange={(e) => setThresholdNote(e.target.value)}
              />
            )}
          </FormField>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setThresholdItem(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={thresholdMutation.isPending}>
              Save Threshold
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
