"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addCartItem,
  fetchCart,
  removeCartItem,
  updateCartItem,
  validateCart,
} from "@/lib/cartApi";
import { queryKeys } from "@/lib/queryClient";

/**
 * Shared cart server-state hook backed by Django session/customer Cart API.
 */
export function useCart() {
  const queryClient = useQueryClient();

  const cartQuery = useQuery({
    queryKey: queryKeys.cart,
    queryFn: ({ signal }) => fetchCart({ signal }),
    staleTime: 15 * 1000,
  });

  const syncSummary = (summary) => {
    if (summary) {
      queryClient.setQueryData(queryKeys.cart, summary);
    } else {
      queryClient.invalidateQueries({ queryKey: queryKeys.cart });
    }
  };

  const addItemMutation = useMutation({
    mutationFn: ({ vendor_offer_public_id, quantity }) =>
      addCartItem({ vendor_offer_public_id, quantity }),
    onSuccess: syncSummary,
  });

  const updateItemMutation = useMutation({
    mutationFn: ({ itemUuid, quantity }) =>
      updateCartItem(itemUuid, { quantity }),
    onSuccess: syncSummary,
  });

  const removeItemMutation = useMutation({
    mutationFn: (itemUuid) => removeCartItem(itemUuid),
    onSuccess: syncSummary,
  });

  const validateCartMutation = useMutation({
    mutationFn: (opts) => validateCart(opts),
    onSuccess: syncSummary,
  });

  return {
    cart: cartQuery.data || null,
    isLoading: cartQuery.isPending,
    isFetching: cartQuery.isFetching,
    error: cartQuery.error,
    refetch: cartQuery.refetch,
    addItem: addItemMutation.mutateAsync,
    isAddingItem: addItemMutation.isPending,
    updateItem: updateItemMutation.mutateAsync,
    isUpdatingItem: updateItemMutation.isPending,
    removeItem: removeItemMutation.mutateAsync,
    isRemovingItem: removeItemMutation.isPending,
    validateCartNow: validateCartMutation.mutateAsync,
    isValidatingCart: validateCartMutation.isPending,
  };
}
