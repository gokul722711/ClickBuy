import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { RouteGuard } from "@/features/auth/RouteGuard";

export const metadata = {
  title: "My Orders — ClickBuy",
  description: "View your ClickBuy order history and shipment tracking.",
};

export default function OrdersProtectedLayout({ children }) {
  return (
    <RouteGuard requirePortal="customer">
      <MarketplaceLayout>{children}</MarketplaceLayout>
    </RouteGuard>
  );
}
