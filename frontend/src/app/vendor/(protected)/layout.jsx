import { VendorLayout } from "@/components/layouts/VendorLayout";
import { RouteGuard } from "@/features/auth/RouteGuard";

export const metadata = {
  title: "Vendor Portal — ClickBuy",
  description: "Authenticated multi-vendor operational workspace.",
};

export default function VendorProtectedLayout({ children }) {
  return (
    <RouteGuard requirePortal="vendor">
      <VendorLayout>{children}</VendorLayout>
    </RouteGuard>
  );
}
