import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { API_ORIGIN } from "./config.js";

/**
 * Merge Tailwind CSS class names safely while resolving conflicting utilities.
 * @param {...import("clsx").ClassValue} inputs
 * @returns {string}
 */
export function cn(...inputs) {
  return twMerge(clsx(inputs));
}

/**
 * Format an ISO timestamp safely for UI display.
 * @param {string|Date|null|undefined} value
 * @returns {string}
 */
export function formatDateTime(value) {
  if (!value) return "—";
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

/**
 * Format an authoritative decimal/numeric price string returned by Django.
 * @param {string|number|null|undefined} amount
 * @param {string} [currency="INR"]
 * @returns {string}
 */
export function formatCurrency(amount, currency = "INR") {
  if (amount === null || amount === undefined || amount === "") return "—";
  const num = Number(amount);
  if (Number.isNaN(num)) return String(amount);
  try {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(num);
  } catch {
    return `${currency} ${num.toFixed(2)}`;
  }
}

/**
 * Resolve a Django relative `/media/...` URL against the configured backend origin.
 * @param {string | null | undefined} url
 * @returns {string | null}
 */
export function resolveMediaUrl(url) {
  if (!url || typeof url !== "string") return null;
  if (url.startsWith("http://") || url.startsWith("https://")) {
    return url;
  }
  const normalized = url.startsWith("/") ? url : `/${url}`;
  return `${API_ORIGIN}${normalized}`;
}

/**
 * Format human-readable labels from snake_case backend status codes.
 * @param {string | null | undefined} code
 * @returns {string}
 */
export function formatStatusLabel(code) {
  if (!code || typeof code !== "string") return "Unknown";
  return code
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}
