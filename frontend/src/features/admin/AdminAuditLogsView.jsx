"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Eye, FileSearch } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Dialog } from "@/components/ui/Dialog";
import { Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { fetchAdminAuditLogs } from "@/lib/adminApi";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatDateTime } from "@/lib/utils";

/**
 * Super Admin immutable audit log explorer (`/superadmin/audit`).
 */
export function AdminAuditLogsView() {
  const [searchText, setSearchText] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [actorEmail, setActorEmail] = useState("");
  const [createdAfter, setCreatedAfter] = useState("");
  const [createdBefore, setCreatedBefore] = useState("");
  const [page, setPage] = useState(1);
  const [selectedLog, setSelectedLog] = useState(null);

  const logsQuery = useQuery({
    queryKey: [
      ...queryKeys.admin,
      "audit-logs",
      { searchText, actionFilter, actorEmail, createdAfter, createdBefore, page },
    ],
    queryFn: ({ signal }) =>
      fetchAdminAuditLogs(
        {
          q: searchText.trim() || undefined,
          action: actionFilter.trim() || undefined,
          actor_email: actorEmail.trim() || undefined,
          created_after: createdAfter || undefined,
          created_before: createdBefore || undefined,
          page,
        },
        { signal },
      ),
  });

  const logs = Array.isArray(logsQuery.data?.results) ? logsQuery.data.results : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Security & Compliance"
        title="Platform Audit Logs"
        description="Immutable audit log entries across RBAC, vendor onboarding, catalogue moderation, orders, and refunds."
      />

      <Card>
        <CardContent className="grid gap-3 py-4 sm:grid-cols-2 lg:grid-cols-5">
          <Input
            value={searchText}
            onChange={(e) => {
              setSearchText(e.target.value);
              setPage(1);
            }}
            placeholder="Keyword / target ID..."
            aria-label="Search audit logs"
          />
          <Input
            value={actionFilter}
            onChange={(e) => {
              setActionFilter(e.target.value);
              setPage(1);
            }}
            placeholder="Action code..."
            aria-label="Filter by action"
          />
          <Input
            value={actorEmail}
            onChange={(e) => {
              setActorEmail(e.target.value);
              setPage(1);
            }}
            placeholder="Actor email..."
            aria-label="Filter by actor email"
          />
          <Input
            type="date"
            value={createdAfter}
            onChange={(e) => {
              setCreatedAfter(e.target.value);
              setPage(1);
            }}
            aria-label="Created after"
          />
          <Input
            type="date"
            value={createdBefore}
            onChange={(e) => {
              setCreatedBefore(e.target.value);
              setPage(1);
            }}
            aria-label="Created before"
          />
        </CardContent>
      </Card>

      {logsQuery.isLoading ? (
        <PageLoadingState label="Loading audit records..." />
      ) : logsQuery.isError ? (
        <ErrorState
          title="Unable to load audit logs"
          message={getErrorMessage(logsQuery.error)}
          onRetry={() => logsQuery.refetch()}
        />
      ) : logs.length === 0 ? (
        <EmptyState title="No audit log entries match this filter" />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileSearch className="h-4 w-4 text-primary" aria-hidden="true" />
              Audit Records ({logsQuery.data?.count ?? logs.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                <tr>
                  <th className="px-4 py-3">Timestamp</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Target</th>
                  <th className="px-4 py-3">IP</th>
                  <th className="px-4 py-3 text-right">Diff</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {logs.map((log) => (
                  <tr key={log.public_id}>
                    <td className="px-4 py-3 text-xs text-fg-muted">
                      {formatDateTime(log.created_at)}
                    </td>
                    <td className="px-4 py-3 text-xs">{log.actor_email || "System"}</td>
                    <td className="px-4 py-3 font-mono text-xs font-medium text-fg">
                      {log.action}
                    </td>
                    <td className="px-4 py-3 text-xs text-fg-muted">
                      {log.target_type} ({log.target_id})
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-fg-muted">
                      {log.ip_address || "—"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Button
                        size="xs"
                        variant="outline"
                        onClick={() => setSelectedLog(log)}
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

      <Dialog
        open={Boolean(selectedLog)}
        onClose={() => setSelectedLog(null)}
        title={`Audit Entry · ${selectedLog?.action || ""}`}
        className="max-w-xl"
      >
        {selectedLog ? (
          <div className="space-y-2 text-xs">
            <div>
              <strong>Actor:</strong> {selectedLog.actor_email || "System"} (
              {selectedLog.actor_public_id || "—"})
            </div>
            <div>
              <strong>Target:</strong> {selectedLog.target_type} · {selectedLog.target_id}
            </div>
            <pre className="max-h-72 overflow-auto rounded border border-border bg-surface-subtle p-3 font-mono text-[11px]">
              {JSON.stringify(selectedLog.changes || {}, null, 2)}
            </pre>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}
