"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Pencil, Plus, Trash2, UserPlus } from "lucide-react";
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
import {
  assignAdminUserRole,
  createAdminRole,
  fetchAdminPermissions,
  fetchAdminRoles,
  fetchAdminUserRoles,
  revokeAdminUserRole,
  updateAdminRole,
} from "@/lib/adminApi";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatStatusLabel } from "@/lib/utils";

/**
 * Super Admin RBAC roles, permissions matrix, and user role assignment console (`/superadmin/rbac`).
 */
export function AdminRbacView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [roleModalOpen, setRoleModalOpen] = useState(false);
  const [editingRole, setEditingRole] = useState(null);
  const [roleForm, setRoleForm] = useState({
    code: "",
    scope: "platform",
    name_en: "",
    description: "",
    permission_codes: [],
    is_active: true,
  });

  const [lookupUserUuid, setLookupUserUuid] = useState("");
  const [activeUserUuid, setActiveUserUuid] = useState("");
  const [assignRoleCode, setAssignRoleCode] = useState("");

  const permissionsQuery = useQuery({
    queryKey: [...queryKeys.admin, "permissions"],
    queryFn: ({ signal }) => fetchAdminPermissions({ signal }),
  });

  const rolesQuery = useQuery({
    queryKey: [...queryKeys.admin, "roles"],
    queryFn: ({ signal }) => fetchAdminRoles({ signal }),
  });

  const userRolesQuery = useQuery({
    queryKey: [...queryKeys.admin, "user-roles", activeUserUuid],
    queryFn: ({ signal }) => fetchAdminUserRoles(activeUserUuid, { signal }),
    enabled: Boolean(activeUserUuid),
  });

  const saveRoleMutation = useMutation({
    mutationFn: () => {
      const payload = {
        name: { en: roleForm.name_en.trim() },
        description: roleForm.description.trim(),
        permission_codes: roleForm.permission_codes,
        is_active: roleForm.is_active,
      };
      if (editingRole) {
        return updateAdminRole(editingRole.public_id, payload);
      }
      return createAdminRole({
        ...payload,
        code: roleForm.code.trim(),
        scope: roleForm.scope,
      });
    },
    onSuccess: () => {
      setRoleModalOpen(false);
      setEditingRole(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({
        variant: "success",
        title: editingRole ? "RBAC role updated" : "RBAC role created",
      });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Role save failed",
        description: getErrorMessage(err),
      });
    },
  });

  const assignMutation = useMutation({
    mutationFn: () => assignAdminUserRole(activeUserUuid, assignRoleCode),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: [...queryKeys.admin, "user-roles", activeUserUuid],
      });
      toast({ variant: "success", title: "Role assigned to user" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Role assignment rejected",
        description: getErrorMessage(err),
      });
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (roleUuid) => revokeAdminUserRole(activeUserUuid, roleUuid),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: [...queryKeys.admin, "user-roles", activeUserUuid],
      });
      toast({ variant: "success", title: "Role revoked from user" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not revoke role",
        description: getErrorMessage(err),
      });
    },
  });

  function openNewRole() {
    setEditingRole(null);
    setRoleForm({
      code: "",
      scope: "platform",
      name_en: "",
      description: "",
      permission_codes: [],
      is_active: true,
    });
    setRoleModalOpen(true);
  }

  function openEditRole(role) {
    setEditingRole(role);
    setRoleForm({
      code: role.code || "",
      scope: role.scope || "platform",
      name_en: typeof role.name === "object" ? role.name?.en || "" : role.name || "",
      description: role.description || "",
      permission_codes: Array.isArray(role.permissions) ? role.permissions : [],
      is_active: Boolean(role.is_active),
    });
    setRoleModalOpen(true);
  }

  function togglePerm(code) {
    setRoleForm((prev) => {
      const exists = prev.permission_codes.includes(code);
      return {
        ...prev,
        permission_codes: exists
          ? prev.permission_codes.filter((c) => c !== code)
          : [...prev.permission_codes, code],
      };
    });
  }

  const permissions = Array.isArray(permissionsQuery.data?.results)
    ? permissionsQuery.data.results
    : [];
  const roles = Array.isArray(rolesQuery.data?.results) ? rolesQuery.data.results : [];
  const userAssignments = Array.isArray(userRolesQuery.data?.results)
    ? userRolesQuery.data.results
    : [];

  const filteredPermissionsForModal = permissions.filter(
    (p) => p.scope === roleForm.scope,
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Access Governance"
        title="Roles, Permissions & User Assignments"
        description="Configure ClickBuy RBAC roles and manage platform/customer role assignments without relying on Django staff flags."
        actions={
          <Button size="sm" onClick={openNewRole}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New Role
          </Button>
        }
      />

      {/* Roles Table */}
      {rolesQuery.isLoading ? (
        <PageLoadingState label="Loading RBAC roles..." />
      ) : rolesQuery.isError ? (
        <ErrorState
          title="Unable to load RBAC roles"
          message={getErrorMessage(rolesQuery.error)}
          onRetry={() => rolesQuery.refetch()}
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-primary" aria-hidden="true" />
              Defined Roles ({roles.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                <tr>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Scope</th>
                  <th className="px-4 py-3">Permissions</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Edit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {roles.map((r) => (
                  <tr key={r.public_id}>
                    <td className="px-4 py-3">
                      <div className="font-medium text-fg">
                        {typeof r.name === "object" ? r.name?.en || r.code : r.name}
                      </div>
                      <div className="font-mono text-xs text-fg-muted">{r.code}</div>
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant="info">{formatStatusLabel(r.scope)}</Badge>
                    </td>
                    <td className="px-4 py-3 text-xs text-fg-muted">
                      {(r.permissions || []).length} granted
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={r.is_active ? "success" : "neutral"}>
                        {r.is_active ? "Active" : "Inactive"}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Button size="xs" variant="outline" onClick={() => openEditRole(r)}>
                        <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        Configure
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {/* User Role Assignment Console */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-primary" aria-hidden="true" />
            User Role Assignments (Platform / Customer Scope)
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <Input
              className="max-w-md font-mono text-xs"
              value={lookupUserUuid}
              onChange={(e) => setLookupUserUuid(e.target.value)}
              placeholder="Enter user public UUID..."
              aria-label="User UUID"
            />
            <Button
              variant="outline"
              onClick={() => setActiveUserUuid(lookupUserUuid.trim())}
              disabled={!lookupUserUuid.trim()}
            >
              Load User Roles
            </Button>
          </div>

          {activeUserUuid ? (
            userRolesQuery.isLoading ? (
              <PageLoadingState label="Loading assignments..." />
            ) : userRolesQuery.isError ? (
              <ErrorState
                title="Could not load user roles"
                message={getErrorMessage(userRolesQuery.error)}
              />
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-end gap-2">
                  <Select
                    className="max-w-xs"
                    value={assignRoleCode}
                    onChange={(e) => setAssignRoleCode(e.target.value)}
                    aria-label="Select role to assign"
                  >
                    <option value="">Select role to assign...</option>
                    {roles
                      .filter((r) => r.scope !== "vendor" && r.is_active)
                      .map((r) => (
                        <option key={r.public_id} value={r.code}>
                          {r.code} ({r.scope})
                        </option>
                      ))}
                  </Select>
                  <Button
                    loading={assignMutation.isPending}
                    disabled={!assignRoleCode}
                    onClick={() => assignMutation.mutate()}
                  >
                    Assign Role
                  </Button>
                </div>

                {userAssignments.length === 0 ? (
                  <EmptyState title="No active platform/customer roles on this user" />
                ) : (
                  <ul className="space-y-2">
                    {userAssignments.map((a) => (
                      <li
                        key={a.assignment_public_id}
                        className="flex items-center justify-between rounded border border-border px-3 py-2 text-xs"
                      >
                        <span>
                          <strong className="font-mono">{a.role_code}</strong> ({a.scope})
                        </span>
                        <Button
                          size="xs"
                          variant="ghost"
                          disabled={revokeMutation.isPending}
                          onClick={() => revokeMutation.mutate(a.role_public_id)}
                        >
                          <Trash2 className="h-3.5 w-3.5 text-danger" aria-hidden="true" />
                          Revoke
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )
          ) : null}
        </CardContent>
      </Card>

      {/* Role Create/Edit Modal */}
      <Dialog
        open={roleModalOpen}
        onClose={() => {
          setRoleModalOpen(false);
          setEditingRole(null);
        }}
        title={editingRole ? `Edit Role · ${editingRole.code}` : "Create RBAC Role"}
        className="max-w-2xl"
        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              onClick={() => {
                setRoleModalOpen(false);
                setEditingRole(null);
              }}
            >
              Cancel
            </Button>
            <Button
              loading={saveRoleMutation.isPending}
              onClick={() => saveRoleMutation.mutate()}
            >
              Save Role
            </Button>
          </div>
        }
      >
        <div className="max-h-[65vh] space-y-3 overflow-y-auto pr-1">
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label="Role Code" htmlFor="role-code" required>
              <Input
                id="role-code"
                disabled={Boolean(editingRole)}
                value={roleForm.code}
                onChange={(e) => setRoleForm((f) => ({ ...f, code: e.target.value }))}
              />
            </FormField>
            <FormField label="Scope" htmlFor="role-scope" required>
              <Select
                id="role-scope"
                disabled={Boolean(editingRole)}
                value={roleForm.scope}
                onChange={(e) =>
                  setRoleForm((f) => ({
                    ...f,
                    scope: e.target.value,
                    permission_codes: [],
                  }))
                }
              >
                <option value="platform">Platform</option>
                <option value="vendor">Vendor</option>
                <option value="customer">Customer</option>
              </Select>
            </FormField>
            <FormField label="Display Name (English)" htmlFor="role-name" required>
              <Input
                id="role-name"
                value={roleForm.name_en}
                onChange={(e) => setRoleForm((f) => ({ ...f, name_en: e.target.value }))}
              />
            </FormField>
            <Checkbox
              id="role-active"
              label="Role active"
              checked={roleForm.is_active}
              onChange={(e) =>
                setRoleForm((f) => ({ ...f, is_active: e.target.checked }))
              }
            />
          </div>
          <FormField label="Description" htmlFor="role-desc">
            <Textarea
              id="role-desc"
              rows={2}
              value={roleForm.description}
              onChange={(e) =>
                setRoleForm((f) => ({ ...f, description: e.target.value }))
              }
            />
          </FormField>
          <div>
            <div className="mb-2 text-xs font-semibold uppercase text-fg-muted">
              Scoped Permissions ({roleForm.scope})
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {filteredPermissionsForModal.map((perm) => (
                <Checkbox
                  key={perm.code}
                  id={`perm-${perm.code}`}
                  label={perm.code}
                  checked={roleForm.permission_codes.includes(perm.code)}
                  onChange={() => togglePerm(perm.code)}
                />
              ))}
            </div>
          </div>
        </div>
      </Dialog>
    </div>
  );
}
