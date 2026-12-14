"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  ArrowLeft,
  BarChart3,
  Boxes,
  ClipboardList,
  FileCheck2,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Settings,
  Store,
  Users,
  X,
} from "lucide-react";
import { ThemeToggle } from "@/components/theme/ThemeToggle";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Select } from "@/components/ui/Select";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { getErrorMessage } from "@/lib/apiClient";
import { APP_NAME } from "@/lib/config";
import { cn } from "@/lib/utils";

const VENDOR_NAV_ITEMS = [
  {
    href: "/vendor",
    label: "Dashboard",
    icon: LayoutDashboard,
    exact: true,
    perms: null,
  },
  {
    href: "/vendor/catalogue",
    label: "Catalogue & Offers",
    icon: Package,
    perms: ["vendor.products.manage"],
  },
  {
    href: "/vendor/inventory",
    label: "Inventory",
    icon: Boxes,
    perms: ["vendor.inventory.manage"],
  },
  {
    href: "/vendor/orders",
    label: "Orders & Shipping",
    icon: ClipboardList,
    perms: ["vendor.orders.manage", "vendor.returns.manage"],
  },
  {
    href: "/vendor/reports",
    label: "Analytics & Finance",
    icon: BarChart3,
    perms: [
      "vendor.finance.view",
      "vendor.orders.manage",
      "vendor.products.manage",
    ],
  },
  {
    href: "/vendor/team",
    label: "Team & Access",
    icon: Users,
    perms: ["vendor.members.manage"],
  },
  {
    href: "/vendor/settings",
    label: "Business & Shipping",
    icon: Settings,
    perms: ["vendor.profile.manage"],
  },
];

function VendorSidebarContent({
  pathname,
  vendors,
  activeVendor,
  vendorPermissions,
  hasVendorPermission,
  isVendorSwitching,
  onSelectVendor,
  onNavigate,
}) {
  const visibleItems = VENDOR_NAV_ITEMS.filter((item) => {
    if (!item.perms) return true;
    if (vendorPermissions.length === 0) return false;
    return item.perms.some((p) => hasVendorPermission(p));
  });

  return (
    <div className="flex h-full flex-col justify-between p-4">
      <div className="space-y-5">
        <div className="flex items-center gap-2.5 px-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-accent-hover text-accent-fg">
            <Store className="h-4 w-4" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="truncate text-sm font-bold text-fg">{APP_NAME}</p>
            <p className="text-xs text-fg-muted">Vendor Workspace</p>
          </div>
        </div>

        <div className="space-y-2 rounded-md border border-border bg-surface-elevated p-3 text-xs">
          <p className="font-semibold text-fg">Active Vendor (R-08)</p>
          {vendors.length > 1 ? (
            <div className="space-y-1">
              <label htmlFor="vendor-switcher" className="sr-only">
                Select active vendor organization
              </label>
              <Select
                id="vendor-switcher"
                value={activeVendor?.public_id || ""}
                disabled={isVendorSwitching}
                onChange={(e) => onSelectVendor(e.target.value)}
                className="h-8 text-xs"
              >
                {vendors.map((v) => (
                  <option key={v.public_id} value={v.public_id}>
                    {v.name} ({v.role?.name})
                  </option>
                ))}
              </Select>
            </div>
          ) : (
            <div>
              <p className="truncate font-medium text-fg">
                {activeVendor?.name || "—"}
              </p>
              <p className="text-fg-muted">
                {activeVendor?.role?.name || "Member"}
              </p>
            </div>
          )}
        </div>

        <nav aria-label="Vendor workspace navigation" className="space-y-1">
          {visibleItems.map(({ href, label, icon: Icon, exact }) => {
            const active = exact
              ? pathname === href
              : pathname === href || pathname.startsWith(`${href}/`);
            return (
              <Link
                key={href}
                href={href}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-primary-soft text-primary"
                    : "text-fg-secondary hover:bg-surface-muted hover:text-fg",
                )}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                {label}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="space-y-1 border-t border-border pt-3">
        <Link
          href="/vendor/onboarding"
          onClick={onNavigate}
          className="flex items-center gap-2 rounded-md px-3 py-2 text-xs font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
        >
          <FileCheck2 className="h-3.5 w-3.5" aria-hidden="true" />
          Applications &amp; Invitations
        </Link>
        <Link
          href="/"
          onClick={onNavigate}
          className="flex items-center gap-2 rounded-md px-3 py-2 text-xs font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Marketplace
        </Link>
      </div>
    </div>
  );
}

/**
 * Operational Vendor Portal layout shell (`/vendor`), integrated with AuthProvider
 * and R-08 multi-vendor context switching.
 */
export function VendorLayout({ children }) {
  const pathname = usePathname();
  const router = useRouter();
  const { toast } = useToast();
  const {
    user,
    vendors,
    activeVendor,
    vendorPermissions,
    hasVendorPermission,
    isVendorSwitching,
    selectVendor,
    logout,
  } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  useEffect(() => {
    if (!sidebarOpen) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === "Escape") setSidebarOpen(false);
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [sidebarOpen]);

  async function handleVendorChange(vendorPublicId) {
    try {
      const ctx = await selectVendor(vendorPublicId);
      toast({
        variant: "success",
        title: "Vendor workspace switched",
        description: ctx?.vendor?.name
          ? `Active vendor: ${ctx.vendor.name}`
          : undefined,
      });
    } catch (err) {
      toast({
        variant: "error",
        title: "Unable to switch vendor",
        description: getErrorMessage(err),
      });
    }
  }

  async function handleSignOut() {
    try {
      await logout();
      router.replace("/login?next=%2Fvendor");
    } catch (err) {
      toast({
        variant: "error",
        title: "Sign out failed",
        description: getErrorMessage(err),
      });
    }
  }

  return (
    <div className="flex min-h-screen bg-bg text-fg">
      <a
        href="#vendor-main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-fg"
      >
        Skip to workspace content
      </a>

      <aside className="hidden w-64 shrink-0 border-r border-border bg-surface lg:block">
        <VendorSidebarContent
          pathname={pathname}
          vendors={vendors}
          activeVendor={activeVendor}
          vendorPermissions={vendorPermissions}
          hasVendorPermission={hasVendorPermission}
          isVendorSwitching={isVendorSwitching}
          onSelectVendor={handleVendorChange}
        />
      </aside>

      {sidebarOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden" role="presentation">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
          <aside
            aria-label="Vendor navigation drawer"
            className="relative z-10 w-72 max-w-[85vw] border-r border-border bg-surface shadow-lg"
          >
            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              aria-label="Close sidebar"
              className="absolute top-3 right-3 rounded-md p-1.5 text-fg-muted hover:bg-surface-muted hover:text-fg"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
            <VendorSidebarContent
              pathname={pathname}
              vendors={vendors}
              activeVendor={activeVendor}
              vendorPermissions={vendorPermissions}
              hasVendorPermission={hasVendorPermission}
              isVendorSwitching={isVendorSwitching}
              onSelectVendor={handleVendorChange}
              onNavigate={() => setSidebarOpen(false)}
            />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-border bg-bg/95 px-4 backdrop-blur-xs sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open vendor navigation"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-border text-fg-secondary hover:bg-surface lg:hidden"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>
            <span className="truncate text-sm font-semibold text-fg">
              {activeVendor?.name || "Vendor Portal"}
            </span>
            {activeVendor?.role?.name && (
              <Badge variant="accent" className="hidden sm:inline-flex">
                {activeVendor.role.name}
              </Badge>
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="hidden text-xs text-fg-muted md:inline">
              {user?.email}
            </span>
            <ThemeToggle compact />
            <Button variant="ghost" size="sm" onClick={handleSignOut}>
              <LogOut className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">Sign out</span>
            </Button>
          </div>
        </header>

        <main id="vendor-main" className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-6xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
