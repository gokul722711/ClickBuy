"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { MailCheck, MapPin, ShieldCheck, User } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { PageHeader } from "@/components/ui/PageHeader";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { getErrorMessage } from "@/lib/apiClient";
import { sendVerificationEmail } from "@/lib/authApi";
import { cn } from "@/lib/utils";

const ACCOUNT_TABS = [
  { href: "/account", label: "Profile & Preferences", icon: User },
  { href: "/account/addresses", label: "Addresses", icon: MapPin },
  { href: "/account/security", label: "Password & Session", icon: ShieldCheck },
];

/**
 * Shared navigation tabs and verification banner for authenticated `/account/*` pages.
 * @param {{ children: import("react").ReactNode }} props
 */
export function AccountShell({ children }) {
  const pathname = usePathname();
  const { user } = useAuth();
  const { toast } = useToast();
  const [sendingVerify, setSendingVerify] = useState(false);

  async function handleResendVerification() {
    setSendingVerify(true);
    try {
      const res = await sendVerificationEmail();
      toast({
        variant: "success",
        title: "Verification email sent",
        description:
          res?.detail ||
          "Check your email inbox (or development console output) to verify your address.",
      });
    } catch (err) {
      toast({
        variant: "error",
        title: "Could not send verification email",
        description: getErrorMessage(err),
      });
    } finally {
      setSendingVerify(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Customer Account"
        title={user?.full_name || "My Account"}
        description={user?.email}
        actions={
          user?.is_email_verified ? (
            <Badge variant="success">
              <MailCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Email Verified
            </Badge>
          ) : (
            <Badge variant="warning">Email Unverified</Badge>
          )
        }
      />

      {user && !user.is_email_verified && (
        <div
          role="status"
          className="flex flex-col items-start justify-between gap-3 rounded-lg border border-warning/35 bg-warning-soft p-4 sm:flex-row sm:items-center"
        >
          <div className="text-sm">
            <p className="font-semibold text-fg">
              Verify your email address
            </p>
            <p className="text-xs text-fg-secondary">
              Confirming your email protects password recovery and account notifications.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={handleResendVerification}
            isLoading={sendingVerify}
          >
            Resend verification email
          </Button>
        </div>
      )}

      <nav
        aria-label="Account sections"
        className="flex flex-wrap gap-2 border-b border-border pb-3"
      >
        {ACCOUNT_TABS.map(({ href, label, icon: Icon }) => {
          const active = pathname === href;
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "inline-flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                active
                  ? "bg-primary text-primary-fg"
                  : "bg-surface text-fg-secondary hover:bg-surface-muted hover:text-fg",
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              {label}
            </Link>
          );
        })}
      </nav>

      {children}
    </div>
  );
}
