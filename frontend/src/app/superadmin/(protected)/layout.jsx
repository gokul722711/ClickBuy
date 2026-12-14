import { AdminLayout } from "@/components/layouts/AdminLayout";
import { RouteGuard } from "@/features/auth/RouteGuard";

export const metadata = {
  title: "Super Admin — ClickBuy",
  description: "Restricted RBAC-protected platform administration workspace.",
};

export default function SuperAdminProtectedLayout({ children }) {
  return (
    <RouteGuard requirePortal="admin" loginPath="/superadmin/login">
      <AdminLayout>{children}</AdminLayout>
    </RouteGuard>
  );
}
