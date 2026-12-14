import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { ProductDetailView } from "@/features/catalog/ProductDetailView";

export const metadata = {
  title: "Product Details — ClickBuy",
  description: "Compare canonical product details and active vendor offers.",
};

export default async function ProductDetailPage({ params }) {
  const { slug } = await params;
  return (
    <MarketplaceLayout>
      <ProductDetailView slug={slug} />
    </MarketplaceLayout>
  );
}
