import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { CategoryTreeView } from "@/features/catalog/CategoryTreeView";

export const metadata = {
  title: "Categories — ClickBuy",
  description: "Browse ClickBuy hierarchical product categories.",
};

export default function CategoriesPage() {
  return (
    <MarketplaceLayout>
      <CategoryTreeView />
    </MarketplaceLayout>
  );
}
