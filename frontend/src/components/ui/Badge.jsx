import { cn } from "@/lib/utils";

const BADGE_VARIANTS = {
  default: "bg-surface-muted text-fg-secondary border-border",
  primary: "bg-primary-soft text-primary border-primary/25",
  accent: "bg-accent-soft text-accent-text border-accent/25",
  success: "bg-success-soft text-success border-success/25",
  warning: "bg-warning-soft text-warning border-warning/25",
  danger: "bg-danger-soft text-danger border-danger/25",
  outline: "bg-transparent text-fg-secondary border-border-strong",
};

/**
 * Compact status and metadata badge component.
 * @param {{ variant?: keyof typeof BADGE_VARIANTS, className?: string, children: import("react").ReactNode }} props
 */
export function Badge({ variant = "default", className, children, ...props }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium",
        BADGE_VARIANTS[variant] || BADGE_VARIANTS.default,
        className,
      )}
      {...props}
    >
      {children}
    </span>
  );
}
