import { apiGet, apiPost } from "./apiClient.js";

/**
 * Validate shipping address, stock, and backend-calculated checkout totals (`POST /api/v1/checkout/validate/`).
 */
export function validateCheckout({
  shipping_address_public_id,
  payment_method = "simulated_card",
}) {
  return apiPost("/checkout/validate/", {
    shipping_address_public_id,
    payment_method,
  });
}

/**
 * Execute idempotent multi-vendor checkout (`POST /api/v1/checkout/`).
 */
export function executeCheckout({
  shipping_address_public_id,
  idempotency_key,
  payment_method = "simulated_card",
  simulate_outcome = "succeed",
}) {
  return apiPost(
    "/checkout/",
    {
      shipping_address_public_id,
      idempotency_key,
      payment_method,
      simulate_outcome,
    },
    {
      headers: idempotency_key
        ? { "Idempotency-Key": String(idempotency_key) }
        : undefined,
    },
  );
}

/**
 * List authenticated customer parent orders (`GET /api/v1/orders/`).
 */
export function fetchOrders({ status, page, signal } = {}) {
  return apiGet("/orders/", {
    params: { status, page },
    signal,
    cache: "no-store",
  });
}

/**
 * Retrieve full customer parent order detail (`GET /api/v1/orders/{order_uuid}/`).
 */
export function fetchOrderDetail(orderUuid, { signal } = {}) {
  return apiGet(`/orders/${orderUuid}/`, { signal, cache: "no-store" });
}

/**
 * Retrieve shipments & chronological tracking milestones for a customer order.
 */
export function fetchOrderShipments(orderUuid, { signal } = {}) {
  return apiGet(`/orders/${orderUuid}/shipments/`, {
    signal,
    cache: "no-store",
  });
}

/**
 * Retry simulated payment idempotently for an unpaid pending parent order.
 */
export function retryOrderPayment(
  orderUuid,
  { idempotency_key, payment_method, simulate_outcome = "succeed" },
) {
  const payload = { idempotency_key, simulate_outcome };
  if (payment_method) payload.payment_method = payment_method;
  return apiPost(`/orders/${orderUuid}/payments/retry/`, payload, {
    headers: idempotency_key
      ? { "Idempotency-Key": String(idempotency_key) }
      : undefined,
  });
}

/**
 * Cancel an entire pre-dispatch customer parent order (`POST /api/v1/orders/{order_uuid}/cancel/`).
 */
export function cancelCustomerOrder(orderUuid, { reason }) {
  return apiPost(`/orders/${orderUuid}/cancel/`, { reason });
}

/**
 * Cancel one pre-dispatch vendor sub-order belonging to the customer.
 */
export function cancelVendorSubOrder(vendorOrderUuid, { reason }) {
  return apiPost(`/orders/sub-orders/${vendorOrderUuid}/cancel/`, { reason });
}

/**
 * Create a partial or full return request for a delivered vendor sub-order.
 */
export function createReturnRequest(
  vendorOrderUuid,
  { reason, description = "", items },
) {
  return apiPost(`/orders/sub-orders/${vendorOrderUuid}/returns/`, {
    reason,
    description,
    items,
  });
}

/**
 * List return requests created by the authenticated customer (`GET /api/v1/returns/`).
 */
export function fetchReturns({ status, page, signal } = {}) {
  return apiGet("/returns/", {
    params: { status, page },
    signal,
    cache: "no-store",
  });
}

/**
 * Retrieve one customer return request (`GET /api/v1/returns/{return_uuid}/`).
 */
export function fetchReturnDetail(returnUuid, { signal } = {}) {
  return apiGet(`/returns/${returnUuid}/`, { signal, cache: "no-store" });
}
