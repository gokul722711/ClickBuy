import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from "./apiClient.js";
import { API_BASE_URL } from "./config.js";

function vendorOpts(vendorId, extra = {}) {
  return {
    cache: "no-store",
    ...extra,
    vendorId,
  };
}

function vendorPath(vendorId, suffix) {
  const clean = suffix.startsWith("/") ? suffix : `/${suffix}`;
  return `/vendors/${encodeURIComponent(vendorId)}${clean}`;
}

/* -------------------------------------------------------------------------- */
/* Reports & Analytics (R-08)                                                 */
/* -------------------------------------------------------------------------- */

export function fetchVendorReportSummary(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/reports/summary/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function fetchVendorSalesReport(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/reports/sales/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function fetchVendorOrdersReport(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/reports/orders/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function fetchVendorProductsReport(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/reports/products/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function fetchVendorFinanceReport(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/reports/finance/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

/* -------------------------------------------------------------------------- */
/* Profile, Status, Shipping Profile & Team (R-08 + Invitations)              */
/* -------------------------------------------------------------------------- */

export function fetchVendorProfile(vendorId, { signal } = {}) {
  return apiGet(vendorPath(vendorId, "/profile/"), vendorOpts(vendorId, { signal }));
}

export function updateVendorProfile(vendorId, payload) {
  return apiPatch(vendorPath(vendorId, "/profile/"), payload, vendorOpts(vendorId));
}

export function fetchVendorStatus(vendorId, { signal } = {}) {
  return apiGet(vendorPath(vendorId, "/status/"), vendorOpts(vendorId, { signal }));
}

export function fetchVendorShippingProfile(vendorId, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/shipping-profile/"),
    vendorOpts(vendorId, { signal }),
  );
}

export function updateVendorShippingProfile(vendorId, payload) {
  return apiPut(
    vendorPath(vendorId, "/shipping-profile/"),
    payload,
    vendorOpts(vendorId),
  );
}

export function fetchVendorMembers(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/members/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function addVendorMember(vendorId, payload) {
  return apiPost(vendorPath(vendorId, "/members/"), payload, vendorOpts(vendorId));
}

export function updateVendorMember(vendorId, membershipUuid, payload) {
  return apiPatch(
    vendorPath(vendorId, `/members/${encodeURIComponent(membershipUuid)}/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function removeVendorMember(vendorId, membershipUuid) {
  return apiDelete(
    vendorPath(vendorId, `/members/${encodeURIComponent(membershipUuid)}/`),
    vendorOpts(vendorId),
  );
}

export function fetchVendorMemberHistory(vendorId, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/members/history/"),
    vendorOpts(vendorId, { signal }),
  );
}

export function fetchMyVendorInvitations({ signal } = {}) {
  return apiGet("/vendors/invitations/", { signal, cache: "no-store" });
}

export function acceptVendorInvitation(membershipUuid) {
  return apiPost(`/vendors/invitations/${encodeURIComponent(membershipUuid)}/accept/`, {});
}

export function declineVendorInvitation(membershipUuid) {
  return apiPost(`/vendors/invitations/${encodeURIComponent(membershipUuid)}/decline/`, {});
}

export function fetchVendorApplications({ signal } = {}) {
  return apiGet("/vendors/applications/", { signal, cache: "no-store" });
}

export function createVendorApplication(payload) {
  return apiPost("/vendors/applications/", payload);
}

export function updateVendorApplication(applicationUuid, payload) {
  return apiPatch(
    `/vendors/applications/${encodeURIComponent(applicationUuid)}/`,
    payload,
  );
}

export function submitVendorApplication(applicationUuid) {
  return apiPost(`/vendors/applications/${encodeURIComponent(applicationUuid)}/submit/`, {});
}

export function uploadVendorApplicationDocument(applicationUuid, formData) {
  return apiPost(
    `/vendors/applications/${encodeURIComponent(applicationUuid)}/documents/`,
    formData,
  );
}

export function deleteVendorApplicationDocument(applicationUuid, documentUuid) {
  return apiDelete(
    `/vendors/applications/${encodeURIComponent(applicationUuid)}/documents/${encodeURIComponent(documentUuid)}/`,
  );
}

export function getVendorApplicationDocumentDownloadUrl(
  applicationUuid,
  documentUuid,
) {
  return `${API_BASE_URL}/vendors/applications/${encodeURIComponent(applicationUuid)}/documents/${encodeURIComponent(documentUuid)}/download/`;
}

/* -------------------------------------------------------------------------- */
/* Canonical Search, Proposals, Media & Vendor Offers (R-07 / R-08)           */
/* -------------------------------------------------------------------------- */

export function searchCanonicalProductsForVendor(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/products/search/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function fetchVendorProposals(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/products/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function createVendorProposal(vendorId, payload) {
  return apiPost(vendorPath(vendorId, "/products/"), payload, vendorOpts(vendorId));
}

export function updateVendorProposal(vendorId, productUuid, payload) {
  return apiPatch(
    vendorPath(vendorId, `/products/${encodeURIComponent(productUuid)}/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function submitVendorProposal(vendorId, productUuid, responseNote = "") {
  return apiPost(
    vendorPath(vendorId, `/products/${encodeURIComponent(productUuid)}/submit/`),
    { response_note: responseNote },
    vendorOpts(vendorId),
  );
}

export function addVendorProposalVariant(vendorId, productUuid, payload) {
  return apiPost(
    vendorPath(vendorId, `/products/${encodeURIComponent(productUuid)}/variants/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function uploadVendorProposalMedia(vendorId, productUuid, formData) {
  return apiPost(
    vendorPath(vendorId, `/products/${encodeURIComponent(productUuid)}/media/`),
    formData,
    vendorOpts(vendorId),
  );
}

export function deleteVendorProposalMedia(vendorId, productUuid, mediaUuid) {
  return apiDelete(
    vendorPath(
      vendorId,
      `/products/${encodeURIComponent(productUuid)}/media/${encodeURIComponent(mediaUuid)}/`,
    ),
    vendorOpts(vendorId),
  );
}

export function fetchVendorOffers(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/offers/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function createVendorOffer(vendorId, payload) {
  return apiPost(vendorPath(vendorId, "/offers/"), payload, vendorOpts(vendorId));
}

export function updateVendorOffer(vendorId, offerUuid, payload) {
  return apiPatch(
    vendorPath(vendorId, `/offers/${encodeURIComponent(offerUuid)}/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function archiveVendorOffer(vendorId, offerUuid) {
  return apiDelete(
    vendorPath(vendorId, `/offers/${encodeURIComponent(offerUuid)}/`),
    vendorOpts(vendorId),
  );
}

/* -------------------------------------------------------------------------- */
/* Inventory, Stock Movements & Notifications (R-08)                          */
/* -------------------------------------------------------------------------- */

export function fetchVendorInventoryOverview(vendorId, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/inventory/overview/"),
    vendorOpts(vendorId, { signal }),
  );
}

export function fetchVendorInventory(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/inventory/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function updateVendorInventoryThreshold(vendorId, offerUuid, payload) {
  return apiPatch(
    vendorPath(vendorId, `/inventory/${encodeURIComponent(offerUuid)}/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function adjustVendorInventory(vendorId, offerUuid, payload) {
  return apiPost(
    vendorPath(vendorId, `/inventory/${encodeURIComponent(offerUuid)}/adjust/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function fetchVendorStockMovements(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/stock-movements/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function fetchVendorNotifications(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/notifications/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

/* -------------------------------------------------------------------------- */
/* Vendor Orders, Shipments & Returns (R-08)                                  */
/* -------------------------------------------------------------------------- */

export function fetchVendorOrders(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/orders/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function fetchVendorOrderDetail(vendorId, vendorOrderUuid, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, `/orders/${encodeURIComponent(vendorOrderUuid)}/`),
    vendorOpts(vendorId, { signal }),
  );
}

export function transitionVendorOrder(vendorId, vendorOrderUuid, payload) {
  return apiPost(
    vendorPath(vendorId, `/orders/${encodeURIComponent(vendorOrderUuid)}/transition/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function cancelVendorOrder(vendorId, vendorOrderUuid, payload) {
  return apiPost(
    vendorPath(vendorId, `/orders/${encodeURIComponent(vendorOrderUuid)}/cancel/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function fetchVendorShipments(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/shipments/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function createVendorOrderShipment(vendorId, vendorOrderUuid, payload) {
  return apiPost(
    vendorPath(vendorId, `/orders/${encodeURIComponent(vendorOrderUuid)}/shipments/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function updateVendorShipment(vendorId, shipmentUuid, payload) {
  return apiPatch(
    vendorPath(vendorId, `/shipments/${encodeURIComponent(shipmentUuid)}/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function createVendorShipmentEvent(vendorId, shipmentUuid, payload) {
  return apiPost(
    vendorPath(vendorId, `/shipments/${encodeURIComponent(shipmentUuid)}/events/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function fetchVendorReturns(vendorId, params = {}, { signal } = {}) {
  return apiGet(
    vendorPath(vendorId, "/returns/"),
    vendorOpts(vendorId, { params, signal }),
  );
}

export function decideVendorReturn(vendorId, returnUuid, payload) {
  return apiPost(
    vendorPath(vendorId, `/returns/${encodeURIComponent(returnUuid)}/decision/`),
    payload,
    vendorOpts(vendorId),
  );
}

export function receiveVendorReturn(vendorId, returnUuid, payload) {
  return apiPost(
    vendorPath(vendorId, `/returns/${encodeURIComponent(returnUuid)}/receive/`),
    payload,
    vendorOpts(vendorId),
  );
}
