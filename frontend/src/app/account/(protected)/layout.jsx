import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { AccountShell } from "@/features/account/AccountShell";
import { RouteGuard } from "@/features/auth/RouteGuard";

export const metadata = {
  title: "My Account — ClickBuy",
  description: "Manage your ClickBuy profile, addresses, password, and session.",
};

export default function AccountProtectedLayout({ children }) {
  return (
    <RouteGuard requirePortal="customer">
      <MarketplaceLayout>
        <AccountShell>{children}</AccountShell>
      </MarketplaceLayout>
    </RouteGuard>
  );
}
