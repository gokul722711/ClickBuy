"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, MapPin, Pencil, Plus, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Checkbox } from "@/components/ui/Checkbox";
import { Dialog } from "@/components/ui/Dialog";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { useToast } from "@/components/ui/ToastProvider";
import { addressSchema } from "@/features/auth/schemas";
import {
  createAddress,
  deleteAddress,
  fetchAddresses,
  updateAddress,
} from "@/lib/accountApi";
import { getErrorMessage } from "@/lib/apiClient";
import { applyApiFieldErrors, useZodForm } from "@/lib/forms";
import { queryKeys } from "@/lib/queryClient";

const EMPTY_ADDRESS_VALUES = {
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
  is_default_shipping: false,
  is_default_billing: false,
};

function AddressFormDialog({ open, editingAddress, onClose }) {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [bannerError, setBannerError] = useState(null);

  const initialValues = editingAddress
    ? {
        label: editingAddress.label || "",
        recipient_name: editingAddress.recipient_name || "",
        phone_number: editingAddress.phone_number || "",
        line1: editingAddress.line1 || "",
        line2: editingAddress.line2 || "",
        landmark: editingAddress.landmark || "",
        city: editingAddress.city || "",
        state: editingAddress.state || "",
        postal_code: editingAddress.postal_code || "",
        country: editingAddress.country || "IN",
        is_default_shipping: Boolean(editingAddress.is_default_shipping),
        is_default_billing: Boolean(editingAddress.is_default_billing),
      }
    : EMPTY_ADDRESS_VALUES;

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useZodForm(addressSchema, {
    values: initialValues,
  });

  const saveMutation = useMutation({
    mutationFn: (payload) =>
      editingAddress
        ? updateAddress(editingAddress.public_id, payload)
        : createAddress(payload),
    onSuccess: async () => {
      setBannerError(null);
      await queryClient.invalidateQueries({ queryKey: queryKeys.addresses });
      toast({
        variant: "success",
        title: editingAddress ? "Address updated" : "Address added",
      });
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
      title={editingAddress ? "Edit address" : "Add a new address"}
      description="Used for delivery and billing at checkout."
      className="max-w-2xl"
    >
      <form
        onSubmit={handleSubmit((vals) => saveMutation.mutate(vals))}
        noValidate
        className="space-y-4"
      >
        {bannerError && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-md border border-danger/35 bg-danger-soft p-3 text-xs text-fg"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
            <span>{bannerError}</span>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <FormField
            id="addr-label"
            label="Address label"
            hint="e.g. Home, Office"
            error={errors.label?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("label")}
              />
            )}
          </FormField>

          <FormField
            id="addr-recipient"
            label="Recipient name"
            required
            error={errors.recipient_name?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("recipient_name")}
              />
            )}
          </FormField>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <FormField
            id="addr-phone"
            label="Phone number"
            required
            error={errors.phone_number?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                type="tel"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("phone_number")}
              />
            )}
          </FormField>

          <FormField
            id="addr-country"
            label="Country"
            required
            error={errors.country?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Select
                id={id}
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("country")}
              >
                <option value="IN">India (IN)</option>
              </Select>
            )}
          </FormField>
        </div>

        <FormField
          id="addr-line1"
          label="Address line 1"
          required
          error={errors.line1?.message}
        >
          {({ id, invalid, "aria-describedby": describedBy }) => (
            <Input
              id={id}
              placeholder="House / flat number, street name"
              invalid={invalid}
              aria-describedby={describedBy}
              {...register("line1")}
            />
          )}
        </FormField>

        <div className="grid gap-4 sm:grid-cols-2">
          <FormField
            id="addr-line2"
            label="Address line 2"
            error={errors.line2?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="Apartment, area, locality"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("line2")}
              />
            )}
          </FormField>

          <FormField
            id="addr-landmark"
            label="Landmark"
            error={errors.landmark?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                placeholder="Optional nearby landmark"
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("landmark")}
              />
            )}
          </FormField>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <FormField
            id="addr-city"
            label="City"
            required
            error={errors.city?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("city")}
              />
            )}
          </FormField>

          <FormField
            id="addr-state"
            label="State"
            required
            error={errors.state?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("state")}
              />
            )}
          </FormField>

          <FormField
            id="addr-postal"
            label="Postal / PIN code"
            required
            error={errors.postal_code?.message}
          >
            {({ id, invalid, "aria-describedby": describedBy }) => (
              <Input
                id={id}
                invalid={invalid}
                aria-describedby={describedBy}
                {...register("postal_code")}
              />
            )}
          </FormField>
        </div>

        <div className="flex flex-col gap-2.5 rounded-md border border-border bg-surface p-3 sm:flex-row sm:gap-6">
          <Checkbox
            id="addr-default-shipping"
            label="Set as default shipping address"
            {...register("is_default_shipping")}
          />
          <Checkbox
            id="addr-default-billing"
            label="Set as default billing address"
            {...register("is_default_billing")}
          />
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saveMutation.isPending}>
            {editingAddress ? "Save changes" : "Add address"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/**
 * Customer Address Book view supporting listing, create, edit, default assignment & deletion.
 */
export function AddressBookView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingAddress, setEditingAddress] = useState(null);
  const [deletingAddress, setDeletingAddress] = useState(null);

  const addressesQuery = useQuery({
    queryKey: queryKeys.addresses,
    queryFn: ({ signal }) => fetchAddresses({ signal }),
  });

  const defaultMutation = useMutation({
    mutationFn: ({ addressUuid, payload }) => updateAddress(addressUuid, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.addresses });
      toast({ variant: "success", title: "Default address updated" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not update default address",
        description: getErrorMessage(err),
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (addressUuid) => deleteAddress(addressUuid),
    onSuccess: async () => {
      setDeletingAddress(null);
      await queryClient.invalidateQueries({ queryKey: queryKeys.addresses });
      toast({ variant: "success", title: "Address deleted" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not delete address",
        description: getErrorMessage(err),
      });
    },
  });

  const addresses = Array.isArray(addressesQuery.data?.results)
    ? addressesQuery.data.results
    : [];

  function openCreate() {
    setEditingAddress(null);
    setDialogOpen(true);
  }

  function openEdit(address) {
    setEditingAddress(address);
    setDialogOpen(true);
  }

  if (addressesQuery.isPending) {
    return <PageLoadingState label="Loading saved addresses..." />;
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

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-fg">Saved Addresses</h2>
          <p className="text-sm text-fg-secondary">
            Manage delivery and billing addresses for future orders.
          </p>
        </div>
        <Button onClick={openCreate}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add address
        </Button>
      </div>

      {addresses.length === 0 ? (
        <EmptyState
          icon={MapPin}
          title="No saved addresses yet"
          description="Add a shipping or billing address to save time during checkout."
          action={
            <Button onClick={openCreate}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add your first address
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {addresses.map((addr) => (
            <Card key={addr.public_id} className="flex flex-col justify-between">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle>{addr.label || "Saved Address"}</CardTitle>
                  <div className="flex flex-wrap gap-1.5">
                    {addr.is_default_shipping && (
                      <Badge variant="primary">Default Shipping</Badge>
                    )}
                    {addr.is_default_billing && (
                      <Badge variant="accent">Default Billing</Badge>
                    )}
                  </div>
                </div>
                <CardDescription>
                  {addr.recipient_name} &middot; {addr.phone_number}
                </CardDescription>
              </CardHeader>

              <CardContent className="text-sm text-fg-secondary">
                <p>{addr.line1}</p>
                {addr.line2 && <p>{addr.line2}</p>}
                {addr.landmark && (
                  <p className="text-xs text-fg-muted">Landmark: {addr.landmark}</p>
                )}
                <p>
                  {addr.city}, {addr.state} {addr.postal_code}
                </p>
                <p className="text-xs text-fg-muted">{addr.country}</p>
              </CardContent>

              <CardFooter className="flex-wrap justify-between gap-2">
                <div className="flex flex-wrap gap-2">
                  {!addr.is_default_shipping && (
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={defaultMutation.isPending}
                      onClick={() =>
                        defaultMutation.mutate({
                          addressUuid: addr.public_id,
                          payload: { is_default_shipping: true },
                        })
                      }
                    >
                      Set default shipping
                    </Button>
                  )}
                  {!addr.is_default_billing && (
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={defaultMutation.isPending}
                      onClick={() =>
                        defaultMutation.mutate({
                          addressUuid: addr.public_id,
                          payload: { is_default_billing: true },
                        })
                      }
                    >
                      Set default billing
                    </Button>
                  )}
                </div>

                <div className="flex items-center gap-1.5">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => openEdit(addr)}
                  >
                    <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                    Edit
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Delete ${addr.label || addr.recipient_name} address`}
                    onClick={() => setDeletingAddress(addr)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-danger" aria-hidden="true" />
                  </Button>
                </div>
              </CardFooter>
            </Card>
          ))}
        </div>
      )}

      {dialogOpen && (
        <AddressFormDialog
          open={dialogOpen}
          editingAddress={editingAddress}
          onClose={() => setDialogOpen(false)}
        />
      )}

      <Dialog
        open={Boolean(deletingAddress)}
        onClose={() => setDeletingAddress(null)}
        title="Delete address?"
        description={`Remove "${deletingAddress?.label || deletingAddress?.recipient_name || "this address"}" from your saved addresses?`}
        footer={
          <>
            <Button
              variant="outline"
              onClick={() => setDeletingAddress(null)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              isLoading={deleteMutation.isPending}
              onClick={() =>
                deletingAddress &&
                deleteMutation.mutate(deletingAddress.public_id)
              }
            >
              Delete address
            </Button>
          </>
        }
      >
        <p className="text-sm text-fg-secondary">
          Removing a saved address will not alter existing historical orders.
        </p>
      </Dialog>
    </div>
  );
}
