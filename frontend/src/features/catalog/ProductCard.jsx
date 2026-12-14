"use client";

import { useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { Package, Store } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Card, CardContent } from "@/components/ui/Card";
import { formatCurrency, resolveMediaUrl } from "@/lib/utils";

/**
 * Canonical product summary card displaying catalog metadata and
 * backend-derived offer price range without conflating canonical identity with one vendor.
 *
 * @param {{ product: Record<string, any> }} props
 */
export function ProductCard({ product }) {
  const rawImageUrl = resolveMediaUrl(product?.primary_media?.image_url);
  const [failedImageUrl, setFailedImageUrl] = useState(null);
  const imageUrl = rawImageUrl && failedImageUrl !== rawImageUrl ? rawImageUrl : null;
  const altText = product?.primary_media?.alt_text || product?.title || "Product image";
  const offerCount = Number(product?.active_offer_count || 0);
  const minPrice = product?.min_price;
  const maxPrice = product?.max_price;

  return (
    <Card className="group flex h-full flex-col overflow-hidden transition-colors hover:border-primary/45">
      <Link
        href={`/products/${encodeURIComponent(product.slug)}`}
        className="relative aspect-4/3 w-full overflow-hidden border-b border-border bg-surface"
      >
        {imageUrl ? (
          <Image
            src={imageUrl}
            alt={altText}
            fill
            sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 25vw"
            unoptimized={imageUrl.startsWith("http://127.0.0.1") || imageUrl.startsWith("http://localhost")}
            onError={() => setFailedImageUrl(rawImageUrl)}
            className="object-cover transition-transform duration-200 group-hover:scale-[1.02]"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center text-fg-muted">
            <Package className="h-10 w-10" aria-hidden="true" />
          </div>
        )}
      </Link>

      <CardContent className="flex flex-1 flex-col justify-between gap-3 p-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-fg-muted">
            {product.category_name && <span>{product.category_name}</span>}
            {product.brand_name && (
              <>
                <span aria-hidden="true">&middot;</span>
                <span className="font-medium text-fg-secondary">{product.brand_name}</span>
              </>
            )}
          </div>

          <Link
            href={`/products/${encodeURIComponent(product.slug)}`}
            className="line-clamp-2 block text-sm font-semibold text-fg group-hover:text-primary"
          >
            {product.title}
          </Link>

          {product.short_description && (
            <p className="line-clamp-2 text-xs text-fg-secondary">
              {product.short_description}
            </p>
          )}
        </div>

        <div className="space-y-2 border-t border-border pt-3">
          {offerCount > 0 && minPrice != null ? (
            <div className="flex items-baseline justify-between gap-2">
              <div className="text-sm font-bold text-fg">
                {maxPrice && maxPrice !== minPrice ? (
                  <>
                    {formatCurrency(minPrice)} &ndash; {formatCurrency(maxPrice)}
                  </>
                ) : (
                  <>From {formatCurrency(minPrice)}</>
                )}
              </div>
              <Badge variant="accent">
                <Store className="h-3 w-3" aria-hidden="true" />
                {offerCount} {offerCount === 1 ? "offer" : "offers"}
              </Badge>
            </div>
          ) : (
            <Badge variant="outline">No active offers</Badge>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
