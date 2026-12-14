import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { HomeMarketplaceView } from "@/features/catalog/HomeMarketplaceView";

export default function HomePage() {
  return (
    <MarketplaceLayout>
      <HomeMarketplaceView />
    </MarketplaceLayout>
  );
}
