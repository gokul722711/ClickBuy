# ClickBuy — Decision Log

Distinguishes **Approved** baseline decisions, **Proposed** technical recommendations, and **Pending** product/technical decisions. Do not treat `Proposed` or `Pending` items as approved without user confirmation.

---

## 1. Approved Decisions

| ID | Decision | Status | Brief Rationale |
|---|---|---|---|
| **D-01** | Modular monolith backend (Django + DRF + PostgreSQL) | Approved | Preserves ACID transactions across inventory/orders without premature microservices overhead. |
| **D-02** | Frontend in React + Next.js using JavaScript & JSX only (no TypeScript) | Approved | Explicit project constraint; reduces build/tooling overhead while using JSDoc + ESLint. |
| **D-03** | Celery + Redis-compatible service (Valkey/Redis) for async tasks & caching | Approved | Required for background jobs (notifications, inventory reservation expiry, async workflows). |
| **D-04** | Centralized marketplace initially; branded storefronts deferred | Approved | Focuses initial build on unified discovery, identity, cart, and checkout while keeping `Vendor` boundaries clean. |
| **D-05** | Mandatory authentication before purchase (no guest checkout) | Approved | Simplifies order ownership, address security, and payment/return tracking. |
| **D-06** | Separate common `Product` identity/specs from `VendorOffer`, `ProductVariant`, and `Inventory` | Approved | Avoids duplicating product identity across sellers and separates informational specs from purchasable SKUs. |
| **D-07** | Dynamic category-driven attributes (no hardcoded per-category columns) | Approved | Supports arbitrary category hierarchies, attribute inheritance, validation, filters, and variant axes. |
| **D-08** | Parent `Order` + per-vendor `VendorOrder` sub-orders | Approved | Supports single multi-vendor customer checkout alongside isolated vendor fulfillment and shipping. |
| **D-09** | Basic simulated payment adapter only (no real gateway, ledger, or raw cards) | Approved | Exercises payment attempts, status, transaction refs, failure, retries, and duplicate-callback safety without premature financial infrastructure. |
| **D-10** | Vendor-managed shipping, delivery estimates, and platform-recorded tracking events | Approved | Supports dispatch, PIN/prep-time delivery estimates, and tracking without external logistics aggregators. |
| **D-11** | Independent language, currency, country, timezone, and tax jurisdiction + browser detection/fallback | Approved | Prevents coupling locale UI strings to currency, regional formatting, or tax jurisdiction (PRD Section 12). |
| **D-12** | Configurable RBAC across Admin, Vendor, and Customer roles (not hardcoded account checks) | Approved | Supports configurable Admin roles (Super, Operations, Finance, Support) and Vendor roles (Owner, Store, Product, Inventory, Order, Finance). |
| **D-13** | Internal `BigAutoField` PKs + public `UUID` identifiers (`R-01`) | Approved | Fast relational joins internally with non-sequential public UUID/slug identifiers in APIs. |
| **D-14** | Django Session Authentication with CSRF protection (`R-02`) | Approved | Leverages built-in Django session security with HttpOnly cookies and CSRF protection. |
| **D-15** | Locale maps (`JSONB`) with default-language fallback (`R-04`) | Approved | Supports translatable catalogue labels cleanly in PostgreSQL without extra join tables. |
| **D-16** | Next.js App Router + CSS Modules in JS/JSX only (`R-05`) | Approved | Zero extra CSS framework dependencies; strict JS/JSX only. |
| **D-17** | Native Linux local dev (`backend/.venv` + PostgreSQL + Valkey) (`R-06`) | Approved | Minimal local overhead using native Linux tooling. |
| **D-18** | Initial launch locale baseline: India, `INR`, English (`P-03`) | Approved | Extensible architecture for additional countries, currencies, and languages. |
| **D-19** | Custom email-primary `User` (`AUTH_USER_MODEL = "accounts.User"`, no `username`, `is_email_verified`) | Approved | Centralizes customer, vendor, and admin identity under case-insensitive email authentication. |
| **D-20** | Custom ClickBuy RBAC (`Permission`, `Role`, `UserRole` + `VendorMembership`) | Approved | Separates `platform`, `vendor`, and `customer` scopes with localized `JSONB` role/permission names. |
| **D-21** | Vendor portal context via `Vendor.public_id` (UUID) | Approved | Avoids sequential internal ID exposure and supports multi-vendor membership switching cleanly. |
| **D-22** | Valkey optional for local dev during initial auth foundation | Approved | `/api/v1/health/` and local auth foundation operate even when Valkey is stopped. |

---

## 2. Proposed Recommendations (Awaiting Phase 3 Review)

| ID | Topic | Proposed Option | Alternative(s) |
|---|---|---|---|
| **R-03** | Dynamic Attribute Values | Hybrid: relational `CategoryAttribute` + `AttributeOption` schema with validated PostgreSQL `JSONB` (GIN indexed) on `Product`/`ProductVariant` | Normalized EAV value tables (`ProductAttributeValue`) |
| **R-07** | Canonical Product & Variant Ownership | Admin-curated or vendor-proposed canonical `Product` + `ProductVariant` definitions (moderated) with vendor-owned `VendorOffer` + `Inventory` | Vendor-specific variants without cross-vendor variant matching |

---

## 3. Pending Decisions (Open PRD & Technical Questions)

| ID | Open Question | Needed Before |
|---|---|---|
| **P-01** | **Payment collection model & future real provider:** Prepaid vs. COD support, and target gateway when payments move out of simulation. | Phase 5 / Future |
| **P-02** | **Commission & vendor settlement policy:** Platform fee model, payout schedule, and refund clawback rules. | Future Settlement |
| **P-04** | **Product moderation policy:** Pre-publish admin approval vs. post-publish moderation for new products/offers. | Phase 3 |
| **P-05** | **Cancellation & return policies:** Eligible order states for customer cancellation, return windows, who approves returns, and restocking/refund rules. | Phase 5 |
| **P-06** | **Taxation & invoicing:** Tax-inclusive vs. tax-exclusive pricing, GST/VAT rules, and invoice generation requirements. | Phase 5 |
| **P-07** | **Delivery charge calculation & shipping policy:** Flat per-vendor rate, order-threshold free shipping, weight/zone tiers, and multi-vendor fee aggregation. | Phase 5 |
| **P-08** | **Production hosting environment:** Target Linux hosting / Kubernetes configuration, managed PostgreSQL/Redis, and S3-compatible media storage. | Phase 6 |
| **P-09** | **Detailed enterprise vendor requirements for Phase 2:** Multi-warehouse, bulk integrations, enterprise APIs, and storefront customization rules. | Phase 2 |
| **P-10** | **Pre-login cart behavior:** Require login before adding to cart, or allow local/session cart merged at login (with mandatory login before checkout)? | Phase 5 |
