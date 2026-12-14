import { Suspense } from "react";
import { PageLoadingState } from "@/components/ui/StateViews";
import { OrderDetailView } from "@/features/orders/OrderDetailView";

export const metadata = {
  title: "Order Details — ClickBuy",
};

export default async function OrderDetailPage({ params }) {
  const { orderUuid } = await params;
  return (
    <Suspense fallback={<PageLoadingState label="Loading order..." />}>
      <OrderDetailView orderUuid={orderUuid} />
    </Suspense>
  );
}
