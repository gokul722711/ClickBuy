import { apiDelete, apiGet, apiPatch, apiPost } from "./apiClient.js";

/**
 * Retrieve guest session or authenticated multi-vendor cart summary (`GET /api/v1/cart/`).
 */
export function fetchCart({ signal } = {}) {
  return apiGet("/cart/", { signal, cache: "no-store" });
}

/**
 * Add a vendor offer line to the active guest or customer cart (`POST /api/v1/cart/items/`).
 */
export function addCartItem({ vendor_offer_public_id, quantity = 1 }) {
  return apiPost("/cart/items/", { vendor_offer_public_id, quantity });
}

/**
 * Update quantity for a cart line item (`PATCH /api/v1/cart/items/{item_uuid}/`).
 */
export function updateCartItem(itemUuid, { quantity }) {
  return apiPatch(`/cart/items/${itemUuid}/`, { quantity });
}

/**
 * Remove a line item from the active cart (`DELETE /api/v1/cart/items/{item_uuid}/`).
 */
export function removeCartItem(itemUuid) {
  return apiDelete(`/cart/items/${itemUuid}/`);
}

/**
 * Revalidate all cart offers, inventory availability & live unit prices (`POST /api/v1/cart/validate/`).
 */
export function validateCart({ sync_prices = true } = {}) {
  return apiPost("/cart/validate/", { sync_prices });
}

/**
 * Idempotently merge any active guest session cart into the authenticated customer's cart.
 */
export function mergeGuestCart() {
  return apiPost("/cart/merge/", {});
}
