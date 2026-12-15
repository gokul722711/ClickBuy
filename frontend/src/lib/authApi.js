import { apiGet, apiPost } from "./apiClient.js";

/**
 * Retrieve the currently authenticated user's profile and customer role summary.
 * Uses skipUnauthorizedHandler because 401/not_authenticated is expected for guests.
 */
export function fetchCurrentUser({ signal } = {}) {
  return apiGet("/auth/me/", {
    signal,
    cache: "no-store",
    skipUnauthorizedHandler: true,
  });
}

/**
 * Authenticate with email + password using Django Session Authentication.
 */
export function loginWithPassword({ email, password }) {
  return apiPost("/auth/login/", { email, password });
}

/**
 * Register a new ClickBuy customer account and establish an authenticated session.
 */
export function registerCustomer({ email, password, full_name, phone_number = "" }) {
  return apiPost("/auth/register/", {
    email,
    password,
    full_name,
    phone_number,
  });
}

/**
 * Atomically register a ClickBuy user account together with a DRAFT VendorApplication
 * (never auto-creating an approved Vendor or VendorMembership).
 */
export function registerVendor(payload) {
  return apiPost("/vendors/register/", payload);
}

/**
 * End the current authenticated Django session (CSRF protected).
 */
export function logoutSession() {
  return apiPost("/auth/logout/", {});
}

/**
 * Send or resend an email verification link.
 */
export function sendVerificationEmail({ email } = {}) {
  return apiPost("/auth/email/verification/send/", email ? { email } : {});
}

/**
 * Confirm email verification using uid + single-use token.
 */
export function confirmEmailVerification({ uid, token }) {
  return apiPost("/auth/email/verification/confirm/", { uid, token });
}

/**
 * Request password reset instructions without disclosing account existence.
 */
export function requestPasswordReset({ email }) {
  return apiPost("/auth/password/forgot/", { email });
}

/**
 * Confirm a password reset with uid, token, and validated new password.
 */
export function confirmPasswordReset({ uid, token, new_password }) {
  return apiPost("/auth/password/reset/", { uid, token, new_password });
}

/**
 * Change password for the authenticated user while keeping the active session valid.
 */
export function changePassword({ current_password, new_password }) {
  return apiPost("/auth/password/change/", { current_password, new_password });
}

/**
 * Fetch only portal contexts the authenticated user is authorized to enter.
 */
export function fetchAvailablePortals({ signal } = {}) {
  return apiGet("/portals/", { signal, cache: "no-store" });
}

/**
 * Fetch approved active vendor memberships belonging to the user.
 */
export function fetchAvailableVendors({ signal } = {}) {
  return apiGet("/portals/vendors/", { signal, cache: "no-store" });
}

/**
 * Revalidate and retrieve the active server-side portal context.
 */
export function fetchCurrentPortalContext({ signal } = {}) {
  return apiGet("/portals/current/", { signal, cache: "no-store" });
}

/**
 * Select and store the active portal context in the server-side session.
 */
export function selectPortalContext({ portal, vendor_public_id } = {}) {
  const payload = vendor_public_id ? { portal, vendor_public_id } : { portal };
  return apiPost("/portals/select/", payload);
}

/**
 * Select or switch the active vendor organization in the server-side session.
 */
export function selectVendorContext({ vendor_public_id }) {
  return apiPost("/portals/vendors/select/", { vendor_public_id });
}

/**
 * Clear stored portal context from the server-side session.
 */
export function clearPortalContext() {
  return apiPost("/portals/clear/", {});
}
