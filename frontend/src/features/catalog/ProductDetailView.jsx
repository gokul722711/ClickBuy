"use client";

import { useMemo, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronRight,
  Clock,
  Minus,
  Package,
  Plus,
  ShoppingCart,
  Store,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { useToast } from "@/components/ui/ToastProvider";
import { useCart } from "@/features/cart/useCart";
import { getErrorMessage } from "@/lib/apiClient";
import { fetchProductDetail } from "@/lib/catalogApi";
import { queryKeys } from "@/lib/queryClient";
import { cn, formatCurrency, resolveMediaUrl } from "@/lib/utils";

/**
 * Canonical product detail page (`/products/[slug]`).
 * Explicitly separates canonical product specifications & variants from
 * vendor-specific offers, prices, handling times, and stock availability.
 *
 * @param {{ slug: string }} props
 */
export function ProductDetailView({ slug }) {
  const { toast } = useToast();
  const { addItem, isAddingItem } = useCart();

  const productQuery = useQuery({
    queryKey: [...queryKeys.catalog, "product-detail", slug],
    queryFn: ({ signal }) => fetchProductDetail(slug, { signal }),
    enabled: Boolean(slug),
  });

  const product = productQuery.data || null;
  const variants = useMemo(
    () => (Array.isArray(product?.variants) ? product.variants : []),
    [product],
  );
  const allOffers = useMemo(
    () => (Array.isArray(product?.offers) ? product.offers : []),
    [product],
  );
  const allMedia = useMemo(
    () => (Array.isArray(product?.media) ? product.media : []),
    [product],
  );

  const [selectedVariantId, setSelectedVariantId] = useState(null);
  const [selectedOfferId, setSelectedOfferId] = useState(null);
  const [selectedMediaId, setSelectedMediaId] = useState(null);
  const [failedImageUrl, setFailedImageUrl] = useState(null);
  const [quantity, setQuantity] = useState(1);
  const [justAdded, setJustAdded] = useState(false);

  const activeVariant = useMemo(() => {
    if (variants.length === 0) return null;
    if (selectedVariantId) {
      const found = variants.find((v) => v.public_id === selectedVariantId);
      if (found) return found;
    }
    return variants.find((v) => v.is_default) || variants[0];
  }, [variants, selectedVariantId]);

  const variantOffers = useMemo(() => {
    if (!activeVariant) return allOffers;
    return allOffers.filter(
      (offer) => offer.variant_public_id === activeVariant.public_id,
    );
  }, [allOffers, activeVariant]);

  const activeOffer = useMemo(() => {
    if (variantOffers.length === 0) return null;
    if (selectedOfferId) {
      const found = variantOffers.find((o) => o.public_id === selectedOfferId);
      if (found) return found;
    }
    return variantOffers.find((o) => o.in_stock) || variantOffers[0];
  }, [variantOffers, selectedOfferId]);

  const galleryMedia = useMemo(() => {
    if (!activeVariant) return allMedia;
    const variantSpecific = allMedia.filter(
      (m) => m.variant_public_id === activeVariant.public_id,
    );
    const shared = allMedia.filter((m) => !m.variant_public_id);
    return variantSpecific.length > 0 ? [...variantSpecific, ...shared] : allMedia;
  }, [allMedia, activeVariant]);

  const activeMedia = useMemo(() => {
    if (galleryMedia.length === 0) return null;
    if (selectedMediaId) {
      const found = galleryMedia.find((m) => m.public_id === selectedMediaId);
      if (found) return found;
    }
    return galleryMedia[0];
  }, [galleryMedia, selectedMediaId]);

  function handleSelectVariant(variant) {
    setSelectedVariantId(variant.public_id);
    setSelectedOfferId(null);
    setSelectedMediaId(null);
    setQuantity(1);
    setJustAdded(false);
  }

  function handleSelectOffer(offer) {
    setSelectedOfferId(offer.public_id);
    const minQty = Number(offer.min_order_qty || 1);
    setQuantity(Math.max(1, minQty));
    setJustAdded(false);
  }

  async function handleAddToCart() {
    if (!activeOffer) return;
    try {
      await addItem({
        vendor_offer_public_id: activeOffer.public_id,
        quantity,
      });
      setJustAdded(true);
      toast({
        variant: "success",
        title: "Added to cart",
        description: `${product.title} (${activeOffer.vendor?.name}) × ${quantity}`,
      });
    } catch (err) {
      toast({
        variant: "error",
        title: "Could not add to cart",
        description: getErrorMessage(err),
      });
    }
  }

  if (productQuery.isPending) {
    return <PageLoadingState label="Loading product details..." />;
  }

  if (productQuery.error) {
    return (
      <ErrorState
        title="Product unavailable"
        error={productQuery.error}
        onRetry={() => productQuery.refetch()}
      />
    );
  }

  if (!product) {
    return null;
  }

  const rawActiveImageUrl = resolveMediaUrl(activeMedia?.image_url);
  const activeImageUrl =
    rawActiveImageUrl && failedImageUrl !== rawActiveImageUrl ? rawActiveImageUrl : null;
  const specEntries = Object.entries(product.specifications || {});
  const minAllowedQty = Number(activeOffer?.min_order_qty || 1);
  const availableQty = Number(activeOffer?.available_quantity || 0);
  const maxAllowedQty = activeOffer?.max_order_qty
    ? Math.min(availableQty, Number(activeOffer.max_order_qty))
    : availableQty;
  const clampedQty = Math.max(minAllowedQty, Math.min(quantity, maxAllowedQty || minAllowedQty));

  return (
    <div className="space-y-8">
      <nav aria-label="Product breadcrumb" className="flex flex-wrap items-center gap-1.5 text-xs text-fg-muted">
        <Link href="/products" className="hover:text-fg">
          Products
        </Link>
        {product.category_slug && (
          <>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            <Link
              href={`/categories/${encodeURIComponent(product.category_slug)}`}
              className="hover:text-fg"
            >
              {product.category_name || product.category_slug}
            </Link>
          </>
        )}
        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        <span className="font-medium text-fg">{product.title}</span>
      </nav>

      <div className="grid gap-8 lg:grid-cols-2">
        {/* Canonical Media Gallery */}
        <div className="space-y-3">
          <div className="relative aspect-square w-full overflow-hidden rounded-lg border border-border bg-surface">
            {activeImageUrl ? (
              <Image
                src={activeImageUrl}
                alt={activeMedia?.alt_text || product.title}
                fill
                sizes="(max-width: 1024px) 100vw, 50vw"
                unoptimized={
                  activeImageUrl.startsWith("http://127.0.0.1") ||
                  activeImageUrl.startsWith("http://localhost")
                }
                onError={() => setFailedImageUrl(rawActiveImageUrl)}
                className="object-contain p-4"
              />
            ) : (
              <div className="flex h-full w-full items-center justify-center text-fg-muted">
                <Package className="h-16 w-16" aria-hidden="true" />
              </div>
            )}
          </div>

          {galleryMedia.length > 1 && (
            <div className="flex flex-wrap gap-2">
              {galleryMedia.map((item) => {
                const thumbUrl = resolveMediaUrl(item.image_url);
                const selected = item.public_id === activeMedia?.public_id;
                return (
                  <button
                    key={item.public_id}
                    type="button"
                    onClick={() => setSelectedMediaId(item.public_id)}
                    aria-label={item.alt_text || "Select product image"}
                    className={cn(
                      "relative h-16 w-16 overflow-hidden rounded-md border bg-surface",
                      selected
                        ? "border-primary ring-2 ring-primary/30"
                        : "border-border hover:border-border-strong",
                    )}
                  >
                    {thumbUrl && (
                      <Image
                        src={thumbUrl}
                        alt={item.alt_text || product.title}
                        fill
                        sizes="64px"
                        unoptimized={
                          thumbUrl.startsWith("http://127.0.0.1") ||
                          thumbUrl.startsWith("http://localhost")
                        }
                        className="object-cover"
                      />
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Canonical Info + Variant Picker + Vendor Offers Comparison */}
        <div className="space-y-6">
          <div className="space-y-2 border-b border-border pb-4">
            <div className="flex flex-wrap items-center gap-2">
              {product.brand_name && (
                <Link
                  href={`/products?brand=${encodeURIComponent(product.brand_slug || "")}`}
                >
                  <Badge variant="primary">{product.brand_name}</Badge>
                </Link>
              )}
              <Badge variant="outline">{product.category_name}</Badge>
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-fg sm:text-3xl">
              {product.title}
            </h1>
            {product.short_description && (
              <p className="text-sm text-fg-secondary">
                {product.short_description}
              </p>
            )}
          </div>

          {/* Variant Selector */}
          {variants.length > 0 && (
            <div className="space-y-2.5">
              <p className="text-xs font-semibold tracking-wider text-fg-muted uppercase">
                Select Variant
              </p>
              <div className="flex flex-wrap gap-2">
                {variants.map((variant) => {
                  const selected = variant.public_id === activeVariant?.public_id;
                  const attrSummary = Object.entries(
                    variant.variant_attributes || {},
                  )
                    .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
                    .join(" · ");
                  const label =
                    variant.title_suffix || attrSummary || variant.sku_code;
                  return (
                    <button
                      key={variant.public_id}
                      type="button"
                      onClick={() => handleSelectVariant(variant)}
                      aria-pressed={selected}
                      className={cn(
                        "rounded-md border px-3 py-2 text-left text-xs font-medium transition-colors",
                        selected
                          ? "border-primary bg-primary-soft text-primary"
                          : "border-border-strong bg-surface text-fg-secondary hover:text-fg",
                      )}
                    >
                      <span>{label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Vendor Offers Comparison */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold tracking-wider text-fg-muted uppercase">
                Vendor Offers ({variantOffers.length})
              </p>
              {variantOffers.length > 1 && (
                <span className="text-xs text-fg-muted">
                  Sorted by lowest price
                </span>
              )}
            </div>

            {variantOffers.length === 0 ? (
              <div className="flex items-start gap-2.5 rounded-lg border border-border bg-surface p-4 text-sm">
                <AlertCircle
                  className="mt-0.5 h-4 w-4 shrink-0 text-warning"
                  aria-hidden="true"
                />
                <div>
                  <p className="font-semibold text-fg">
                    No active vendor offers for this variant
                  </p>
                  <p className="mt-0.5 text-xs text-fg-secondary">
                    {variants.length > 1
                      ? "Try selecting another variant above to check seller availability."
                      : "This product currently has no active seller offers."}
                  </p>
                </div>
              </div>
            ) : (
              <div className="space-y-2.5" role="radiogroup" aria-label="Select vendor offer">
                {variantOffers.map((offer) => {
                  const isSelected = offer.public_id === activeOffer?.public_id;
                  return (
                    <button
                      key={offer.public_id}
                      type="button"
                      role="radio"
                      aria-checked={isSelected}
                      onClick={() => handleSelectOffer(offer)}
                      className={cn(
                        "flex w-full flex-col gap-2 rounded-lg border p-3.5 text-left transition-colors sm:flex-row sm:items-center sm:justify-between",
                        isSelected
                          ? "border-primary bg-primary-soft/60"
                          : "border-border bg-surface-elevated hover:border-border-strong",
                      )}
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <Store
                            className="h-3.5 w-3.5 text-accent-text"
                            aria-hidden="true"
                          />
                          <span className="text-sm font-semibold text-fg">
                            {offer.vendor?.name}
                          </span>
                          {isSelected && (
                            <Badge variant="primary">
                              <Check className="h-3 w-3" aria-hidden="true" />
                              Selected
                            </Badge>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-3 text-xs text-fg-secondary">
                          <span>SKU: {offer.vendor_sku}</span>
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3 w-3" aria-hidden="true" />
                            Dispatch in {offer.handling_time_days}d
                          </span>
                          {offer.in_stock ? (
                            <Badge variant="success">
                              {offer.available_quantity} in stock
                            </Badge>
                          ) : (
                            <Badge variant="danger">Out of stock</Badge>
                          )}
                        </div>
                      </div>

                      <div className="text-left sm:text-right">
                        <p className="text-base font-bold text-fg">
                          {formatCurrency(offer.price, offer.currency)}
                        </p>
                        {offer.compare_at_price &&
                          Number(offer.compare_at_price) > Number(offer.price) && (
                            <p className="text-xs text-fg-muted line-through">
                              {formatCurrency(offer.compare_at_price, offer.currency)}
                            </p>
                          )}
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Quantity & Add to Cart Action */}
          {activeOffer && (
            <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-xs text-fg-muted">
                    Sold by <strong className="text-fg">{activeOffer.vendor?.name}</strong>
                  </p>
                  <p className="text-xl font-bold text-fg">
                    {formatCurrency(activeOffer.price, activeOffer.currency)}
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="icon"
                    aria-label="Decrease quantity"
                    disabled={!activeOffer.in_stock || clampedQty <= minAllowedQty}
                    onClick={() => setQuantity((q) => Math.max(minAllowedQty, q - 1))}
                  >
                    <Minus className="h-4 w-4" aria-hidden="true" />
                  </Button>
                  <span
                    aria-label="Selected quantity"
                    className="min-w-8 text-center text-sm font-semibold text-fg"
                  >
                    {clampedQty}
                  </span>
                  <Button
                    variant="outline"
                    size="icon"
                    aria-label="Increase quantity"
                    disabled={!activeOffer.in_stock || clampedQty >= maxAllowedQty}
                    onClick={() => setQuantity((q) => Math.min(maxAllowedQty, q + 1))}
                  >
                    <Plus className="h-4 w-4" aria-hidden="true" />
                  </Button>
                </div>
              </div>

              {(minAllowedQty > 1 || activeOffer.max_order_qty) && (
                <p className="text-xs text-fg-muted">
                  Order limits: min {minAllowedQty}
                  {activeOffer.max_order_qty
                    ? `, max ${activeOffer.max_order_qty}`
                    : ""}
                  .
                </p>
              )}

              <div className="flex flex-wrap items-center gap-2.5">
                <Button
                  size="lg"
                  className="flex-1"
                  disabled={!activeOffer.in_stock}
                  isLoading={isAddingItem}
                  onClick={handleAddToCart}
                >
                  <ShoppingCart className="h-4 w-4" aria-hidden="true" />
                  {activeOffer.in_stock ? "Add to Cart" : "Out of Stock"}
                </Button>

                {justAdded && (
                  <Link
                    href="/cart"
                    className={buttonVariants({ variant: "accent", size: "lg" })}
                  >
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                    View Cart
                  </Link>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Canonical Description & Shared Specifications */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Product Overview</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm text-fg-secondary">
            {product.description ? (
              <p className="whitespace-pre-line">{product.description}</p>
            ) : (
              <p className="text-fg-muted">
                No detailed product description provided.
              </p>
            )}
            {(product.gtin || product.mpn) && (
              <div className="flex flex-wrap gap-4 border-t border-border pt-3 text-xs text-fg-muted">
                {product.gtin && <span>GTIN: {product.gtin}</span>}
                {product.mpn && <span>MPN: {product.mpn}</span>}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Canonical Specifications</CardTitle>
          </CardHeader>
          <CardContent>
            {specEntries.length === 0 ? (
              <p className="text-sm text-fg-muted">
                No shared technical specifications recorded.
              </p>
            ) : (
              <dl className="divide-y divide-border text-sm">
                {specEntries.map(([key, value]) => (
                  <div
                    key={key}
                    className="flex items-start justify-between gap-4 py-2.5"
                  >
                    <dt className="font-medium text-fg-secondary capitalize">
                      {key.replaceAll("_", " ")}
                    </dt>
                    <dd className="text-right text-fg">
                      {Array.isArray(value)
                        ? value.join(", ")
                        : typeof value === "boolean"
                          ? value
                            ? "Yes"
                            : "No"
                          : String(value)}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
