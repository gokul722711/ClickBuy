import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";

import {
  createAddress,
  deleteAddress,
  fetchAddresses,
  fetchCustomerProfile,
  fetchUserPreferences,
  updateAddress,
  updateCustomerProfile,
  updateUserPreferences,
} from "../src/lib/accountApi.js";
import {
  ApiError,
  apiGet,
  isPermissionDeniedError,
  isUnauthenticatedError,
  registerUnauthorizedHandler,
} from "../src/lib/apiClient.js";
import {
  changePassword,
  clearPortalContext,
  confirmEmailVerification,
  confirmPasswordReset,
  fetchAvailablePortals,
  fetchCurrentUser,
  loginWithPassword,
  logoutSession,
  registerCustomer,
  requestPasswordReset,
  selectVendorContext,
  sendVerificationEmail,
} from "../src/lib/authApi.js";
import {
  buildLoginRedirectUrl,
  getSafeRedirectPath,
} from "../src/lib/redirects.js";
import {
  addressSchema,
  changePasswordSchema,
  loginSchema,
  registerSchema,
  resetPasswordSchema,
} from "../src/features/auth/schemas.js";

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

describe("safe redirect validation", () => {
  it("allows internal single-slash paths and blocks open redirects and auth loops", () => {
    assert.equal(getSafeRedirectPath("/account/addresses"), "/account/addresses");
    assert.equal(getSafeRedirectPath("/vendor?tab=overview"), "/vendor?tab=overview");
    assert.equal(getSafeRedirectPath("https://evil.example/phish", "/"), "/");
    assert.equal(getSafeRedirectPath("//evil.example/phish", "/"), "/");
    assert.equal(getSafeRedirectPath("/\\evil.example", "/"), "/");
    assert.equal(getSafeRedirectPath("/login", "/"), "/");
    assert.equal(getSafeRedirectPath("/superadmin/login", "/"), "/");
    assert.equal(
      buildLoginRedirectUrl("/login", "/account/addresses"),
      "/login?next=%2Faccount%2Faddresses",
    );
    assert.equal(buildLoginRedirectUrl("/login", "//evil.com"), "/login");
  });
});

describe("401 vs 403 and unauthorized handler behavior", () => {
  it("distinguishes unauthenticated DRF 403 from RBAC permission denial", async () => {
    let unauthorizedCalls = 0;
    const unsubscribe = registerUnauthorizedHandler(() => {
      unauthorizedCalls += 1;
    });

    try {
      // Guest /auth/me/ probe skips unauthorized handler cleanly
      globalThis.fetch = async () =>
        mockJsonResponse(403, {
          error: {
            code: "not_authenticated",
            message: "Authentication credentials were not provided.",
            details: {},
          },
        });

      await assert.rejects(
        () => fetchCurrentUser(),
        (err) => isUnauthenticatedError(err) && !isPermissionDeniedError(err),
      );
      assert.equal(unauthorizedCalls, 0);

      // Expired session on protected endpoint triggers unauthorized handler
      await assert.rejects(
        () => apiGet("/me/profile/"),
        (err) => isUnauthenticatedError(err),
      );
      assert.equal(unauthorizedCalls, 1);

      // True 403 permission denial does NOT fire unauthorized handler
      globalThis.fetch = async () =>
        mockJsonResponse(403, {
          error: {
            code: "vendor_access_denied",
            message: "Vendor context is invalid or unauthorized.",
            details: {},
          },
        });

      await assert.rejects(
        () => apiGet("/portals/current/"),
        (err) => isPermissionDeniedError(err) && !isUnauthenticatedError(err),
      );
      assert.equal(unauthorizedCalls, 1);
    } finally {
      unsubscribe();
    }
  });
});

describe("auth, portal, profile, and address API service contracts", () => {
  it("dispatches registration, login, verification, password flows, portals, and logout cleanly", async () => {
    globalThis.document = { cookie: "csrftoken=tok-xyz" };
    const calls = [];
    globalThis.fetch = async (url, opts) => {
      calls.push({
        url,
        method: opts.method,
        body: opts.body ? JSON.parse(opts.body) : undefined,
        csrf: opts.headers["X-CSRFToken"],
      });
      return mockJsonResponse(200, { ok: true });
    };

    await registerCustomer({
      email: "a@example.com",
      password: "Password!2026",
      full_name: "Asha",
      phone_number: "+919999999999",
    });
    await loginWithPassword({ email: "a@example.com", password: "Password!2026" });
    await sendVerificationEmail({ email: "a@example.com" });
    await confirmEmailVerification({ uid: "Mg", token: "abc-123" });
    await requestPasswordReset({ email: "a@example.com" });
    await confirmPasswordReset({
      uid: "Mg",
      token: "rst-123",
      new_password: "NewPassword!2026",
    });
    await changePassword({
      current_password: "Password!2026",
      new_password: "NewPassword!2026",
    });
    await fetchAvailablePortals();
    await selectVendorContext({ vendor_public_id: "11111111-1111-1111-1111-111111111111" });
    await clearPortalContext();
    await logoutSession();

    const expectedPaths = [
      ["POST", "/api/v1/auth/register/"],
      ["POST", "/api/v1/auth/login/"],
      ["POST", "/api/v1/auth/email/verification/send/"],
      ["POST", "/api/v1/auth/email/verification/confirm/"],
      ["POST", "/api/v1/auth/password/forgot/"],
      ["POST", "/api/v1/auth/password/reset/"],
      ["POST", "/api/v1/auth/password/change/"],
      ["GET", "/api/v1/portals/"],
      ["POST", "/api/v1/portals/vendors/select/"],
      ["POST", "/api/v1/portals/clear/"],
      ["POST", "/api/v1/auth/logout/"],
    ];

    assert.equal(calls.length, expectedPaths.length);
    calls.forEach((call, idx) => {
      const [method, suffix] = expectedPaths[idx];
      assert.equal(call.method, method);
      assert.ok(call.url.endsWith(suffix), `Expected ${call.url} to end with ${suffix}`);
      if (method !== "GET") {
        assert.equal(call.csrf, "tok-xyz");
      }
    });
  });

  it("dispatches customer profile, preferences, and address CRUD endpoints", async () => {
    globalThis.document = { cookie: "csrftoken=tok-me" };
    const calls = [];
    globalThis.fetch = async (url, opts) => {
      calls.push({ url, method: opts.method });
      return mockJsonResponse(opts.method === "DELETE" ? 204 : 200, { ok: true });
    };

    await fetchCustomerProfile();
    await updateCustomerProfile({ full_name: "Updated User" });
    await fetchUserPreferences();
    await updateUserPreferences({ time_zone: "UTC" });
    await fetchAddresses();
    await createAddress({
      recipient_name: "Asha",
      phone_number: "+919876543210",
      line1: "221B MG Road",
      city: "Bengaluru",
      state: "Karnataka",
      postal_code: "560001",
      country: "IN",
    });
    await updateAddress("addr-uuid", { is_default_shipping: true });
    await deleteAddress("addr-uuid");

    assert.deepEqual(
      calls.map((c) => [c.method, new URL(c.url).pathname]),
      [
        ["GET", "/api/v1/me/profile/"],
        ["PATCH", "/api/v1/me/profile/"],
        ["GET", "/api/v1/me/preferences/"],
        ["PATCH", "/api/v1/me/preferences/"],
        ["GET", "/api/v1/me/addresses/"],
        ["POST", "/api/v1/me/addresses/"],
        ["PATCH", "/api/v1/me/addresses/addr-uuid/"],
        ["DELETE", "/api/v1/me/addresses/addr-uuid/"],
      ],
    );
  });
});

describe("Zod form validation schemas", () => {
  it("validates login, registration confirmation, password reset/change, and addresses", () => {
    assert.equal(
      loginSchema.safeParse({ email: "bad-email", password: "" }).success,
      false,
    );
    assert.equal(
      registerSchema.safeParse({
        full_name: "Asha",
        email: "asha@example.com",
        password: "StrongPassword!2026",
        confirm_password: "MismatchPassword",
      }).success,
      false,
    );
    assert.equal(
      resetPasswordSchema.safeParse({
        new_password: "StrongPassword!2026",
        confirm_password: "StrongPassword!2026",
      }).success,
      true,
    );
    assert.equal(
      changePasswordSchema.safeParse({
        current_password: "OldPassword!2026",
        new_password: "NewPassword!2026",
        confirm_password: "NewPassword!2026",
      }).success,
      true,
    );
    assert.equal(
      addressSchema.safeParse({
        recipient_name: " ",
        phone_number: "999",
        line1: "Street",
        city: "City",
        state: "State",
        postal_code: "560001",
        country: "IN",
      }).success,
      false,
    );
  });

  it("constructs ApiError instances cleanly", () => {
    const err = new ApiError("Forbidden", { status: 403, code: "permission_denied" });
    assert.equal(err.status, 403);
    assert.equal(err.code, "permission_denied");
  });
});
