"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, RefreshCw } from "lucide-react";
import { fetchHealthStatus } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { ErrorState, Skeleton } from "@/components/ui/StateViews";

/**
 * Verifies live API client + TanStack Query integration against Django GET /api/v1/health/.
 */
export function FoundationHealthCard() {
  const { data, error, isPending, isFetching, refetch } = useQuery({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => fetchHealthStatus({ signal }),
  });

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div className="space-y-1">
          <CardTitle className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-primary" aria-hidden="true" />
            Backend Connectivity
          </CardTitle>
          <CardDescription>
            Live readiness check via centralized fetch client &amp; TanStack Query.
          </CardDescription>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => refetch()}
          isLoading={isFetching}
          aria-label="Refresh backend health status"
        >
          {!isFetching && <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          Refresh
        </Button>
      </CardHeader>
      <CardContent>
        {isPending ? (
          <div className="grid gap-3 sm:grid-cols-3" role="status" aria-label="Checking backend health">
            <Skeleton className="h-14 w-full" />
            <Skeleton className="h-14 w-full" />
            <Skeleton className="h-14 w-full" />
          </div>
        ) : error ? (
          <ErrorState
            title="Backend health check unavailable"
            error={error}
            onRetry={() => refetch()}
          />
        ) : (
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-md border border-border bg-surface p-3">
              <p className="text-xs text-fg-muted">API Status</p>
              <div className="mt-1 flex items-center justify-between">
                <span className="text-sm font-semibold text-fg uppercase">
                  {data?.status || "unknown"}
                </span>
                <Badge variant={data?.status === "ok" ? "success" : "danger"}>
                  {data?.status === "ok" ? "Healthy" : "Degraded"}
                </Badge>
              </div>
            </div>

            <div className="rounded-md border border-border bg-surface p-3">
              <p className="text-xs text-fg-muted">PostgreSQL</p>
              <div className="mt-1 flex items-center justify-between">
                <span className="text-sm font-semibold text-fg capitalize">
                  {data?.database || "unknown"}
                </span>
                <Badge variant={data?.database === "connected" ? "success" : "danger"}>
                  {data?.database === "connected" ? "Ready" : "Offline"}
                </Badge>
              </div>
            </div>

            <div className="rounded-md border border-border bg-surface p-3">
              <p className="text-xs text-fg-muted">Valkey Broker</p>
              <div className="mt-1 flex items-center justify-between">
                <span className="text-sm font-semibold text-fg capitalize">
                  {data?.broker || "unknown"}
                </span>
                <Badge variant={data?.broker === "connected" ? "success" : "warning"}>
                  {data?.broker === "connected" ? "Ready" : "Optional"}
                </Badge>
              </div>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
