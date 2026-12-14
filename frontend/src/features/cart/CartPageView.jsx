"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Minus,
  Plus,
  RefreshCw,
  ShoppingCart,
  Store,
  Trash2,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { getErrorMessage } from "@/lib/apiClient";
import { formatCurrency, formatStatusLabel } from "@/lib/utils";
import { useCart } from "./useCart";

const ISSUE_LABELS = {
  out_of_stock: "Out of stock",
  insufficient_stock: "Exceeds available stock",
  below_min_order_qty: "Below minimum order quantity",
  above_max_order_qty: "Exceeds maximum order quantity",
  offer_unavailable: "Offer is no longer active",
  vendor_unavailable: "Vendor currently unavailable",
  product_unavailable: "Product no longer available",
};

/**
 * Shared guest-session & authenticated multi-vendor shopping cart (`/cart`).
 */
export function CartPageView() {
  const { toast } = useToast();
  const { isAuthenticated } = useAuth();
  const {
    cart,
    isLoading,
    error,
    refetch,
    updateItem,
    isUpdatingItem,
    removeItem,
    isRemovingItem,
    validateCartNow,
    isValidatingCart,
  } = useCart();

  const vendorGroups = Array.isArray(cart?.vendor_groups)
    ? cart.vendor_groups
    : [];
  const warnings = Array.isArray(cart?.warnings) ? cart.warnings : [];

  async function handleQuantityChange(item, nextQty) {
    try {
      await updateItem({ itemUuid: item.public_id, quantity: nextQty });
    } catch (err) {
      toast({
        variant: "error",
        title: "Could not update quantity",
        description: getErrorMessage(err),
      });
    }
  }

  async function handleRemove(item) {
    try {
      await removeItem(item.public_id);
      toast({ variant: "info", title: "Item removed from cart" });
    } catch (err) {
      toast({
        variant: "error",
        title: "Could not remove item",
        description: getErrorMessage(err),
      });
    }
  }

  async function handleRevalidate() {
    try {
      const res = await validateCartNow({ sync_prices: true });
      toast({
        variant: res?.has_issues ? "error" : "success",
        title: res?.has_issues
          ? "Cart revalidated with issues"
          : "Cart prices & stock verified",
      });
    } catch (err) {
      toast({
        variant: "error",
        title: "Revalidation failed",
        description: getErrorMessage(err),
      });
    }
  }

  if (isLoading) {
    return <PageLoadingState label="Loading shopping cart..." />;
  }

  if (error) {
    return (
      <ErrorState
        title="Unable to load your cart"
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={cart?.is_guest ? "Guest Session Cart" : "Customer Cart"}
        title="Shopping Cart"
        description="Items are grouped by vendor and validated live against server prices and inventory."
        actions={
          vendorGroups.length > 0 && (
            <Button
              variant="outline"
              size="sm"
              isLoading={isValidatingCart}
              onClick={handleRevalidate}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Revalidate Stock &amp; Prices
            </Button>
          )
        }
      />

      {warnings.length > 0 && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-warning/40 bg-warning-soft p-4 text-sm"
        >
          <AlertTriangle
            className="mt-0.5 h-5 w-5 shrink-0 text-warning"
            aria-hidden="true"
          />
          <div className="space-y-1">
            <p className="font-semibold text-fg">
              Review cart updates before checkout
            </p>
            <ul className="list-disc pl-4 text-xs text-fg-secondary">
              {warnings.map((w, idx) => (
                <li key={`${w.code}-${w.item_public_id}-${idx}`}>
                  {w.code === "price_changed"
                    ? `Price updated for SKU ${w.vendor_sku}: ${formatCurrency(w.old_price)} → ${formatCurrency(w.new_price)}`
                    : `Availability issue on SKU ${w.vendor_sku}: ${(w.issues || []).map((i) => ISSUE_LABELS[i] || formatStatusLabel(i)).join(", ")}`}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {vendorGroups.length === 0 ? (
        <EmptyState
          icon={ShoppingCart}
          title="Your shopping cart is empty"
          description="Browse the ClickBuy marketplace to compare vendor offers and add products."
          action={
            <Link
              href="/products"
              className={buttonVariants({ variant: "primary" })}
            >
              Browse Marketplace
            </Link>
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
          <div className="space-y-4">
            {vendorGroups.map((group) => (
              <Card key={group.vendor_public_id}>
                <CardHeader className="flex flex-row items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Store
                      className="h-4 w-4 text-accent-text"
                      aria-hidden="true"
                    />
                    <CardTitle>{group.vendor_name}</CardTitle>
                  </div>
                  <span className="text-xs font-medium text-fg-secondary">
                    Subtotal:{" "}
                    <strong className="text-fg">
                      {formatCurrency(group.subtotal, cart?.currency)}
                    </strong>
                  </span>
                </CardHeader>
                <CardContent className="divide-y divide-border p-0">
                  {group.items.map((item) => {
                    const attrText = Object.entries(
                      item.variant_attributes || {},
                    )
                      .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
                      .join(" · ");
                    const minQty = Number(item.min_order_qty || 1);
                    const maxQty = item.max_order_qty
                      ? Math.min(item.available_quantity, item.max_order_qty)
                      : item.available_quantity;

                    return (
                      <div
                        key={item.public_id}
                        className="flex flex-col gap-4 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
                      >
                        <div className="min-w-0 space-y-1">
                          <Link
                            href={`/products/${encodeURIComponent(item.product_slug)}`}
                            className="text-sm font-semibold text-fg hover:text-primary"
                          >
                            {item.product_title}
                          </Link>
                          <div className="flex flex-wrap items-center gap-2 text-xs text-fg-muted">
                            <span>SKU: {item.vendor_sku}</span>
                            {attrText && <span>&middot; {attrText}</span>}
                          </div>
                          <div className="flex flex-wrap items-center gap-2 pt-0.5">
                            <span className="text-sm font-semibold text-fg">
                              {formatCurrency(item.unit_price, item.currency)}
                            </span>
                            {item.price_changed && (
                              <Badge variant="warning">
                                Was {formatCurrency(item.previous_unit_price, item.currency)}
                              </Badge>
                            )}
                            {!item.is_available &&
                              (item.issues || []).map((issue) => (
                                <Badge key={issue} variant="danger">
                                  {ISSUE_LABELS[issue] || formatStatusLabel(issue)}
                                </Badge>
                              ))}
                          </div>
                        </div>

                        <div className="flex items-center justify-between gap-4 sm:justify-end">
                          <div className="flex items-center gap-1.5">
                            <Button
                              variant="outline"
                              size="icon"
                              aria-label={`Decrease quantity for ${item.product_title}`}
                              disabled={isUpdatingItem || item.quantity <= minQty}
                              onClick={() =>
                                handleQuantityChange(
                                  item,
                                  Math.max(minQty, item.quantity - 1),
                                )
                              }
                            >
                              <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                            </Button>
                            <span className="min-w-7 text-center text-sm font-semibold text-fg">
                              {item.quantity}
                            </span>
                            <Button
                              variant="outline"
                              size="icon"
                              aria-label={`Increase quantity for ${item.product_title}`}
                              disabled={
                                isUpdatingItem ||
                                !item.is_available ||
                                item.quantity >= maxQty
                              }
                              onClick={() =>
                                handleQuantityChange(item, item.quantity + 1)
                              }
                            >
                              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                            </Button>
                          </div>

                          <div className="text-right">
                            <p className="text-sm font-bold text-fg">
                              {formatCurrency(item.line_total, item.currency)}
                            </p>
                          </div>

                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={`Remove ${item.product_title}`}
                            disabled={isRemovingItem}
                            onClick={() => handleRemove(item)}
                          >
                            <Trash2
                              className="h-4 w-4 text-danger"
                              aria-hidden="true"
                            />
                          </Button>
                        </div>
                      </div>
                    );
                  })}
                </CardContent>
              </Card>
            ))}
          </div>

          <Card className="self-start">
            <CardHeader>
              <CardTitle>Cart Summary</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div className="flex justify-between text-fg-secondary">
                <span>Items ({cart?.total_quantity || 0})</span>
                <span className="font-medium text-fg">
                  {formatCurrency(cart?.subtotal, cart?.currency)}
                </span>
              </div>
              <div className="flex justify-between text-fg-secondary">
                <span>Vendors</span>
                <span className="font-medium text-fg">
                  {vendorGroups.length}
                </span>
              </div>
              <div className="border-t border-border pt-3 text-xs text-fg-muted">
                Shipping charges and taxes are finalized by the server during checkout validation.
              </div>
            </CardContent>
            <CardFooter className="flex-col items-stretch gap-2.5">
              {isAuthenticated ? (
                <Link
                  href={cart?.is_checkout_ready ? "/checkout" : "#"}
                  aria-disabled={!cart?.is_checkout_ready}
                  onClick={(e) => {
                    if (!cart?.is_checkout_ready) e.preventDefault();
                  }}
                  className={buttonVariants({
                    variant: "primary",
                    size: "lg",
                    className: !cart?.is_checkout_ready
                      ? "pointer-events-none opacity-50"
                      : "",
                  })}
                >
                  Proceed to Checkout
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              ) : (
                <>
                  <div className="rounded-md border border-border bg-bg p-3 text-xs text-fg-secondary">
                    Sign in or create an account to place your order. Your guest cart items merge automatically.
                  </div>
                  <Link
                    href="/login?next=%2Fcheckout"
                    className={buttonVariants({ variant: "primary", size: "lg" })}
                  >
                    Sign in to Checkout
                  </Link>
                  <Link
                    href="/register?next=%2Fcheckout"
                    className={buttonVariants({ variant: "outline", size: "md" })}
                  >
                    Create Account &amp; Checkout
                  </Link>
                </>
              )}
            </CardFooter>
          </Card>
        </div>
      )}
    </div>
  );
}
