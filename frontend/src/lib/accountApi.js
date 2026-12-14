import { apiDelete, apiGet, apiPatch, apiPost } from "./apiClient.js";

/**
 * Retrieve authenticated customer profile details (/api/v1/me/profile/).
 */
export function fetchCustomerProfile({ signal } = {}) {
  return apiGet("/me/profile/", { signal, cache: "no-store" });
}

/**
 * Update customer display name and/or phone number.
 */
export function updateCustomerProfile(payload) {
  return apiPatch("/me/profile/", payload);
}

/**
 * Retrieve independent regional/language preferences (/api/v1/me/preferences/).
 */
export function fetchUserPreferences({ signal } = {}) {
  return apiGet("/me/preferences/", { signal, cache: "no-store" });
}

/**
 * Update independent regional/language preferences.
 */
export function updateUserPreferences(payload) {
  return apiPatch("/me/preferences/", payload);
}

/**
 * List saved customer addresses (/api/v1/me/addresses/).
 */
export function fetchAddresses({ signal } = {}) {
  return apiGet("/me/addresses/", { signal, cache: "no-store" });
}

/**
 * Create a new customer delivery/billing address.
 */
export function createAddress(payload) {
  return apiPost("/me/addresses/", payload);
}

/**
 * Partially update an existing customer-owned address.
 */
export function updateAddress(addressUuid, payload) {
  return apiPatch(`/me/addresses/${addressUuid}/`, payload);
}

/**
 * Delete a customer-owned address.
 */
export function deleteAddress(addressUuid) {
  return apiDelete(`/me/addresses/${addressUuid}/`);
}
