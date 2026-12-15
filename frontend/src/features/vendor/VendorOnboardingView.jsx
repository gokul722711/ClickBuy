"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Check, FileUp, Mail, Plus, Send, Trash2, X } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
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
import { getErrorMessage } from "@/lib/apiClient";
import { sendVerificationEmail } from "@/lib/authApi";
import { queryKeys } from "@/lib/queryClient";
import { formatDateTime, formatStatusLabel } from "@/lib/utils";
import {
  acceptVendorInvitation,
  createVendorApplication,
  declineVendorInvitation,
  deleteVendorApplicationDocument,
  fetchMyVendorInvitations,
  fetchVendorApplications,
  submitVendorApplication,
  updateVendorApplication,
  uploadVendorApplicationDocument,
} from "@/lib/vendorApi";

const INITIAL_APP_FORM = {
  legal_name: "",
  store_name: "",
  desired_slug: "",
  business_type: "private_limited",
  registration_number: "",
  business_email: "",
  business_phone: "",
  country: "India",
  state: "",
  city: "",
  address_line: "",
  postal_code: "",
  business_description: "",
  applicant_designation: "",
};

function appStatusVariant(status) {
  if (status === "approved") return "success";
  if (status === "rejected") return "danger";
  if (status === "info_requested") return "warning";
  if (status === "submitted" || status === "under_review") return "info";
  return "neutral";
}

/**
 * Customer-accessible vendor onboarding & membership invitation center (`/vendor/onboarding`).
 */
export function VendorOnboardingView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { user, vendorPortal } = useAuth();
  const hasVendorAccess = Boolean(vendorPortal && vendorPortal.vendors?.length > 0);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingApp, setEditingApp] = useState(null);
  const [form, setForm] = useState(INITIAL_APP_FORM);

  const [docApp, setDocApp] = useState(null);
  const [docType, setDocType] = useState("business_registration");
  const [docFile, setDocFile] = useState(null);

  const invitationsQuery = useQuery({
    queryKey: [...queryKeys.portals, "invitations"],
    queryFn: ({ signal }) => fetchMyVendorInvitations({ signal }),
  });

  const applicationsQuery = useQuery({
    queryKey: [...queryKeys.portals, "applications"],
    queryFn: ({ signal }) => fetchVendorApplications({ signal }),
  });

  const acceptInviteMutation = useMutation({
    mutationFn: (membershipUuid) => acceptVendorInvitation(membershipUuid),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.portals });
      toast({
        variant: "success",
        title: "Invitation accepted",
        description: "You can now switch into the Vendor Portal.",
      });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not accept invitation",
        description: getErrorMessage(err),
      });
    },
  });

  const declineInviteMutation = useMutation({
    mutationFn: (membershipUuid) => declineVendorInvitation(membershipUuid),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.portals });
      toast({ variant: "info", title: "Invitation declined" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not decline invitation",
        description: getErrorMessage(err),
      });
    },
  });

  const saveAppMutation = useMutation({
    mutationFn: () =>
      editingApp
        ? updateVendorApplication(editingApp.public_id, form)
        : createVendorApplication(form),
    onSuccess: () => {
      setModalOpen(false);
      setEditingApp(null);
      queryClient.invalidateQueries({ queryKey: [...queryKeys.portals, "applications"] });
      toast({
        variant: "success",
        title: editingApp ? "Application updated" : "Vendor application drafted",
      });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not save application",
        description: getErrorMessage(err),
      });
    },
  });

  const submitAppMutation = useMutation({
    mutationFn: (applicationUuid) => submitVendorApplication(applicationUuid),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [...queryKeys.portals, "applications"] });
      toast({ variant: "success", title: "Application submitted for review" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Submission failed",
        description: getErrorMessage(err),
      });
    },
  });

  const resendVerifyMutation = useMutation({
    mutationFn: () => sendVerificationEmail({ email: user?.email }),
    onSuccess: (res) => {
      toast({
        variant: "success",
        title: "Verification email sent",
        description: res?.detail || "Check your inbox (or dev server log) for the verification link.",
      });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not send verification email",
        description: getErrorMessage(err),
      });
    },
  });

  const uploadDocMutation = useMutation({
    mutationFn: () => {
      if (!docFile) {
        throw new Error("Choose a document file to upload.");
      }
      const fd = new FormData();
      fd.append("document_type", docType);
      fd.append("file", docFile);
      return uploadVendorApplicationDocument(docApp.public_id, fd);
    },
    onSuccess: (uploaded) => {
      setDocFile(null);
      setDocApp((prev) =>
        prev
          ? { ...prev, documents: [...(prev.documents || []), uploaded] }
          : prev,
      );
      queryClient.invalidateQueries({ queryKey: [...queryKeys.portals, "applications"] });
      toast({ variant: "success", title: "Supporting document uploaded" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Document upload failed",
        description: err instanceof Error && !err.status ? err.message : getErrorMessage(err),
      });
    },
  });

  const deleteDocMutation = useMutation({
    mutationFn: ({ applicationUuid, documentUuid }) =>
      deleteVendorApplicationDocument(applicationUuid, documentUuid),
    onSuccess: (_, { documentUuid }) => {
      setDocApp((prev) =>
        prev
          ? {
              ...prev,
              documents: (prev.documents || []).filter((d) => d.public_id !== documentUuid),
            }
          : prev,
      );
      queryClient.invalidateQueries({ queryKey: [...queryKeys.portals, "applications"] });
      toast({ variant: "success", title: "Document removed" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not delete document",
        description: getErrorMessage(err),
      });
    },
  });

  function openNewApp() {
    setEditingApp(null);
    setForm(INITIAL_APP_FORM);
    setModalOpen(true);
  }

  function openEditApp(app) {
    setEditingApp(app);
    setForm({
      legal_name: app.legal_name || "",
      store_name: app.store_name || "",
      desired_slug: app.desired_slug || "",
      business_type: app.business_type || "private_limited",
      registration_number: app.registration_number || "",
      business_email: app.business_email || "",
      business_phone: app.business_phone || "",
      country: app.country || "India",
      state: app.state || "",
      city: app.city || "",
      address_line: app.address_line || "",
      postal_code: app.postal_code || "",
      business_description: app.business_description || "",
      applicant_designation: app.applicant_designation || "",
    });
    setModalOpen(true);
  }

  const invitations = Array.isArray(invitationsQuery.data?.results)
    ? invitationsQuery.data.results
    : Array.isArray(invitationsQuery.data)
      ? invitationsQuery.data
      : [];
  const applications = Array.isArray(applicationsQuery.data?.results)
    ? applicationsQuery.data.results
    : Array.isArray(applicationsQuery.data)
      ? applicationsQuery.data
      : [];

  const hasActiveOrApprovedApp = applications.some((app) =>
    ["draft", "submitted", "under_review", "info_requested", "approved"].includes(
      app.status,
    ),
  );
  const hasRejectedApp = applications.some((app) => app.status === "rejected");

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Vendor Onboarding"
        title="Become a ClickBuy Vendor or Accept Invitations"
        description="Use your shared ClickBuy customer identity to accept a team invitation or apply to sell on the marketplace."
        actions={
          <div className="flex gap-2">
            {hasVendorAccess && (
              <Link href="/vendor" className={buttonVariants({ variant: "outline", size: "sm" })}>
                Open Vendor Portal
              </Link>
            )}
            {!hasActiveOrApprovedApp && (
              <Button size="sm" onClick={openNewApp}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                {hasRejectedApp ? "Reapply as Vendor" : "New Application"}
              </Button>
            )}
          </div>
        }
      />

      {user && !user.is_email_verified ? (
        <Card className="border-warning/40 bg-warning/5">
          <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm text-fg">
            <span>
              Your email address is not yet verified. You can save drafts and upload
              documents now, but email verification is required before final submission.
            </span>
            <div className="flex flex-wrap gap-2">
              <Button
                size="xs"
                variant="primary"
                loading={resendVerifyMutation.isPending}
                onClick={() => resendVerifyMutation.mutate()}
              >
                Send Verification Email
              </Button>
              <Link
                href="/account/security"
                className={buttonVariants({ size: "xs", variant: "outline" })}
              >
                Verify Email in Account Security
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Team Invitations */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Mail className="h-4 w-4 text-primary" aria-hidden="true" />
            Pending Vendor Team Invitations
          </CardTitle>
        </CardHeader>
        <CardContent>
          {invitationsQuery.isLoading ? (
            <PageLoadingState label="Checking team invitations..." />
          ) : invitationsQuery.isError ? (
            <ErrorState
              title="Unable to load invitations"
              message={getErrorMessage(invitationsQuery.error)}
            />
          ) : invitations.length === 0 ? (
            <p className="text-sm text-fg-muted">
              No pending vendor membership invitations for your account.
            </p>
          ) : (
            <div className="space-y-3">
              {invitations.map((inv) => (
                <div
                  key={inv.public_id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border p-3"
                >
                  <div>
                    <div className="font-semibold text-fg">
                      {inv.vendor?.name || inv.vendor_name}
                    </div>
                    <div className="text-xs text-fg-muted">
                      Role: {inv.role_name || formatStatusLabel(inv.role_code)} · Invited{" "}
                      {formatDateTime(inv.invited_at || inv.created_at)}
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      size="xs"
                      variant="primary"
                      disabled={acceptInviteMutation.isPending}
                      onClick={() => acceptInviteMutation.mutate(inv.public_id)}
                    >
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      Accept
                    </Button>
                    <Button
                      size="xs"
                      variant="outline"
                      disabled={declineInviteMutation.isPending}
                      onClick={() => declineInviteMutation.mutate(inv.public_id)}
                    >
                      <X className="h-3.5 w-3.5" aria-hidden="true" />
                      Decline
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Applications */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
            Your Vendor Applications
          </CardTitle>
        </CardHeader>
        <CardContent>
          {applicationsQuery.isLoading ? (
            <PageLoadingState label="Loading your applications..." />
          ) : applicationsQuery.isError ? (
            <ErrorState
              title="Unable to load applications"
              message={getErrorMessage(applicationsQuery.error)}
            />
          ) : applications.length === 0 ? (
            <EmptyState
              title="No vendor applications yet"
              description="Submit your business details and supporting verification documents to onboard as an approved ClickBuy seller."
              action={<Button onClick={openNewApp}>Start Vendor Application</Button>}
            />
          ) : (
            <div className="space-y-3">
              {applications.map((app) => {
                const editable = ["draft", "info_requested"].includes(app.status);
                return (
                  <div
                    key={app.public_id}
                    className="space-y-2 rounded-md border border-border p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-fg">
                            {app.store_name || app.legal_name || "Untitled Application"}
                          </span>
                          <Badge variant={appStatusVariant(app.status)}>
                            {formatStatusLabel(app.status)}
                          </Badge>
                        </div>
                        <p className="text-xs text-fg-muted">
                          {app.legal_name ? `${app.legal_name} · ` : ""}
                          {formatStatusLabel(app.business_type)} · Documents:{" "}
                          {app.documents?.length ?? 0}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {editable ? (
                          <>
                            <Button
                              size="xs"
                              variant="outline"
                              onClick={() => openEditApp(app)}
                            >
                              Edit Details
                            </Button>
                            <Button
                              size="xs"
                              variant="outline"
                              onClick={() => {
                                setDocApp(app);
                                setDocFile(null);
                              }}
                            >
                              <FileUp className="h-3.5 w-3.5" aria-hidden="true" />
                              Documents ({app.documents?.length ?? 0})
                            </Button>
                            <Button
                              size="xs"
                              variant="primary"
                              disabled={submitAppMutation.isPending}
                              onClick={() => submitAppMutation.mutate(app.public_id)}
                            >
                              <Send className="h-3.5 w-3.5" aria-hidden="true" />
                              Submit
                            </Button>
                          </>
                        ) : null}
                      </div>
                    </div>
                    {app.status === "draft" ? (
                      <p className="rounded bg-surface-muted p-2 text-xs text-fg-secondary">
                        Draft application — complete business details, verify your email, upload supporting documents, and click Submit for administrator review.
                      </p>
                    ) : null}
                    {app.status === "submitted" || app.status === "under_review" ? (
                      <p className="rounded bg-info-soft p-2 text-xs text-fg">
                        {app.status === "submitted"
                          ? "Submitted — awaiting platform administrator review. Vendor Workspace access unlocks upon approval."
                          : "Currently under review by ClickBuy administrators."}
                      </p>
                    ) : null}
                    {app.status === "approved" && !app.approved_vendor ? (
                      <p className="rounded bg-warning/10 p-2 text-xs text-fg">
                        <strong>Provisioning Incomplete:</strong> Your application status is approved, but your vendor organization and owner membership have not been provisioned yet. Contact a platform administrator to complete provisioning.
                      </p>
                    ) : app.status === "approved" &&
                    app.approved_vendor?.status === "suspended" ? (
                      <p className="rounded bg-danger/10 p-2 text-xs text-danger">
                        <strong>Vendor Suspended:</strong> Your vendor organization (
                        {app.approved_vendor.name}) is currently suspended and cannot access the Vendor Workspace.
                      </p>
                    ) : app.status === "approved" && hasVendorAccess ? (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded bg-success/10 p-2 text-xs text-fg">
                        <span>
                          Approved vendor: <strong>{app.approved_vendor?.name}</strong>
                        </span>
                        <Link
                          href="/vendor"
                          className={buttonVariants({ size: "xs", variant: "primary" })}
                        >
                          Open Vendor Portal
                        </Link>
                      </div>
                    ) : app.status === "approved" ? (
                      <p className="rounded bg-warning/10 p-2 text-xs text-fg">
                        Application approved, but your vendor membership is currently inactive or suspended.
                      </p>
                    ) : null}
                    {app.info_requested_message ? (
                      <p className="rounded bg-warning/10 p-2 text-xs text-fg">
                        <strong>Reviewer note:</strong> {app.info_requested_message}
                      </p>
                    ) : null}
                    {app.rejection_reason ? (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded bg-danger/10 p-2 text-xs text-danger">
                        <span>
                          <strong>Rejection reason:</strong> {app.rejection_reason}
                        </span>
                        {!hasActiveOrApprovedApp && (
                          <Button size="xs" variant="outline" onClick={openNewApp}>
                            Reapply as Vendor
                          </Button>
                        )}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Draft / Edit Application Modal */}
      <Dialog
        open={modalOpen}
        onClose={() => {
          setModalOpen(false);
          setEditingApp(null);
        }}
        title={editingApp ? "Edit Vendor Application" : "Draft Vendor Application"}
        className="max-w-2xl"
        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              onClick={() => {
                setModalOpen(false);
                setEditingApp(null);
              }}
            >
              Cancel
            </Button>
            <Button
              loading={saveAppMutation.isPending}
              onClick={() => saveAppMutation.mutate()}
            >
              Save Draft
            </Button>
          </div>
        }
      >
        <div className="grid max-h-[65vh] gap-3 overflow-y-auto pr-1 sm:grid-cols-2">
          <FormField label="Legal Business Name" htmlFor="app-legal" required>
            <Input
              id="app-legal"
              value={form.legal_name}
              onChange={(e) => setForm((f) => ({ ...f, legal_name: e.target.value }))}
            />
          </FormField>
          <FormField label="Store / Display Name" htmlFor="app-store" required>
            <Input
              id="app-store"
              value={form.store_name}
              onChange={(e) => setForm((f) => ({ ...f, store_name: e.target.value }))}
            />
          </FormField>
          <FormField label="Desired Slug" htmlFor="app-slug">
            <Input
              id="app-slug"
              value={form.desired_slug}
              onChange={(e) => setForm((f) => ({ ...f, desired_slug: e.target.value }))}
            />
          </FormField>
          <FormField label="Business Type" htmlFor="app-type" required>
            <Select
              id="app-type"
              value={form.business_type}
              onChange={(e) => setForm((f) => ({ ...f, business_type: e.target.value }))}
            >
              <option value="individual">Individual / Sole Trader</option>
              <option value="sole_proprietorship">Sole Proprietorship</option>
              <option value="partnership">Partnership</option>
              <option value="llp">Limited Liability Partnership (LLP)</option>
              <option value="private_limited">Private Limited Company</option>
              <option value="public_limited">Public Limited Company</option>
              <option value="other">Other</option>
            </Select>
          </FormField>
          <FormField label="Registration Number" htmlFor="app-reg">
            <Input
              id="app-reg"
              value={form.registration_number}
              onChange={(e) =>
                setForm((f) => ({ ...f, registration_number: e.target.value }))
              }
            />
          </FormField>
          <FormField label="Applicant Designation" htmlFor="app-desig">
            <Input
              id="app-desig"
              value={form.applicant_designation}
              onChange={(e) =>
                setForm((f) => ({ ...f, applicant_designation: e.target.value }))
              }
              placeholder="Founder / Director"
            />
          </FormField>
          <FormField label="Business Email" htmlFor="app-email" required>
            <Input
              id="app-email"
              type="email"
              value={form.business_email}
              onChange={(e) => setForm((f) => ({ ...f, business_email: e.target.value }))}
            />
          </FormField>
          <FormField label="Business Phone" htmlFor="app-phone" required>
            <Input
              id="app-phone"
              value={form.business_phone}
              onChange={(e) => setForm((f) => ({ ...f, business_phone: e.target.value }))}
            />
          </FormField>
          <FormField label="Business Address" htmlFor="app-addr" className="sm:col-span-2">
            <Input
              id="app-addr"
              value={form.address_line}
              onChange={(e) => setForm((f) => ({ ...f, address_line: e.target.value }))}
            />
          </FormField>
          <FormField label="City" htmlFor="app-city">
            <Input
              id="app-city"
              value={form.city}
              onChange={(e) => setForm((f) => ({ ...f, city: e.target.value }))}
            />
          </FormField>
          <FormField label="State" htmlFor="app-state">
            <Input
              id="app-state"
              value={form.state}
              onChange={(e) => setForm((f) => ({ ...f, state: e.target.value }))}
            />
          </FormField>
          <FormField label="Postal Code" htmlFor="app-postal">
            <Input
              id="app-postal"
              value={form.postal_code}
              onChange={(e) => setForm((f) => ({ ...f, postal_code: e.target.value }))}
            />
          </FormField>
          <FormField label="Country" htmlFor="app-country">
            <Input
              id="app-country"
              value={form.country}
              onChange={(e) => setForm((f) => ({ ...f, country: e.target.value }))}
            />
          </FormField>
          <FormField
            label="Business Description"
            htmlFor="app-desc"
            className="sm:col-span-2"
          >
            <Textarea
              id="app-desc"
              rows={3}
              value={form.business_description}
              onChange={(e) =>
                setForm((f) => ({ ...f, business_description: e.target.value }))
              }
            />
          </FormField>
        </div>
      </Dialog>

      {/* Supporting Documents Modal */}
      <Dialog
        open={Boolean(docApp)}
        onClose={() => setDocApp(null)}
        title={`Documents · ${docApp?.store_name || ""}`}
      >
        <div className="space-y-4">
          {Array.isArray(docApp?.documents) && docApp.documents.length > 0 ? (
            <ul className="space-y-2">
              {docApp.documents.map((d) => (
                <li
                  key={d.public_id}
                  className="flex items-center justify-between gap-2 rounded border border-border px-3 py-2 text-xs"
                >
                  <div>
                    <div className="font-medium text-fg">{d.original_filename}</div>
                    <div className="text-fg-muted">
                      {formatStatusLabel(d.document_type)} · v{d.version} ·{" "}
                      {formatStatusLabel(d.review_status)}
                    </div>
                  </div>
                  <Button
                    size="xs"
                    variant="ghost"
                    disabled={deleteDocMutation.isPending}
                    onClick={() =>
                      deleteDocMutation.mutate({
                        applicationUuid: docApp.public_id,
                        documentUuid: d.public_id,
                      })
                    }
                    aria-label="Delete document"
                  >
                    <Trash2 className="h-3.5 w-3.5 text-danger" />
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-fg-muted">No supporting documents uploaded yet.</p>
          )}

          <div className="space-y-3 border-t border-border pt-3">
            <FormField label="Document Type" htmlFor="doc-type">
              <Select
                id="doc-type"
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
              >
                <option value="business_registration">Business Registration Certificate</option>
                <option value="tax_certificate">Tax / GST Certificate</option>
                <option value="identity_proof">Applicant Identity Proof</option>
                <option value="address_proof">Business Address Proof</option>
                <option value="bank_proof">Bank Account Proof</option>
                <option value="other">Other Supporting Document</option>
              </Select>
            </FormField>
            <FormField label="Upload Document (PDF / Image)" htmlFor="doc-file">
              <Input
                id="doc-file"
                type="file"
                onChange={(e) => setDocFile(e.target.files?.[0] || null)}
              />
            </FormField>
            <div className="flex justify-end">
              <Button
                loading={uploadDocMutation.isPending}
                onClick={() => uploadDocMutation.mutate()}
              >
                Upload Document
              </Button>
            </div>
          </div>
        </div>
      </Dialog>
    </div>
  );
}
