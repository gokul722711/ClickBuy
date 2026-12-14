/**
 * Helpers for synchronizing catalog search, sorting, pagination, and dynamic
 * `attr.<code>` filters cleanly with Next.js URLSearchParams.
 */

export const CATALOG_SORT_OPTIONS = [
  { value: "", label: "Newest Published" },
  { value: "price_asc", label: "Price: Low to High" },
  { value: "price_desc", label: "Price: High to Low" },
  { value: "relevance", label: "Search Relevance" },
];

/**
 * Parse URLSearchParams into structured catalog query state.
 * @param {URLSearchParams | { get: (k: string) => string | null, entries: () => Iterable<[string, string]> }} searchParams
 * @param {string | null} [lockedCategorySlug]
 */
export function parseCatalogFilterState(searchParams, lockedCategorySlug = null) {
  const q = searchParams.get("q") || "";
  const category = lockedCategorySlug || searchParams.get("category") || "";
  const brand = searchParams.get("brand") || "";
  const minPrice = searchParams.get("min_price") || "";
  const maxPrice = searchParams.get("max_price") || "";
  const inStock = searchParams.get("in_stock") === "true";
  const sort = searchParams.get("sort") || "";
  const rawPage = Number.parseInt(searchParams.get("page") || "1", 10);
  const page = Number.isFinite(rawPage) && rawPage > 0 ? rawPage : 1;

  const attrFilters = {};
  for (const [key, value] of searchParams.entries()) {
    if (key.startsWith("attr.") && key.length > 5 && value !== "") {
      attrFilters[key.slice(5)] = value;
    }
  }

  return {
    q,
    category,
    brand,
    minPrice,
    maxPrice,
    inStock,
    sort,
    page,
    attrFilters,
  };
}

/**
 * Build API query object for `GET /api/v1/products/`.
 * @param {ReturnType<typeof parseCatalogFilterState>} state
 */
export function buildProductsApiParams(state) {
  const params = {
    q: state.q.trim() || undefined,
    category: state.category || undefined,
    brand: state.brand || undefined,
    min_price: state.minPrice || undefined,
    max_price: state.maxPrice || undefined,
    in_stock: state.inStock ? "true" : undefined,
    sort: state.sort || undefined,
    page: state.page > 1 ? state.page : undefined,
  };
  for (const [code, value] of Object.entries(state.attrFilters || {})) {
    if (value !== "" && value !== null && value !== undefined) {
      params[`attr.${code}`] = value;
    }
  }
  return params;
}

/**
 * Build a relative URL path reflecting updated filter mutations, resetting page to 1 unless specified.
 * @param {string} pathname
 * @param {URLSearchParams} currentParams
 * @param {Record<string, string | null | undefined>} updates
 * @param {{ preservePage?: boolean, lockedCategorySlug?: string | null }} [opts]
 */
export function buildUpdatedCatalogUrl(
  pathname,
  currentParams,
  updates,
  { preservePage = false, lockedCategorySlug = null } = {},
) {
  const next = new URLSearchParams(currentParams.toString());
  if (!preservePage) {
    next.delete("page");
  }

  for (const [key, value] of Object.entries(updates)) {
    if (lockedCategorySlug && key === "category") continue;
    if (value === null || value === undefined || value === "") {
      next.delete(key);
    } else {
      next.set(key, String(value));
    }
  }

  if (next.get("category") !== currentParams.get("category")) {
    for (const key of [...next.keys()]) {
      if (key.startsWith("attr.")) {
        next.delete(key);
      }
    }
  }

  const qs = next.toString();
  return qs ? `${pathname}?${qs}` : pathname;
}

/**
 * Flatten hierarchical category tree into ordered option entries.
 */
export function flattenCategories(nodes = [], depth = 0) {
  const list = [];
  for (const node of nodes) {
    list.push({
      public_id: node.public_id,
      slug: node.slug,
      name: node.name,
      depth,
      children: node.children || [],
    });
    if (Array.isArray(node.children) && node.children.length > 0) {
      list.push(...flattenCategories(node.children, depth + 1));
    }
  }
  return list;
}

/**
 * Find category node and breadcrumb trail matching a slug in a category tree.
 */
export function findCategoryTrail(nodes = [], targetSlug, trail = []) {
  for (const node of nodes) {
    const nextTrail = [...trail, node];
    if (node.slug === targetSlug) {
      return { node, trail: nextTrail };
    }
    if (Array.isArray(node.children) && node.children.length > 0) {
      const found = findCategoryTrail(node.children, targetSlug, nextTrail);
      if (found) return found;
    }
  }
  return null;
}
