import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { ApiError } from "./apiClient.js";

/**
 * Shared React Hook Form + Zod wrapper for ClickBuy forms.
 * Keeps schema validation consistent across Phase 6.2+ modules.
 *
 * @template T
 * @param {import("zod").ZodType<T>} schema
 * @param {Omit<import("react-hook-form").UseFormProps, "resolver">} [options]
 */
export function useZodForm(schema, options = {}) {
  return useForm({
    mode: "onTouched",
    ...options,
    resolver: zodResolver(schema),
  });
}

/**
 * Map normalized Django DRF field errors (`ApiError.details`) onto React Hook Form fields.
 * Returns any non-field message so callers can render a banner alert.
 *
 * @param {unknown} error
 * @param {(name: string, error: { type: string, message: string }) => void} setError
 * @returns {string | null}
 */
export function applyApiFieldErrors(error, setError) {
  if (!(error instanceof ApiError)) {
    return error instanceof Error ? error.message : "An unexpected error occurred.";
  }

  const details = error.details;
  let assignedFieldError = false;

  if (details && typeof details === "object") {
    for (const [field, value] of Object.entries(details)) {
      if (field === "non_field_errors" || field === "detail") continue;
      const msg = Array.isArray(value) ? String(value[0] || "") : String(value || "");
      if (msg) {
        setError(field, { type: "server", message: msg });
        assignedFieldError = true;
      }
    }
  }

  const nonField = details?.non_field_errors;
  if (Array.isArray(nonField) && nonField.length > 0) {
    return String(nonField[0]);
  }
  return assignedFieldError && error.message === "Request validation failed."
    ? "Please review the highlighted fields."
    : error.message;
}
