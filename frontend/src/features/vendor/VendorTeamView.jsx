"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, Users } from "lucide-react";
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
  addVendorMember,
  fetchVendorMemberHistory,
  fetchVendorMembers,
  removeVendorMember,
  updateVendorMember,
} from "@/lib/vendorApi";

const VENDOR_ROLE_OPTIONS = [
  { code: "vendor_owner", label: "Vendor Owner" },
  { code: "store_manager", label: "Store Manager" },
  { code: "product_manager", label: "Product Manager" },
  { code: "inventory_manager", label: "Inventory Manager" },
  { code: "order_manager", label: "Order Manager" },
  { code: "finance_staff", label: "Finance Staff" },
];

/**
 * Vendor staff & invitation membership administration (`/vendor/team`).
 */
export function VendorTeamView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { activeVendorId } = useAuth();

  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("order_manager");
  const [inviteStatus, setInviteStatus] = useState("invited");

  const [editingMember, setEditingMember] = useState(null);
  const [editRole, setEditRole] = useState("order_manager");
  const [editStatus, setEditStatus] = useState("active");
  const [removingMember, setRemovingMember] = useState(null);

  const membersQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "members"],
    queryFn: ({ signal }) =>
      fetchVendorMembers(activeVendorId, {}, { signal }),
    enabled: Boolean(activeVendorId),
  });

  const historyQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "member-history"],
    queryFn: ({ signal }) =>
      fetchVendorMemberHistory(activeVendorId, { signal }),
    enabled: Boolean(activeVendorId),
  });

  const addMutation = useMutation({
    mutationFn: () =>
      addVendorMember(activeVendorId, {
        email: inviteEmail.trim(),
        role_code: inviteRole,
        status: inviteStatus,
      }),
    onSuccess: () => {
      setInviteOpen(false);
      setInviteEmail("");
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Vendor membership added" });
    },
    onError: (err) =>
      toast({
        variant: "error",
        title: "Could not add member",
        description: getErrorMessage(err),
      }),
  });

  const updateMutation = useMutation({
    mutationFn: () =>
      updateVendorMember(activeVendorId, editingMember.public_id, {
        role_code: editRole,
        status: editStatus,
      }),
    onSuccess: () => {
      setEditingMember(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Membership updated" });
    },
    onError: (err) =>
      toast({
        variant: "error",
        title: "Update blocked",
        description: getErrorMessage(err),
      }),
  });

  const removeMutation = useMutation({
    mutationFn: (membershipUuid) =>
      removeVendorMember(activeVendorId, membershipUuid),
    onSuccess: () => {
      setRemovingMember(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "info", title: "Member removed" });
    },
    onError: (err) =>
      toast({
        variant: "error",
        title: "Cannot remove member",
        description: getErrorMessage(err),
      }),
  });

  const members = Array.isArray(membersQuery.data?.results)
    ? membersQuery.data.results
    : [];
  const history = Array.isArray(historyQuery.data?.results)
    ? historyQuery.data.results
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Tenant RBAC"
        title="Team & Memberships"
        description="Manage staff roles, invitations, and membership status within this vendor tenant only."
        actions={
          <Button size="sm" onClick={() => setInviteOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Invite / Add Member
          </Button>
        }
      />

      {membersQuery.isPending ? (
        <PageLoadingState label="Loading vendor team..." />
      ) : membersQuery.error ? (
        <ErrorState
          error={membersQuery.error}
          onRetry={() => membersQuery.refetch()}
        />
      ) : members.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No vendor members found"
          description="Invite existing ClickBuy user accounts to collaborate on this vendor."
        />
      ) : (
        <div className="space-y-3">
          {members.map((m) => (
            <Card key={m.public_id}>
              <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-fg">
                      {m.user_full_name || m.user_email}
                    </span>
                    <Badge
                      variant={
                        m.status === "active"
                          ? "success"
                          : m.status === "invited"
                            ? "warning"
                            : "danger"
                      }
                    >
                      {formatStatusLabel(m.status)}
                    </Badge>
                    <Badge variant="primary">{m.role_name}</Badge>
                  </div>
                  <p className="text-xs text-fg-muted">{m.user_email}</p>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setEditingMember(m);
                      setEditRole(m.role_code);
                      setEditStatus(m.status);
                    }}
                  >
                    Edit Role / Status
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${m.user_email}`}
                    onClick={() => setRemovingMember(m)}
                  >
                    <Trash2 className="h-4 w-4 text-danger" aria-hidden="true" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Membership Audit History</CardTitle>
        </CardHeader>
        <CardContent>
          {history.length === 0 ? (
            <p className="text-xs text-fg-muted">No membership changes recorded.</p>
          ) : (
            <ul className="divide-y divide-border text-xs">
              {history.slice(0, 15).map((e) => (
                <li key={e.public_id} className="flex justify-between gap-4 py-2">
                  <span className="font-medium text-fg">{e.action}</span>
                  <span className="text-fg-muted">
                    {e.actor_email || "system"} · {formatDateTime(e.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Dialog
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Add or Invite Vendor Member"
        description="Assigns a vendor-scoped role to an existing ClickBuy user account."
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addMutation.mutate();
          }}
          className="space-y-4"
        >
          <FormField id="tm-email" label="User email address" required>
            {({ id }) => (
              <Input
                id={id}
                type="email"
                required
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                placeholder="staff@example.com"
              />
            )}
          </FormField>
          <FormField id="tm-role" label="Vendor role">
            {({ id }) => (
              <Select
                id={id}
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value)}
              >
                {VENDOR_ROLE_OPTIONS.map((r) => (
                  <option key={r.code} value={r.code}>
                    {r.label}
                  </option>
                ))}
              </Select>
            )}
          </FormField>
          <FormField id="tm-status" label="Initial membership mode">
            {({ id }) => (
              <Select
                id={id}
                value={inviteStatus}
                onChange={(e) => setInviteStatus(e.target.value)}
              >
                <option value="invited">Send Invitation (Pending Accept)</option>
                <option value="active">Activate Immediately</option>
              </Select>
            )}
          </FormField>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setInviteOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={addMutation.isPending}>
              Confirm
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={Boolean(editingMember)}
        onClose={() => setEditingMember(null)}
        title={`Edit Membership · ${editingMember?.user_email || ""}`}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            updateMutation.mutate();
          }}
          className="space-y-4"
        >
          <FormField id="edit-role" label="Vendor role">
            {({ id }) => (
              <Select
                id={id}
                value={editRole}
                onChange={(e) => setEditRole(e.target.value)}
              >
                {VENDOR_ROLE_OPTIONS.map((r) => (
                  <option key={r.code} value={r.code}>
                    {r.label}
                  </option>
                ))}
              </Select>
            )}
          </FormField>
          <FormField id="edit-status" label="Membership status">
            {({ id }) => (
              <Select
                id={id}
                value={editStatus}
                onChange={(e) => setEditStatus(e.target.value)}
              >
                <option value="active">Active</option>
                <option value="suspended">Suspended</option>
              </Select>
            )}
          </FormField>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditingMember(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={updateMutation.isPending}>
              Save Changes
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={Boolean(removingMember)}
        onClose={() => setRemovingMember(null)}
        title="Remove team member?"
        description={`Remove ${removingMember?.user_email || "this member"} from your vendor organization? Last owner removal is protected by the backend.`}
        footer={
          <>
            <Button
              variant="outline"
              onClick={() => setRemovingMember(null)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              isLoading={removeMutation.isPending}
              onClick={() => removeMutation.mutate(removingMember.public_id)}
            >
              Remove Member
            </Button>
          </>
        }
      >
        <p className="text-sm text-fg-secondary">
          They will immediately lose access to this vendor workspace.
        </p>
      </Dialog>
    </div>
  );
}
