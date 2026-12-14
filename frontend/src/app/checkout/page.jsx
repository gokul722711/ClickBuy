import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { RouteGuard } from "@/features/auth/RouteGuard";
import { CheckoutPageView } from "@/features/checkout/CheckoutPageView";

export const metadata = {
  title: "Checkout — ClickBuy",
  description: "Select delivery address and complete simulated checkout.",
};

export default function CheckoutPage() {
  return (
    <RouteGuard requirePortal="customer">
      <MarketplaceLayout>
        <CheckoutPageView />
      </MarketplaceLayout>
    </RouteGuard>
  );
}
