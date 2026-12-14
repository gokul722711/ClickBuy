import { cn } from "@/lib/utils";

/**
 * Accessible multi-line textarea control.
 */
export function Textarea({ className, rows = 3, invalid = false, ...props }) {
  return (
    <textarea
      rows={rows}
      aria-invalid={invalid || undefined}
      className={cn(
        "flex w-full rounded-md border bg-bg px-3 py-2 text-sm text-fg placeholder:text-fg-muted transition-colors disabled:cursor-not-allowed disabled:bg-surface disabled:opacity-60",
        invalid
          ? "border-danger focus-visible:outline-danger"
          : "border-border-strong hover:border-fg-muted",
        className,
      )}
      {...props}
    />
  );
}
