const AUTH_ROUTES = new Set([
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/verify-email",
  "/superadmin/login",
]);

/**
 * Validate a post-authentication redirect path strictly to prevent open redirects
 * and auth redirect loops. Allows only relative single-slash internal paths.
 *
 * @param {string | null | undefined} candidate
 * @param {string} [fallback="/"]
 * @returns {string}
 */
export function getSafeRedirectPath(candidate, fallback = "/") {
  if (!candidate || typeof candidate !== "string") {
    return fallback;
  }
  const trimmed = candidate.trim();
  if (
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//") ||
    trimmed.startsWith("/\\") ||
    trimmed.includes("://")
  ) {
    return fallback;
  }
  const pathname = trimmed.split("?")[0].split("#")[0];
  if (AUTH_ROUTES.has(pathname)) {
    return fallback;
  }
  return trimmed;
}

/**
 * Build a login URL preserving a validated intended destination path.
 * @param {string} loginPath
 * @param {string | null | undefined} nextPath
 * @returns {string}
 */
export function buildLoginRedirectUrl(loginPath, nextPath) {
  const safeNext = getSafeRedirectPath(nextPath, "");
  if (!safeNext) return loginPath;
  return `${loginPath}?next=${encodeURIComponent(safeNext)}`;
}
