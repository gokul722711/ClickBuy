import { Label } from "./Label";
import { cn } from "@/lib/utils";

/**
 * Reusable accessible form field wrapper linking label, hint, error text, and control.
 * @param {object} props
 * @param {string} props.id
 * @param {string} props.label
 * @param {string} [props.hint]
 * @param {string} [props.error]
 * @param {boolean} [props.required]
 * @param {string} [props.className]
 * @param {import("react").ReactNode | ((ariaProps: { id: string, "aria-describedby": string | undefined, invalid: boolean }) => import("react").ReactNode)} props.children
 */
export function FormField({
  id,
  label,
  hint,
  error,
  required = false,
  className,
  children,
}) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <Label htmlFor={id} required={required}>
        {label}
      </Label>
      {typeof children === "function"
        ? children({
            id,
            invalid: Boolean(error),
            "aria-describedby": describedBy,
          })
        : children}
      {hint && (
        <p id={hintId} className="text-xs text-fg-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="text-xs font-medium text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
