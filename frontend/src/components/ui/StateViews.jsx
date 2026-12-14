import { AlertTriangle, Inbox, Loader2, RefreshCw } from "lucide-react";
import { cn } from "@/lib/utils";
import { getErrorMessage } from "@/lib/apiClient";
import { Button } from "./Button";

/**
 * Inline loading spinner indicator.
 */
export function LoadingSpinner({ label = "Loading", className }) {
  return (
    <div
      role="status"
      className={cn("inline-flex items-center gap-2 text-sm text-fg-secondary", className)}
    >
      <Loader2 className="h-4 w-4 animate-spin text-primary" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

/**
 * Animated skeleton placeholder block respecting reduced motion.
 */
export function Skeleton({ className }) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "animate-pulse rounded-md bg-surface-muted motion-reduce:animate-none",
        className,
      )}
    />
  );
}

/**
 * Full-panel loading placeholder layout.
 */
export function PageLoadingState({ label = "Loading content..." }) {
  return (
    <div
      role="status"
      aria-label={label}
      className="space-y-4 rounded-lg border border-border bg-surface-elevated p-6"
    >
      <Skeleton className="h-6 w-48" />
      <Skeleton className="h-4 w-72 max-w-full" />
      <div className="grid gap-3 pt-2 sm:grid-cols-3">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    </div>
  );
}

/**
 * Understandable empty-state panel with optional primary action.
 */
export function EmptyState({
  icon: Icon = Inbox,
  title = "Nothing here yet",
  description = "No items matched your current view.",
  action,
  className,
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-lg border border-dashed border-border-strong bg-surface px-6 py-12 text-center",
        className,
      )}
    >
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full border border-border bg-surface-elevated text-fg-muted">
        <Icon className="h-5 w-5" aria-hidden="true" />
      </div>
      <h3 className="text-base font-semibold text-fg">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-fg-secondary">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

/**
 * Safe error-state alert with optional retry action.
 */
export function ErrorState({
  title = "Unable to load data",
  error,
  message,
  onRetry,
  className,
}) {
  const displayMessage =
    message || getErrorMessage(error, "An unexpected error occurred while loading this section.");

  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-start justify-between gap-4 rounded-lg border border-danger/35 bg-danger-soft p-5 sm:flex-row sm:items-center",
        className,
      )}
    >
      <div className="flex items-start gap-3">
        <AlertTriangle
          className="mt-0.5 h-5 w-5 shrink-0 text-danger"
          aria-hidden="true"
        />
        <div>
          <h3 className="text-sm font-semibold text-fg">{title}</h3>
          <p className="mt-0.5 text-sm text-fg-secondary">{displayMessage}</p>
        </div>
      </div>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry} className="shrink-0">
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </Button>
      )}
    </div>
  );
}
