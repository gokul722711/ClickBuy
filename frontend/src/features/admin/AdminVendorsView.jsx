"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, CheckCircle2, ClipboardList, ExternalLink, ShieldAlert } from "lucide-react";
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
  approveVendorApplication,
  fetchAdminVendorApplicationDetail,
  fetchAdminVendorApplications,
  fetchAdminVendorHistory,
  fetchAdminVendorMembers,
  fetchAdminVendors,
  getAdminVendorApplicationDocumentDownloadUrl,
  reactivateAdminVendor,
  rejectVendorApplication,
  requestVendorApplicationInfo,
  startVendorApplicationReview,
  suspendAdminVendor,
} from "@/lib/adminApi";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatDateTime, formatStatusLabel } from "@/lib/utils";

function vendorBadge(status) {
  if (status === "approved") return "success";
  if (status === "suspended" || status === "rejected") return "danger";
  if (status === "info_requested") return "warning";
  return "info";
}

/**
 * Super Admin vendor organizations and onboarding applications governance (`/superadmin/vendors`).
 */
export function AdminVendorsView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { hasAdminPermission } = useAuth();
  const canManageVendors = hasAdminPermission("platform.vendors.manage");

  const [tab, setTab] = useState("vendors");
  const [vendorSearch, setVendorSearch] = useState("");
  const [vendorStatus, setVendorStatus] = useState("");
  const [appStatus, setAppStatus] = useState("");

  const [selectedVendorUuid, setSelectedVendorUuid] = useState(null);
  const [vendorStatusAction, setVendorStatusAction] = useState(null); // { mode: "suspend" | "reactivate", vendor }
  const [statusReason, setStatusReason] = useState("");

  const [selectedAppUuid, setSelectedAppUuid] = useState(null);
  const [appAction, setAppAction] = useState(null); // { mode: "approve" | "request_info" | "reject", app }
  const [appMessage, setAppMessage] = useState("");
  const [appNotes, setAppNotes] = useState("");

  const vendorsQuery = useQuery({
    queryKey: [...queryKeys.admin, "vendors", { vendorSearch, vendorStatus }],
    queryFn: ({ signal }) =>
      fetchAdminVendors(
        { q: vendorSearch.trim() || undefined, status: vendorStatus || undefined },
        { signal },
      ),
    enabled: tab === "vendors",
  });

  const appsQuery = useQuery({
    queryKey: [...queryKeys.admin, "vendor-applications", { appStatus }],
    queryFn: ({ signal }) =>
      fetchAdminVendorApplications({ status: appStatus || undefined }, { signal }),
    enabled: tab === "applications",
  });

  const vendorMembersQuery = useQuery({
    queryKey: [...queryKeys.admin, "vendor-members", selectedVendorUuid],
    queryFn: ({ signal }) => fetchAdminVendorMembers(selectedVendorUuid, {}, { signal }),
    enabled: Boolean(selectedVendorUuid),
  });

  const vendorHistoryQuery = useQuery({
    queryKey: [...queryKeys.admin, "vendor-history", selectedVendorUuid],
    queryFn: ({ signal }) => fetchAdminVendorHistory(selectedVendorUuid, { signal }),
    enabled: Boolean(selectedVendorUuid),
  });

  const appDetailQuery = useQuery({
    queryKey: [...queryKeys.admin, "vendor-application-detail", selectedAppUuid],
    queryFn: ({ signal }) => fetchAdminVendorApplicationDetail(selectedAppUuid, { signal }),
    enabled: Boolean(selectedAppUuid),
  });

  const vendorActionMutation = useMutation({
    mutationFn: () => {
      if (vendorStatusAction.mode === "suspend") {
        return suspendAdminVendor(vendorStatusAction.vendor.public_id, statusReason.trim());
      }
      return reactivateAdminVendor(
        vendorStatusAction.vendor.public_id,
        statusReason.trim(),
      );
    },
    onSuccess: () => {
      setVendorStatusAction(null);
      setStatusReason("");
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Vendor status updated" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Vendor status change failed",
        description: getErrorMessage(err),
      });
    },
  });

  const startReviewMutation = useMutation({
    mutationFn: (uuid) => startVendorApplicationReview(uuid),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Application moved to under review" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not start review",
        description: getErrorMessage(err),
      });
    },
  });

  const decideAppMutation = useMutation({
    mutationFn: () => {
      const uuid = appAction.app.public_id;
      if (appAction.mode === "approve") {
        return approveVendorApplication(uuid, appNotes.trim());
      }
      if (appAction.mode === "request_info") {
        return requestVendorApplicationInfo(uuid, appMessage.trim(), appNotes.trim());
      }
      return rejectVendorApplication(uuid, appMessage.trim(), appNotes.trim());
    },
    onSuccess: () => {
      setAppAction(null);
      setAppMessage("");
      setAppNotes("");
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Vendor application updated" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Application action failed",
        description: getErrorMessage(err),
      });
    },
  });

  const vendors = Array.isArray(vendorsQuery.data?.results)
    ? vendorsQuery.data.results
    : Array.isArray(vendorsQuery.data)
      ? vendorsQuery.data
      : [];
  const apps = Array.isArray(appsQuery.data?.results)
    ? appsQuery.data.results
    : Array.isArray(appsQuery.data)
      ? appsQuery.data
      : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Vendor Governance"
        title="Vendors & Onboarding Applications"
        description="Inspect vendor organizations, audit status transitions, and review KYC onboarding submissions."
        actions={
          <div className="flex gap-2">
            <Button
              size="sm"
              variant={tab === "vendors" ? "primary" : "outline"}
              onClick={() => setTab("vendors")}
            >
              <Building2 className="h-4 w-4" aria-hidden="true" />
              Vendors
            </Button>
            <Button
              size="sm"
              variant={tab === "applications" ? "primary" : "outline"}
              onClick={() => setTab("applications")}
            >
              <ClipboardList className="h-4 w-4" aria-hidden="true" />
              Onboarding Applications
            </Button>
          </div>
        }
      />

      {tab === "vendors" ? (
        <>
          <Card>
            <CardContent className="grid gap-3 py-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <Input
                  value={vendorSearch}
                  onChange={(e) => setVendorSearch(e.target.value)}
                  placeholder="Search vendor name, slug, or business email..."
                  aria-label="Search vendors"
                />
              </div>
              <Select
                value={vendorStatus}
                onChange={(e) => setVendorStatus(e.target.value)}
                aria-label="Filter by vendor status"
              >
                <option value="">All statuses</option>
                <option value="approved">Approved</option>
                <option value="suspended">Suspended</option>
                <option value="pending">Pending</option>
                <option value="rejected">Rejected</option>
              </Select>
            </CardContent>
          </Card>

          {vendorsQuery.isLoading ? (
            <PageLoadingState label="Loading vendors..." />
          ) : vendorsQuery.isError ? (
            <ErrorState
              title="Unable to load vendors"
              message={getErrorMessage(vendorsQuery.error)}
              onRetry={() => vendorsQuery.refetch()}
            />
          ) : vendors.length === 0 ? (
            <EmptyState title="No vendors found" />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Vendors ({vendors.length})</CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto p-0">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                    <tr>
                      <th className="px-4 py-3">Vendor</th>
                      <th className="px-4 py-3">Location</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {vendors.map((v) => (
                      <tr key={v.public_id} className="hover:bg-surface-subtle/50">
                        <td className="px-4 py-3">
                          <div className="font-medium text-fg">{v.name}</div>
                          <div className="text-xs text-fg-muted">
                            <span className="font-mono">{v.slug}</span>
                            {v.business_email ? ` · ${v.business_email}` : ""}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-xs text-fg-muted">
                          {[v.city, v.state, v.country].filter(Boolean).join(", ") || "—"}
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={vendorBadge(v.status)}>
                            {formatStatusLabel(v.status)}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="flex justify-end gap-1.5">
                            <Button
                              size="xs"
                              variant="outline"
                              onClick={() => setSelectedVendorUuid(v.public_id)}
                            >
                              Inspect
                            </Button>
                            {canManageVendors && v.status === "approved" ? (
                              <Button
                                size="xs"
                                variant="danger"
                                onClick={() => {
                                  setVendorStatusAction({ mode: "suspend", vendor: v });
                                  setStatusReason("");
                                }}
                              >
                                <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                                Suspend
                              </Button>
                            ) : null}
                            {canManageVendors && v.status === "suspended" ? (
                              <Button
                                size="xs"
                                variant="primary"
                                onClick={() => {
                                  setVendorStatusAction({ mode: "reactivate", vendor: v });
                                  setStatusReason("");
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
        </>
      ) : null}

      {tab === "applications" ? (
        <div className="space-y-4">
          <div className="flex justify-end">
            <Select
              value={appStatus}
              onChange={(e) => setAppStatus(e.target.value)}
              className="w-56"
              aria-label="Filter applications by status"
            >
              <option value="">All application statuses</option>
              <option value="submitted">Submitted</option>
              <option value="under_review">Under Review</option>
              <option value="info_requested">Info Requested</option>
              <option value="draft">Draft</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </Select>
          </div>

          {appsQuery.isLoading ? (
            <PageLoadingState label="Loading onboarding applications..." />
          ) : appsQuery.isError ? (
            <ErrorState
              title="Unable to load applications"
              message={getErrorMessage(appsQuery.error)}
              onRetry={() => appsQuery.refetch()}
            />
          ) : apps.length === 0 ? (
            <EmptyState title="No vendor applications match this filter" />
          ) : (
            <div className="space-y-3">
              {apps.map((app) => (
                <Card key={app.public_id}>
                  <CardContent className="flex flex-wrap items-start justify-between gap-4 py-4">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-fg">
                          {app.store_name || app.legal_name}
                        </span>
                        <Badge variant={vendorBadge(app.status)}>
                          {formatStatusLabel(app.status)}
                        </Badge>
                        {app.status === "approved" && !app.approved_vendor ? (
                          <Badge variant="warning">Provisioning Incomplete</Badge>
                        ) : null}
                      </div>
                      <p className="text-xs text-fg-muted">
                        Applicant: {app.applicant_full_name} ({app.applicant_email}) ·{" "}
                        {formatStatusLabel(app.business_type)} · Documents:{" "}
                        {app.documents?.length ?? 0}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <Button
                        size="xs"
                        variant="outline"
                        onClick={() => setSelectedAppUuid(app.public_id)}
                      >
                        Review Details
                      </Button>
                      {app.status === "approved" && !app.approved_vendor ? (
                        <Button
                          size="xs"
                          variant="primary"
                          onClick={() => {
                            setAppAction({ mode: "approve", app });
                            setAppNotes("Complete missing vendor provisioning");
                          }}
                        >
                          Complete Provisioning
                        </Button>
                      ) : null}
                      {app.status === "submitted" ? (
                        <Button
                          size="xs"
                          variant="primary"
                          disabled={startReviewMutation.isPending}
                          onClick={() => startReviewMutation.mutate(app.public_id)}
                        >
                          Start Review
                        </Button>
                      ) : null}
                      {["submitted", "under_review", "info_requested"].includes(app.status) ? (
                        <>
                          <Button
                            size="xs"
                            variant="outline"
                            onClick={() => {
                              setAppAction({ mode: "request_info", app });
                              setAppMessage("");
                              setAppNotes("");
                            }}
                          >
                            Request Info
                          </Button>
                          <Button
                            size="xs"
                            variant="primary"
                            onClick={() => {
                              setAppAction({ mode: "approve", app });
                              setAppNotes("");
                            }}
                          >
                            Approve
                          </Button>
                          <Button
                            size="xs"
                            variant="danger"
                            onClick={() => {
                              setAppAction({ mode: "reject", app });
                              setAppMessage("");
                              setAppNotes("");
                            }}
                          >
                            Reject
                          </Button>
                        </>
                      ) : null}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {/* Inspect Vendor Members & History Dialog */}
      <Dialog
        open={Boolean(selectedVendorUuid)}
        onClose={() => setSelectedVendorUuid(null)}
        title="Vendor Members & Status History"
        className="max-w-2xl"
      >
        <div className="max-h-[65vh] space-y-4 overflow-y-auto text-sm">
          <div>
            <h4 className="mb-2 font-semibold text-fg">Members</h4>
            {vendorMembersQuery.isLoading ? (
              <p className="text-xs text-fg-muted">Loading members...</p>
            ) : (
              <ul className="space-y-1.5">
                {(vendorMembersQuery.data?.results || []).map((m) => (
                  <li
                    key={m.public_id}
                    className="flex items-center justify-between rounded border border-border px-3 py-2 text-xs"
                  >
                    <span>
                      <strong>{m.user_full_name}</strong> ({m.user_email})
                    </span>
                    <span>
                      {formatStatusLabel(m.role_code)} · {formatStatusLabel(m.status)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <h4 className="mb-2 font-semibold text-fg">Status History</h4>
            {vendorHistoryQuery.isLoading ? (
              <p className="text-xs text-fg-muted">Loading history...</p>
            ) : (
              <ul className="space-y-1.5">
                {(vendorHistoryQuery.data?.history || []).map((h) => (
                  <li
                    key={h.public_id || h.created_at}
                    className="flex justify-between rounded border border-border px-3 py-2 text-xs"
                  >
                    <span>
                      {formatStatusLabel(h.to_status || h.action)}
                      {h.note ? ` — ${h.note}` : ""}
                    </span>
                    <span className="text-fg-muted">{formatDateTime(h.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </Dialog>

      {/* Application Detail & Document Download Dialog */}
      <Dialog
        open={Boolean(selectedAppUuid)}
        onClose={() => setSelectedAppUuid(null)}
        title="Vendor Application Review"
        className="max-w-2xl"
      >
        {appDetailQuery.isLoading ? (
          <PageLoadingState label="Loading application..." />
        ) : appDetailQuery.data ? (
          <div className="max-h-[65vh] space-y-4 overflow-y-auto text-xs">
            <div className="grid gap-2 sm:grid-cols-2">
              <div>
                <strong>Legal Name:</strong> {appDetailQuery.data.legal_name}
              </div>
              <div>
                <strong>Store Name:</strong> {appDetailQuery.data.store_name}
              </div>
              <div>
                <strong>Business Email:</strong> {appDetailQuery.data.business_email}
              </div>
              <div>
                <strong>Phone:</strong> {appDetailQuery.data.business_phone}
              </div>
              <div>
                <strong>Registration #:</strong> {appDetailQuery.data.registration_number || "—"}
              </div>
              <div>
                <strong>Location:</strong>{" "}
                {[
                  appDetailQuery.data.address_line,
                  appDetailQuery.data.city,
                  appDetailQuery.data.state,
                  appDetailQuery.data.country,
                ]
                  .filter(Boolean)
                  .join(", ")}
              </div>
            </div>
            <div>
              <strong>Uploaded Verification Documents:</strong>
              {(appDetailQuery.data.documents || []).length === 0 ? (
                <p className="mt-1 text-fg-muted">None uploaded.</p>
              ) : (
                <ul className="mt-2 space-y-1.5">
                  {appDetailQuery.data.documents.map((doc) => (
                    <li
                      key={doc.public_id}
                      className="flex items-center justify-between rounded border border-border px-3 py-2"
                    >
                      <span>
                        {doc.original_filename} ({formatStatusLabel(doc.document_type)})
                      </span>
                      <a
                        href={getAdminVendorApplicationDocumentDownloadUrl(
                          appDetailQuery.data.public_id,
                          doc.public_id,
                        )}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                      >
                        Download
                        <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <strong>Application History:</strong>
              {(appDetailQuery.data.history || []).length === 0 ? (
                <p className="mt-1 text-fg-muted">No history entries recorded.</p>
              ) : (
                <ul className="mt-2 space-y-1.5">
                  {appDetailQuery.data.history.map((entry) => (
                    <li
                      key={entry.public_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded border border-border px-3 py-2"
                    >
                      <div>
                        <span className="font-medium text-fg">
                          {formatStatusLabel(entry.action)}
                        </span>
                        {" · "}
                        <span>
                          {entry.from_status ? `${formatStatusLabel(entry.from_status)} → ` : ""}
                          {formatStatusLabel(entry.to_status)}
                        </span>
                        {entry.actor_email ? ` (${entry.actor_email})` : ""}
                        {entry.note ? ` — ${entry.note}` : ""}
                      </div>
                      <span className="text-fg-muted">{formatDateTime(entry.created_at)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ) : null}
      </Dialog>

      {/* Suspend / Reactivate Vendor Dialog */}
      <Dialog
        open={Boolean(vendorStatusAction)}
        onClose={() => setVendorStatusAction(null)}
        title={
          vendorStatusAction?.mode === "suspend"
            ? `Suspend Vendor · ${vendorStatusAction?.vendor?.name}`
            : `Reactivate Vendor · ${vendorStatusAction?.vendor?.name}`
        }
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setVendorStatusAction(null)}>
              Cancel
            </Button>
            <Button
              variant={vendorStatusAction?.mode === "suspend" ? "danger" : "primary"}
              loading={vendorActionMutation.isPending}
              onClick={() => vendorActionMutation.mutate()}
            >
              Confirm
            </Button>
          </div>
        }
      >
        <FormField
          label={vendorStatusAction?.mode === "suspend" ? "Suspension Reason" : "Note"}
          htmlFor="v-status-reason"
          required={vendorStatusAction?.mode === "suspend"}
        >
          <Textarea
            id="v-status-reason"
            rows={3}
            value={statusReason}
            onChange={(e) => setStatusReason(e.target.value)}
          />
        </FormField>
      </Dialog>

      {/* Application Decision Dialog */}
      <Dialog
        open={Boolean(appAction)}
        onClose={() => setAppAction(null)}
        title={
          appAction?.mode === "approve"
            ? "Approve Vendor Application"
            : appAction?.mode === "request_info"
              ? "Request Additional Information"
              : "Reject Vendor Application"
        }
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setAppAction(null)}>
              Cancel
            </Button>
            <Button
              variant={appAction?.mode === "reject" ? "danger" : "primary"}
              loading={decideAppMutation.isPending}
              onClick={() => decideAppMutation.mutate()}
            >
              Submit Decision
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          {appAction?.mode !== "approve" ? (
            <FormField
              label={
                appAction?.mode === "reject"
                  ? "Rejection Reason (shown to applicant)"
                  : "Information Request Message (shown to applicant)"
              }
              htmlFor="app-msg"
              required
            >
              <Textarea
                id="app-msg"
                rows={3}
                value={appMessage}
                onChange={(e) => setAppMessage(e.target.value)}
              />
            </FormField>
          ) : null}
          <FormField label="Internal Review Notes (optional)" htmlFor="app-notes">
            <Textarea
              id="app-notes"
              rows={2}
              value={appNotes}
              onChange={(e) => setAppNotes(e.target.value)}
            />
          </FormField>
        </div>
      </Dialog>
    </div>
  );
}
