import Link from "next/link";
import { ShoppingBag } from "lucide-react";
import { ThemeToggle } from "@/components/theme/ThemeToggle";
import { APP_NAME } from "@/lib/config";

/**
 * Shared authentication chrome ready for Phase 6.2 login, registration & recovery routes.
 * Reflects ClickBuy's single shared-identity model across customer and vendor portals.
 *
 * @param {{ title: string, subtitle?: string, maxWidthClass?: string, children: import("react").ReactNode }} props
 */
export function AuthLayout({ title, subtitle, maxWidthClass = "max-w-md", children }) {
  return (
    <div className="flex min-h-screen flex-col bg-surface text-fg">
      <header className="flex items-center justify-between px-4 py-4 sm:px-6">
        <Link
          href="/"
          className="flex items-center gap-2 text-base font-bold tracking-tight text-fg"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-primary-fg">
            <ShoppingBag className="h-4 w-4" aria-hidden="true" />
          </span>
          <span>{APP_NAME}</span>
        </Link>
        <ThemeToggle compact />
      </header>

      <main className="flex flex-1 items-center justify-center px-4 py-8">
        <div className={`w-full ${maxWidthClass} rounded-lg border border-border bg-surface-elevated p-6 shadow-sm sm:p-8`}>
          <div className="mb-6 space-y-1">
            <h1 className="text-xl font-bold tracking-tight text-fg">{title}</h1>
            {subtitle && (
              <p className="text-sm text-fg-secondary">{subtitle}</p>
            )}
          </div>
          {children}
        </div>
      </main>

      <footer className="px-4 py-4 text-center text-xs text-fg-muted">
        One central {APP_NAME} account identity across customer and vendor workspaces.
      </footer>
    </div>
  );
}
