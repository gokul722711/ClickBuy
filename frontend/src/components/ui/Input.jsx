import { cn } from "@/lib/utils";

/**
 * Styled text/email/password/search input primitive.
 */
export function Input({ className, type = "text", invalid = false, ...props }) {
  return (
    <input
      type={type}
      aria-invalid={invalid || undefined}
      className={cn(
        "flex h-10 w-full rounded-md border bg-bg px-3 py-2 text-sm text-fg placeholder:text-fg-muted transition-colors disabled:cursor-not-allowed disabled:bg-surface disabled:opacity-60",
        invalid
          ? "border-danger focus-visible:outline-danger"
          : "border-border-strong hover:border-fg-muted",
        className,
      )}
      {...props}
    />
  );
}
