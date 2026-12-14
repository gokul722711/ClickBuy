import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * Native accessible <select> control styled consistently with ClickBuy tokens.
 */
export function Select({ className, invalid = false, children, ...props }) {
  return (
    <div className="relative">
      <select
        aria-invalid={invalid || undefined}
        className={cn(
          "h-10 w-full appearance-none rounded-md border bg-bg pr-9 pl-3 text-sm text-fg transition-colors disabled:cursor-not-allowed disabled:bg-surface disabled:opacity-60",
          invalid
            ? "border-danger focus-visible:outline-danger"
            : "border-border-strong hover:border-fg-muted",
          className,
        )}
        {...props}
      >
        {children}
      </select>
      <ChevronDown
        className="pointer-events-none absolute top-1/2 right-3 h-4 w-4 -translate-y-1/2 text-fg-muted"
        aria-hidden="true"
      />
    </div>
  );
}
