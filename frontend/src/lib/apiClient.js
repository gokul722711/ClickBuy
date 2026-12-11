const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000/api/v1";

/**
 * Execute an API request against the ClickBuy Django backend.
 * Includes credentials for Django Session Authentication.
 *
 * @param {string} path - Path relative to `/api/v1` (e.g. `/health/`).
 * @param {RequestInit} [options]
 * @returns {Promise<any>}
 */
export async function apiRequest(path, options = {}) {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${API_BASE_URL}${normalizedPath}`;

  const response = await fetch(url, {
    credentials: "include",
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(payload?.error?.message || `API request failed (${response.status})`);
    error.status = response.status;
    error.payload = payload;
    throw error;
  }

  return payload;
}

/**
 * Fetch backend health and database connectivity status.
 * @returns {Promise<{status: string, database: string, broker: string}>}
 */
export function fetchHealthStatus() {
  return apiRequest("/health/", { method: "GET", cache: "no-store" });
}
