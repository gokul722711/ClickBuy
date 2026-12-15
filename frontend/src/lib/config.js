/**
 * Centralized frontend configuration for ClickBuy (Phase 6.1).
 * Never expose secrets in NEXT_PUBLIC_* variables.
 */

const CONFIGURED_API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000/api/v1"
).replace(/\/+$/, "");

function resolveRuntimeApiBaseUrl() {
  if (typeof window === "undefined") {
    return CONFIGURED_API_BASE_URL;
  }
  try {
    const configured = new URL(CONFIGURED_API_BASE_URL);
    const currentHost = window.location.hostname;
    const isLoopbackPair =
      (currentHost === "localhost" || currentHost === "127.0.0.1") &&
      (configured.hostname === "localhost" || configured.hostname === "127.0.0.1");
    // Preserve first-party SameSite=Lax cookies when Next.js is opened on localhost while API env uses 127.0.0.1
    if (isLoopbackPair && currentHost !== configured.hostname) {
      return `${window.location.origin}/api/v1`;
    }
  } catch {
    // Keep configured base URL
  }
  return CONFIGURED_API_BASE_URL;
}

export const API_BASE_URL = resolveRuntimeApiBaseUrl();

export const API_ORIGIN = (() => {
  try {
    return new URL(API_BASE_URL).origin;
  } catch {
    return "http://127.0.0.1:8000";
  }
})();

export const APP_NAME = "ClickBuy";
export const THEME_STORAGE_KEY = "clickbuy-theme";
export const CSRF_COOKIE_NAME = "csrftoken";
export const DEFAULT_REQUEST_TIMEOUT_MS = 15000;

export const QUERY_DEFAULTS = {
  staleTime: 30 * 1000,
  gcTime: 5 * 60 * 1000,
  retry: 1,
};

export const PORTAL_CONFIG = {
  customer: {
    id: "customer",
    label: "Marketplace",
    description: "Centralized multi-vendor storefront",
    basePath: "/",
  },
  vendor: {
    id: "vendor",
    label: "Vendor Portal",
    description: "Catalog, inventory, fulfilment & operational analytics",
    basePath: "/vendor",
  },
  admin: {
    id: "admin",
    label: "Super Admin",
    description: "Platform governance, moderation & administration",
    basePath: "/superadmin",
  },
};
