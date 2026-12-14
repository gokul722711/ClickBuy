import { AuthLayout } from "@/components/layouts/AuthLayout";
import { ForgotPasswordForm } from "@/features/auth/ForgotPasswordForm";

export const metadata = {
  title: "Forgot password — ClickBuy",
  description: "Request password reset instructions for your ClickBuy account.",
};

export default function ForgotPasswordPage() {
  return (
    <AuthLayout
      title="Forgot your password?"
      subtitle="Enter your email address and we will send password recovery instructions if an account matches."
    >
      <ForgotPasswordForm />
    </AuthLayout>
  );
}
