import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { afterEach, describe, it } from "node:test";

import {
  approveVendorApplication,
  assignAdminUserRole,
  cancelAdminVendorOrder,
  createAdminAttribute,
  createAdminBrand,
  createAdminCategory,
  createAdminProduct,
  createAdminRefund,
  createAdminRole,
  decideAdminReturn,
  fetchAdminAttributes,
  fetchAdminAuditLogs,
  fetchAdminBrands,
  fetchAdminCategories,
  fetchAdminCustomerDetail,
  fetchAdminCustomers,
  fetchAdminDashboard,
  fetchAdminModerationQueue,
  fetchAdminOffers,
  fetchAdminOrderDetail,
  fetchAdminOrders,
  fetchAdminPermissions,
  fetchAdminProducts,
  fetchAdminRefunds,
  fetchAdminReturns,
  fetchAdminRoles,
  fetchAdminSettings,
  fetchAdminShipments,
  fetchAdminUserRoles,
  fetchAdminVendorApplicationDetail,
  fetchAdminVendorApplications,
  fetchAdminVendorHistory,
  fetchAdminVendorMembers,
  fetchAdminVendors,
  getAdminVendorApplicationDocumentDownloadUrl,
  moderateAdminOffer,
  moderateAdminProduct,
  reactivateAdminCustomer,
  reactivateAdminVendor,
  rejectVendorApplication,
  requestVendorApplicationInfo,
  revokeAdminUserRole,
  startVendorApplicationReview,
  suspendAdminCustomer,
  suspendAdminVendor,
  updateAdminRole,
} from "../src/lib/adminApi.js";
import { ApiError } from "../src/lib/apiClient.js";
import {
  acceptVendorInvitation,
  addVendorMember,
  addVendorProposalVariant,
  adjustVendorInventory,
  archiveVendorOffer,
  cancelVendorOrder,
  createVendorApplication,
  createVendorOffer,
  createVendorOrderShipment,
  createVendorProposal,
  createVendorShipmentEvent,
  decideVendorReturn,
  declineVendorInvitation,
  deleteVendorApplicationDocument,
  deleteVendorProposalMedia,
  fetchMyVendorInvitations,
  fetchVendorApplications,
  fetchVendorFinanceReport,
  fetchVendorInventory,
  fetchVendorInventoryOverview,
  fetchVendorMemberHistory,
  fetchVendorMembers,
  fetchVendorNotifications,
  fetchVendorOffers,
  fetchVendorOrderDetail,
  fetchVendorOrders,
  fetchVendorOrdersReport,
  fetchVendorProductsReport,
  fetchVendorProfile,
  fetchVendorProposals,
  fetchVendorReportSummary,
  fetchVendorReturns,
  fetchVendorSalesReport,
  fetchVendorShipments,
  fetchVendorShippingProfile,
  fetchVendorStatus,
  fetchVendorStockMovements,
  getVendorApplicationDocumentDownloadUrl,
  receiveVendorReturn,
  removeVendorMember,
  searchCanonicalProductsForVendor,
  submitVendorApplication,
  submitVendorProposal,
  transitionVendorOrder,
  updateVendorApplication,
  updateVendorInventoryThreshold,
  updateVendorMember,
  updateVendorOffer,
  updateVendorProfile,
  updateVendorProposal,
  updateVendorShippingProfile,
  uploadVendorApplicationDocument,
  uploadVendorProposalMedia,
} from "../src/lib/vendorApi.js";

const originalFetch = globalThis.fetch;
const originalDocument = globalThis.document;

function setupCsrf(token = "csrf-test-token") {
  globalThis.document = { cookie: `csrftoken=${token}` };
}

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

describe("vendorApi R-08 scoping & operational contracts", () => {
  const VENDOR_ID = "vendor-uuid-123";

  it("injects X-Vendor-ID and scopes URL path across vendor reports, profile, team & inventory", async () => {
    setupCsrf();
    const calls = [];
    globalThis.fetch = async (url, init) => {
      calls.push({ url, method: init.method, headers: init.headers, body: init.body });
      return mockJsonResponse(200, { ok: true });
    };

    await fetchVendorReportSummary(VENDOR_ID, { start_date: "2026-01-01" });
    await fetchVendorSalesReport(VENDOR_ID, { period: "daily" });
    await fetchVendorOrdersReport(VENDOR_ID);
    await fetchVendorProductsReport(VENDOR_ID);
    await fetchVendorFinanceReport(VENDOR_ID);
    await fetchVendorProfile(VENDOR_ID);
    await updateVendorProfile(VENDOR_ID, { name: "Acme Store" });
    await fetchVendorStatus(VENDOR_ID);
    await fetchVendorShippingProfile(VENDOR_ID);
    await updateVendorShippingProfile(VENDOR_ID, { default_carrier_name: "BlueDart" });
    await fetchVendorMembers(VENDOR_ID);
    await addVendorMember(VENDOR_ID, { email: "ops@acme.com", role_code: "vendor_staff" });
    await updateVendorMember(VENDOR_ID, "mem-1", { status: "active" });
    await removeVendorMember(VENDOR_ID, "mem-1");
    await fetchVendorMemberHistory(VENDOR_ID);
    await fetchVendorInventoryOverview(VENDOR_ID);
    await fetchVendorInventory(VENDOR_ID, { low_stock: "true" });
    await updateVendorInventoryThreshold(VENDOR_ID, "off-1", { low_stock_threshold: 8 });
    await adjustVendorInventory(VENDOR_ID, "off-1", { operation: "restock", quantity: 5 });
    await fetchVendorStockMovements(VENDOR_ID);
    await fetchVendorNotifications(VENDOR_ID);

    assert.equal(calls.length, 21);
    for (const c of calls) {
      assert.equal(c.headers["X-Vendor-ID"], VENDOR_ID);
      assert.match(c.url, new RegExp(`/api/v1/vendors/${VENDOR_ID}/`));
      if (c.method !== "GET") {
        assert.equal(c.headers["X-CSRFToken"], "csrf-test-token");
      }
    }
    assert.ok(calls[0].url.includes("start_date=2026-01-01"));
    assert.equal(calls[9].method, "PUT");
    assert.equal(calls[13].method, "DELETE");
  });

  it("handles canonical search, product proposals, multipart media, offers, orders, shipments & returns", async () => {
    setupCsrf();
    const calls = [];
    globalThis.fetch = async (url, init) => {
      calls.push({ url, method: init.method, headers: init.headers, body: init.body });
      return mockJsonResponse(200, { results: [] });
    };

    const fd = new FormData();
    fd.append("image", new Blob(["abc"], { type: "image/png" }), "item.png");

    await searchCanonicalProductsForVendor(VENDOR_ID, { q: "laptop" });
    await fetchVendorProposals(VENDOR_ID);
    await createVendorProposal(VENDOR_ID, { title: { en: "Widget" } });
    await updateVendorProposal(VENDOR_ID, "prod-1", { title: { en: "Widget v2" } });
    await submitVendorProposal(VENDOR_ID, "prod-1", "Ready for review");
    await addVendorProposalVariant(VENDOR_ID, "prod-1", { sku_code: "WID-BLK" });
    await uploadVendorProposalMedia(VENDOR_ID, "prod-1", fd);
    await deleteVendorProposalMedia(VENDOR_ID, "prod-1", "med-1");
    await fetchVendorOffers(VENDOR_ID);
    await createVendorOffer(VENDOR_ID, { product_variant_public_id: "var-1", price: "499.00" });
    await updateVendorOffer(VENDOR_ID, "off-1", { price: "449.00" });
    await archiveVendorOffer(VENDOR_ID, "off-1");
    await fetchVendorOrders(VENDOR_ID, { status: "confirmed" });
    await fetchVendorOrderDetail(VENDOR_ID, "vo-1");
    await transitionVendorOrder(VENDOR_ID, "vo-1", { status: "processing" });
    await cancelVendorOrder(VENDOR_ID, "vo-1", { reason: "Out of stock" });
    await fetchVendorShipments(VENDOR_ID);
    await createVendorOrderShipment(VENDOR_ID, "vo-1", { carrier_name: "Delhivery", tracking_number: "TRK1" });
    await createVendorShipmentEvent(VENDOR_ID, "sh-1", { status: "in_transit" });
    await fetchVendorReturns(VENDOR_ID);
    await decideVendorReturn(VENDOR_ID, "ret-1", { decision: "approve" });
    await receiveVendorReturn(VENDOR_ID, "ret-1", { restock: true });

    assert.equal(calls.length, 22);
    assert.ok(calls[6].body instanceof FormData);
    assert.equal(calls[6].headers["Content-Type"], undefined);
    assert.equal(calls[4].body, JSON.stringify({ response_note: "Ready for review" }));
    assert.ok(
      calls[18].url.endsWith(`/api/v1/vendors/${VENDOR_ID}/shipments/sh-1/events/`),
    );
  });

  it("handles user-scoped invitations & vendor onboarding drafts, documents & submit", async () => {
    setupCsrf();
    const calls = [];
    globalThis.fetch = async (url, init) => {
      calls.push({ url, method: init.method, headers: init.headers, body: init.body });
      return mockJsonResponse(200, { ok: true });
    };

    const docFd = new FormData();
    docFd.append("document_type", "tax_certificate");
    docFd.append("file", new Blob(["pdf"], { type: "application/pdf" }), "gst.pdf");

    await fetchMyVendorInvitations();
    await acceptVendorInvitation("mem-1");
    await declineVendorInvitation("mem-2");
    await fetchVendorApplications();
    await createVendorApplication({ store_name: "Demo Store" });
    await updateVendorApplication("app-1", { city: "Bengaluru" });
    await uploadVendorApplicationDocument("app-1", docFd);
    await deleteVendorApplicationDocument("app-1", "doc-1");
    await submitVendorApplication("app-1");

    assert.equal(calls[0].headers["X-Vendor-ID"], undefined);
    assert.equal(calls[5].method, "PATCH");
    assert.ok(calls[6].body instanceof FormData);
    assert.equal(calls[7].method, "DELETE");
    assert.ok(calls[8].url.endsWith("/api/v1/vendors/applications/app-1/submit/"));
    assert.ok(
      getVendorApplicationDocumentDownloadUrl("app-1", "doc-1").endsWith(
        "/api/v1/vendors/applications/app-1/documents/doc-1/download/",
      ),
    );
    assert.ok(
      getVendorApplicationDocumentDownloadUrl("app-1", "doc-1").startsWith("http"),
    );
  });
});

describe("adminApi Super Admin contracts & error propagation", () => {
  it("routes dashboard, settings, audit logs, customers & RBAC endpoints cleanly", async () => {
    setupCsrf();
    const calls = [];
    globalThis.fetch = async (url, init) => {
      calls.push({ url, method: init.method, headers: init.headers, body: init.body });
      return mockJsonResponse(200, { results: [] });
    };

    await fetchAdminDashboard({ start_date: "2026-01-01" });
    await fetchAdminSettings();
    await fetchAdminAuditLogs({ action: "vendor.approved" });
    await fetchAdminCustomers({ q: "alice" });
    await fetchAdminCustomerDetail("usr-1");
    await suspendAdminCustomer("usr-1", "Abuse");
    await reactivateAdminCustomer("usr-1", "Verified");
    await fetchAdminPermissions();
    await fetchAdminRoles();
    await createAdminRole({ code: "ops_mgr", scope: "platform", name: { en: "Ops" } });
    await updateAdminRole("role-1", { description: "Updated" });
    await fetchAdminUserRoles("usr-1");
    await assignAdminUserRole("usr-1", "ops_mgr");
    await revokeAdminUserRole("usr-1", "role-1");

    assert.equal(calls.length, 14);
    assert.ok(calls[0].url.includes("/api/v1/admin/dashboard/"));
    assert.equal(calls[10].method, "PATCH");
    assert.equal(calls[13].method, "DELETE");
  });

  it("matches backend vendor-application, moderation, order, shipment, return & refund payloads", async () => {
    setupCsrf();
    const calls = [];
    globalThis.fetch = async (url, init) => {
      calls.push({ url, method: init.method, headers: init.headers, body: init.body });
      return mockJsonResponse(200, { ok: true });
    };

    await fetchAdminVendors({ status: "approved" });
    await fetchAdminVendorMembers("ven-1");
    await fetchAdminVendorHistory("ven-1");
    await suspendAdminVendor("ven-1", "Policy hold");
    await reactivateAdminVendor("ven-1", "Resolved");
    await fetchAdminVendorApplications({ status: "submitted" });
    await fetchAdminVendorApplicationDetail("app-1");
    await startVendorApplicationReview("app-1", "Claimed");
    await requestVendorApplicationInfo("app-1", "Need clearer PAN", "Internal note");
    await approveVendorApplication("app-1", "Looks good");
    await rejectVendorApplication("app-1", "Invalid license", "Failed check");

    await fetchAdminCategories();
    await createAdminCategory({ slug: "phones", name: { en: "Phones" } });
    await fetchAdminBrands();
    await createAdminBrand({ slug: "acme", name: { en: "Acme" } });
    await fetchAdminAttributes();
    await createAdminAttribute({ category_public_id: "cat-1", code: "color", labels: { en: "Color" } });
    await fetchAdminProducts();
    await createAdminProduct({ category_public_id: "cat-1", title: { en: "Phone" } });
    await fetchAdminModerationQueue();
    await moderateAdminProduct("prod-1", { action: "approve" });
    await fetchAdminOffers();
    await moderateAdminOffer("off-1", { action: "suspend", reason: "Pricing error" });

    await fetchAdminOrders({ status: "confirmed" });
    await fetchAdminOrderDetail("ord-1");
    await cancelAdminVendorOrder("vo-1", "Admin cancel");
    await fetchAdminShipments({ carrier_name: "BlueDart" });
    await fetchAdminReturns();
    await decideAdminReturn("ret-1", { decision: "approve" });
    await fetchAdminRefunds();
    await createAdminRefund("vo-1", {
      idempotency_key: "idem-rf-1",
      amount: "100.00",
      reason: "Goodwill",
      simulate_outcome: "succeed",
    });

    assert.equal(calls.length, 31);
    assert.equal(
      calls[8].body,
      JSON.stringify({ message: "Need clearer PAN", review_notes: "Internal note" }),
    );
    assert.equal(calls[9].body, JSON.stringify({ review_notes: "Looks good" }));
    assert.equal(
      calls[10].body,
      JSON.stringify({ rejection_reason: "Invalid license", review_notes: "Failed check" }),
    );
    assert.equal(calls[30].headers["Idempotency-Key"], "idem-rf-1");
    assert.ok(
      getAdminVendorApplicationDocumentDownloadUrl("app-1", "doc-1").endsWith(
        "/api/v1/admin/vendor-applications/app-1/documents/doc-1/download/",
      ),
    );
    assert.ok(
      getAdminVendorApplicationDocumentDownloadUrl("app-1", "doc-1").startsWith(
        "http",
      ),
    );
  });

  it("propagates backend 403 permission failures as structured ApiError", async () => {
    globalThis.fetch = async () =>
      mockJsonResponse(403, {
        error: {
          code: "permission_denied",
          message: "You do not have platform.finance.refunds permission.",
          details: {},
        },
      });

    await assert.rejects(
      () =>
        createAdminRefund("vo-1", {
          idempotency_key: "k1",
          amount: "50.00",
          reason: "Test",
        }),
      (err) => {
        assert.ok(err instanceof ApiError);
        assert.equal(err.status, 403);
        assert.equal(err.code, "permission_denied");
        return true;
      },
    );
  });

  it("ensures Admin views & Super Admin routes use AuthProvider's hasAdminPermission", async () => {
    const dirs = [
      path.resolve("src/features/admin"),
      path.resolve("src/app/superadmin"),
    ];
    async function walk(dir) {
      const entries = await fs.readdir(dir, { withFileTypes: true });
      const files = [];
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) files.push(...(await walk(full)));
        else if (entry.name.endsWith(".js") || entry.name.endsWith(".jsx")) files.push(full);
      }
      return files;
    }
    const allFiles = (await Promise.all(dirs.map((d) => walk(d)))).flat();
    assert.ok(allFiles.length >= 10);
    for (const file of allFiles) {
      const src = await fs.readFile(file, "utf8");
      assert.equal(
        src.includes("hasPlatformPermission"),
        false,
        `Non-existent AuthProvider field hasPlatformPermission referenced in ${file}`,
      );
    }
  });
});
