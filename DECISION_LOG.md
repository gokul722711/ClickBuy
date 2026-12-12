# ClickBuy — Decision Log

Distinguishes **Approved** baseline decisions, **Proposed** technical recommendations, and **Pending** product/technical decisions. Do not treat `Proposed` or `Pending` items as approved without explicit user confirmation.

*(Phase terminology: **Engineering Phases 0–6** follow the seven-phase engineering roadmap; **Product-Release Phase 1 / Phase 2** refer to the product-release boundary in `docs/PRD.md`.)*

---

## 1. Approved Decisions

| ID | Decision | Status | Brief Rationale |
|---|---|---|---|
| **D-01** | Modular monolith backend (Django + DRF + PostgreSQL) | Approved | Preserves ACID transactions across inventory/orders without premature microservices overhead. |
| **D-02** | Frontend in React + Next.js using JavaScript & JSX only (no TypeScript) | Approved | Explicit project constraint; reduces build/tooling overhead while using JSDoc + ESLint. |
| **D-03** | Celery + Redis-compatible service (Valkey/Redis) for async tasks & caching | Approved | Required for background jobs (notifications, inventory reservation expiry, async workflows). |
| **D-04** | Centralized marketplace initially; branded storefronts deferred (Product-Release Phase 2) | Approved | Focuses initial build on unified discovery, identity, cart, and checkout while keeping `Vendor` boundaries clean. |
| **D-05** | Mandatory authentication before checkout & order placement (no guest checkout) | Approved | Simplifies order ownership, address security, and payment/return tracking; complements guest session cart (`P-10`). |
| **D-06** | Separate common `Product` identity/specs from `VendorOffer`, `ProductVariant`, and `Inventory` | Approved | Avoids duplicating product identity across sellers and separates informational specs from purchasable SKUs. |
| **D-07** | Dynamic category-driven attributes (no hardcoded per-category columns) | Approved | Supports arbitrary category hierarchies, attribute inheritance, validation, filters, and variant axes. |
| **D-08** | Parent `Order` + per-vendor `VendorOrder` sub-orders | Approved | Supports single multi-vendor customer checkout alongside isolated vendor fulfillment and shipping. |
| **D-09** | Basic simulated payment adapter only (no real gateway, ledger, or raw cards) | Approved | Exercises payment attempts, status, transaction refs, failure, retries, and duplicate-callback safety without premature financial infrastructure. |
| **D-10** | Vendor-managed shipping, delivery estimates, and platform-recorded tracking events | Approved | Supports dispatch, PIN/prep-time delivery estimates, and tracking without external logistics aggregators. |
| **D-11** | Independent language, currency, country, timezone, and tax jurisdiction + browser detection/fallback | Approved | Prevents coupling locale UI strings to currency, regional formatting, or tax jurisdiction (`docs/PRD.md` Section 12). |
| **D-12** | Configurable RBAC across Admin, Vendor, and Customer roles (not hardcoded account checks; `is_staff`/`is_superuser` never grant ClickBuy RBAC) | Approved | Supports configurable Admin roles (Super, Operations, Finance, Support) and Vendor roles (Owner, Store, Product, Inventory, Order, Finance). |
| **D-13** | Internal `BigAutoField` PKs + public `UUID` identifiers (`R-01`) | Approved | Fast relational joins internally with non-sequential public UUID/slug identifiers in APIs. |
| **D-14** | Django Session Authentication with CSRF protection (`R-02`) | Approved | Leverages built-in Django session security with `HttpOnly` cookies and CSRF protection across portals. |
| **D-15** | Locale maps (`JSONB`) with default-language fallback (`R-04`) | Approved | Supports translatable catalogue labels cleanly in PostgreSQL without extra join tables. |
| **D-16** | Next.js App Router + CSS Modules in JS/JSX only (`R-05`) | Approved | Zero extra CSS framework dependencies; strict JS/JSX only. |
| **D-17** | Native Linux local dev (`backend/.venv` + PostgreSQL + Valkey) (`R-06`) | Approved | Minimal local overhead using native Linux tooling. |
| **D-18** | Initial launch locale baseline: India, `INR`, English (`P-03`) | Approved | Extensible architecture for additional countries, currencies, and languages. |
| **D-19** | One central email-primary `accounts.User` (`AUTH_USER_MODEL = "accounts.User"`, no `username`, `is_email_verified`) across all portals | Approved | Shared customer/vendor/admin identity and email/password credentials; no duplicate user tables or credential stores; vendor approval never creates a second user account. |
| **D-20** | Custom scoped ClickBuy RBAC (`Permission`, `Role`, `UserRole` + `VendorMembership`) | Approved | Separates `platform`, `vendor`, and `customer` scopes with localized `JSONB` names; vendor and customer capabilities coexist on one identity. |
| **D-21** | Vendor portal context via `Vendor.public_id` (UUID) with live server-side revalidation | Approved | Avoids sequential internal ID exposure and validates active vendor membership/approval status per request, accounting for multi-tab safety. |
| **D-22** | Valkey optional for local dev during initial auth foundation | Approved | `/api/v1/health/` and local auth foundation operate even when Valkey is stopped (`THROTTLE_FAIL_OPEN=True` in local settings only). |
| **D-23** *(resolves `P-10`)* | **Guest Session Cart & Login/Register Merge** | Approved | Visitors browse/search and add multi-vendor offers to a backend session-backed cart persisting across navigation/refresh (not `localStorage`-only). Login/registration performs a safe, idempotent merge handling duplicate lines, unavailable offers, price changes, and insufficient stock; checkout revalidates all lines and requires authentication. |
| **D-24** | **Hidden `/superadmin` & Account-Dropdown Vendor Entry** | Approved | Reserve `/superadmin` with zero public navigation/footer/dropdown exposure and no public admin registration. Provide vendor login/application entry inside the customer-facing account dropdown using shared credentials. Enforce server-side RBAC on every protected route and API. |
| **D-25** | **Separation of Identity, Authorization & Portal Context** | Approved | Identity (*who*), Authorization (*roles/memberships*), and Portal Context (*which experience `/`, `/vendor`, `/superadmin`*) remain independent; separate portal login pages use the same authentication backend and never grant portal access by URL alone. |
| **D-26** *(approves `R-03`)* | **Hybrid Relational & JSONB Catalogue Architecture** | Approved | Relational `CategoryAttribute` + `AttributeOption` taxonomy/schema paired with validated PostgreSQL `JSONB` (GIN-indexed) `Product.specifications` and `ProductVariant.variant_attributes`. |
| **D-27** *(approves `R-07`)* | **Centralized Canonical Product Catalogue** | Approved | Search-existing canonical registry with vendor-proposed canonical `Product`/`ProductVariant` records reviewed, approved, or merged by platform admins; vendor offers remain vendor-owned. |
| **D-28** *(approves `P-04`)* | **Central Canonical Product Approval & Vendor-Managed Offers** | Approved | Pre-publish admin approval for canonical products/proposals paired with validated vendor-managed `VendorOffer` pricing/SKUs and admin suspend/moderation audit controls. |
| **D-29** *(approves `R-08`)* | **Request-Scoped Vendor Authorization** | Approved | Multi-tab safe request-scoped vendor context (`X-Vendor-ID` / route validation) verified live against `VendorMembership` and `VendorStatus.APPROVED`, independent of session-global portal state across customer/admin/vendor tabs. |
| **D-30** | **Backend First → Frontend Second → Final Integration & Production** | Approved | Execute full backend scope across Phases 1–5 (models, services, RBAC, REST APIs, tests) before full frontend Track 2 buildout and Track 3 E2E/production deployment. |

*(Historical note: `P-10` resolved into **`D-23`**; `R-03`, `R-07`, `P-04`, `R-08` approved into **`D-26`–`D-29`**.)*

---

## 2. Open Product & Infrastructure Decisions

| ID | Open Question | Status | Needed Before |
|---|---|---|---|
| **P-01** | **Payment collection model & future real provider:** Prepaid vs. COD support, and target gateway when moving out of simulation. | **Pending** | Engineering Phase 3–4 (Checkout / Orders) & Future Real Payments |
| **P-02** | **Commission & vendor settlement policy:** Platform fee model, payout schedule, and refund clawback rules. | **Pending** | Post-Initial Release / Settlement Phase |
| **P-05** | **Cancellation & return policies:** Eligible order states for customer cancellation, return windows, return approval ownership, and restocking/refund rules. | **Pending** | Engineering Phase 4 (Order Management) |
| **P-06** | **Taxation & invoicing:** Tax-inclusive vs. tax-exclusive pricing, GST/VAT rules, and invoice generation requirements. | **Pending** | Engineering Phase 3–4 (Checkout / Orders) |
| **P-07** | **Delivery charge calculation & shipping policy:** Flat per-vendor rate, order-threshold free shipping, weight/zone tiers, and multi-vendor fee aggregation. | **Pending** | Engineering Phase 3–4 (Checkout / Shipping) |
| **P-08** | **Production hosting environment:** Target Linux hosting / Kubernetes configuration, managed PostgreSQL/Redis, and private S3-compatible media storage. | **Pending** | Engineering Phase 6 (Production Preparation) |
| **P-09** | **Detailed enterprise vendor requirements (Product-Release Phase 2):** Multi-warehouse, bulk integrations, enterprise APIs, and branded storefront customization rules. | **Pending** | Product-Release Phase 2 |

---

## 3. Approved Architecture Rationale (`R-03`, `R-07`, `P-04`)

### 3.1 `R-03` — Dynamic Category Attribute Storage & Indexing

**Problem:** Categories require hierarchical inheritance, configurable metadata (types, units, allowed options, validation rules, localized labels, required/searchable/filterable/displayable/variant-axis flags), and fast faceted filtering (`?attr.ram_gb=16&min_price=...`) without hardcoded per-category SQL columns.

**Alternatives Compared:**

| Criterion | Option A: Pure `JSONB` on `Product`/`ProductVariant` | Option B: Pure Normalized EAV (`ProductAttributeValue` rows) | Option C: **Hybrid Relational Schema + Typed/GIN `JSONB` (Approved)** |
|---|---|---|---|
| **Schema & Validation** | Easy to drift if attribute definitions live only in code | Strong FK integrity (`attribute_id`, `option_id`), verbose joins for reads | `CategoryAttribute` + `AttributeOption` enforce types/options/inheritance relationally; values validated at service layer before storing in `JSONB` (`specifications` / `variant_attributes`) |
| **Attribute Inheritance** | Computed dynamically against `Category.path` | Same relational lookup, extra value joins | Relational assignment table (`Category` + ancestors via `path`) determines effective schema cleanly |
| **Specifications vs. Variants** | Cleanly separates `Product.specifications` (`JSONB`) and `ProductVariant.variant_attributes` (`JSONB`) | Harder to prevent duplicate variant combinations uniquely across EAV rows | Native unique constraint `(product_id, attribute_signature)` prevents duplicate purchasable variants |
| **Search & Faceted Filtering** | Fast containment (`@>`) via PostgreSQL `GIN jsonb_path_ops`, **weak** on numeric range queries (`storage_gb >= 256`) unless extracted | Range queries work via typed value column (`numeric_value`), **slow** multi-attribute `AND` filters (multiple self-joins) | **Hybrid:** Primary `JSONB` (`GIN`) on `Product`/`ProductVariant` for fast equality/select/read rendering + either partial expression B-tree indexes or optional lightweight indexed filter projection for numeric ranges and facet counts |
| **Maintainability & Growth** | Zero `ALTER TABLE` for new attributes; 1-row reads with no N+1 EAV joins | High SQL complexity for PDP specs + facet aggregation as rows reach millions | Simple Django ORM reads (`select_related`), no DDL migrations per category, scalable PostgreSQL indexing |

- **Approved Approach (`D-26`):** **Option C — Hybrid Relational Metadata + Validated PostgreSQL `JSONB` (`GIN`)**.
- **Trade-offs & Consequences:** Keeps PDP specification rendering fast (1 row vs. 20+ EAV joins) and variant uniqueness strict; requires deterministic canonical JSON serialization/hashing on variant attributes and explicit service-layer re-validation when a category attribute changes from optional to required.
- **Dependencies:** Interacts with `R-07` (canonical `Product` attributes vs. vendor-entered attributes) and `P-04` (editing attributes triggers moderation checks if approved products become non-compliant).

---

### 3.2 `R-07` — Canonical Product Governance

**Problem:** Multiple vendors may sell the exact same physical item (e.g., an identical smartphone or branded shirt) at different prices/SKUs (`docs/PRD.md` Section 8.4), while avoiding duplicate canonical product pages and protecting catalog quality.

**Alternatives Compared:**

| Criterion | Option A: Strict Admin-Only Canonical Creation | Option B: Open Vendor Creation (Separate Product per Vendor) | Option C: **Controlled Hybrid Canonical Registry (Approved)** |
|---|---|---|---|
| **How Products Enter** | Only Platform Admins create canonical `Product` + `ProductVariant`; vendors attach `VendorOffer` | Vendors freely create and publish independent `Product` records | Vendors first search existing canonical `Product`s to attach `VendorOffer`; if absent, approved vendors submit a **Canonical Product Proposal** (`draft` -> `pending_review`) alongside their initial offer |
| **Duplicate Control** | High, but admin team becomes a catalogue bottleneck | Severe catalog fragmentation; breaks multi-vendor price comparison | Search-first workflow + `GTIN/EAN/UPC/MPN` + `(brand, normalized_title, category)` similarity flagging allows admins to **Approve** as new canonical product or **Merge/Re-link** vendor offer onto an existing canonical `Product` |
| **Ownership & Corrections** | Admin owns all canonical edits | Vendor edits freely (fragments shared catalog) | Canonical `Product`/`ProductVariant` locked from arbitrary single-vendor overwrites once published; vendors submit **Suggested Corrections** or edit only when sole un-shared draft owner, while retaining full ownership of their `VendorOffer`, `vendor_sku`, price, and `Inventory` |

- **Approved Approach (`D-27`):** **Option C — Controlled Hybrid Canonical Registry (Search-Existing + Vendor-Proposed Canonical Products Reviewed/Merged by Admins)**.
- **Trade-offs & Consequences:** Avoids admin data-entry bottlenecks while protecting offer comparison and preventing one vendor from vandalizing shared product specs/images displayed for competitors' offers. Requires admin merge/re-linking tooling (`Product` proposal -> existing `ProductVariant`).
- **Dependencies:** Tightly coupled to `P-04` (pre-publish vs. post-publish moderation) and `R-03` (shared canonical `specifications` vs. `variant_attributes`).

---

### 3.3 `P-04` — Product & Vendor Offer Moderation Policy

**Problem:** Determine when canonical products, vendor offers, and post-approval updates become visible to customers, balancing marketplace trust against vendor onboarding velocity.

**Alternatives Compared:**

| Policy Aspect | Option A: Pre-Publish Moderation Everywhere | Option B: Post-Publish Moderation Everywhere | Option C: **Tiered Pre-Publish Canonical + Validated Vendor Offer Policy (Approved)** |
|---|---|---|---|
| **New Canonical `Product` / `ProductVariant`** | Admin approval required before `published` | Immediately live; flagged later | **Pre-publish Admin approval required** (`draft` -> `pending_review` -> `approved` / `rejected` / `changes_requested`) to prevent spam/duplicates/invalid category specs |
| **New `VendorOffer` on an Already-Approved Canonical Variant** | Admin reviews every price/SKU addition | Immediately active (once SKU, price > 0, valid status, approved vendor) | **Configurable per policy (Approved default: auto-active for Approved Vendors** unless flagged/moderated; suspendable anytime by Admin) |
| **Edits to Already-Approved Records** | Any edit hides live product until re-approved (hurts conversion) | Edits overwrite live immediately | **Canonical `Product` edits:** protected from unilateral vendor overwrite (`canonical_product_locked`). **`VendorOffer` edits (price/stock/SKU):** take effect immediately with immutable `AuditLog`, plus suspension/flag hooks if suspicious |
| **Suspension / Removal & Audit** | Manual admin toggle | Reactive takedown | Explicit `suspended` / `archived` status at Category, Canonical Product, Variant, and Vendor Offer levels; every state transition recorded in an immutable moderation/audit trail (`actor`, `reason`, `timestamp`, `diff`) |

- **Approved Approach (`D-28`):** **Option C — Pre-Publish Moderation for Canonical Products/Proposals + Validated Instant Activation for Approved-Vendor Offers (with Admin Suspend/Takedown & Audit History)**.
- **Trade-offs & Consequences:** Preserves clean canonical catalog quality without blocking vendors from updating prices/stock or attaching offers to verified products. Needs clear status separation (`moderation_status` vs. `is_active`) and an explicit revision workflow if vendors suggest canonical edits later.
- **Dependencies:** Depends directly on `R-07` (canonical ownership vs. vendor offer separation) and `R-03` (validation against category attributes prior to moderation submission).
