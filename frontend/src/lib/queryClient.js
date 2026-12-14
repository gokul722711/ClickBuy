import { QueryClient } from "@tanstack/react-query";
import { ApiError } from "./apiClient.js";
import { QUERY_DEFAULTS } from "./config.js";

/**
 * Create a QueryClient configured with sensible defaults for ClickBuy.
 * Avoids retrying client/auth errors (4xx) or aborted requests.
 * @returns {QueryClient}
 */
export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: QUERY_DEFAULTS.staleTime,
        gcTime: QUERY_DEFAULTS.gcTime,
        refetchOnWindowFocus: false,
        retry(failureCount, error) {
          if (error instanceof ApiError) {
            if (error.isAborted) return false;
            if (error.status >= 400 && error.status < 500) return false;
          }
          return failureCount < QUERY_DEFAULTS.retry;
        },
      },
      mutations: {
        retry: false,
      },
    },
  });
}

/**
 * Standardized top-level query key namespaces across ClickBuy domains.
 */
export const queryKeys = {
  health: ["health"],
  auth: ["auth"],
  portals: ["portals"],
  portalCurrent: ["portals", "current"],
  accountProfile: ["me", "profile"],
  accountPreferences: ["me", "preferences"],
  addresses: ["me", "addresses"],
  catalog: ["catalog"],
  cart: ["cart"],
  orders: ["orders"],
  returns: ["returns"],
  vendor: (vendorId) => ["vendor", vendorId],
  admin: ["admin"],
};
