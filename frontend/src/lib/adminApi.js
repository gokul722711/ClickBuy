import { apiDelete, apiGet, apiPatch, apiPost } from "./apiClient.js";
import { API_BASE_URL } from "./config.js";

/* -------------------------------------------------------------------------- */
/* Platform Dashboard, Settings & Audit Logs                                  */
/* -------------------------------------------------------------------------- */

export function fetchAdminDashboard(params = {}, { signal } = {}) {
  return apiGet("/admin/dashboard/", { params, signal, cache: "no-store" });
}

export function fetchAdminSettings({ signal } = {}) {
  return apiGet("/admin/settings/", { signal, cache: "no-store" });
}

export function fetchAdminAuditLogs(params = {}, { signal } = {}) {
  return apiGet("/admin/audit-logs/", { params, signal, cache: "no-store" });
}

/* -------------------------------------------------------------------------- */
/* Customer Administration & Platform RBAC                                    */
/* -------------------------------------------------------------------------- */

export function fetchAdminCustomers(params = {}, { signal } = {}) {
  return apiGet("/admin/customers/", { params, signal, cache: "no-store" });
}

export function fetchAdminCustomerDetail(userUuid, { signal } = {}) {
  return apiGet(`/admin/customers/${encodeURIComponent(userUuid)}/`, {
    signal,
    cache: "no-store",
  });
}

export function suspendAdminCustomer(userUuid, reason) {
  return apiPost(`/admin/customers/${encodeURIComponent(userUuid)}/suspend/`, {
    reason,
  });
}

export function reactivateAdminCustomer(userUuid, note = "") {
  return apiPost(
    `/admin/customers/${encodeURIComponent(userUuid)}/reactivate/`,
    { note },
  );
}

export function fetchAdminPermissions({ signal } = {}) {
  return apiGet("/admin/permissions/", { signal, cache: "no-store" });
}

export function fetchAdminRoles({ signal } = {}) {
  return apiGet("/admin/roles/", { signal, cache: "no-store" });
}

export function createAdminRole(payload) {
  return apiPost("/admin/roles/", payload);
}

export function updateAdminRole(roleUuid, payload) {
  return apiPatch(`/admin/roles/${encodeURIComponent(roleUuid)}/`, payload);
}

export function fetchAdminUserRoles(userUuid, { signal } = {}) {
  return apiGet(`/admin/users/${encodeURIComponent(userUuid)}/roles/`, {
    signal,
    cache: "no-store",
  });
}

export function assignAdminUserRole(userUuid, roleCode) {
  return apiPost(`/admin/users/${encodeURIComponent(userUuid)}/roles/`, {
    role_code: roleCode,
  });
}

export function revokeAdminUserRole(userUuid, roleUuid) {
  return apiDelete(
    `/admin/users/${encodeURIComponent(userUuid)}/roles/${encodeURIComponent(roleUuid)}/`,
  );
}

/* -------------------------------------------------------------------------- */
/* Vendor Administration & Onboarding Review                                  */
/* -------------------------------------------------------------------------- */

export function fetchAdminVendors(params = {}, { signal } = {}) {
  return apiGet("/admin/vendors/", { params, signal, cache: "no-store" });
}

export function fetchAdminVendorDetail(vendorUuid, { signal } = {}) {
  return apiGet(`/admin/vendors/${encodeURIComponent(vendorUuid)}/`, {
    signal,
    cache: "no-store",
  });
}

export function fetchAdminVendorMembers(vendorUuid, params = {}, { signal } = {}) {
  return apiGet(`/admin/vendors/${encodeURIComponent(vendorUuid)}/members/`, {
    params,
    signal,
    cache: "no-store",
  });
}

export function fetchAdminVendorHistory(vendorUuid, { signal } = {}) {
  return apiGet(`/admin/vendors/${encodeURIComponent(vendorUuid)}/history/`, {
    signal,
    cache: "no-store",
  });
}

export function suspendAdminVendor(vendorUuid, reason) {
  return apiPost(`/admin/vendors/${encodeURIComponent(vendorUuid)}/suspend/`, {
    reason,
  });
}

export function reactivateAdminVendor(vendorUuid, note = "") {
  return apiPost(
    `/admin/vendors/${encodeURIComponent(vendorUuid)}/reactivate/`,
    { note },
  );
}

export function fetchAdminVendorApplications(params = {}, { signal } = {}) {
  return apiGet("/admin/vendor-applications/", {
    params,
    signal,
    cache: "no-store",
  });
}

export function fetchAdminVendorApplicationDetail(applicationUuid, { signal } = {}) {
  return apiGet(
    `/admin/vendor-applications/${encodeURIComponent(applicationUuid)}/`,
    { signal, cache: "no-store" },
  );
}

export function startVendorApplicationReview(applicationUuid, reviewNotes = "") {
  return apiPost(
    `/admin/vendor-applications/${encodeURIComponent(applicationUuid)}/review/`,
    { review_notes: reviewNotes },
  );
}

export function requestVendorApplicationInfo(
  applicationUuid,
  message,
  reviewNotes = "",
) {
  return apiPost(
    `/admin/vendor-applications/${encodeURIComponent(applicationUuid)}/request-information/`,
    { message, review_notes: reviewNotes },
  );
}

export function approveVendorApplication(applicationUuid, reviewNotes = "") {
  return apiPost(
    `/admin/vendor-applications/${encodeURIComponent(applicationUuid)}/approve/`,
    { review_notes: reviewNotes },
  );
}

export function rejectVendorApplication(
  applicationUuid,
  rejectionReason,
  reviewNotes = "",
) {
  return apiPost(
    `/admin/vendor-applications/${encodeURIComponent(applicationUuid)}/reject/`,
    { rejection_reason: rejectionReason, review_notes: reviewNotes },
  );
}

export function getAdminVendorApplicationDocumentDownloadUrl(
  applicationUuid,
  documentUuid,
) {
  return `${API_BASE_URL}/admin/vendor-applications/${encodeURIComponent(applicationUuid)}/documents/${encodeURIComponent(documentUuid)}/download/`;
}

/* -------------------------------------------------------------------------- */
/* Catalogue Moderation, Taxonomy & Offer Governance (R-07 / P-04)            */
/* -------------------------------------------------------------------------- */

export function fetchAdminCategories({ signal } = {}) {
  return apiGet("/admin/categories/", { signal, cache: "no-store" });
}

export function createAdminCategory(payload) {
  return apiPost("/admin/categories/", payload);
}

export function updateAdminCategory(categoryUuid, payload) {
  return apiPatch(
    `/admin/categories/${encodeURIComponent(categoryUuid)}/`,
    payload,
  );
}

export function fetchAdminBrands({ signal } = {}) {
  return apiGet("/admin/brands/", { signal, cache: "no-store" });
}

export function createAdminBrand(payload) {
  return apiPost("/admin/brands/", payload);
}

export function updateAdminBrand(brandUuid, payload) {
  return apiPatch(`/admin/brands/${encodeURIComponent(brandUuid)}/`, payload);
}

export function fetchAdminAttributes(params = {}, { signal } = {}) {
  return apiGet("/admin/attributes/", { params, signal, cache: "no-store" });
}

export function createAdminAttribute(payload) {
  return apiPost("/admin/attributes/", payload);
}

export function fetchAdminProducts(params = {}, { signal } = {}) {
  return apiGet("/admin/products/", { params, signal, cache: "no-store" });
}

export function createAdminProduct(payload) {
  return apiPost("/admin/products/", payload);
}

export function updateAdminProduct(productUuid, payload) {
  return apiPatch(`/admin/products/${encodeURIComponent(productUuid)}/`, payload);
}

export function fetchAdminModerationQueue(params = {}, { signal } = {}) {
  return apiGet("/admin/products/moderation/", {
    params,
    signal,
    cache: "no-store",
  });
}

export function moderateAdminProduct(productUuid, payload) {
  return apiPost(
    `/admin/products/${encodeURIComponent(productUuid)}/moderate/`,
    payload,
  );
}

export function fetchAdminOffers(params = {}, { signal } = {}) {
  return apiGet("/admin/offers/", { params, signal, cache: "no-store" });
}

export function moderateAdminOffer(offerUuid, payload) {
  return apiPost(
    `/admin/offers/${encodeURIComponent(offerUuid)}/moderate/`,
    payload,
  );
}

/* -------------------------------------------------------------------------- */
/* Platform Order, Shipment, Return & Simulated Refund Oversight              */
/* -------------------------------------------------------------------------- */

export function fetchAdminOrders(params = {}, { signal } = {}) {
  return apiGet("/admin/orders/", { params, signal, cache: "no-store" });
}

export function fetchAdminOrderDetail(orderUuid, { signal } = {}) {
  return apiGet(`/admin/orders/${encodeURIComponent(orderUuid)}/`, {
    signal,
    cache: "no-store",
  });
}

export function cancelAdminVendorOrder(vendorOrderUuid, reason) {
  return apiPost(
    `/admin/orders/sub-orders/${encodeURIComponent(vendorOrderUuid)}/cancel/`,
    { reason },
  );
}

export function fetchAdminShipments(params = {}, { signal } = {}) {
  return apiGet("/admin/shipments/", { params, signal, cache: "no-store" });
}

export function fetchAdminReturns(params = {}, { signal } = {}) {
  return apiGet("/admin/returns/", { params, signal, cache: "no-store" });
}

export function decideAdminReturn(returnUuid, payload) {
  return apiPost(
    `/admin/returns/${encodeURIComponent(returnUuid)}/decision/`,
    payload,
  );
}

export function fetchAdminRefunds(params = {}, { signal } = {}) {
  return apiGet("/admin/refunds/", { params, signal, cache: "no-store" });
}

export function createAdminRefund(vendorOrderUuid, payload) {
  return apiPost(
    `/admin/orders/sub-orders/${encodeURIComponent(vendorOrderUuid)}/refunds/`,
    payload,
    {
      headers: payload?.idempotency_key
        ? { "Idempotency-Key": String(payload.idempotency_key) }
        : undefined,
    },
  );
}
