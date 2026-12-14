import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";

import {
  buildProductsApiParams,
  buildUpdatedCatalogUrl,
  findCategoryTrail,
  flattenCategories,
  parseCatalogFilterState,
} from "../src/features/catalog/catalogFilters.js";
import { ApiError } from "../src/lib/apiClient.js";
import {
  addCartItem,
  fetchCart,
  mergeGuestCart,
  removeCartItem,
  updateCartItem,
  validateCart,
} from "../src/lib/cartApi.js";
import {
  fetchBrands,
  fetchCategories,
  fetchCategoryAttributes,
  fetchProductDetail,
  fetchProducts,
} from "../src/lib/catalogApi.js";
import {
  cancelCustomerOrder,
  cancelVendorSubOrder,
  createReturnRequest,
  executeCheckout,
  fetchOrderDetail,
  fetchOrderShipments,
  fetchOrders,
  fetchReturnDetail,
  fetchReturns,
  retryOrderPayment,
  validateCheckout,
} from "../src/lib/orderApi.js";
import {
  formatCurrency,
  formatStatusLabel,
  resolveMediaUrl,
} from "../src/lib/utils.js";

const originalFetch = globalThis.fetch;
const originalDocument = globalThis.document;

function mockJsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: {
      get(name) {
        return name.toLowerCase() === "content-type" ? "application/json" : null;
      },
    },
    async json() {
      return body;
    },
    async text() {
      return body == null ? "" : JSON.stringify(body);
    },
  };
}

afterEach(() => {
  globalThis.fetch = originalFetch;
  if (originalDocument === undefined) {
    delete globalThis.document;
  } else {
    globalThis.document = originalDocument;
  }
});

describe("catalog filtering, URL state & category tree utilities", () => {
  it("parses dynamic attr filters, locked category slug, and builds API params cleanly", () => {
    const sp = new URLSearchParams(
      "q=laptop&brand=dell&min_price=30000&in_stock=true&sort=price_asc&page=2&attr.ram_gb=16&attr.color=silver",
    );
    const state = parseCatalogFilterState(sp, "electronics-laptops");
    assert.equal(state.category, "electronics-laptops");
    assert.equal(state.page, 2);
    assert.deepEqual(state.attrFilters, { ram_gb: "16", color: "silver" });

    const params = buildProductsApiParams(state);
    assert.deepEqual(params, {
      q: "laptop",
      category: "electronics-laptops",
      brand: "dell",
      min_price: "30000",
      max_price: undefined,
      in_stock: "true",
      sort: "price_asc",
      page: 2,
      "attr.ram_gb": "16",
      "attr.color": "silver",
    });
  });

  it("resets pagination and obsolete attr filters when switching category", () => {
    const sp = new URLSearchParams(
      "category=electronics&page=3&attr.ram_gb=16&q=mouse",
    );
    const nextUrl = buildUpdatedCatalogUrl("/products", sp, {
      category: "fashion",
    });
    assert.equal(nextUrl, "/products?category=fashion&q=mouse");

    const pagedUrl = buildUpdatedCatalogUrl(
      "/products",
      sp,
      { page: "4" },
      { preservePage: true },
    );
    assert.equal(
      pagedUrl,
      "/products?category=electronics&page=4&attr.ram_gb=16&q=mouse",
    );
  });

  it("resolves category breadcrumbs and flattened tree options", () => {
    const tree = [
      {
        public_id: "1",
        slug: "electronics",
        name: "Electronics",
        children: [
          { public_id: "2", slug: "laptops", name: "Laptops", children: [] },
        ],
      },
    ];
    assert.equal(flattenCategories(tree).length, 2);
    const match = findCategoryTrail(tree, "laptops");
    assert.equal(match?.node.name, "Laptops");
    assert.deepEqual(
      match?.trail.map((n) => n.slug),
      ["electronics", "laptops"],
    );
  });
});

describe("public catalog API contract", () => {
  it("calls categories, attributes, brands, products with attr filters, and product detail", async () => {
    const calls = [];
    globalThis.fetch = async (url) => {
      calls.push(url);
      return mockJsonResponse(200, { results: [] });
    };

    await fetchCategories();
    await fetchCategoryAttributes("mobiles");
    await fetchBrands();
    await fetchProducts({
      q: "phone",
      category: "mobiles",
      brand: "acme",
      min_price: "10000",
      sort: "price_asc",
      "attr.storage_gb": "128",
    });
    await fetchProductDetail("pixel-9-pro");

    assert.equal(calls[0], "http://127.0.0.1:8000/api/v1/categories/");
    assert.equal(
      calls[1],
      "http://127.0.0.1:8000/api/v1/categories/mobiles/attributes/",
    );
    assert.equal(calls[2], "http://127.0.0.1:8000/api/v1/brands/");
    const productListUrl = new URL(calls[3]);
    assert.equal(productListUrl.pathname, "/api/v1/products/");
    assert.equal(productListUrl.searchParams.get("attr.storage_gb"), "128");
    assert.equal(productListUrl.searchParams.get("sort"), "price_asc");
    assert.equal(calls[4], "http://127.0.0.1:8000/api/v1/products/pixel-9-pro/");
  });
});

describe("guest & authenticated cart API contract", () => {
  it("dispatches cart fetch, add offer, update quantity, remove, validate, and merge", async () => {
    globalThis.document = { cookie: "csrftoken=cart-csrf" };
    const calls = [];
    globalThis.fetch = async (url, opts) => {
      calls.push({
        method: opts.method,
        path: new URL(url).pathname,
        body: opts.body ? JSON.parse(opts.body) : undefined,
        csrf: opts.headers["X-CSRFToken"],
      });
      return mockJsonResponse(200, { vendor_groups: [], total_quantity: 0 });
    };

    await fetchCart();
    await addCartItem({
      vendor_offer_public_id: "offer-uuid-1",
      quantity: 2,
    });
    await updateCartItem("item-uuid-1", { quantity: 3 });
    await removeCartItem("item-uuid-1");
    await validateCart({ sync_prices: true });
    await mergeGuestCart();

    assert.deepEqual(
      calls.map((c) => [c.method, c.path]),
      [
        ["GET", "/api/v1/cart/"],
        ["POST", "/api/v1/cart/items/"],
        ["PATCH", "/api/v1/cart/items/item-uuid-1/"],
        ["DELETE", "/api/v1/cart/items/item-uuid-1/"],
        ["POST", "/api/v1/cart/validate/"],
        ["POST", "/api/v1/cart/merge/"],
      ],
    );
    assert.equal(calls[1].body.vendor_offer_public_id, "offer-uuid-1");
    assert.equal(calls[1].csrf, "cart-csrf");
  });
});

describe("checkout, orders, tracking & returns API contract", () => {
  it("sends Idempotency-Key on checkout and payment retry, plus handles 402 failed payment", async () => {
    globalThis.document = { cookie: "csrftoken=ord-csrf" };
    const calls = [];
    globalThis.fetch = async (url, opts) => {
      calls.push({
        method: opts.method,
        path: new URL(url).pathname,
        search: new URL(url).search,
        idem: opts.headers["Idempotency-Key"],
      });
      if (url.endsWith("/checkout/") && calls.length === 2) {
        return mockJsonResponse(402, {
          status: "failed",
          failure_reason: "Simulated decline",
        });
      }
      return mockJsonResponse(200, { ok: true });
    };

    await validateCheckout({
      shipping_address_public_id: "addr-1",
      payment_method: "simulated_card",
    });

    await assert.rejects(
      () =>
        executeCheckout({
          shipping_address_public_id: "addr-1",
          idempotency_key: "idem-key-1",
          payment_method: "simulated_card",
          simulate_outcome: "fail",
        }),
      (err) => err instanceof ApiError && err.status === 402,
    );

    await fetchOrders({ status: "delivered", page: 2 });
    await fetchOrderDetail("ord-1");
    await fetchOrderShipments("ord-1");
    await retryOrderPayment("ord-1", {
      idempotency_key: "retry-key-1",
      payment_method: "simulated_upi",
      simulate_outcome: "succeed",
    });
    await cancelCustomerOrder("ord-1", { reason: "Changed mind" });
    await cancelVendorSubOrder("vo-1", { reason: "No longer needed" });
    await createReturnRequest("vo-1", {
      reason: "Defective",
      items: [{ order_item_public_id: "oi-1", quantity: 1 }],
    });
    await fetchReturns({ status: "requested" });
    await fetchReturnDetail("ret-1");

    assert.equal(calls[1].idem, "idem-key-1");
    assert.equal(calls[2].search, "?status=delivered&page=2");
    assert.equal(calls[5].idem, "retry-key-1");
    assert.deepEqual(
      calls.map((c) => c.path),
      [
        "/api/v1/checkout/validate/",
        "/api/v1/checkout/",
        "/api/v1/orders/",
        "/api/v1/orders/ord-1/",
        "/api/v1/orders/ord-1/shipments/",
        "/api/v1/orders/ord-1/payments/retry/",
        "/api/v1/orders/ord-1/cancel/",
        "/api/v1/orders/sub-orders/vo-1/cancel/",
        "/api/v1/orders/sub-orders/vo-1/returns/",
        "/api/v1/returns/",
        "/api/v1/returns/ret-1/",
      ],
    );
  });

  it("formats currency, media URLs, and status labels safely", () => {
    assert.ok(formatCurrency("1499.00", "INR").includes("1,499"));
    assert.equal(
      resolveMediaUrl("/media/products/a.jpg"),
      "http://127.0.0.1:8000/media/products/a.jpg",
    );
    assert.equal(
      resolveMediaUrl("https://cdn.example.com/a.jpg"),
      "https://cdn.example.com/a.jpg",
    );
    assert.equal(formatStatusLabel("partially_shipped"), "Partially Shipped");
  });
});
