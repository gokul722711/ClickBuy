"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Filter, Package, Search, X } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Checkbox } from "@/components/ui/Checkbox";
import { Input } from "@/components/ui/Input";
import { Label } from "@/components/ui/Label";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/StateViews";
import {
  fetchBrands,
  fetchCategories,
  fetchCategoryAttributes,
  fetchProducts,
} from "@/lib/catalogApi";
import { queryKeys } from "@/lib/queryClient";
import { ProductCard } from "./ProductCard";
import {
  CATALOG_SORT_OPTIONS,
  buildProductsApiParams,
  buildUpdatedCatalogUrl,
  findCategoryTrail,
  flattenCategories,
  parseCatalogFilterState,
} from "./catalogFilters";

/**
 * Search, category-metadata attribute filter, sort, and paginated product explorer.
 * Shared cleanly between `/products` and `/categories/[slug]`.
 *
 * @param {{ lockedCategorySlug?: string | null }} [props]
 */
export function ProductCatalogExplorer({ lockedCategorySlug = null }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);

  const filterState = useMemo(
    () => parseCatalogFilterState(searchParams, lockedCategorySlug),
    [searchParams, lockedCategorySlug],
  );

  const [syncedQ, setSyncedQ] = useState(filterState.q);
  const [draftQ, setDraftQ] = useState(filterState.q);
  if (filterState.q !== syncedQ) {
    setSyncedQ(filterState.q);
    setDraftQ(filterState.q);
  }

  const [syncedPriceKey, setSyncedPriceKey] = useState(
    `${filterState.minPrice}|${filterState.maxPrice}`,
  );
  const [draftMinPrice, setDraftMinPrice] = useState(filterState.minPrice);
  const [draftMaxPrice, setDraftMaxPrice] = useState(filterState.maxPrice);
  const currentPriceKey = `${filterState.minPrice}|${filterState.maxPrice}`;
  if (currentPriceKey !== syncedPriceKey) {
    setSyncedPriceKey(currentPriceKey);
    setDraftMinPrice(filterState.minPrice);
    setDraftMaxPrice(filterState.maxPrice);
  }

  const applyUpdates = useCallback(
    (updates, { preservePage = false } = {}) => {
      const target = buildUpdatedCatalogUrl(pathname, searchParams, updates, {
        preservePage,
        lockedCategorySlug,
      });
      router.push(target);
    },
    [pathname, searchParams, lockedCategorySlug, router],
  );

  // Debounce search text cleanly when draftQ diverges from URL query
  useEffect(() => {
    if (draftQ === filterState.q) return undefined;
    const timer = setTimeout(() => {
      applyUpdates({ q: draftQ.trim() || null });
    }, 300);
    return () => clearTimeout(timer);
  }, [draftQ, filterState.q, applyUpdates]);

  const categoriesQuery = useQuery({
    queryKey: [...queryKeys.catalog, "categories"],
    queryFn: ({ signal }) => fetchCategories({ signal }),
  });

  const brandsQuery = useQuery({
    queryKey: [...queryKeys.catalog, "brands"],
    queryFn: ({ signal }) => fetchBrands({ signal }),
  });

  const activeCategorySlug = filterState.category || null;

  const categoryAttrsQuery = useQuery({
    queryKey: [...queryKeys.catalog, "category-attrs", activeCategorySlug],
    queryFn: ({ signal }) =>
      fetchCategoryAttributes(activeCategorySlug, { signal }),
    enabled: Boolean(activeCategorySlug),
  });

  const apiParams = useMemo(
    () => buildProductsApiParams(filterState),
    [filterState],
  );

  const productsQuery = useQuery({
    queryKey: [...queryKeys.catalog, "products", apiParams],
    queryFn: ({ signal }) => fetchProducts(apiParams, { signal }),
  });

  const categoryTree = useMemo(
    () =>
      Array.isArray(categoriesQuery.data?.results)
        ? categoriesQuery.data.results
        : [],
    [categoriesQuery.data],
  );
  const flatCategories = useMemo(
    () => flattenCategories(categoryTree),
    [categoryTree],
  );
  const categoryContext = useMemo(
    () =>
      activeCategorySlug
        ? findCategoryTrail(categoryTree, activeCategorySlug)
        : null,
    [categoryTree, activeCategorySlug],
  );

  const brands = Array.isArray(brandsQuery.data?.results)
    ? brandsQuery.data.results
    : [];

  const filterableAttributes = useMemo(() => {
    const raw = Array.isArray(categoryAttrsQuery.data?.results)
      ? categoryAttrsQuery.data.results
      : [];
    return raw.filter((attr) => attr.is_filterable);
  }, [categoryAttrsQuery.data]);

  const products = Array.isArray(productsQuery.data?.results)
    ? productsQuery.data.results
    : [];
  const totalCount = Number(productsQuery.data?.count ?? products.length);
  const hasPrev = Boolean(productsQuery.data?.previous);
  const hasNext = Boolean(productsQuery.data?.next);

  function clearAllFilters() {
    setDraftQ("");
    setDraftMinPrice("");
    setDraftMaxPrice("");
    router.push(pathname);
  }

  function applyPriceFilter(event) {
    event.preventDefault();
    applyUpdates({
      min_price: draftMinPrice.trim() || null,
      max_price: draftMaxPrice.trim() || null,
    });
  }

  const activeChips = [];
  if (filterState.q) {
    activeChips.push({
      key: "q",
      label: `Search: "${filterState.q}"`,
      onRemove: () => {
        setDraftQ("");
        applyUpdates({ q: null });
      },
    });
  }
  if (!lockedCategorySlug && filterState.category) {
    activeChips.push({
      key: "category",
      label: `Category: ${categoryContext?.node?.name || filterState.category}`,
      onRemove: () => applyUpdates({ category: null }),
    });
  }
  if (filterState.brand) {
    const matchedBrand = brands.find((b) => b.slug === filterState.brand);
    activeChips.push({
      key: "brand",
      label: `Brand: ${matchedBrand?.name || filterState.brand}`,
      onRemove: () => applyUpdates({ brand: null }),
    });
  }
  if (filterState.minPrice || filterState.maxPrice) {
    activeChips.push({
      key: "price",
      label: `Price: ${filterState.minPrice || "0"} – ${filterState.maxPrice || "Any"}`,
      onRemove: () => {
        setDraftMinPrice("");
        setDraftMaxPrice("");
        applyUpdates({ min_price: null, max_price: null });
      },
    });
  }
  if (filterState.inStock) {
    activeChips.push({
      key: "in_stock",
      label: "In stock only",
      onRemove: () => applyUpdates({ in_stock: null }),
    });
  }
  for (const [code, val] of Object.entries(filterState.attrFilters)) {
    const meta = filterableAttributes.find((a) => a.code === code);
    activeChips.push({
      key: `attr.${code}`,
      label: `${meta?.label || code}: ${val}`,
      onRemove: () => applyUpdates({ [`attr.${code}`]: null }),
    });
  }

  const filterSidebarContent = (
    <div className="space-y-6">
      {!lockedCategorySlug && (
        <div className="space-y-1.5">
          <Label htmlFor="filter-category">Category</Label>
          <Select
            id="filter-category"
            value={filterState.category}
            onChange={(e) => applyUpdates({ category: e.target.value || null })}
          >
            <option value="">All Categories</option>
            {flatCategories.map((cat) => (
              <option key={cat.public_id} value={cat.slug}>
                {"— ".repeat(cat.depth)}
                {cat.name}
              </option>
            ))}
          </Select>
        </div>
      )}

      <div className="space-y-1.5">
        <Label htmlFor="filter-brand">Brand</Label>
        <Select
          id="filter-brand"
          value={filterState.brand}
          onChange={(e) => applyUpdates({ brand: e.target.value || null })}
        >
          <option value="">All Brands</option>
          {brands.map((b) => (
            <option key={b.public_id} value={b.slug}>
              {b.name}
            </option>
          ))}
        </Select>
      </div>

      <form onSubmit={applyPriceFilter} className="space-y-2">
        <Label htmlFor="filter-min-price">Price Range (INR)</Label>
        <div className="grid grid-cols-2 gap-2">
          <Input
            id="filter-min-price"
            type="number"
            min="0"
            step="0.01"
            placeholder="Min"
            value={draftMinPrice}
            onChange={(e) => setDraftMinPrice(e.target.value)}
          />
          <Input
            id="filter-max-price"
            type="number"
            min="0"
            step="0.01"
            aria-label="Maximum price"
            placeholder="Max"
            value={draftMaxPrice}
            onChange={(e) => setDraftMaxPrice(e.target.value)}
          />
        </div>
        <Button type="submit" variant="outline" size="sm" className="w-full">
          Apply Price
        </Button>
      </form>

      <Checkbox
        id="filter-in-stock"
        label="In stock offers only"
        checked={filterState.inStock}
        onChange={(e) =>
          applyUpdates({ in_stock: e.target.checked ? "true" : null })
        }
      />

      {activeCategorySlug && (
        <div className="space-y-4 border-t border-border pt-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold tracking-wider text-fg-muted uppercase">
              Category Filters
            </p>
            {categoryAttrsQuery.isPending && (
              <span className="text-[11px] text-fg-muted">Loading...</span>
            )}
          </div>

          {categoryAttrsQuery.error ? (
            <p className="text-xs text-danger">
              Could not load attribute filters for this category.
            </p>
          ) : filterableAttributes.length === 0 && !categoryAttrsQuery.isPending ? (
            <p className="text-xs text-fg-muted">
              No attribute filters defined for this category.
            </p>
          ) : (
            filterableAttributes.map((attr) => {
              const currentValue = filterState.attrFilters[attr.code] || "";
              const fieldId = `attr-filter-${attr.code}`;
              const labelWithUnit = attr.unit
                ? `${attr.label} (${attr.unit})`
                : attr.label;

              if (
                (attr.data_type === "select" ||
                  attr.data_type === "multi_select") &&
                Array.isArray(attr.options) &&
                attr.options.length > 0
              ) {
                return (
                  <div key={attr.public_id} className="space-y-1.5">
                    <Label htmlFor={fieldId}>{labelWithUnit}</Label>
                    <Select
                      id={fieldId}
                      value={currentValue}
                      onChange={(e) =>
                        applyUpdates({
                          [`attr.${attr.code}`]: e.target.value || null,
                        })
                      }
                    >
                      <option value="">Any</option>
                      {attr.options.map((opt) => (
                        <option key={opt.public_id} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </Select>
                  </div>
                );
              }

              if (attr.data_type === "boolean") {
                return (
                  <div key={attr.public_id} className="space-y-1.5">
                    <Label htmlFor={fieldId}>{labelWithUnit}</Label>
                    <Select
                      id={fieldId}
                      value={currentValue}
                      onChange={(e) =>
                        applyUpdates({
                          [`attr.${attr.code}`]: e.target.value || null,
                        })
                      }
                    >
                      <option value="">Any</option>
                      <option value="true">Yes</option>
                      <option value="false">No</option>
                    </Select>
                  </div>
                );
              }

              return (
                <div key={attr.public_id} className="space-y-1.5">
                  <Label htmlFor={fieldId}>{labelWithUnit}</Label>
                  <Input
                    id={fieldId}
                    type={
                      attr.data_type === "integer" ||
                      attr.data_type === "decimal"
                        ? "number"
                        : attr.data_type === "date"
                          ? "date"
                          : "text"
                    }
                    placeholder={`Filter ${attr.label}...`}
                    defaultValue={currentValue}
                    key={`${attr.code}-${currentValue}`}
                    onBlur={(e) => {
                      const nextVal = e.target.value.trim();
                      if (nextVal !== currentValue) {
                        applyUpdates({
                          [`attr.${attr.code}`]: nextVal || null,
                        });
                      }
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        const nextVal = e.currentTarget.value.trim();
                        applyUpdates({
                          [`attr.${attr.code}`]: nextVal || null,
                        });
                      }
                    }}
                  />
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );

  const pageTitle = lockedCategorySlug
    ? categoryContext?.node?.name ||
      categoryAttrsQuery.data?.category?.name ||
      lockedCategorySlug
    : "Product Catalog";

  return (
    <div className="space-y-6">
      {lockedCategorySlug && categoryContext?.trail?.length > 0 && (
        <nav aria-label="Category breadcrumb" className="flex flex-wrap items-center gap-1.5 text-xs text-fg-muted">
          <Link href="/categories" className="hover:text-fg">
            Categories
          </Link>
          {categoryContext.trail.map((node, idx) => (
            <span key={node.public_id} className="inline-flex items-center gap-1.5">
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              {idx === categoryContext.trail.length - 1 ? (
                <span className="font-medium text-fg">{node.name}</span>
              ) : (
                <Link
                  href={`/categories/${encodeURIComponent(node.slug)}`}
                  className="hover:text-fg"
                >
                  {node.name}
                </Link>
              )}
            </span>
          ))}
        </nav>
      )}

      <PageHeader
        eyebrow={lockedCategorySlug ? "Category Catalog" : "Marketplace Discovery"}
        title={pageTitle}
        description={
          categoryContext?.node?.description ||
          "Search and filter canonical products across ClickBuy vendors."
        }
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              className="lg:hidden"
              onClick={() => setMobileFiltersOpen((prev) => !prev)}
            >
              <Filter className="h-4 w-4" aria-hidden="true" />
              Filters
            </Button>
          </div>
        }
      />

      {lockedCategorySlug &&
        Array.isArray(categoryContext?.node?.children) &&
        categoryContext.node.children.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-fg-muted">
              Subcategories:
            </span>
            {categoryContext.node.children.map((child) => (
              <Link
                key={child.public_id}
                href={`/categories/${encodeURIComponent(child.slug)}`}
                className="rounded-md border border-border bg-surface px-2.5 py-1 text-xs font-medium text-fg-secondary hover:border-primary hover:text-primary"
              >
                {child.name}
              </Link>
            ))}
          </div>
        )}

      <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
        <aside
          aria-label="Catalog filters"
          className={`${mobileFiltersOpen ? "block" : "hidden"} rounded-lg border border-border bg-surface p-4 lg:block lg:self-start`}
        >
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-fg">Filters</h2>
            {activeChips.length > 0 && (
              <button
                type="button"
                onClick={clearAllFilters}
                className="text-xs font-medium text-primary hover:underline"
              >
                Clear all
              </button>
            )}
          </div>
          {filterSidebarContent}
        </aside>

        <div className="min-w-0 space-y-5">
          <div className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-3.5 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-fg-muted"
                aria-hidden="true"
              />
              <Input
                type="search"
                aria-label="Search within results"
                placeholder="Filter by keyword, title, SKU, or GTIN..."
                value={draftQ}
                onChange={(e) => setDraftQ(e.target.value)}
                className="pl-9"
              />
            </div>

            <div className="flex items-center gap-2 sm:w-56">
              <Label htmlFor="catalog-sort" className="sr-only">
                Sort products
              </Label>
              <Select
                id="catalog-sort"
                value={filterState.sort}
                onChange={(e) => applyUpdates({ sort: e.target.value || null })}
              >
                {CATALOG_SORT_OPTIONS.filter(
                  (opt) => opt.value !== "relevance" || Boolean(filterState.q),
                ).map((opt) => (
                  <option key={opt.value || "newest"} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          {activeChips.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              {activeChips.map((chip) => (
                <Badge key={chip.key} variant="primary" className="gap-1.5 pr-1">
                  <span>{chip.label}</span>
                  <button
                    type="button"
                    onClick={chip.onRemove}
                    aria-label={`Remove ${chip.label}`}
                    className="rounded p-0.5 hover:bg-primary/20"
                  >
                    <X className="h-3 w-3" aria-hidden="true" />
                  </button>
                </Badge>
              ))}
              <Button variant="ghost" size="sm" onClick={clearAllFilters}>
                Clear all filters
              </Button>
            </div>
          )}

          {productsQuery.isPending ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              <Skeleton className="h-72 w-full" />
              <Skeleton className="h-72 w-full" />
              <Skeleton className="h-72 w-full" />
            </div>
          ) : productsQuery.error ? (
            <ErrorState
              title="Unable to load products"
              error={productsQuery.error}
              onRetry={() => productsQuery.refetch()}
            />
          ) : products.length === 0 ? (
            <EmptyState
              icon={Package}
              title="No matching products found"
              description="Try clearing some category filters, price constraints, or search keywords."
              action={
                activeChips.length > 0 ? (
                  <Button variant="outline" onClick={clearAllFilters}>
                    Reset all filters
                  </Button>
                ) : null
              }
            />
          ) : (
            <>
              <div className="flex items-center justify-between text-xs text-fg-muted">
                <span>
                  Showing {products.length} of {totalCount}{" "}
                  {totalCount === 1 ? "product" : "products"}
                </span>
                <span>Page {filterState.page}</span>
              </div>

              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {products.map((product) => (
                  <ProductCard key={product.public_id} product={product} />
                ))}
              </div>

              {(hasPrev || hasNext) && (
                <div className="flex items-center justify-between border-t border-border pt-4">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={!hasPrev}
                    onClick={() =>
                      applyUpdates(
                        { page: filterState.page > 2 ? String(filterState.page - 1) : null },
                        { preservePage: true },
                      )
                    }
                  >
                    Previous
                  </Button>
                  <span className="text-xs text-fg-secondary">
                    Page {filterState.page}
                  </span>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={!hasNext}
                    onClick={() =>
                      applyUpdates(
                        { page: String(filterState.page + 1) },
                        { preservePage: true },
                      )
                    }
                  >
                    Next
                  </Button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
