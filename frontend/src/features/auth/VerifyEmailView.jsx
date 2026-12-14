"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AlertCircle, CheckCircle2, Mail } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Label } from "@/components/ui/Label";
import { LoadingSpinner } from "@/components/ui/StateViews";
import { getErrorMessage } from "@/lib/apiClient";
import {
  confirmEmailVerification,
  sendVerificationEmail,
} from "@/lib/authApi";
import { useAuth } from "./AuthProvider";

/**
 * Handles both token confirmation from emailed verification links (`?uid=&token=`)
 * and resending verification instructions.
 */
export function VerifyEmailView() {
  const searchParams = useSearchParams();
  const uid = searchParams.get("uid") || "";
  const token = searchParams.get("token") || "";
  const { isAuthenticated, user, refreshSession } = useAuth();

  const [statusState, setStatusState] = useState(
    uid && token ? "verifying" : "idle",
  );
  const [message, setMessage] = useState("");
  const [resendEmail, setResendEmail] = useState("");
  const [resendPending, setResendPending] = useState(false);
  const [resendMessage, setResendMessage] = useState(null);
  const [resendError, setResendError] = useState(null);
  const attemptedRef = useRef(false);

  useEffect(() => {
    if (!uid || !token || attemptedRef.current) return;
    attemptedRef.current = true;

    confirmEmailVerification({ uid, token })
      .then(async (res) => {
        setStatusState("verified");
        setMessage(res?.detail || "Email verified successfully.");
        await refreshSession();
      })
      .catch((err) => {
        setStatusState("error");
        setMessage(
          getErrorMessage(
            err,
            "The verification link is invalid or has expired.",
          ),
        );
      });
  }, [uid, token, refreshSession]);

  async function handleResend(event) {
    event.preventDefault();
    setResendPending(true);
    setResendError(null);
    setResendMessage(null);
    try {
      const res = await sendVerificationEmail(
        isAuthenticated ? {} : { email: resendEmail.trim() },
      );
      setResendMessage(
        res?.detail ||
          "If an unverified account matches that email, a verification email has been sent.",
      );
    } catch (err) {
      setResendError(getErrorMessage(err));
    } finally {
      setResendPending(false);
    }
  }

  return (
    <div className="space-y-5">
      {statusState === "verifying" && (
        <div className="rounded-md border border-border bg-surface p-4">
          <LoadingSpinner label="Verifying your email address..." />
        </div>
      )}

      {statusState === "verified" && (
        <div className="space-y-4">
          <div
            role="status"
            className="flex items-start gap-3 rounded-md border border-success/35 bg-success-soft p-4 text-sm text-fg"
          >
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-success" aria-hidden="true" />
            <div>
              <p className="font-semibold">Email verified</p>
              <p className="mt-1 text-fg-secondary">{message}</p>
            </div>
          </div>
          <Link
            href={isAuthenticated ? "/account" : "/login"}
            className={buttonVariants({ variant: "primary", className: "w-full" })}
          >
            {isAuthenticated ? "Go to My Account" : "Continue to Sign in"}
          </Link>
        </div>
      )}

      {statusState === "error" && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-danger/35 bg-danger-soft p-4 text-sm text-fg"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
          <div>
            <p className="font-semibold">Verification failed</p>
            <p className="mt-1 text-fg-secondary">{message}</p>
          </div>
        </div>
      )}

      {statusState !== "verified" && statusState !== "verifying" && (
        <form onSubmit={handleResend} className="space-y-3 border-t border-border pt-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-fg">
            <Mail className="h-4 w-4 text-primary" aria-hidden="true" />
            Resend verification email
          </div>

          {!isAuthenticated && (
            <div className="space-y-1.5">
              <Label htmlFor="verify-resend-email" required>
                Email address
              </Label>
              <Input
                id="verify-resend-email"
                type="email"
                required
                value={resendEmail}
                onChange={(e) => setResendEmail(e.target.value)}
                placeholder="you@example.com"
              />
            </div>
          )}

          {isAuthenticated && user?.is_email_verified && (
            <p className="text-xs text-success">
              Your email ({user.email}) is already verified.
            </p>
          )}

          {resendError && (
            <p role="alert" className="text-xs font-medium text-danger">
              {resendError}
            </p>
          )}
          {resendMessage && (
            <p role="status" className="text-xs font-medium text-success">
              {resendMessage}
            </p>
          )}

          <Button
            type="submit"
            variant="outline"
            className="w-full"
            isLoading={resendPending}
            disabled={isAuthenticated && Boolean(user?.is_email_verified)}
          >
            Send verification email
          </Button>
        </form>
      )}
    </div>
  );
}
