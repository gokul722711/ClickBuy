"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ChevronDown,
  Grid2x2,
  LogOut,
  MapPin,
  Menu,
  Package,
  Search,
  ShieldCheck,
  ShoppingBag,
  ShoppingCart,
  Store,
  User,
  X,
} from "lucide-react";
import { ThemeToggle } from "@/components/theme/ThemeToggle";
import { Badge } from "@/components/ui/Badge";
import { buttonVariants } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import {
  DropdownMenu,
  DropdownMenuItem,
} from "@/components/ui/DropdownMenu";
import { Skeleton } from "@/components/ui/StateViews";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { useCart } from "@/features/cart/useCart";
import { getErrorMessage } from "@/lib/apiClient";
import { APP_NAME } from "@/lib/config";

/**
 * Customer Marketplace layout shell (`/`).
 * Deliberately excludes any public or dropdown links to `/superadmin` per PRD Section 7.
 *
 * @param {{ children: import("react").ReactNode }} props
 */
export function MarketplaceLayout({ children }) {
  const router = useRouter();
  const { toast } = useToast();
  const { user, isAuthenticated, isInitializing, vendorPortal, logout } =
    useAuth();
  const { cart } = useCart();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchInput, setSearchInput] = useState("");

  const hasVendorAccess = Boolean(
    vendorPortal && vendorPortal.vendors?.length > 0,
  );
  const cartQty = Number(cart?.total_quantity || 0);

  function handleSearchSubmit(event) {
    event.preventDefault();
    const trimmed = searchInput.trim();
    setMobileMenuOpen(false);
    router.push(
      trimmed ? `/products?q=${encodeURIComponent(trimmed)}` : "/products",
    );
  }

  async function handleSignOut(closeMenu) {
    try {
      await logout();
      closeMenu?.();
      setMobileMenuOpen(false);
      toast({ variant: "info", title: "Signed out" });
      router.refresh();
    } catch (err) {
      toast({
        variant: "error",
        title: "Sign out failed",
        description: getErrorMessage(err),
      });
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-bg text-fg">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-fg"
      >
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 border-b border-border bg-bg/95 backdrop-blur-xs">
        <Container className="flex h-16 items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-expanded={mobileMenuOpen}
              aria-controls="marketplace-mobile-nav"
              aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
              className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-border text-fg-secondary hover:bg-surface lg:hidden"
            >
              {mobileMenuOpen ? (
                <X className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Menu className="h-4 w-4" aria-hidden="true" />
              )}
            </button>

            <Link
              href="/"
              className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-fg"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-primary-fg">
                <ShoppingBag className="h-4 w-4" aria-hidden="true" />
              </span>
              <span>{APP_NAME}</span>
            </Link>
          </div>

          <form
            role="search"
            onSubmit={handleSearchSubmit}
            className="hidden max-w-lg flex-1 items-center gap-2 md:flex"
          >
            <label htmlFor="header-catalog-search" className="sr-only">
              Search products, SKU, or brand
            </label>
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-fg-muted"
                aria-hidden="true"
              />
              <input
                id="header-catalog-search"
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search products, brands, or SKUs..."
                className="h-9 w-full rounded-md border border-border-strong bg-surface pr-3 pl-9 text-sm text-fg placeholder:text-fg-muted focus:border-primary"
              />
            </div>
            <button
              type="submit"
              className={buttonVariants({ variant: "primary", size: "sm" })}
            >
              Search
            </button>
          </form>

          <nav
            aria-label="Marketplace utility navigation"
            className="flex items-center gap-2 sm:gap-2.5"
          >
            <Link
              href="/cart"
              aria-label={`Shopping cart (${cartQty} items)`}
              className={buttonVariants({
                variant: "outline",
                size: "sm",
                className: "relative gap-1.5",
              })}
            >
              <ShoppingCart className="h-4 w-4 text-primary" aria-hidden="true" />
              <span className="hidden sm:inline">Cart</span>
              <Badge variant={cartQty > 0 ? "primary" : "default"}>
                {cartQty}
              </Badge>
            </Link>

            {isInitializing ? (
              <Skeleton className="h-9 w-24" />
            ) : isAuthenticated ? (
              <DropdownMenu
                trigger={({ open, toggle, menuId }) => (
                  <button
                    type="button"
                    onClick={toggle}
                    aria-expanded={open}
                    aria-haspopup="menu"
                    aria-controls={menuId}
                    className="inline-flex h-9 items-center gap-2 rounded-md border border-border bg-surface px-3 text-sm font-medium text-fg transition-colors hover:bg-surface-muted"
                  >
                    <User className="h-4 w-4 text-primary" aria-hidden="true" />
                    <span className="hidden max-w-28 truncate sm:inline">
                      {user?.full_name || user?.email}
                    </span>
                    <ChevronDown
                      className="h-3.5 w-3.5 text-fg-muted"
                      aria-hidden="true"
                    />
                  </button>
                )}
              >
                {({ close }) => (
                  <div className="space-y-0.5">
                    <div className="border-b border-border px-2.5 py-2">
                      <p className="truncate text-xs font-semibold text-fg">
                        {user?.full_name}
                      </p>
                      <p className="truncate text-[11px] text-fg-muted">
                        {user?.email}
                      </p>
                    </div>
                    <DropdownMenuItem
                      onClick={() => {
                        close();
                        router.push("/orders");
                      }}
                    >
                      <Package className="h-4 w-4" aria-hidden="true" />
                      My Orders
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      onClick={() => {
                        close();
                        router.push("/account");
                      }}
                    >
                      <User className="h-4 w-4" aria-hidden="true" />
                      My Account
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      onClick={() => {
                        close();
                        router.push("/account/addresses");
                      }}
                    >
                      <MapPin className="h-4 w-4" aria-hidden="true" />
                      Saved Addresses
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      onClick={() => {
                        close();
                        router.push("/account/security");
                      }}
                    >
                      <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                      Password &amp; Session
                    </DropdownMenuItem>
                    {hasVendorAccess ? (
                      <DropdownMenuItem
                        onClick={() => {
                          close();
                          router.push("/vendor");
                        }}
                      >
                        <Store
                          className="h-4 w-4 text-accent-text"
                          aria-hidden="true"
                        />
                        Vendor Portal
                      </DropdownMenuItem>
                    ) : (
                      <DropdownMenuItem
                        onClick={() => {
                          close();
                          router.push("/vendor/onboarding");
                        }}
                      >
                        <Store className="h-4 w-4 text-primary" aria-hidden="true" />
                        Vendor Onboarding
                      </DropdownMenuItem>
                    )}
                    <div className="my-1 border-t border-border" />
                    <DropdownMenuItem
                      onClick={() => handleSignOut(close)}
                      className="text-danger hover:text-danger"
                    >
                      <LogOut className="h-4 w-4" aria-hidden="true" />
                      Sign out
                    </DropdownMenuItem>
                  </div>
                )}
              </DropdownMenu>
            ) : (
              <div className="flex items-center gap-1.5">
                <Link
                  href="/login"
                  className={buttonVariants({ variant: "ghost", size: "sm" })}
                >
                  Sign in
                </Link>
                <Link
                  href="/register"
                  className={buttonVariants({
                    variant: "primary",
                    size: "sm",
                    className: "hidden sm:inline-flex",
                  })}
                >
                  Register
                </Link>
              </div>
            )}

            <ThemeToggle compact />
          </nav>
        </Container>

        <div className="hidden border-t border-border bg-surface lg:block">
          <Container className="flex h-10 items-center justify-between text-xs text-fg-secondary">
            <div className="flex items-center gap-6">
              <Link href="/" className="font-medium text-fg hover:text-primary">
                Home
              </Link>
              <Link
                href="/products"
                className="font-medium hover:text-primary"
              >
                All Products
              </Link>
              <Link
                href="/categories"
                className="inline-flex items-center gap-1.5 font-medium hover:text-primary"
              >
                <Grid2x2 className="h-3.5 w-3.5" aria-hidden="true" />
                Categories
              </Link>
              {isAuthenticated && (
                <Link href="/orders" className="font-medium hover:text-primary">
                  Orders
                </Link>
              )}
              {hasVendorAccess && (
                <Link
                  href="/vendor"
                  className="font-medium text-accent-text hover:underline"
                >
                  Vendor Portal
                </Link>
              )}
            </div>
            <Link href="/cart" className="font-medium hover:text-primary">
              Cart ({cartQty})
            </Link>
          </Container>
        </div>

        {mobileMenuOpen && (
          <nav
            id="marketplace-mobile-nav"
            aria-label="Mobile marketplace navigation"
            className="space-y-3 border-t border-border bg-surface px-4 py-4 lg:hidden"
          >
            <form onSubmit={handleSearchSubmit} className="flex gap-2 md:hidden">
              <label htmlFor="mobile-catalog-search" className="sr-only">
                Search products
              </label>
              <input
                id="mobile-catalog-search"
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search products..."
                className="h-9 flex-1 rounded-md border border-border-strong bg-bg px-3 text-sm text-fg placeholder:text-fg-muted"
              />
              <button
                type="submit"
                className={buttonVariants({ variant: "primary", size: "sm" })}
              >
                Go
              </button>
            </form>

            <div className="flex flex-col gap-1">
              <Link
                href="/"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-md px-3 py-2 text-sm font-medium text-fg hover:bg-surface-muted"
              >
                Marketplace Home
              </Link>
              <Link
                href="/products"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-md px-3 py-2 text-sm font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
              >
                All Products
              </Link>
              <Link
                href="/categories"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-md px-3 py-2 text-sm font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
              >
                Browse Categories
              </Link>
              <Link
                href="/cart"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-md px-3 py-2 text-sm font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
              >
                Shopping Cart ({cartQty})
              </Link>

              {isAuthenticated ? (
                <>
                  <Link
                    href="/orders"
                    onClick={() => setMobileMenuOpen(false)}
                    className="rounded-md px-3 py-2 text-sm font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
                  >
                    My Orders
                  </Link>
                  <Link
                    href="/account"
                    onClick={() => setMobileMenuOpen(false)}
                    className="rounded-md px-3 py-2 text-sm font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
                  >
                    My Account
                  </Link>
                  {hasVendorAccess ? (
                    <Link
                      href="/vendor"
                      onClick={() => setMobileMenuOpen(false)}
                      className="flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-accent-text hover:bg-surface-muted"
                    >
                      <Store className="h-4 w-4" aria-hidden="true" />
                      Vendor Portal
                    </Link>
                  ) : (
                    <Link
                      href="/vendor/onboarding"
                      onClick={() => setMobileMenuOpen(false)}
                      className="flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
                    >
                      <Store className="h-4 w-4" aria-hidden="true" />
                      Vendor Onboarding
                    </Link>
                  )}
                  <button
                    type="button"
                    onClick={() => handleSignOut()}
                    className="rounded-md px-3 py-2 text-left text-sm font-medium text-danger hover:bg-surface-muted"
                  >
                    Sign out
                  </button>
                </>
              ) : (
                <>
                  <Link
                    href="/login"
                    onClick={() => setMobileMenuOpen(false)}
                    className="rounded-md px-3 py-2 text-sm font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
                  >
                    Sign in
                  </Link>
                  <Link
                    href="/register"
                    onClick={() => setMobileMenuOpen(false)}
                    className="rounded-md px-3 py-2 text-sm font-medium text-primary hover:bg-surface-muted"
                  >
                    Create account
                  </Link>
                </>
              )}
            </div>
          </nav>
        )}
      </header>

      <main id="main-content" className="flex-1 py-8 sm:py-10">
        <Container>{children}</Container>
      </main>

      <footer className="border-t border-border bg-surface py-8 text-sm text-fg-secondary">
        <Container className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="font-semibold text-fg">{APP_NAME}</p>
            <p className="mt-1 text-xs text-fg-muted">
              Centralized multi-vendor e-commerce marketplace.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-5 text-xs">
            <Link href="/products" className="hover:text-fg">
              Products
            </Link>
            <Link href="/categories" className="hover:text-fg">
              Categories
            </Link>
            <Link href="/cart" className="hover:text-fg">
              Cart
            </Link>
            <Link href="/vendor/register" className="hover:text-fg">
              Become a Vendor
            </Link>
            <Link href="/login?next=%2Fvendor" className="hover:text-fg">
              Vendor Sign in
            </Link>
            <span className="text-fg-muted">Currency: INR</span>
          </div>
        </Container>
      </footer>
    </div>
  );
}
