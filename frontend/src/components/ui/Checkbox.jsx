import { cn } from "@/lib/utils";

/**
 * Accessible native checkbox paired cleanly with label text.
 */
export function Checkbox({ id, label, description, className, ...props }) {
  return (
    <div className={cn("flex items-start gap-2.5", className)}>
      <input
        id={id}
        type="checkbox"
        className="mt-0.5 h-4 w-4 shrink-0 rounded border border-border-strong accent-primary"
        {...props}
      />
      {(label || description) && (
        <div className="text-sm leading-snug">
          {label && (
            <label htmlFor={id} className="font-medium text-fg select-none">
              {label}
            </label>
          )}
          {description && (
            <p className="text-xs text-fg-muted">{description}</p>
          )}
        </div>
      )}
    </div>
  );
}
