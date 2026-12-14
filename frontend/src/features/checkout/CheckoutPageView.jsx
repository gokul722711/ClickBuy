"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  CreditCard,
  MapPin,
  Plus,
  ShieldCheck,
  Store,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Dialog } from "@/components/ui/Dialog";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { useToast } from "@/components/ui/ToastProvider";
import { addressSchema } from "@/features/auth/schemas";
import { useCart } from "@/features/cart/useCart";
import { createAddress, fetchAddresses } from "@/lib/accountApi";
import { getErrorMessage } from "@/lib/apiClient";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";
import { executeCheckout, validateCheckout } from "@/lib/orderApi";
import { queryKeys } from "@/lib/queryClient";
import { cn, formatCurrency } from "@/lib/utils";

const PAYMENT_METHODS = [
  { value: "simulated_card", label: "Simulated Card (No real charge)" },
  { value: "simulated_upi", label: "Simulated UPI (No real charge)" },
  { value: "simulated_netbanking", label: "Simulated NetBanking (No real charge)" },
];

const SIMULATE_OUTCOMES = [
  { value: "succeed", label: "Simulate Immediate Payment Success" },
  { value: "pending", label: "Simulate Pending Payment (Retry Later)" },
  { value: "fail", label: "Simulate Payment Failure" },
];

function QuickAddressDialog({ open, onClose, onCreated }) {
  const [bannerError, setBannerError] = useState(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useZodForm(addressSchema, {
    defaultValues: {
      label: "Home",
      recipient_name: "",
      phone_number: "",
      line1: "",
      line2: "",
      landmark: "",
      city: "",
      state: "",
      postal_code: "",
      country: "IN",
      is_default_shipping: true,
      is_default_billing: false,
    },
  });

  const mutation = useMutation({
    mutationFn: (payload) => createAddress(payload),
    onSuccess: (created) => {
      setBannerError(null);
      onCreated(created);
      onClose();
    },
    onError: (err) => {
      setBannerError(applyApiFieldErrors(err, setError));
    },
  });

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Add Delivery Address"
      className="max-w-xl"
    >
      <form
        onSubmit={handleSubmit((vals) => mutation.mutate(vals))}
        noValidate
        className="space-y-3"
      >
        {bannerError && (
          <p role="alert" className="text-xs font-medium text-danger">
            {bannerError}
          </p>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <FormField id="co-recipient" label="Recipient name" required error={errors.recipient_name?.message}>
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input id={id} invalid={invalid} aria-describedby={describedBy} {...register("recipient_name")} />
            )}
          </FormField>
          <FormField id="co-phone" label="Phone number" required error={errors.phone_number?.message}>
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input id={id} invalid={invalid} aria-describedby={describedBy} {...register("phone_number")} />
            )}
          </FormField>
        </div>
        <FormField id="co-line1" label="Address line 1" required error={errors.line1?.message}>
          {({ id, invalid, "aria-describedby": describedBy }) => (
            <Input id={id} invalid={invalid} aria-describedby={describedBy} {...register("line1")} />
          )}
        </FormField>
        <div className="grid gap-3 sm:grid-cols-3">
          <FormField id="co-city" label="City" required error={errors.city?.message}>
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input id={id} invalid={invalid} aria-describedby={describedBy} {...register("city")} />
            )}
          </FormField>
          <FormField id="co-state" label="State" required error={errors.state?.message}>
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input id={id} invalid={invalid} aria-describedby={describedBy} {...register("state")} />
            )}
          </FormField>
          <FormField id="co-postal" label="Postal code" required error={errors.postal_code?.message}>
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input id={id} invalid={invalid} aria-describedby={describedBy} {...register("postal_code")} />
            )}
          </FormField>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={mutation.isPending}>
            Save Address
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/**
 * Authenticated multi-vendor checkout workflow (`/checkout`).
 * Uses backend-authoritative `POST /checkout/validate/` and idempotent `POST /checkout/`.
 */
export function CheckoutPageView() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { cart, isLoading: cartLoading } = useCart();

  const [selectedAddressId, setSelectedAddressId] = useState(null);
  const [paymentMethod, setPaymentMethod] = useState("simulated_card");
  const [simulateOutcome, setSimulateOutcome] = useState("succeed");
  const [addressDialogOpen, setAddressDialogOpen] = useState(false);
  const [submissionError, setSubmissionError] = useState(null);
  const [idempotencyKey, setIdempotencyKey] = useState(() =>
    typeof crypto !== "undefined" && crypto.randomUUID
      ? crypto.randomUUID()
      : `cb-${Date.now()}`,
  );

  const addressesQuery = useQuery({
    queryKey: queryKeys.addresses,
    queryFn: ({ signal }) => fetchAddresses({ signal }),
  });

  const addresses = Array.isArray(addressesQuery.data?.results)
    ? addressesQuery.data.results
    : [];

  const activeAddressId =
    selectedAddressId && addresses.some((a) => a.public_id === selectedAddressId)
      ? selectedAddressId
      : (addresses.find((a) => a.is_default_shipping) || addresses[0])?.public_id ||
        null;

  const hasCartItems = (cart?.vendor_groups?.length || 0) > 0;

  const validateQuery = useQuery({
    queryKey: [
      "checkout",
      "validate",
      activeAddressId,
      paymentMethod,
      cart?.total_quantity,
      cart?.subtotal,
    ],
    queryFn: () =>
      validateCheckout({
        shipping_address_public_id: activeAddressId,
        payment_method: paymentMethod,
      }),
    enabled: Boolean(activeAddressId && hasCartItems),
    retry: false,
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      executeCheckout({
        shipping_address_public_id: activeAddressId,
        idempotency_key: idempotencyKey,
        payment_method: paymentMethod,
        simulate_outcome: simulateOutcome,
      }),
    onSuccess: async (submission) => {
      setSubmissionError(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.cart }),
        queryClient.invalidateQueries({ queryKey: queryKeys.orders }),
      ]);
      toast({
        variant: "success",
        title: "Order placed",
        description: `Reference ${submission.order_reference}`,
      });
      router.replace(`/orders/${submission.order_public_id}?confirmed=1`);
    },
    onError: (err) => {
      const msg = getErrorMessage(err, "Checkout failed.");
      setSubmissionError(msg);
      // Generate a fresh key on non-network domain rejections (e.g. 402 payment failed)
      // so the customer can cleanly retry with another simulated outcome or method.
      if (err?.status === 402 || err?.status === 409) {
        setIdempotencyKey(
          typeof crypto !== "undefined" && crypto.randomUUID
            ? crypto.randomUUID()
            : `cb-${Date.now()}`,
        );
      }
      queryClient.invalidateQueries({ queryKey: queryKeys.cart });
    },
  });

  if (cartLoading || addressesQuery.isPending) {
    return <PageLoadingState label="Preparing checkout..." />;
  }

  if (addressesQuery.error) {
    return (
      <ErrorState
        title="Unable to load saved addresses"
        error={addressesQuery.error}
        onRetry={() => addressesQuery.refetch()}
      />
    );
  }

  if (!hasCartItems) {
    return (
      <EmptyState
        title="Your cart is empty"
        description="Add items to your cart before starting checkout."
        action={
          <Link href="/products" className={buttonVariants({ variant: "primary" })}>
            Browse Marketplace
          </Link>
        }
      />
    );
  }

  const summary = validateQuery.data || null;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Authenticated Checkout"
        title="Review & Place Order"
        description="Authoritative totals, vendor split plan, and stock reservation are verified by ClickBuy servers."
      />

      {submissionError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-danger/35 bg-danger-soft p-4 text-sm text-fg"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-danger" aria-hidden="true" />
          <div>
            <p className="font-semibold">Checkout could not complete</p>
            <p className="mt-0.5 text-fg-secondary">{submissionError}</p>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <div className="space-y-6">
          {/* 1. Delivery Address */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-2">
              <div className="space-y-1">
                <CardTitle className="flex items-center gap-2">
                  <MapPin className="h-4 w-4 text-primary" aria-hidden="true" />
                  1. Delivery Address
                </CardTitle>
                <CardDescription>
                  Select an existing address or add a new delivery location.
                </CardDescription>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setAddressDialogOpen(true)}
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Add Address
              </Button>
            </CardHeader>
            <CardContent>
              {addresses.length === 0 ? (
                <EmptyState
                  icon={MapPin}
                  title="No saved delivery addresses"
                  description="Add a shipping address to calculate totals and place your order."
                  action={
                    <Button onClick={() => setAddressDialogOpen(true)}>
                      Add Delivery Address
                    </Button>
                  }
                />
              ) : (
                <div className="grid gap-3 sm:grid-cols-2" role="radiogroup" aria-label="Delivery address">
                  {addresses.map((addr) => {
                    const selected = addr.public_id === activeAddressId;
                    return (
                      <button
                        key={addr.public_id}
                        type="button"
                        role="radio"
                        aria-checked={selected}
                        onClick={() => setSelectedAddressId(addr.public_id)}
                        className={cn(
                          "rounded-lg border p-3.5 text-left text-sm transition-colors",
                          selected
                            ? "border-primary bg-primary-soft/60"
                            : "border-border bg-surface hover:border-border-strong",
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-fg">
                            {addr.label || "Address"}
                          </span>
                          {addr.is_default_shipping && (
                            <Badge variant="primary">Default</Badge>
                          )}
                        </div>
                        <p className="mt-1 text-xs font-medium text-fg">
                          {addr.recipient_name} &middot; {addr.phone_number}
                        </p>
                        <p className="mt-0.5 text-xs text-fg-secondary">
                          {addr.line1}, {addr.city}, {addr.state} {addr.postal_code}
                        </p>
                      </button>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>

          {/* 2. Simulated Payment Abstraction */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <CreditCard className="h-4 w-4 text-accent-text" aria-hidden="true" />
                2. Payment Method (Simulated Adapter)
              </CardTitle>
              <CardDescription>
                ClickBuy uses an isolated simulated payment abstraction in this release. No real money is charged and no card details are collected.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <FormField id="co-payment-method" label="Payment method">
                {({ id }) => (
                  <Select
                    id={id}
                    value={paymentMethod}
                    onChange={(e) => setPaymentMethod(e.target.value)}
                  >
                    {PAYMENT_METHODS.map((m) => (
                      <option key={m.value} value={m.value}>
                        {m.label}
                      </option>
                    ))}
                  </Select>
                )}
              </FormField>

              <FormField id="co-sim-outcome" label="Simulation outcome">
                {({ id }) => (
                  <Select
                    id={id}
                    value={simulateOutcome}
                    onChange={(e) => setSimulateOutcome(e.target.value)}
                  >
                    {SIMULATE_OUTCOMES.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </Select>
                )}
              </FormField>
            </CardContent>
          </Card>

          {/* 3. Vendor Order Split Preview */}
          {summary?.vendor_groups && (
            <Card>
              <CardHeader>
                <CardTitle>3. Participating Vendors ({summary.vendor_groups.length})</CardTitle>
                <CardDescription>
                  A single checkout creates one parent order split cleanly into vendor-specific sub-orders.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {summary.vendor_groups.map((group) => (
                  <div
                    key={group.vendor_public_id}
                    className="rounded-md border border-border bg-surface p-3.5"
                  >
                    <div className="mb-2 flex items-center justify-between text-sm font-semibold text-fg">
                      <span className="flex items-center gap-1.5">
                        <Store className="h-4 w-4 text-accent-text" aria-hidden="true" />
                        {group.vendor_name}
                      </span>
                      <span>{formatCurrency(group.subtotal, summary.currency)}</span>
                    </div>
                    <ul className="space-y-1 text-xs text-fg-secondary">
                      {group.items.map((line) => (
                        <li key={line.public_id} className="flex justify-between gap-2">
                          <span>
                            {line.product_title} × {line.quantity}
                          </span>
                          <span>{formatCurrency(line.line_total, line.currency)}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>

        {/* Authoritative Totals & Submit */}
        <Card className="self-start">
          <CardHeader>
            <CardTitle>Order Summary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {validateQuery.isPending && activeAddressId ? (
              <p className="text-xs text-fg-muted">
                Validating inventory &amp; totals with server...
              </p>
            ) : validateQuery.error ? (
              <ErrorState
                title="Checkout validation blocked"
                error={validateQuery.error}
                onRetry={() => validateQuery.refetch()}
              />
            ) : summary ? (
              <>
                <div className="flex justify-between text-fg-secondary">
                  <span>Subtotal ({summary.total_quantity} items)</span>
                  <span className="text-fg">
                    {formatCurrency(summary.subtotal_amount, summary.currency)}
                  </span>
                </div>
                <div className="flex justify-between text-fg-secondary">
                  <span>Shipping</span>
                  <span className="text-fg">
                    {formatCurrency(summary.shipping_amount, summary.currency)}
                  </span>
                </div>
                <div className="flex justify-between text-fg-secondary">
                  <span>Tax</span>
                  <span className="text-fg">
                    {formatCurrency(summary.tax_amount, summary.currency)}
                  </span>
                </div>
                <div className="flex justify-between border-t border-border pt-3 text-base font-bold text-fg">
                  <span>Total</span>
                  <span>
                    {formatCurrency(summary.total_amount, summary.currency)}
                  </span>
                </div>
                <div className="flex items-center gap-1.5 text-xs text-success">
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Stock &amp; pricing verified
                </div>
              </>
            ) : (
              <p className="text-xs text-fg-muted">
                Select or add a delivery address to calculate authoritative totals.
              </p>
            )}
          </CardContent>
          <CardFooter className="flex-col items-stretch gap-2.5">
            <Button
              size="lg"
              disabled={!summary?.is_valid || submitMutation.isPending}
              isLoading={submitMutation.isPending}
              onClick={() => submitMutation.mutate()}
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              Place Simulated Order
            </Button>
            <Link
              href="/cart"
              className={buttonVariants({ variant: "ghost", size: "sm" })}
            >
              Back to Cart
            </Link>
          </CardFooter>
        </Card>
      </div>

      {addressDialogOpen && (
        <QuickAddressDialog
          open={addressDialogOpen}
          onClose={() => setAddressDialogOpen(false)}
          onCreated={(created) => {
            queryClient.invalidateQueries({ queryKey: queryKeys.addresses });
            setSelectedAddressId(created.public_id);
            toast({ variant: "success", title: "Delivery address added" });
          }}
        />
      )}
    </div>
  );
}
