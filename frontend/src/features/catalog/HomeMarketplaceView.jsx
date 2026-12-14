"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Grid2x2, Package, Search, Tag } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { buttonVariants } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/StateViews";
import { fetchBrands, fetchCategories, fetchProducts } from "@/lib/catalogApi";
import { queryKeys } from "@/lib/queryClient";
import { ProductCard } from "./ProductCard";

/**
 * Customer-facing marketplace homepage (`/`) backed strictly by real catalog endpoints.
 */
export function HomeMarketplaceView() {
  const router = useRouter();
  const [heroQuery, setHeroQuery] = useState("");

  const categoriesQuery = useQuery({
    queryKey: [...queryKeys.catalog, "categories"],
    queryFn: ({ signal }) => fetchCategories({ signal }),
  });

  const brandsQuery = useQuery({
    queryKey: [...queryKeys.catalog, "brands"],
    queryFn: ({ signal }) => fetchBrands({ signal }),
  });

  const recentProductsQuery = useQuery({
    queryKey: [...queryKeys.catalog, "products", "home-recent"],
    queryFn: ({ signal }) => fetchProducts({ page: 1 }, { signal }),
  });

  const categories = Array.isArray(categoriesQuery.data?.results)
    ? categoriesQuery.data.results
    : [];
  const brands = Array.isArray(brandsQuery.data?.results)
    ? brandsQuery.data.results
    : [];
  const recentProducts = Array.isArray(recentProductsQuery.data?.results)
    ? recentProductsQuery.data.results.slice(0, 8)
    : [];

  function handleHeroSearch(event) {
    event.preventDefault();
    const cleaned = heroQuery.trim();
    router.push(
      cleaned ? `/products?q=${encodeURIComponent(cleaned)}` : "/products",
    );
  }

  return (
    <div className="space-y-10">
      <section className="rounded-xl border border-border bg-surface p-6 sm:p-8">
        <div className="max-w-3xl space-y-4">
          <Badge variant="accent">Centralized Multi-Vendor Marketplace</Badge>
          <h1 className="text-3xl font-bold tracking-tight text-fg sm:text-4xl">
            Compare verified vendor offers on every product.
          </h1>
          <p className="text-sm text-fg-secondary sm:text-base">
            Browse canonical products across approved ClickBuy vendors, filter by category specifications, and check out from multiple sellers in one unified cart.
          </p>

          <form
            role="search"
            onSubmit={handleHeroSearch}
            className="flex flex-col gap-2 pt-2 sm:flex-row"
          >
            <label htmlFor="home-hero-search" className="sr-only">
              Search marketplace catalog
            </label>
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-fg-muted"
                aria-hidden="true"
              />
              <input
                id="home-hero-search"
                type="search"
                value={heroQuery}
                onChange={(e) => setHeroQuery(e.target.value)}
                placeholder="Search laptops, apparel, brands, GTIN, or SKU..."
                className="h-11 w-full rounded-md border border-border-strong bg-bg pr-3 pl-9 text-sm text-fg placeholder:text-fg-muted"
              />
            </div>
            <button
              type="submit"
              className={buttonVariants({ variant: "primary", size: "lg" })}
            >
              Search Catalog
            </button>
            <Link
              href="/products"
              className={buttonVariants({ variant: "outline", size: "lg" })}
            >
              Browse All
            </Link>
          </form>
        </div>
      </section>

      <section aria-labelledby="home-categories-heading" className="space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Grid2x2 className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2
              id="home-categories-heading"
              className="text-xl font-bold tracking-tight text-fg"
            >
              Browse Categories
            </h2>
          </div>
          <Link
            href="/categories"
            className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
          >
            All categories
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>

        {categoriesQuery.isPending ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : categoriesQuery.error ? (
          <ErrorState
            title="Could not load categories"
            error={categoriesQuery.error}
            onRetry={() => categoriesQuery.refetch()}
          />
        ) : categories.length === 0 ? (
          <EmptyState
            icon={Grid2x2}
            title="No categories published yet"
            description="Categories created and activated by marketplace administrators will appear here."
          />
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {categories.slice(0, 8).map((cat) => (
              <Card key={cat.public_id} className="hover:border-primary/45">
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">
                    <Link
                      href={`/categories/${encodeURIComponent(cat.slug)}`}
                      className="hover:text-primary"
                    >
                      {cat.name}
                    </Link>
                  </CardTitle>
                  {cat.description && (
                    <CardDescription className="line-clamp-2 text-xs">
                      {cat.description}
                    </CardDescription>
                  )}
                </CardHeader>
                {Array.isArray(cat.children) && cat.children.length > 0 && (
                  <CardContent className="flex flex-wrap gap-1.5 pt-2">
                    {cat.children.slice(0, 4).map((child) => (
                      <Link
                        key={child.public_id}
                        href={`/categories/${encodeURIComponent(child.slug)}`}
                        className="rounded border border-border bg-surface px-2 py-0.5 text-xs text-fg-secondary hover:border-primary hover:text-primary"
                      >
                        {child.name}
                      </Link>
                    ))}
                  </CardContent>
                )}
              </Card>
            ))}
          </div>
        )}
      </section>

      <section aria-labelledby="home-recent-products-heading" className="space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Package className="h-5 w-5 text-accent-text" aria-hidden="true" />
            <h2
              id="home-recent-products-heading"
              className="text-xl font-bold tracking-tight text-fg"
            >
              Published Marketplace Catalog
            </h2>
          </div>
          <Link
            href="/products"
            className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
          >
            View all products
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>

        {recentProductsQuery.isPending ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Skeleton className="h-72 w-full" />
            <Skeleton className="h-72 w-full" />
            <Skeleton className="h-72 w-full" />
            <Skeleton className="h-72 w-full" />
          </div>
        ) : recentProductsQuery.error ? (
          <ErrorState
            title="Could not load catalog products"
            error={recentProductsQuery.error}
            onRetry={() => recentProductsQuery.refetch()}
          />
        ) : recentProducts.length === 0 ? (
          <EmptyState
            icon={Package}
            title="No published products available yet"
            description="Approved canonical products with active offers will appear here once published."
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {recentProducts.map((product) => (
              <ProductCard key={product.public_id} product={product} />
            ))}
          </div>
        )}
      </section>

      {brands.length > 0 && (
        <section aria-labelledby="home-brands-heading" className="space-y-3">
          <div className="flex items-center gap-2">
            <Tag className="h-4 w-4 text-fg-muted" aria-hidden="true" />
            <h2
              id="home-brands-heading"
              className="text-base font-semibold text-fg"
            >
              Shop by Brand
            </h2>
          </div>
          <div className="flex flex-wrap gap-2">
            {brands.map((brand) => (
              <Link
                key={brand.public_id}
                href={`/products?brand=${encodeURIComponent(brand.slug)}`}
                className="rounded-md border border-border bg-surface px-3 py-1.5 text-xs font-medium text-fg-secondary transition-colors hover:border-primary hover:text-primary"
              >
                {brand.name}
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
