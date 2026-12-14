import { cn } from "@/lib/utils";

/**
 * Accessible form label component with optional required indicator.
 */
export function Label({ htmlFor, required = false, className, children, ...props }) {
  return (
    <label
      htmlFor={htmlFor}
      className={cn(
        "block text-sm font-medium text-fg select-none",
        className,
      )}
      {...props}
    >
      {children}
      {required && (
        <span className="ml-1 text-danger" aria-hidden="true">
          *
        </span>
      )}
    </label>
  );
}
