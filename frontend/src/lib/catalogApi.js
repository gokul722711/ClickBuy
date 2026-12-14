import { apiGet } from "./apiClient.js";

/**
 * Fetch the active hierarchical category tree (`GET /api/v1/categories/`).
 */
export function fetchCategories({ signal } = {}) {
  return apiGet("/categories/", { signal });
}

/**
 * Fetch direct and inherited attributes/filter options for a category slug.
 */
export function fetchCategoryAttributes(slug, { signal } = {}) {
  return apiGet(`/categories/${encodeURIComponent(slug)}/attributes/`, {
    signal,
  });
}

/**
 * Fetch active public canonical brands (`GET /api/v1/brands/`).
 */
export function fetchBrands({ signal } = {}) {
  return apiGet("/brands/", { signal });
}

/**
 * Search and filter public canonical products (`GET /api/v1/products/`).
 * Supports `q`, `category`, `brand`, `min_price`, `max_price`, `in_stock`, `sort`,
 * `page`, and dynamic `attr.<code_name>` keys.
 */
export function fetchProducts(params = {}, { signal } = {}) {
  return apiGet("/products/", { params, signal });
}

/**
 * Fetch a published canonical product with specs, variants, offers, and media.
 */
export function fetchProductDetail(slug, { signal } = {}) {
  return apiGet(`/products/${encodeURIComponent(slug)}/`, { signal });
}
