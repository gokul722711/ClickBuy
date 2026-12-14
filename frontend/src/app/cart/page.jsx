import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { CartPageView } from "@/features/cart/CartPageView";

export const metadata = {
  title: "Shopping Cart — ClickBuy",
  description: "Review your multi-vendor cart before authenticated checkout.",
};

export default function CartPage() {
  return (
    <MarketplaceLayout>
      <CartPageView />
    </MarketplaceLayout>
  );
}
