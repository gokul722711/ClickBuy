"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  isPermissionDeniedError,
  isUnauthenticatedError,
  registerUnauthorizedHandler,
} from "@/lib/apiClient";
import {
  fetchAvailablePortals,
  fetchCurrentUser,
  logoutSession,
  selectVendorContext,
} from "@/lib/authApi";
import { mergeGuestCart } from "@/lib/cartApi";
import { queryKeys } from "@/lib/queryClient";

const AuthContext = createContext({
  user: null,
  isAuthenticated: false,
  isInitializing: true,
  authError: null,
  portals: [],
  customerPortal: null,
  vendorPortal: null,
  adminPortal: null,
  vendors: [],
  activeVendor: null,
  activeVendorId: null,
  vendorPermissions: [],
  hasVendorPermission: () => false,
  isVendorSwitching: false,
  hasAdminPermission: () => false,
  onAuthSuccess: async () => {},
  logout: async () => {},
  refreshSession: async () => {},
  selectVendor: async () => {},
});

const USER_SCOPED_KEY_PREFIXES = [
  queryKeys.portals,
  queryKeys.portalCurrent,
  queryKeys.accountProfile,
  queryKeys.accountPreferences,
  queryKeys.addresses,
  queryKeys.cart,
  queryKeys.orders,
  queryKeys.returns,
  queryKeys.admin,
  ["vendor"],
];

/**
 * Centralized authentication & portal capability provider backed by React Query
 * and authoritative Django Session + RBAC endpoints.
 */
export function AuthProvider({ children }) {
  const queryClient = useQueryClient();
  const [selectedVendorId, setSelectedVendorId] = useState(null);
  const [isVendorSwitching, setIsVendorSwitching] = useState(false);

  const clearProtectedCaches = useCallback(() => {
    setSelectedVendorId(null);
    queryClient.setQueryData(queryKeys.auth, null);
    for (const prefix of USER_SCOPED_KEY_PREFIXES) {
      queryClient.removeQueries({ queryKey: prefix });
    }
  }, [queryClient]);

  useEffect(() => {
    return registerUnauthorizedHandler(() => {
      clearProtectedCaches();
    });
  }, [clearProtectedCaches]);

  const authQuery = useQuery({
    queryKey: queryKeys.auth,
    queryFn: async ({ signal }) => {
      try {
        return await fetchCurrentUser({ signal });
      } catch (err) {
        if (isUnauthenticatedError(err)) {
          return null;
        }
        throw err;
      }
    },
    staleTime: 60 * 1000,
    retry: false,
  });

  const user = authQuery.data ?? null;

  const portalsQuery = useQuery({
    queryKey: queryKeys.portals,
    queryFn: async ({ signal }) => {
      try {
        const res = await fetchAvailablePortals({ signal });
        return Array.isArray(res?.portals) ? res.portals : [];
      } catch (err) {
        if (isUnauthenticatedError(err)) {
          clearProtectedCaches();
          return [];
        }
        throw err;
      }
    },
    enabled: Boolean(user),
    staleTime: 60 * 1000,
    retry: false,
  });

  const portals = useMemo(
    () => (user && Array.isArray(portalsQuery.data) ? portalsQuery.data : []),
    [user, portalsQuery.data],
  );

  const customerPortal = useMemo(
    () => portals.find((p) => p.portal === "customer") || null,
    [portals],
  );
  const vendorPortal = useMemo(
    () => portals.find((p) => p.portal === "vendor") || null,
    [portals],
  );
  const adminPortal = useMemo(
    () => portals.find((p) => p.portal === "admin") || null,
    [portals],
  );

  const vendors = useMemo(
    () => (Array.isArray(vendorPortal?.vendors) ? vendorPortal.vendors : []),
    [vendorPortal],
  );

  const activeVendor = useMemo(() => {
    if (vendors.length === 0) return null;
    if (selectedVendorId) {
      const matched = vendors.find((v) => v.public_id === selectedVendorId);
      if (matched) return matched;
    }
    return vendors.find((v) => v.is_default) || vendors[0];
  }, [vendors, selectedVendorId]);

  const activeVendorId = activeVendor?.public_id || null;

  const vendorContextQuery = useQuery({
    queryKey: ["vendor", activeVendorId, "portal-context"],
    queryFn: async () => {
      if (!activeVendorId) return null;
      return selectVendorContext({ vendor_public_id: activeVendorId });
    },
    enabled: Boolean(user && activeVendorId),
    staleTime: 60 * 1000,
    retry: false,
  });

  const vendorPermissions = useMemo(() => {
    const perms = vendorContextQuery.data?.permissions;
    return Array.isArray(perms) ? perms : [];
  }, [vendorContextQuery.data]);

  const hasVendorPermission = useCallback(
    (code) => vendorPermissions.includes(code),
    [vendorPermissions],
  );

  const hasAdminPermission = useCallback(
    (code) => {
      const perms = adminPortal?.permissions;
      return Array.isArray(perms) && perms.includes(code);
    },
    [adminPortal],
  );

  const onAuthSuccess = useCallback(
    async (authenticatedUser) => {
      clearProtectedCaches();
      queryClient.setQueryData(queryKeys.auth, authenticatedUser);
      await queryClient.invalidateQueries({ queryKey: queryKeys.portals });
      await queryClient.refetchQueries({ queryKey: queryKeys.portals });
      const latestPortals = queryClient.getQueryData(queryKeys.portals);
      const isCustomer =
        Array.isArray(latestPortals) &&
        latestPortals.some((p) => p.portal === "customer");
      if (isCustomer) {
        await mergeGuestCart().catch(() => null);
      }
      await queryClient.invalidateQueries({ queryKey: queryKeys.cart });
    },
    [clearProtectedCaches, queryClient],
  );

  const refreshSession = useCallback(async () => {
    const res = await authQuery.refetch();
    if (res.data) {
      await queryClient.invalidateQueries({ queryKey: queryKeys.portals });
    }
    return res.data ?? null;
  }, [authQuery, queryClient]);

  const logout = useCallback(async () => {
    try {
      await logoutSession();
    } catch (err) {
      if (!isUnauthenticatedError(err)) {
        throw err;
      }
    } finally {
      clearProtectedCaches();
      queryClient.invalidateQueries({ queryKey: queryKeys.cart });
    }
  }, [clearProtectedCaches, queryClient]);

  const selectVendor = useCallback(
    async (vendorPublicId) => {
      if (!vendorPublicId) return null;
      setIsVendorSwitching(true);
      try {
        const ctx = await selectVendorContext({
          vendor_public_id: vendorPublicId,
        });
        queryClient.removeQueries({ queryKey: ["vendor"] });
        setSelectedVendorId(vendorPublicId);
        queryClient.setQueryData(queryKeys.portalCurrent, ctx);
        queryClient.setQueryData(
          ["vendor", vendorPublicId, "portal-context"],
          ctx,
        );
        return ctx;
      } catch (err) {
        if (isPermissionDeniedError(err)) {
          await queryClient.invalidateQueries({ queryKey: queryKeys.portals });
        }
        throw err;
      } finally {
        setIsVendorSwitching(false);
      }
    },
    [queryClient],
  );

  const isInitializing =
    authQuery.isPending ||
    (Boolean(user) && portalsQuery.isPending && !portalsQuery.error);

  const value = useMemo(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      isInitializing,
      authError: authQuery.error || (user ? portalsQuery.error : null) || null,
      portals,
      customerPortal,
      vendorPortal,
      adminPortal,
      vendors,
      activeVendor,
      activeVendorId,
      vendorPermissions,
      hasVendorPermission,
      isVendorSwitching,
      hasAdminPermission,
      onAuthSuccess,
      logout,
      refreshSession,
      selectVendor,
    }),
    [
      user,
      isInitializing,
      authQuery.error,
      portalsQuery.error,
      portals,
      customerPortal,
      vendorPortal,
      adminPortal,
      vendors,
      activeVendor,
      activeVendorId,
      vendorPermissions,
      hasVendorPermission,
      isVendorSwitching,
      hasAdminPermission,
      onAuthSuccess,
      logout,
      refreshSession,
      selectVendor,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/**
 * Consume ClickBuy authentication & backend-authoritative portal entitlements.
 */
export function useAuth() {
  return useContext(AuthContext);
}
