import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

const VARIANT_CLASSES = {
  primary:
    "bg-primary text-primary-fg hover:bg-primary-hover shadow-xs",
  secondary:
    "bg-surface-muted text-fg hover:bg-border",
  accent:
    "bg-accent-hover text-accent-fg hover:opacity-95 shadow-xs",
  outline:
    "border border-border-strong bg-bg text-fg hover:bg-surface",
  ghost:
    "bg-transparent text-fg-secondary hover:bg-surface-muted hover:text-fg",
  danger:
    "bg-danger text-danger-fg hover:bg-danger-hover shadow-xs",
};

const SIZE_CLASSES = {
  sm: "h-8 px-3 text-xs gap-1.5",
  md: "h-10 px-4 text-sm gap-2",
  lg: "h-11 px-5 text-sm gap-2",
  icon: "h-9 w-9 p-0",
};

/**
 * Compute consistent Tailwind button classes for <button> or Next.js <Link>.
 * @param {{ variant?: keyof typeof VARIANT_CLASSES, size?: keyof typeof SIZE_CLASSES, className?: string }} [opts]
 */
export function buttonVariants({
  variant = "primary",
  size = "md",
  className,
} = {}) {
  return cn(
    "inline-flex items-center justify-center rounded-md font-medium whitespace-nowrap transition-colors select-none disabled:pointer-events-none disabled:opacity-50",
    VARIANT_CLASSES[variant] || VARIANT_CLASSES.primary,
    SIZE_CLASSES[size] || SIZE_CLASSES.md,
    className,
  );
}

/**
 * Accessible button primitive supporting variants, sizes, and loading spinner state.
 * @param {object} props
 */
export function Button({
  variant = "primary",
  size = "md",
  type = "button",
  isLoading = false,
  disabled = false,
  className,
  children,
  ...props
}) {
  return (
    <button
      type={type}
      disabled={disabled || isLoading}
      aria-busy={isLoading || undefined}
      className={buttonVariants({ variant, size, className })}
      {...props}
    >
      {isLoading && (
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
      )}
      {children}
    </button>
  );
}
