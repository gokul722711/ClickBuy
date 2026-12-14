import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";

import {
  ApiError,
  apiDelete,
  apiGet,
  apiPost,
  buildApiUrl,
  fetchHealthStatus,
  getCookie,
} from "../src/lib/apiClient.js";

const originalFetch = globalThis.fetch;
const originalDocument = globalThis.document;

function mockResponse({
  ok = true,
  status = 200,
  contentType = "application/json",
  body = null,
}) {
  return {
    ok,
    status,
    headers: {
      get(name) {
        return name.toLowerCase() === "content-type" ? contentType : null;
      },
    },
    async json() {
      if (typeof body === "string") return JSON.parse(body);
      return body;
    },
    async text() {
      if (typeof body === "string") return body;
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

describe("apiClient foundation contract", () => {
  it("builds URLs cleanly while skipping empty query params", () => {
    const url = buildApiUrl("catalog/products/", {
      q: "laptop",
      page: 2,
      empty: "",
      missing: null,
      undef: undefined,
    });
    assert.equal(
      url,
      "http://127.0.0.1:8000/api/v1/catalog/products/?q=laptop&page=2",
    );
  });

  it("fetches health status with Session credentials and handles 200 JSON", async () => {
    let seenUrl = "";
    let seenOpts = null;
    globalThis.fetch = async (url, opts) => {
      seenUrl = url;
      seenOpts = opts;
      return mockResponse({
        status: 200,
        body: { status: "ok", database: "connected", broker: "unavailable" },
      });
    };

    const data = await fetchHealthStatus();
    assert.equal(seenUrl, "http://127.0.0.1:8000/api/v1/health/");
    assert.equal(seenOpts.credentials, "include");
    assert.equal(seenOpts.method, "GET");
    assert.equal(data.status, "ok");
    assert.equal(data.database, "connected");
  });

  it("bootstraps CSRF cookie and injects X-CSRFToken and X-Vendor-ID on unsafe requests", async () => {
    const cookieJar = { cookie: "" };
    globalThis.document = cookieJar;

    const calls = [];
    globalThis.fetch = async (url, opts) => {
      calls.push({ url, opts });
      if (url.endsWith("/auth/csrf/")) {
        cookieJar.cookie = "sessionid=abc; csrftoken=csrf-secret-123";
        return mockResponse({ status: 200, body: { detail: "CSRF cookie set." } });
      }
      return mockResponse({ status: 201, body: { created: true } });
    };

    const res = await apiPost(
      "/vendors/vendor-uuid/offers/",
      { price: "999.00" },
      { vendorId: "vendor-uuid" },
    );

    assert.deepEqual(res, { created: true });
    assert.equal(calls.length, 2);
    assert.equal(calls[0].url, "http://127.0.0.1:8000/api/v1/auth/csrf/");
    assert.equal(calls[1].opts.method, "POST");
    assert.equal(calls[1].opts.headers["X-CSRFToken"], "csrf-secret-123");
    assert.equal(calls[1].opts.headers["X-Vendor-ID"], "vendor-uuid");
    assert.equal(calls[1].opts.headers["Content-Type"], "application/json");
    assert.equal(getCookie("csrftoken"), "csrf-secret-123");
  });

  it("preserves FormData uploads without forcing JSON Content-Type", async () => {
    globalThis.document = { cookie: "csrftoken=ready-token" };
    let capturedHeaders = null;
    globalThis.fetch = async (_url, opts) => {
      capturedHeaders = opts.headers;
      return mockResponse({ status: 204 });
    };

    const fd = new FormData();
    fd.append("file", new Blob(["hello"], { type: "text/plain" }), "doc.txt");

    const res = await apiPost("/vendors/applications/1/documents/", fd);
    assert.equal(res, null);
    assert.equal(capturedHeaders["Content-Type"], undefined);
    assert.equal(capturedHeaders["X-CSRFToken"], "ready-token");
  });

  it("normalizes Django error envelopes and non-JSON error responses into ApiError", async () => {
    globalThis.fetch = async () =>
      mockResponse({
        ok: false,
        status: 400,
        body: {
          error: {
            code: "validation_error",
            message: "Request validation failed.",
            details: { email: ["Enter a valid email address."] },
          },
        },
      });

    await assert.rejects(
      () => apiGet("/me/"),
      (err) => {
        assert.ok(err instanceof ApiError);
        assert.equal(err.status, 400);
        assert.equal(err.code, "validation_error");
        assert.deepEqual(err.details, {
          email: ["Enter a valid email address."],
        });
        return true;
      },
    );

    globalThis.fetch = async () =>
      mockResponse({
        ok: false,
        status: 502,
        contentType: "text/html",
        body: "<html>Bad Gateway</html>",
      });

    await assert.rejects(
      () => apiDelete("/me/addresses/1/"),
      (err) => {
        assert.ok(err instanceof ApiError);
        assert.equal(err.status, 502);
        assert.equal(err.code, "http_502");
        return true;
      },
    );
  });

  it("surfaces aborted signals cleanly as aborted ApiError", async () => {
    const controller = new AbortController();
    controller.abort();

    await assert.rejects(
      () => apiGet("/health/", { signal: controller.signal }),
      (err) => {
        assert.ok(err instanceof ApiError);
        assert.equal(err.isAborted, true);
        assert.equal(err.code, "request_aborted");
        return true;
      },
    );
  });

  it("extracts failure_reason from HTTP 402 CheckoutSubmission payloads", async () => {
    globalThis.document = { cookie: "csrftoken=ready-token" };
    globalThis.fetch = async () =>
      mockResponse({
        ok: false,
        status: 402,
        body: {
          public_id: "sub-1",
          status: "failed",
          failure_reason: "Simulated payment was declined.",
        },
      });

    await assert.rejects(
      () => apiPost("/checkout/", { shipping_address_public_id: "addr-1" }),
      (err) => {
        assert.ok(err instanceof ApiError);
        assert.equal(err.status, 402);
        assert.equal(err.message, "Simulated payment was declined.");
        assert.equal(err.details.public_id, "sub-1");
        return true;
      },
    );
  });
});
