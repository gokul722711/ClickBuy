import { Suspense } from "react";
import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { PageLoadingState } from "@/components/ui/StateViews";
import { ProductCatalogExplorer } from "@/features/catalog/ProductCatalogExplorer";

export const metadata = {
  title: "Category Products — ClickBuy",
  description: "Filter and discover products in this category.",
};

export default async function CategoryDetailPage({ params }) {
  const { slug } = await params;
  return (
    <MarketplaceLayout>
      <Suspense fallback={<PageLoadingState label="Loading category products..." />}>
        <ProductCatalogExplorer lockedCategorySlug={slug} />
      </Suspense>
    </MarketplaceLayout>
  );
}
