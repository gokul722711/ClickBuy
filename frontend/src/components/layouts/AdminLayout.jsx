"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  ArrowLeft,
  FolderTree,
  LayoutGrid,
  LogOut,
  Menu,
  ScrollText,
  Settings,
  ShieldCheck,
  ShoppingBag,
  Store,
  Truck,
  Users,
  X,
} from "lucide-react";
import { ThemeToggle } from "@/components/theme/ThemeToggle";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { getErrorMessage } from "@/lib/apiClient";
import { APP_NAME } from "@/lib/config";
import { cn } from "@/lib/utils";

const ADMIN_NAV_ITEMS = [
  {
    href: "/superadmin",
    label: "Dashboard",
    icon: LayoutGrid,
    exact: true,
    requiredPerms: null,
  },
  {
    href: "/superadmin/vendors",
    label: "Vendors & Onboarding",
    icon: Store,
    requiredPerms: ["platform.vendors.review", "platform.vendors.manage"],
  },
  {
    href: "/superadmin/customers",
    label: "Customers",
    icon: Users,
    requiredPerms: ["platform.customers.view", "platform.customers.manage"],
  },
  {
    href: "/superadmin/catalogue",
    label: "Catalogue Moderation",
    icon: FolderTree,
    requiredPerms: ["platform.catalog.manage", "platform.catalog.moderate"],
  },
  {
    href: "/superadmin/orders",
    label: "Orders, Returns & Refunds",
    icon: ShoppingBag,
    requiredPerms: [
      "platform.orders.view",
      "platform.orders.manage",
      "platform.finance.view",
    ],
  },
  {
    href: "/superadmin/shipments",
    label: "Shipments",
    icon: Truck,
    requiredPerms: ["platform.orders.view"],
  },
  {
    href: "/superadmin/rbac",
    label: "Roles & Permissions",
    icon: ShieldCheck,
    requiredPerms: ["platform.rbac.manage"],
  },
  {
    href: "/superadmin/audit",
    label: "Audit Logs",
    icon: ScrollText,
    requiredPerms: ["platform.audit.view"],
  },
  {
    href: "/superadmin/settings",
    label: "Platform Settings",
    icon: Settings,
    requiredPerms: ["platform.settings.manage"],
  },
];

function AdminSidebarContent({ pathname, hasAdminPermission, onNavigate }) {
  const permittedItems = ADMIN_NAV_ITEMS.filter(
    (item) =>
      !item.requiredPerms ||
      item.requiredPerms.some((perm) => hasAdminPermission(perm)),
  );

  return (
    <div className="flex h-full flex-col justify-between p-3.5">
      <div className="space-y-5">
        <div className="flex items-center gap-2.5 px-2 pt-0.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-primary-fg">
            <Activity className="h-4 w-4" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="truncate text-sm font-bold text-fg">{APP_NAME} Admin</p>
            <p className="text-[11px] text-fg-muted">Platform Governance</p>
          </div>
        </div>

        <nav aria-label="Super Admin workspace navigation" className="space-y-1">
          {permittedItems.map(({ href, label, icon: Icon, exact }) => {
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
                  "flex items-center gap-2 rounded-md px-2.5 py-2 text-xs font-medium transition-colors",
                  active
                    ? "bg-primary-soft font-semibold text-primary"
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

      <div className="border-t border-border pt-3">
        <Link
          href="/"
          onClick={onNavigate}
          className="flex items-center gap-2 rounded-md px-2.5 py-2 text-xs font-medium text-fg-secondary hover:bg-surface-muted hover:text-fg"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Exit to Marketplace
        </Link>
      </div>
    </div>
  );
}

/**
 * High-density Platform Administration layout shell (`/superadmin`),
 * permission-filtered via backend `adminPortal` entitlements.
 */
export function AdminLayout({ children }) {
  const pathname = usePathname();
  const router = useRouter();
  const { toast } = useToast();
  const { user, adminPortal, hasAdminPermission, logout } = useAuth();
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (!drawerOpen) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [drawerOpen]);

  async function handleSignOut() {
    try {
      await logout();
      router.replace("/superadmin/login");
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
        href="#admin-main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-fg"
      >
        Skip to administration content
      </a>

      <aside className="hidden w-60 shrink-0 border-r border-border bg-surface lg:block">
        <AdminSidebarContent
          pathname={pathname}
          hasAdminPermission={hasAdminPermission}
        />
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden" role="presentation">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />
          <aside
            aria-label="Admin navigation drawer"
            className="relative z-10 w-68 max-w-[85vw] border-r border-border bg-surface shadow-lg"
          >
            <button
              type="button"
              onClick={() => setDrawerOpen(false)}
              aria-label="Close admin sidebar"
              className="absolute top-3 right-3 rounded-md p-1.5 text-fg-muted hover:bg-surface-muted hover:text-fg"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
            <AdminSidebarContent
              pathname={pathname}
              hasAdminPermission={hasAdminPermission}
              onNavigate={() => setDrawerOpen(false)}
            />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-13 items-center justify-between gap-3 border-b border-border bg-surface px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open admin navigation"
              className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-border bg-bg text-fg-secondary hover:bg-surface-muted lg:hidden"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>
            <span className="text-sm font-semibold text-fg">
              Super Admin Portal
            </span>
            {adminPortal?.roles?.[0]?.name && (
              <Badge variant="primary" className="hidden sm:inline-flex">
                {adminPortal.roles[0].name}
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

        <main id="admin-main" className="flex-1 px-4 py-5 sm:px-6">
          <div className="mx-auto max-w-7xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
