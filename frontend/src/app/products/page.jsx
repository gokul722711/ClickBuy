import { Suspense } from "react";
import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { PageLoadingState } from "@/components/ui/StateViews";
import { ProductCatalogExplorer } from "@/features/catalog/ProductCatalogExplorer";

export const metadata = {
  title: "Products — ClickBuy",
  description: "Search, filter, and sort published ClickBuy catalog products.",
};

export default function ProductsPage() {
  return (
    <MarketplaceLayout>
      <Suspense fallback={<PageLoadingState label="Loading product catalog..." />}>
        <ProductCatalogExplorer />
      </Suspense>
    </MarketplaceLayout>
  );
}
