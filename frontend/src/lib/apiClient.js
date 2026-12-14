import {
  API_BASE_URL,
  CSRF_COOKIE_NAME,
  DEFAULT_REQUEST_TIMEOUT_MS,
} from "./config.js";

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS", "TRACE"]);
let csrfBootstrapPromise = null;
let unauthorizedHandler = null;

/**
 * Register a single listener notified when a protected API request fails due to
 * expired or missing authentication (HTTP 401 or DRF `not_authenticated`).
 * Returns an unsubscribe callback.
 *
 * @param {(error: ApiError) => void} handler
 * @returns {() => void}
 */
export function registerUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
  return () => {
    if (unauthorizedHandler === handler) {
      unauthorizedHandler = null;
    }
  };
}

/**
 * Determine whether an error indicates missing or expired authentication.
 * Distinguishes DRF SessionAuthentication's `not_authenticated` 403 from true RBAC 403.
 * @param {unknown} error
 * @returns {boolean}
 */
export function isUnauthenticatedError(error) {
  return (
    error instanceof ApiError &&
    (error.status === 401 || error.code === "not_authenticated")
  );
}

/**
 * Determine whether an error indicates an authenticated user lacks RBAC/portal permission.
 * @param {unknown} error
 * @returns {boolean}
 */
export function isPermissionDeniedError(error) {
  return (
    error instanceof ApiError &&
    error.status === 403 &&
    error.code !== "not_authenticated"
  );
}

/**
 * Structured error returned by the centralized ClickBuy API client.
 */
export class ApiError extends Error {
  /**
   * @param {string} message
   * @param {object} [meta]
   * @param {number} [meta.status]
   * @param {string} [meta.code]
   * @param {Record<string, any>} [meta.details]
   * @param {boolean} [meta.isAborted]
   * @param {boolean} [meta.isNetworkError]
   */
  constructor(
    message,
    {
      status = 0,
      code = "api_error",
      details = {},
      isAborted = false,
      isNetworkError = false,
    } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.isAborted = isAborted;
    this.isNetworkError = isNetworkError;
  }
}

/**
 * Extract a user-safe message from an unknown thrown error.
 * @param {unknown} error
 * @param {string} [fallback="Something went wrong. Please try again."]
 * @returns {string}
 */
export function getErrorMessage(
  error,
  fallback = "Something went wrong. Please try again.",
) {
  if (error instanceof ApiError) {
    return error.message || fallback;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
}

/**
 * Read a cookie value by name in browser contexts.
 * @param {string} name
 * @returns {string | null}
 */
export function getCookie(name) {
  if (typeof document === "undefined" || !document.cookie) {
    return null;
  }
  const cookies = document.cookie.split(";");
  for (const rawCookie of cookies) {
    const cookie = rawCookie.trim();
    if (cookie.startsWith(`${name}=`)) {
      return decodeURIComponent(cookie.slice(name.length + 1));
    }
  }
  return null;
}

/**
 * Build a URL from an API-relative path and optional query parameters.
 * @param {string} path
 * @param {Record<string, string | number | boolean | null | undefined>} [params]
 * @returns {string}
 */
export function buildApiUrl(path, params) {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${API_BASE_URL}${normalizedPath}`);
  if (params && typeof params === "object") {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }
  return url.toString();
}

/**
 * Ensure the Django CSRF cookie is present before executing state-changing requests.
 * Deduplicates concurrent bootstrap requests.
 * @param {AbortSignal} [signal]
 * @returns {Promise<string | null>}
 */
export async function ensureCsrfCookie(signal) {
  const existing = getCookie(CSRF_COOKIE_NAME);
  if (existing) {
    return existing;
  }

  if (!csrfBootstrapPromise) {
    csrfBootstrapPromise = fetch(buildApiUrl("/auth/csrf/"), {
      method: "GET",
      credentials: "include",
      cache: "no-store",
      signal,
    })
      .then((res) => {
        if (!res.ok) {
          throw new ApiError("Unable to initialize security session.", {
            status: res.status,
            code: "csrf_bootstrap_failed",
          });
        }
        return getCookie(CSRF_COOKIE_NAME);
      })
      .finally(() => {
        csrfBootstrapPromise = null;
      });
  }

  return csrfBootstrapPromise;
}

/**
 * Parse a fetch Response body cleanly for JSON, empty, or plain-text responses.
 * @param {Response} response
 * @returns {Promise<any>}
 */
async function parseResponseBody(response) {
  if (response.status === 204 || response.status === 205) {
    return null;
  }
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return response.json().catch(() => null);
  }
  const text = await response.text().catch(() => "");
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return { rawText: text };
  }
}

/**
 * Execute an HTTP request against the ClickBuy Django REST API using native fetch.
 *
 * - Sends `credentials: "include"` for Django Session Authentication (`R-02`).
 * - Bootstraps & injects `X-CSRFToken` on unsafe HTTP methods.
 * - Supports request cancellation (`signal`) and request timeouts (`timeoutMs`).
 * - Normalizes Django `{ error: { code, message, details } }` error envelopes.
 *
 * @param {string} path
 * @param {RequestInit & {
 *   params?: Record<string, any>,
 *   data?: any,
 *   vendorId?: string,
 *   timeoutMs?: number,
 * }} [options]
 * @returns {Promise<any>}
 */
export async function apiRequest(path, options = {}) {
  const {
    method = "GET",
    params,
    data,
    body: rawBody,
    headers: customHeaders = {},
    signal: callerSignal,
    vendorId,
    timeoutMs = DEFAULT_REQUEST_TIMEOUT_MS,
    skipUnauthorizedHandler = false,
    ...restOptions
  } = options;

  const upperMethod = String(method).toUpperCase();
  const isUnsafe = !SAFE_METHODS.has(upperMethod);

  const timeoutController = new AbortController();
  let didTimeout = false;
  const timeoutId =
    timeoutMs > 0
      ? setTimeout(() => {
          didTimeout = true;
          timeoutController.abort();
        }, timeoutMs)
      : null;

  const onCallerAbort = () => {
    timeoutController.abort();
  };

  if (callerSignal) {
    if (callerSignal.aborted) {
      if (timeoutId) clearTimeout(timeoutId);
      throw new ApiError("Request was cancelled.", {
        code: "request_aborted",
        isAborted: true,
      });
    }
    callerSignal.addEventListener("abort", onCallerAbort, { once: true });
  }

  try {
    const requestHeaders = {
      Accept: "application/json",
      ...customHeaders,
    };

    const payloadBody = data !== undefined ? data : rawBody;
    const isFormData =
      typeof FormData !== "undefined" && payloadBody instanceof FormData;

    if (!isFormData && payloadBody !== undefined && !requestHeaders["Content-Type"]) {
      requestHeaders["Content-Type"] = "application/json";
    }

    if (vendorId) {
      requestHeaders["X-Vendor-ID"] = String(vendorId);
    }

    if (isUnsafe && typeof document !== "undefined") {
      const csrfToken = await ensureCsrfCookie(timeoutController.signal);
      if (csrfToken && !requestHeaders["X-CSRFToken"]) {
        requestHeaders["X-CSRFToken"] = csrfToken;
      }
    }

    const encodedBody =
      payloadBody === undefined
        ? undefined
        : isFormData || typeof payloadBody === "string"
          ? payloadBody
          : JSON.stringify(payloadBody);

    const response = await fetch(buildApiUrl(path, params), {
      credentials: "include",
      ...restOptions,
      method: upperMethod,
      headers: requestHeaders,
      body: encodedBody,
      signal: timeoutController.signal,
    });

    const parsed = await parseResponseBody(response);

    if (!response.ok) {
      const apiErr = parsed?.error;
      const fallbackMessage =
        response.status === 401
          ? "Authentication is required."
          : response.status === 403
            ? "You do not have permission to perform this action."
            : response.status === 404
              ? "The requested resource was not found."
              : `Request failed with status ${response.status}.`;

      const message =
        apiErr?.message ||
        (typeof parsed?.failure_reason === "string" && parsed.failure_reason) ||
        (typeof parsed?.detail === "string" && parsed.detail) ||
        fallbackMessage;

      const apiError = new ApiError(message, {
        status: response.status,
        code: apiErr?.code || `http_${response.status}`,
        details: apiErr?.details || (parsed && typeof parsed === "object" ? parsed : {}),
      });
      if (
        !skipUnauthorizedHandler &&
        unauthorizedHandler &&
        isUnauthenticatedError(apiError)
      ) {
        unauthorizedHandler(apiError);
      }
      throw apiError;
    }

    return parsed;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err?.name === "AbortError") {
      if (didTimeout) {
        throw new ApiError("The request timed out. Please try again.", {
          code: "request_timeout",
          isAborted: true,
        });
      }
      throw new ApiError("Request was cancelled.", {
        code: "request_aborted",
        isAborted: true,
      });
    }
    throw new ApiError("Unable to reach the ClickBuy API server.", {
      code: "network_error",
      isNetworkError: true,
    });
  } finally {
    if (timeoutId) clearTimeout(timeoutId);
    if (callerSignal) {
      callerSignal.removeEventListener("abort", onCallerAbort);
    }
  }
}

/**
 * Convenience GET helper.
 * @param {string} path
 * @param {object} [options]
 */
export function apiGet(path, options = {}) {
  return apiRequest(path, { ...options, method: "GET" });
}

/**
 * Convenience POST helper.
 * @param {string} path
 * @param {any} [data]
 * @param {object} [options]
 */
export function apiPost(path, data, options = {}) {
  return apiRequest(path, { ...options, method: "POST", data });
}

/**
 * Convenience PATCH helper.
 * @param {string} path
 * @param {any} [data]
 * @param {object} [options]
 */
export function apiPatch(path, data, options = {}) {
  return apiRequest(path, { ...options, method: "PATCH", data });
}

/**
 * Convenience PUT helper.
 * @param {string} path
 * @param {any} [data]
 * @param {object} [options]
 */
export function apiPut(path, data, options = {}) {
  return apiRequest(path, { ...options, method: "PUT", data });
}

/**
 * Convenience DELETE helper.
 * @param {string} path
 * @param {object} [options]
 */
export function apiDelete(path, options = {}) {
  return apiRequest(path, { ...options, method: "DELETE" });
}

/**
 * Fetch backend health and PostgreSQL/Valkey readiness status.
 * @param {{ signal?: AbortSignal }} [options]
 * @returns {Promise<{ status: string, database: string, broker: string }>}
 */
export function fetchHealthStatus(options = {}) {
  return apiGet("/health/", {
    cache: "no-store",
    signal: options.signal,
  });
}
