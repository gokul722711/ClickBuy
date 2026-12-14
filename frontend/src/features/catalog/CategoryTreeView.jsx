"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Grid2x2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { fetchCategories } from "@/lib/catalogApi";
import { queryKeys } from "@/lib/queryClient";

function CategorySubtree({ node, depth = 0 }) {
  const children = Array.isArray(node.children) ? node.children : [];
  return (
    <li className={depth > 0 ? "ml-4 border-l border-border pl-3" : ""}>
      <Link
        href={`/categories/${encodeURIComponent(node.slug)}`}
        className="inline-flex items-center gap-1.5 py-1 text-sm font-medium text-fg-secondary hover:text-primary"
      >
        <ChevronRight className="h-3.5 w-3.5 text-fg-muted" aria-hidden="true" />
        <span>{node.name}</span>
      </Link>
      {children.length > 0 && (
        <ul className="mt-0.5 space-y-0.5">
          {children.map((child) => (
            <CategorySubtree key={child.public_id} node={child} depth={depth + 1} />
          ))}
        </ul>
      )}
    </li>
  );
}

/**
 * Hierarchical category browser (`/categories`).
 */
export function CategoryTreeView() {
  const categoriesQuery = useQuery({
    queryKey: [...queryKeys.catalog, "categories"],
    queryFn: ({ signal }) => fetchCategories({ signal }),
  });

  const tree = Array.isArray(categoriesQuery.data?.results)
    ? categoriesQuery.data.results
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Catalog Taxonomy"
        title="All Categories"
        description="Browse parent and child product categories to discover category-specific filters and offers."
      />

      {categoriesQuery.isPending ? (
        <PageLoadingState label="Loading category hierarchy..." />
      ) : categoriesQuery.error ? (
        <ErrorState
          title="Could not load categories"
          error={categoriesQuery.error}
          onRetry={() => categoriesQuery.refetch()}
        />
      ) : tree.length === 0 ? (
        <EmptyState
          icon={Grid2x2}
          title="No categories available"
          description="Active categories will appear here once configured."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {tree.map((root) => (
            <Card key={root.public_id}>
              <CardHeader>
                <CardTitle>
                  <Link
                    href={`/categories/${encodeURIComponent(root.slug)}`}
                    className="hover:text-primary"
                  >
                    {root.name}
                  </Link>
                </CardTitle>
                {root.description && (
                  <CardDescription>{root.description}</CardDescription>
                )}
              </CardHeader>
              <CardContent>
                {Array.isArray(root.children) && root.children.length > 0 ? (
                  <ul className="space-y-1">
                    {root.children.map((child) => (
                      <CategorySubtree key={child.public_id} node={child} />
                    ))}
                  </ul>
                ) : (
                  <Link
                    href={`/categories/${encodeURIComponent(root.slug)}`}
                    className="text-sm font-medium text-primary hover:underline"
                  >
                    View products in {root.name}
                  </Link>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
