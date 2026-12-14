import { MarketplaceLayout } from "@/components/layouts/MarketplaceLayout";
import { Container } from "@/components/ui/Container";
import { RouteGuard } from "@/features/auth/RouteGuard";
import { VendorOnboardingView } from "@/features/vendor/VendorOnboardingView";

export const metadata = {
  title: "Vendor Onboarding & Invitations — ClickBuy",
  description: "Apply to sell on ClickBuy or accept an organization team invitation.",
};

export default function VendorOnboardingPage() {
  return (
    <MarketplaceLayout>
      <Container className="py-8">
        <RouteGuard requirePortal="customer">
          <VendorOnboardingView />
        </RouteGuard>
      </Container>
    </MarketplaceLayout>
  );
}
