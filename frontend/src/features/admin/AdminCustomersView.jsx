"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Eye, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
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
  fetchAdminCustomerDetail,
  fetchAdminCustomers,
  reactivateAdminCustomer,
  suspendAdminCustomer,
} from "@/lib/adminApi";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatDateTime, formatStatusLabel } from "@/lib/utils";

/**
 * Super Admin customer account directory and suspension governance (`/superadmin/customers`).
 */
export function AdminCustomersView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { hasAdminPermission } = useAuth();
  const canManageCustomers = hasAdminPermission("platform.customers.manage");

  const [searchText, setSearchText] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [verifiedFilter, setVerifiedFilter] = useState("");
  const [page, setPage] = useState(1);

  const [detailUuid, setDetailUuid] = useState(null);
  const [statusModal, setStatusModal] = useState(null); // { mode: "suspend" | "reactivate", customer }
  const [reasonNote, setReasonNote] = useState("");

  const customersQuery = useQuery({
    queryKey: [
      ...queryKeys.admin,
      "customers",
      { searchText, activeFilter, verifiedFilter, page },
    ],
    queryFn: ({ signal }) =>
      fetchAdminCustomers(
        {
          q: searchText.trim() || undefined,
          is_active: activeFilter || undefined,
          is_email_verified: verifiedFilter || undefined,
          page,
        },
        { signal },
      ),
  });

  const detailQuery = useQuery({
    queryKey: [...queryKeys.admin, "customer-detail", detailUuid],
    queryFn: ({ signal }) => fetchAdminCustomerDetail(detailUuid, { signal }),
    enabled: Boolean(detailUuid),
  });

  const actionMutation = useMutation({
    mutationFn: () => {
      if (statusModal.mode === "suspend") {
        return suspendAdminCustomer(statusModal.customer.user_public_id, reasonNote.trim());
      }
      return reactivateAdminCustomer(
        statusModal.customer.user_public_id,
        reasonNote.trim(),
      );
    },
    onSuccess: () => {
      setStatusModal(null);
      setReasonNote("");
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Customer status updated" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Action failed",
        description: getErrorMessage(err),
      });
    },
  });

  const customers = Array.isArray(customersQuery.data?.results)
    ? customersQuery.data.results
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Customer Governance"
        title="Customer Accounts"
        description="Search registered customer profiles, verify order totals, and suspend or reactivate accounts."
      />

      <Card>
        <CardContent className="grid gap-3 py-4 sm:grid-cols-4">
          <div className="sm:col-span-2">
            <Input
              value={searchText}
              onChange={(e) => {
                setSearchText(e.target.value);
                setPage(1);
              }}
              placeholder="Search by customer email, full name, or phone..."
              aria-label="Search customers"
            />
          </div>
          <Select
            value={activeFilter}
            onChange={(e) => {
              setActiveFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by account active status"
          >
            <option value="">All active states</option>
            <option value="true">Active only</option>
            <option value="false">Suspended only</option>
          </Select>
          <Select
            value={verifiedFilter}
            onChange={(e) => {
              setVerifiedFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by verification status"
          >
            <option value="">All verification states</option>
            <option value="true">Email verified</option>
            <option value="false">Unverified</option>
          </Select>
        </CardContent>
      </Card>

      {customersQuery.isLoading ? (
        <PageLoadingState label="Loading customers..." />
      ) : customersQuery.isError ? (
        <ErrorState
          title="Unable to load customers"
          message={getErrorMessage(customersQuery.error)}
          onRetry={() => customersQuery.refetch()}
        />
      ) : customers.length === 0 ? (
        <EmptyState title="No customers match the current filter" />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>
              Customers ({customersQuery.data?.count ?? customers.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                <tr>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Email Verified</th>
                  <th className="px-4 py-3">Joined</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {customers.map((c) => (
                  <tr key={c.user_public_id} className="hover:bg-surface-subtle/50">
                    <td className="px-4 py-3">
                      <div className="font-medium text-fg">{c.full_name}</div>
                      <div className="text-xs text-fg-muted">{c.email}</div>
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={c.is_active ? "success" : "danger"}>
                        {c.is_active ? "Active" : "Suspended"}
                      </Badge>
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={c.is_email_verified ? "info" : "neutral"}>
                        {c.is_email_verified ? "Verified" : "Unverified"}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-xs text-fg-muted">
                      {formatDateTime(c.date_joined)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex justify-end gap-1.5">
                        <Button
                          size="xs"
                          variant="outline"
                          onClick={() => setDetailUuid(c.user_public_id)}
                        >
                          <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                          Details
                        </Button>
                        {canManageCustomers && c.is_active ? (
                          <Button
                            size="xs"
                            variant="danger"
                            onClick={() => {
                              setStatusModal({ mode: "suspend", customer: c });
                              setReasonNote("");
                            }}
                          >
                            <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                            Suspend
                          </Button>
                        ) : null}
                        {canManageCustomers && !c.is_active ? (
                          <Button
                            size="xs"
                            variant="primary"
                            onClick={() => {
                              setStatusModal({ mode: "reactivate", customer: c });
                              setReasonNote("");
                            }}
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                            Reactivate
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {/* Customer Detail Modal */}
      <Dialog
        open={Boolean(detailUuid)}
        onClose={() => setDetailUuid(null)}
        title="Customer Profile & Order Summary"
      >
        {detailQuery.isLoading ? (
          <PageLoadingState label="Loading customer details..." />
        ) : detailQuery.data ? (
          <div className="space-y-3 text-sm">
            <div>
              <div className="font-semibold text-fg">{detailQuery.data.full_name}</div>
              <div className="text-xs text-fg-muted">{detailQuery.data.email}</div>
              <div className="text-xs text-fg-muted">
                User UUID: <span className="font-mono">{detailQuery.data.user_public_id}</span>
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2 rounded border border-border p-3 text-center text-xs">
              <div>
                <div className="text-fg-muted">Total Orders</div>
                <div className="text-base font-semibold">
                  {detailQuery.data.order_summary?.total_orders ?? 0}
                </div>
              </div>
              <div>
                <div className="text-fg-muted">Paid Orders</div>
                <div className="text-base font-semibold">
                  {detailQuery.data.order_summary?.paid_orders ?? 0}
                </div>
              </div>
              <div>
                <div className="text-fg-muted">Total Spent</div>
                <div className="text-base font-semibold">
                  {formatCurrency(detailQuery.data.order_summary?.total_spent ?? "0.00")}
                </div>
              </div>
            </div>
            <div>
              <div className="mb-1 text-xs font-semibold text-fg-muted">Active Roles</div>
              <div className="flex flex-wrap gap-1.5">
                {(detailQuery.data.roles || []).map((r) => (
                  <Badge key={r.public_id} variant="neutral">
                    {formatStatusLabel(r.code)} ({r.scope})
                  </Badge>
                ))}
              </div>
            </div>
          </div>
        ) : null}
      </Dialog>

      {/* Suspend / Reactivate Modal */}
      <Dialog
        open={Boolean(statusModal)}
        onClose={() => setStatusModal(null)}
        title={
          statusModal?.mode === "suspend"
            ? `Suspend ${statusModal?.customer?.email}`
            : `Reactivate ${statusModal?.customer?.email}`
        }
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setStatusModal(null)}>
              Cancel
            </Button>
            <Button
              variant={statusModal?.mode === "suspend" ? "danger" : "primary"}
              loading={actionMutation.isPending}
              onClick={() => actionMutation.mutate()}
            >
              Confirm
            </Button>
          </div>
        }
      >
        <FormField
          label={statusModal?.mode === "suspend" ? "Suspension Reason" : "Reactivation Note"}
          htmlFor="cust-reason"
          required={statusModal?.mode === "suspend"}
        >
          <Textarea
            id="cust-reason"
            rows={3}
            value={reasonNote}
            onChange={(e) => setReasonNote(e.target.value)}
          />
        </FormField>
      </Dialog>
    </div>
  );
}
