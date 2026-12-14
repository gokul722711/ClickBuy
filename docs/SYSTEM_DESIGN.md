# ClickBuy — System Design (`docs/SYSTEM_DESIGN.md`)

Authoritative technical architecture for **ClickBuy**: system topology, shared identity/portal architecture, PostgreSQL data model & ER diagram, `/api/v1/` contracts, repository conventions, and local development environment.

> **Design Status:** Reflects the approved **Backend First → Frontend Second → Final Integration & Production** strategy and approved architecture baselines (`R-03`, `R-07`, `P-04`, `R-08`, `D-23`). Unresolved future business policies (`P-01`, `P-02`, `P-05`–`P-09`) remain marked **Pending** in [`DECISION_LOG.md`](../DECISION_LOG.md).

---

## 1. System Architecture

### 1.1 High-Level Topology (Modular Monolith)

```text
+-------------------------------------------------------------------+
|                   Client Browser (Desktop / Mobile)               |
+---------------------------------+---------------------------------+
                                  | HTTPS (Session Cookie, CSRF, Accept-Language)
                                  v
+-------------------------------------------------------------------+
|              Next.js Frontend (React, JS / JSX Only)              |
|  Customer Marketplace (/) | Vendor Portal (/vendor) | /superadmin |
+---------------------------------+---------------------------------+
                                  | JSON /api/v1/
                                  v
+-------------------------------------------------------------------+
|          Django + DRF Backend (Modular Monolith WSGI/ASGI)        |
|  accounts | vendors | catalog | cart | orders | shipping | common |
+----------+-----------------------+-----------------------+--------+
           |                       |                       |
           v                       v                       v
+--------------------+  +--------------------+  +-------------------+
|     PostgreSQL     |  |   Valkey / Redis   |  |   Celery Worker   |
| (Primary ACID DB)  |  |  (Cache & Broker)  |<--|(Async Tasks/Beat)|
+--------------------+  +--------------------+  +-------------------+
```

### 1.2 Backend Domain Modules (`backend/apps/`)
- **`accounts`**: Users (`AUTH_USER_MODEL = "accounts.User"`, email-primary with no `username`, `is_email_verified`), configurable RBAC (`Role` with `platform`/`vendor`/`customer` scope, `Permission`, `UserRole`), `CustomerProfile`, `UserPreference` (independent `language`, `currency`, `country`, `time_zone`, `tax_jurisdiction`), `Address`.
- **`vendors`**: `Vendor` (`public_id` UUID + `slug`, status), `VendorApplication` (draft -> submitted -> under_review -> info_requested -> approved/rejected), `VendorApplicationDocument` (private `STORAGES["private"]`, never public URL), `VendorApplicationHistory` (append-only), `VendorShippingProfile` (dispatch location, handling time, shipping estimates), `VendorMembership` (scoped vendor RBAC: Vendor Owner, Store Manager, Product Manager, Inventory Manager, Order Manager, Finance Staff).
- **`catalog`**: `Category`, `Brand`, `CategoryAttribute`, `AttributeOption`, common `Product` (identity & specifications), `ProductVariant` (common purchasable variant definitions), `VendorOffer` (vendor SKU, price, selling conditions per variant), `Inventory`, `StockMovement`, `ProductMedia`.
- **`cart`**: Unified guest session (`session_key` / secure guest cart token) and authenticated customer `Cart` + `CartItem` referencing `VendorOffer` across multiple vendors, with idempotent login/registration merge.
- **`orders`**: Checkout orchestration, parent `Order`, per-vendor `VendorOrder`, `OrderStatusHistory`, immutable `OrderItem`, `PaymentAttempt` (simulated adapter with duplicate-callback safety), `ReturnRequest` / `ReturnItem` / `RefundRecord`.
- **`shipping`**: Vendor-managed `Shipment`, delivery estimate calculation inputs (customer PIN, vendor dispatch location, prep time, stock), and chronological `ShipmentEvent` tracking.
- **`common`**: Base timestamp/UUID helpers, DRF exception handler, centralized RBAC & portal context (`common.permissions`, `common.portals`, `PORTAL_SESSION_KEY`), rate-limiting helpers, upload validators, `HomepageSection`, `Notification`, `AuditLog`, i18n helpers.

### 1.3 Cross-App Boundaries & Async Workflows
- **In-process services/selectors:** Apps interact via `services.py` (mutations + `@transaction.atomic`), `selectors.py` (optimized reads), and `tasks.py` (Celery)—never arbitrary cross-app model writes.
- **Celery + Redis/Valkey:** Handles async notifications, account verification/password-reset emails, low-stock alerts, expired inventory reservation cleanup (`Beat`), and cache invalidation; Redis/Valkey also backs DRF rate limiting for sensitive endpoints.
- **Vendor Isolation:** Every `/vendor/` endpoint resolves the acting user's server-side portal session (`VendorMembership` role + RBAC permissions for `Vendor.public_id` UUID) via `resolve_vendor_context` / `IsVendorMemberWithPermission`, revalidates live DB status (`approved` vendor + `active` membership), and filters querysets by `vendor_id`—client-supplied vendor IDs are never trusted without authorization.
- **Internationalization (i18n):** Middleware/request context detects `Accept-Language`, falls back to platform default, applies persisted `UserPreference.language` for authenticated users, and keeps `language`, `currency`, `country`, `time_zone`, and `tax_jurisdiction` independent.
- **Future Product-Release Phase 2 Readiness:** `Vendor.slug` and strict `VendorOffer` / `VendorOrder` scoping allow future `/stores/<slug>` branded storefronts to reuse the shared marketplace core without redesign.

### 1.4 Shared Identity, Routes, Authorization & Multi-Tab Portal Context

1. **Identity, Authorization & Portal Context Separation:**
   - **Identity (Authentication):** One central `accounts.User` model (`email` + password, no `username`) via Django Session Authentication + CSRF (`R-02`). All portal login interfaces authenticate against `/api/v1/auth/login/` using the exact same credentials—no separate user tables or credential stores exist.
   - **Authorization (RBAC):** Custom scoped RBAC (`Permission`, `Role`, `UserRole` for `customer` and `platform` scopes; `VendorMembership` for `vendor` scope). Django's `is_staff` and `is_superuser` flags are reserved solely for `/admin/` (Django Admin ops) and **never** grant ClickBuy platform RBAC permissions (`HasPlatformPermission`).
   - **Route & Navigation Conventions:**
     - **Customer Marketplace (`/`):** Default experience; public browsing + guest session cart; customer account dropdown offers customer sign-in/sign-up, profile/orders, and vendor login/onboarding entry points.
     - **Vendor Portal (`/vendor`):** Entered via `/vendor` or the customer account dropdown using shared credentials; customer-to-vendor onboarding attaches an approved `Vendor` + `VendorMembership` to the existing `User` while retaining customer capabilities and order history.
     - **Super Admin Portal (`/superadmin`):** Reserved restricted route **omitted** from all public navigation, account dropdowns, and footers, with no public registration. Both Next.js route guards and backend `/api/v1/admin/*` APIs enforce `HasPlatformPermission` server-side.
2. **Existing Portal Context Implementation (`common/portals.py` & `common/permissions.py`) & Multi-Tab Limitations:**
   - **Current Behavior:** `/api/v1/portals/select/` and `/api/v1/portals/vendors/select/` store `request.session["clickbuy_portal_context"] = {"portal": ..., "vendor_public_id": ...}`. `resolve_vendor_context(request)` and `IsVendorMemberWithPermission` read this session key, verify any optional `X-Vendor-ID` header matches it, and revalidate live `VendorMembership.status == ACTIVE` and `Vendor.status == APPROVED` against PostgreSQL. Meanwhile, `/api/v1/admin/vendor-applications/*` checks `HasPlatformPermission` independently of `clickbuy_portal_context`.
   - **Multi-Tab Hazard:** Because all tabs in a browser share one `sessionid` cookie, mutating one global `clickbuy_portal_context` dict in Tab B (e.g., switching from Vendor to Customer, switching Vendor `V1` -> `V2`, or clearing context) immediately changes what Tab A sees on its next request—causing Tab A's `/vendor` API calls to fail with HTTP 403 or mismatch `X-Vendor-ID`.
   - **Live State & Session Expiry:** Because `resolve_vendor_context()` and `HasPlatformPermission` query PostgreSQL on every request, session expiry returns HTTP 401/403, vendor suspension (`VendorStatus.SUSPENDED`) or membership suspension (`MembershipStatus.SUSPENDED`) clears stale context (`clear_portal_session`) and immediately denies access, and RBAC permission changes take effect immediately without requiring re-login.
   - **Approved Request-Scoped Vendor Authorization (`R-08`):** Preserve shared `sessionid` authentication, evaluate customer APIs (`/api/v1/me/*`, `/cart/*`, `/orders/*`) and platform admin APIs (`/api/v1/admin/*`) strictly from active user identity + scoped RBAC (never failing because another tab used `/vendor`), and authorize `/api/v1/vendor/*` endpoints using **request-scoped vendor context** (`X-Vendor-ID` header or URL path `/api/v1/vendors/{vendor_public_id}/...` validated live via `get_active_vendor_membership()`, with safe fallback to `PORTAL_SESSION_KEY` when absent). Keep `/api/v1/portals/*` for capability discovery and optional UI default preference rather than a cross-tab lock.

---

## 2. Database Design & ER Diagram

### 2.1 Core vs. Deferred Entities

| Tier | Entities | Notes |
|---|---|---|
| **Core (Phase 1–3)** | `User`, `Role`, `Permission`, `UserRole`, `UserPreference`, `CustomerProfile`, `Address`, `Vendor`, `VendorApplication`, `VendorApplicationDocument`, `VendorApplicationHistory`, `VendorShippingProfile`, `VendorMembership`, `Category`, `Brand`, `CategoryAttribute`, `AttributeOption`, `Product`, `ProductVariant`, `VendorOffer`, `Inventory`, `StockMovement`, `ProductMedia`, `HomepageSection`, `Notification`, `AuditLog` | RBAC, vendor isolation, onboarding applications/docs/history, shipping profiles, hierarchical categories, brands, dynamic attributes, common product/variant vs. vendor offer/inventory separation, homepage config, notifications. |
| **Core (Engineering Phase 2 — Catalogue)** | `Category`, `Brand`, `CategoryAttribute`, `AttributeOption`, `Product`, `ProductVariant`, `VendorOffer`, `Inventory`, `StockMovement`, `ProductMedia` | Detailed design in [`docs/CATALOGUE_ARCHITECTURE.md`](CATALOGUE_ARCHITECTURE.md). Storage (`R-03`), canonical governance (`R-07`), and moderation (`P-04`) await approval before implementation. |
| **Core (Engineering Phase 3–4)** | `Cart`, `CartItem`, `Order`, `VendorOrder`, `OrderItem`, `OrderStatusHistory`, `PaymentAttempt`, `Shipment`, `ShipmentEvent` | Guest session + authenticated cart merge (`D-23`), authenticated checkout (`D-05`), parent/sub-order split, simulated payment retries, vendor tracking. |
| **Phase 5+ / Policy-Gated** | `ReturnRequest`, `ReturnItem`, `RefundRecord` | Schema designed now; business rules gated on Pending Decision `P-05`. |
| **Future Extensions (Deferred)** | `VendorStorefrontConfig`, `PaymentGatewayWebhook`, `VendorLedgerEntry`, `VendorPayout`, `ShippingRateRule` | Excluded from initial migrations until storefront/payment/settlement phases. |

### 2.2 Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    User ||--o| CustomerProfile : has
    User ||--o| UserPreference : sets
    User ||--o{ Address : owns
    User ||--o{ UserRole : assigned
    Role ||--o{ UserRole : grants
    Role }o--o{ Permission : includes
    User ||--o{ VendorMembership : belongs_to
    Vendor ||--o{ VendorMembership : has
    Role ||--o{ VendorMembership : scopes
    Vendor ||--o| VendorShippingProfile : configures
    Vendor ||--o{ VendorApplication : approved_for
    User ||--o{ VendorApplication : submits
    VendorApplication ||--o{ VendorApplicationDocument : attaches
    VendorApplication ||--o{ VendorApplicationHistory : records

    Category ||--o{ Category : parent_of
    Category ||--o{ CategoryAttribute : defines
    CategoryAttribute ||--o{ AttributeOption : allows
    Category ||--o{ Product : classifies
    Brand ||--o{ Product : brands

    Product ||--o{ ProductVariant : defines
    ProductVariant ||--o{ VendorOffer : offered_by
    Vendor ||--o{ VendorOffer : owns
    VendorOffer ||--|| Inventory : tracks
    Inventory ||--o{ StockMovement : logs
    Product ||--o{ ProductMedia : has
    ProductVariant ||--o{ ProductMedia : overrides

    User |o--o| Cart : owns_auth
    Cart ||--o{ CartItem : contains
    VendorOffer ||--o{ CartItem : referenced_in

    User ||--o{ Order : places
    Order ||--o{ VendorOrder : splits_into
    Order ||--o{ OrderStatusHistory : logs
    Vendor ||--o{ VendorOrder : fulfills
    VendorOrder ||--o{ OrderItem : contains
    VendorOrder ||--o{ OrderStatusHistory : logs
    VendorOffer ||--o{ OrderItem : snapshots
    Order ||--o{ PaymentAttempt : attempts

    VendorOrder ||--o{ Shipment : dispatches
    Shipment ||--o{ ShipmentEvent : records

    VendorOrder ||--o{ ReturnRequest : receives
    ReturnRequest ||--o{ ReturnItem : includes
    OrderItem ||--o{ ReturnItem : references
    ReturnRequest ||--o{ RefundRecord : triggers

    User ||--o{ Notification : receives
    User ||--o{ AuditLog : performs
```

### 2.3 Key Schema Design Rules (Satisfying All 8 Data Requirements)

1. **Common Product & Variant vs. Vendor Offer (PRD 8.4 & [`docs/CATALOGUE_ARCHITECTURE.md`](CATALOGUE_ARCHITECTURE.md)):** `Product` holds canonical identity (`category_id`, `brand_id`, localized `title`, `slug`, `description`, `specifications`, `ProductMedia`) and canonical `ProductVariant` definitions (at least one default variant per product). `VendorOffer` (`vendor_id`, `product_variant_id`, `vendor_sku`, `price`, `status`, `handling_time_days`) represents each vendor's listing of a variant so multiple vendors can sell the exact same product/variant with distinct SKUs, prices, and stock. *(Canonical creation/merge `R-07`, attribute storage `R-03`, and moderation `P-04` remain Proposed/Pending until approved.)*
2. **Specifications vs. Variants:** `CategoryAttribute` flags `is_specification` (informational, stored on `Product.specifications`) vs. `is_variant_axis` (purchasable differentiators like Size/Color, stored on `ProductVariant.variant_attributes`).
3. **Dynamic Attributes & Inheritance (No Hardcoded Category Columns):** `Category` maintains a materialized `path` (or ancestor lookup) for fast inheritance; `CategoryAttribute` stores `code`, `data_type` (`text`, `number`, `boolean`, `select`, `multi_select`), `unit`, `validation_rules` JSONB, `labels` JSONB, `is_required`, `is_searchable`, `is_filterable`, `is_displayable`, `is_variant_axis`, `inherit_to_children`, and `display_order`.
4. **Key Constraints & Indexes:**
   - RBAC: unique `(user_id, role_id)` on `UserRole` and unique `(user_id, vendor_id)` on `VendorMembership`; `Role.scope` (`platform` vs. `vendor` vs. `customer`).
   - Catalogue: unique `(category_id, code)` on `CategoryAttribute`; unique `(attribute_id, value)` on `AttributeOption`; unique `(vendor_id, product_variant_id)` and `(vendor_id, vendor_sku)` on `VendorOffer`.
   - Discovery & Search: PostgreSQL **GIN indexes** on `Product.specifications` and `ProductVariant.variant_attributes` JSONB, `pg_trgm` / full-text `SearchVector` GIN index on `Product` searchable text, and B-tree indexes on `Product(category_id, status)` and `VendorOffer(status, price)`.
5. **Explicit Vendor Ownership:** `VendorOffer`, `VendorShippingProfile`, `VendorOrder`, `Shipment`, and `StockMovement` enforce `vendor_id` scoping.
6. **Transaction-Safe Inventory Reservation & Alerts:** `Inventory` (1:1 with `VendorOffer`) tracks `quantity_on_hand`, `quantity_reserved`, and `low_stock_threshold` (`CheckConstraint: quantity_on_hand >= 0`, `quantity_reserved >= 0`, `quantity_reserved <= quantity_on_hand`). Checkout locks `Inventory` rows in deterministic PK order (`order_by("id")` + `select_for_update()`) inside `@transaction.atomic` to prevent overselling and deadlocks, logs immutable `StockMovement` rows (`reserve`, `release`, `commit`, `restock`, `adjustment`), and triggers a Celery low-stock alert (`Notification`) when available stock drops to or below `low_stock_threshold`.
7. **Guest Session Cart, Merge on Login/Register & Multi-Vendor Checkout (`D-23`, `D-05`):**
   - `Cart` supports either an authenticated `user_id` (`status='active'`, partial unique on `user_id`) OR an anonymous backend-managed `guest_token` / `session_key` (`status='active'`, partial unique on `guest_token`)—never relying solely on browser `localStorage`.
   - Upon customer login or registration, `@transaction.atomic` runs an **idempotent guest-cart merge**: locks both guest and user carts (`select_for_update`), skips or flags unavailable/suspended vendor offers, re-fetches live `VendorOffer.price` and `Inventory` availability, combines quantities for matching `vendor_offer_id` lines capped safely to available stock (recording any adjustments/warnings in response metadata), and marks the guest cart `merged` so replay cannot duplicate items.
   - `POST /api/v1/checkout/` strictly enforces `IsAuthenticated` + `IsCustomerUser` (no guest checkout), revalidates prices/stock, locks `Inventory` rows, creates one parent `Order` and per-vendor `VendorOrder`s (`OrderItem` snapshots), and logs `OrderStatusHistory` + cancellation/release metadata.
8. **Simulated Payments, Returns, Notifications & Audit:**
   - `PaymentAttempt`: `order_id`, `adapter`, `amount`, `currency`, `status` (`initiated`, `pending`, `succeeded`, `failed`, `cancelled`), `transaction_reference`, `failure_reason`, `idempotency_key` (unique), `external_reference` (partial unique when non-null, for duplicate-callback safety). **Zero card PAN/CVV fields.**
   - `ReturnRequest` / `ReturnItem` / `RefundRecord`: linked to `VendorOrder` / `OrderItem` for permitted vendor/admin return workflows (`P-05`).
   - `Notification` & `AuditLog`: Celery-backed customer/vendor notifications (`order_placed`, `shipment_updated`, `low_stock`) and immutable `AuditLog` (`actor_id`, `action`, `target_type`, `target_id`, `changes` JSONB, `ip_address`, `created_at`).

---

## 3. Initial API Contracts (`/api/v1/`)

### 3.1 Cross-Cutting API Conventions
- **Content-Type:** `application/json` (`multipart/form-data` for validated media/document uploads).
- **Headers:** `Accept-Language` (i18n fallback), `X-Currency` (optional display context if multi-currency approved).
- **Pagination & Throttling:** Standard DRF envelope `{ "count", "next", "previous", "results": [...] }`; DRF rate limiting (throttling) backed by Valkey/Redis on auth, checkout, and payment retry endpoints.
- **Standard Error Envelope:**
  ```json
  {
    "error": {
      "code": "validation_error",
      "message": "Human-readable summary",
      "details": { "field_name": ["Specific error message"] }
    }
  }
  ```

### 3.2 Endpoint Specification by Domain

#### 1. Authentication & Identity
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/auth/csrf/` | Issue CSRF cookie for SPA clients | Public |
| `POST` | `/api/v1/auth/register/` | Register customer account, profile & `registered_customer` role | Public |
| `POST` | `/api/v1/auth/login/` | Authenticate with email + password (Django session) | Public |
| `POST` | `/api/v1/auth/logout/` | End authenticated session (CSRF-protected) | Authenticated |
| `GET` | `/api/v1/auth/me/` | Return safe customer profile, verification status & customer roles | Authenticated |
| `POST` | `/api/v1/auth/email/verification/send/` | Send or resend time-limited verification token | Public / Authenticated |
| `POST` | `/api/v1/auth/email/verification/confirm/` | Confirm single-use email verification token (`uid`, `token`) | Public |
| `POST` | `/api/v1/auth/password/forgot/` | Send password reset email without account enumeration | Public |
| `POST` | `/api/v1/auth/password/reset/` | Reset password using `uid`, `token`, `new_password` | Public |

#### 1b. Portal Context & Vendor Switching (`/api/v1/portals/`)
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/portals/` | Discover portals (`customer`, `vendor`, `admin`) entitled to user | Authenticated |
| `POST` | `/api/v1/portals/select/` | Select and store validated portal/vendor context in session | Authenticated |
| `GET` | `/api/v1/portals/current/` | Return live-revalidated active portal context (clears stale context) | Authenticated |
| `POST` | `/api/v1/portals/clear/` | Clear active portal context from session | Authenticated |
| `GET` | `/api/v1/portals/vendors/` | List approved active vendors and roles for user | Authenticated |
| `POST` | `/api/v1/portals/vendors/select/` | Select or switch active vendor context (`vendor_public_id`) | Authenticated |

#### 2. Customer Accounts, Preferences & Addresses
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET/PATCH` | `/api/v1/me/profile/` | View/update customer profile | Customer (Owner) |
| `GET/PATCH` | `/api/v1/me/preferences/` | View/persist `language`, `currency`, `country`, `time_zone`, `tax_jurisdiction` | Authenticated (Owner) |
| `GET` | `/api/v1/i18n/config/` | Supported languages, currencies, countries, time zones | Public |
| `GET/POST` | `/api/v1/me/addresses/` | List or create customer addresses | Authenticated (Owner) |
| `GET/PATCH/DELETE` | `/api/v1/me/addresses/{id}/` | Manage specific address (`user == request.user`) | Authenticated (Owner) |

#### 3. Vendor Registration & Onboarding
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `POST/GET` | `/api/v1/vendors/applications/` | Create draft application or list own applications | Authenticated |
| `GET/PATCH` | `/api/v1/vendors/applications/{uuid}/` | Retrieve or update `DRAFT`/`INFO_REQUESTED` application | Applicant (Owner) |
| `POST` | `/api/v1/vendors/applications/{uuid}/submit/` | Submit completed application (verified email required) | Applicant (Owner) |
| `POST/GET` | `/api/v1/vendors/applications/{uuid}/documents/` | Upload validated private document or list metadata | Applicant (Owner) |
| `DELETE` | `/api/v1/vendors/applications/{uuid}/documents/{doc_uuid}/` | Delete unreviewed draft document | Applicant (Owner) |
| `GET` | `/api/v1/vendors/applications/{uuid}/documents/{doc_uuid}/download/` | Download private document | Applicant (Owner) |

#### 4. Vendor Management (`/api/v1/vendors/{vendor_uuid}/` & legacy `/api/v1/vendor/`)
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET/PATCH` | `/api/v1/vendors/{vendor_uuid}/profile/` | Retrieve or update permitted vendor business info (`approval_info` & `shipping_profile` read-only) | Vendor RBAC (`vendor.profile.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/status/` | Retrieve operational status, approval metadata & vendor lifecycle audit history | Vendor RBAC (`vendor.profile.manage`) |
| `GET/POST` | `/api/v1/vendors/{vendor_uuid}/members/` | List, invite (`invited`), or associate active vendor staff members (`?status=`, `?role_code=`) | Vendor RBAC (`vendor.members.manage`) |
| `GET/PATCH/DELETE` | `/api/v1/vendors/{vendor_uuid}/members/{membership_uuid}/` | Retrieve, update role/status (`active`/`suspended`), or remove member (protects last `vendor_owner`) | Vendor RBAC (`vendor.members.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/members/history/` | Query immutable membership audit events scoped to vendor | Vendor RBAC (`vendor.members.manage`) |
| `GET` | `/api/v1/vendors/invitations/` | List pending `invited` vendor staff memberships for the authenticated user | Authenticated (Recipient) |
| `POST` | `/api/v1/vendors/invitations/{membership_uuid}/accept/` | Accept a pending vendor staff invitation (intended user only) | Authenticated (Recipient) |
| `POST` | `/api/v1/vendors/invitations/{membership_uuid}/decline/` | Decline a pending vendor staff invitation (intended user only) | Authenticated (Recipient) |
| `GET` | `/api/v1/admin/vendors/{vendor_uuid}/history/` | Admin view of vendor operational status & lifecycle audit history | Admin RBAC (`platform.vendors.review`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/reports/summary/` | Vendor dashboard operational & financial summary (gross/refund/net sales, counts, inventory health) | Vendor RBAC (`vendor.finance.view`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/reports/sales/` | Date-filtered sales analytics (`daily`/`weekly`/`monthly`, `?start_date=`, `?end_date=`) | Vendor RBAC (`vendor.finance.view`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/reports/orders/` | Order & fulfillment status distributions and recent vendor sub-orders | Vendor RBAC (`vendor.orders.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/reports/products/` | Best-selling offer/SKU units & snapshot revenue analytics | Vendor RBAC (`vendor.products.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/reports/finance/` | Payment status breakdown, refund totals & net sales summary (non-commission) | Vendor RBAC (`vendor.finance.view`) |
| `GET` | `/api/v1/vendor/reports/summary/` | Legacy portal-context vendor dashboard summary (backwards-compatible) | Vendor RBAC (`vendor.finance.view`) |

#### 5. Categories & Attributes
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/categories/` | Hierarchical category tree (localized) | Public |
| `GET` | `/api/v1/categories/{slug}/attributes/` | Resolved inherited attributes (specs, filters, variant axes, options, validation) | Public |

*Sample `GET /categories/{slug}/attributes/` response item:*
```json
{
  "code": "ram_gb",
  "label": "RAM",
  "data_type": "select",
  "unit": "GB",
  "is_required": true,
  "is_filterable": true,
  "is_displayable": true,
  "is_variant_axis": true,
  "options": [{"value": "8", "label": "8 GB"}, {"value": "16", "label": "16 GB"}]
}
```

#### 6. Products, Offers & Variants (`/api/v1/vendors/{vendor_uuid}/`)
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/vendors/{vendor_uuid}/products/search/` | Search existing approved canonical products before proposing duplicates | Vendor RBAC (`vendor.products.manage`) |
| `GET/POST` | `/api/v1/vendors/{vendor_uuid}/products/` | List vendor proposals or create new `DRAFT` canonical proposal | Vendor RBAC (`vendor.products.manage`) |
| `GET/PATCH` | `/api/v1/vendors/{vendor_uuid}/products/{product_uuid}/` | Retrieve or edit `DRAFT`/`CHANGES_REQUESTED` proposal | Vendor RBAC (`vendor.products.manage`) |
| `POST` | `/api/v1/vendors/{vendor_uuid}/products/{product_uuid}/submit/` | Submit or resubmit proposal with optional `response_note` for moderation | Vendor RBAC (`vendor.products.manage`) |
| `GET/POST` | `/api/v1/vendors/{vendor_uuid}/products/{product_uuid}/variants/` | List or add canonical variants on editable proposal | Vendor RBAC (`vendor.products.manage`) |
| `PATCH/DELETE` | `/api/v1/vendors/{vendor_uuid}/products/{product_uuid}/variants/{variant_uuid}/` | Update or remove variant on editable proposal | Vendor RBAC (`vendor.products.manage`) |
| `GET/POST` | `/api/v1/vendors/{vendor_uuid}/products/{product_uuid}/media/` | List or upload validated product/variant images on editable proposal | Vendor RBAC (`vendor.products.manage`) |
| `GET/PATCH/DELETE` | `/api/v1/vendors/{vendor_uuid}/products/{product_uuid}/media/{media_uuid}/` | Retrieve, update metadata, or delete proposal media | Vendor RBAC (`vendor.products.manage`) |
| `GET/POST` | `/api/v1/vendors/{vendor_uuid}/offers/` | Search/filter/sort (`?q=`, `?category=`, `?brand=`, `?in_stock=`, `?sort=`) or create offer on approved variant | Vendor RBAC (`vendor.products.manage`) |
| `GET/PATCH/DELETE` | `/api/v1/vendors/{vendor_uuid}/offers/{offer_uuid}/` | Retrieve, update pricing/SKU/status, or archive vendor offer | Vendor RBAC (`vendor.products.manage`) |

#### 7. Inventory (`/api/v1/vendors/{vendor_uuid}/`)
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/vendors/{vendor_uuid}/inventory/` | Search, filter (`?q=`, `?product=`, `?low_stock=`, `?out_of_stock=`, `?in_stock=`) & sort inventory | Vendor RBAC (`vendor.inventory.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/inventory/overview/` | Aggregate inventory totals & in-stock/low-stock/out-of-stock counts | Vendor RBAC (`vendor.inventory.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/inventory/low-stock/` | List inventory at or below `low_stock_threshold` | Vendor RBAC (`vendor.inventory.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/inventory/out-of-stock/` | List inventory with zero sellable stock | Vendor RBAC (`vendor.inventory.manage`) |
| `GET/PATCH` | `/api/v1/vendors/{vendor_uuid}/inventory/{offer_uuid}/` | Retrieve single inventory detail or update `low_stock_threshold` | Vendor RBAC (`vendor.inventory.manage`) |
| `POST` | `/api/v1/vendors/{vendor_uuid}/inventory/{offer_uuid}/adjust/` | Atomic `restock`/`adjustment`/`set_on_hand` (`select_for_update`), immutable `StockMovement` & deduplicated low-stock alerts | Vendor RBAC (`vendor.inventory.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/inventory/{offer_uuid}/movements/` | Audit history of stock movements for one offer | Vendor RBAC (`vendor.inventory.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/stock-movements/` | Vendor-wide movement ledger (`?offer=`, `?product=`, `?movement_type=`, `?created_after=`) | Vendor RBAC (`vendor.inventory.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/stock-movements/{movement_uuid}/` | Single immutable `StockMovement` detail (`quantity_before_on_hand`) | Vendor RBAC (`vendor.inventory.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/notifications/` | Low-stock & moderation notifications scoped to vendor member | Vendor Member (Scoped) |

#### 8. Product Discovery, Search & Filters
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/homepage/` | Configured marketplace homepage & featured sections | Public |
| `GET` | `/api/v1/products/` | Search & filter (`?q=`, `?category=`, `?brand=`, `?attr.<code>=`, `?min_price=`, `?max_price=`, `?sort=`) | Public |
| `GET` | `/api/v1/products/{slug}/` | Common product details, localized specs, active `VendorOffer`s, variants, stock & delivery estimates | Public |

#### 9. Cart & Checkout
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/cart/` | Retrieve guest-session or customer cart grouped by vendor with live stock/price revalidation | Public (Session) / Authenticated |
| `POST` | `/api/v1/cart/items/` | Add vendor offer (`vendor_offer_public_id`, `quantity`) to guest or customer cart | Public (Session) / Authenticated |
| `PATCH/DELETE` | `/api/v1/cart/items/{item_uuid}/` | Update quantity or remove line in owning guest/customer cart | Owner (Session / User) |
| `POST` | `/api/v1/cart/validate/` | Revalidate offer availability, live prices, stock & order bounds | Public (Session) / Authenticated |
| `POST` | `/api/v1/cart/merge/` | Explicit idempotent guest-to-customer merge fallback (also triggered automatically on login/register) | Authenticated (`IsCustomerUser`) |
| `POST` | `/api/v1/checkout/validate/` | Authoritative delivery address, cart, stock & multi-vendor totals preview | Authenticated (`IsCustomerUser`) |
| `POST` | `/api/v1/checkout/` | Idempotent checkout (`Idempotency-Key`): lock cart, reserve stock (`select_for_update`), simulate payment, persist `CheckoutSubmission` & hand off `ParentOrderContract` to Phase 4 (**No guest checkout**) | Authenticated (`IsCustomerUser`) |

*Sample `POST /checkout/` request & response:*
```json
// Request
{ "shipping_address_id": 12, "payment_method": "simulated_card", "simulate_outcome": "succeed" }
// Response (201)
{
  "order_number": "CB-2026-000142",
  "status": "confirmed",
  "currency": "USD",
  "total_amount": "149.98",
  "payment_attempt": { "status": "succeeded", "transaction_reference": "SIM-9F3A1C" },
  "vendor_orders": [{ "id": 45, "vendor_slug": "acme-tech", "status": "confirmed", "subtotal": "149.98" }]
}
```

#### 10. Orders & Sub-Orders
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/orders/` | List customer's parent orders (`?status=`) | Customer (`customer.orders.view`) |
| `GET` | `/api/v1/orders/{order_uuid}/` | Order detail with nested `vendor_orders`, items, shipments, status history, payments, refunds | Customer (`customer.orders.view`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/orders/` | List vendor's `VendorOrder` sub-orders (`?status=`) | Vendor RBAC (`vendor.orders.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/orders/{vendor_order_uuid}/` | Retrieve vendor sub-order detail | Vendor RBAC (`vendor.orders.manage`) |
| `POST` | `/api/v1/vendors/{vendor_uuid}/orders/{vendor_order_uuid}/transition/` | Advance fulfillment status (`processing`, `packed`) | Vendor RBAC (`vendor.orders.manage`) |

#### 11. Payments (Simulated)
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `POST` | `/api/v1/orders/{order_uuid}/payments/retry/` | Idempotently create simulated `PaymentAttempt` (`idempotency_key`, test outcome) | Customer (`customer.cart.manage`) |

#### 12. Shipping & Tracking
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET/PUT/PATCH` | `/api/v1/vendors/{vendor_uuid}/shipping-profile/` | Manage vendor dispatch origin, prep time & estimated delivery bounds | Vendor RBAC (`vendor.profile.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/shipments/` | Filter (`?carrier_name=`, `?tracking_number=`, `?q=`, `?status=`, `?vendor_order=`) & list vendor shipments | Vendor RBAC (`vendor.orders.manage`) |
| `POST` | `/api/v1/vendors/{vendor_uuid}/orders/{vendor_order_uuid}/shipments/` | Create shipment, commit reserved inventory & mark sub-order `shipped` | Vendor RBAC (`vendor.orders.manage`) |
| `GET/PATCH` | `/api/v1/vendors/{vendor_uuid}/shipments/{shipment_uuid}/` | Retrieve shipment timeline or update non-terminal tracking metadata | Vendor RBAC (`vendor.orders.manage`) |
| `GET/POST` | `/api/v1/vendors/{vendor_uuid}/shipments/{shipment_uuid}/events/` | List chronological tracking events or append monotonic `ShipmentEvent` milestone | Vendor RBAC (`vendor.orders.manage`) |
| `GET` | `/api/v1/orders/{order_uuid}/shipments/` | Customer view of shipments and tracking timeline across sub-orders | Customer (`customer.orders.view`) |

#### 13. Cancellations, Returns & Simulated Refunds
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `POST` | `/api/v1/orders/{order_uuid}/cancel/` | Customer full-order pre-dispatch cancellation releasing reserved stock | Customer (`customer.orders.view`) |
| `POST` | `/api/v1/orders/sub-orders/{vendor_order_uuid}/cancel/` | Customer single sub-order pre-dispatch cancellation | Customer (`customer.orders.view`) |
| `POST` | `/api/v1/vendors/{vendor_uuid}/orders/{vendor_order_uuid}/cancel/` | Vendor pre-dispatch sub-order cancellation | Vendor RBAC (`vendor.orders.manage`) |
| `POST` | `/api/v1/orders/sub-orders/{vendor_order_uuid}/returns/` | Customer submit partial/full `ReturnRequest` for delivered sub-order | Customer (`customer.orders.view`) |
| `GET` | `/api/v1/returns/` | List customer return requests (`?status=`) | Customer (`customer.orders.view`) |
| `GET` | `/api/v1/returns/{return_uuid}/` | Retrieve customer return request detail & status history | Customer (`customer.orders.view`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/returns/` | List vendor return requests (`?status=`) | Vendor RBAC (`vendor.returns.manage`) |
| `GET` | `/api/v1/vendors/{vendor_uuid}/returns/{return_uuid}/` | Retrieve vendor return request detail | Vendor RBAC (`vendor.returns.manage`) |
| `POST` | `/api/v1/vendors/{vendor_uuid}/returns/{return_uuid}/decision/` | Approve or reject customer return request | Vendor RBAC (`vendor.returns.manage`) |
| `POST` | `/api/v1/vendors/{vendor_uuid}/returns/{return_uuid}/receive/` | Mark approved return received and restock inventory (`restock_on_receive`) | Vendor RBAC (`vendor.returns.manage`) |

#### 14. Administration (`/api/v1/admin/` + Django Admin)
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/admin/dashboard/` | Domain-scoped platform admin KPI overview (filters `customers`/`vendors`/`catalogue`/`orders`/`sales` by held RBAC permissions; `?start_date=`, `?end_date=`) | Admin RBAC (domain-scoped `platform.*`) |
| `GET` | `/api/v1/admin/customers/` | List customer accounts (`?q=`, `?is_active=`, `?is_email_verified=`) | Admin RBAC (`platform.customers.view`) |
| `GET` | `/api/v1/admin/customers/{user_uuid}/` | Retrieve safe customer detail, addresses, roles & order summary | Admin RBAC (`platform.customers.view`) |
| `POST` | `/api/v1/admin/customers/{user_uuid}/suspend/` | Suspend customer account with required reason & `AuditLog` entry (protects self & active super admins) | Admin RBAC (`platform.customers.manage`) |
| `POST` | `/api/v1/admin/customers/{user_uuid}/reactivate/` | Reactivate customer account with `AuditLog` entry | Admin RBAC (`platform.customers.manage`) |
| `GET/POST` | `/api/v1/admin/users/{user_uuid}/roles/` | List or assign platform-scoped `UserRole` (`role_code`/`role_public_id`; rejects vendor-scoped roles) | Admin RBAC (`platform.rbac.manage`) |
| `DELETE` | `/api/v1/admin/users/{user_uuid}/roles/{role_uuid}/` | Revoke platform-scoped `UserRole` (blocks self-demotion & removing last `super_administrator`) | Admin RBAC (`platform.rbac.manage`) |
| `GET` | `/api/v1/admin/orders/` | List all parent & vendor sub-orders (`?status=`, `?payment_status=`, `?q=`, `?created_after=`, `?created_before=`) | Admin RBAC (`platform.orders.view`) |
| `GET` | `/api/v1/admin/orders/{order_uuid}/` | Retrieve full order detail for platform admin monitoring | Admin RBAC (`platform.orders.view`) |
| `POST` | `/api/v1/admin/orders/sub-orders/{vendor_order_uuid}/cancel/` | Platform-admin pre-dispatch sub-order cancellation override | Admin RBAC (`platform.orders.manage`) |
| `GET` | `/api/v1/admin/shipments/` | Monitor vendor shipments (`?status=`, `?vendor_public_id=`, `?order_number=`, `?carrier_name=`, `?tracking_number=`) | Admin RBAC (`platform.orders.view`) |
| `GET` | `/api/v1/admin/returns/` | List all customer return requests across vendors | Admin RBAC (`platform.orders.view`) |
| `GET` | `/api/v1/admin/returns/{return_uuid}/` | Retrieve single return request for admin oversight | Admin RBAC (`platform.orders.view`) |
| `POST` | `/api/v1/admin/returns/{return_uuid}/decision/` | Admin return approval/rejection override | Admin RBAC (`platform.orders.manage`) |
| `GET` | `/api/v1/admin/refunds/` | List simulated `RefundRecord` history | Admin RBAC (`platform.finance.view`) |
| `POST` | `/api/v1/admin/orders/sub-orders/{vendor_order_uuid}/refunds/` | Issue idempotent simulated full or partial refund | Admin RBAC (`platform.orders.manage`) |
| `GET` | `/api/v1/admin/vendors/` | List approved/suspended marketplace vendors (`?status=`, `?q=`) | Admin RBAC (`platform.vendors.review`) |
| `GET` | `/api/v1/admin/vendors/{vendor_uuid}/members/` | List vendor memberships & roles for administrative oversight | Admin RBAC (`platform.vendors.review`) |
| `GET` | `/api/v1/admin/vendor-applications/` | List onboarding applications (`?status=`) | Admin RBAC (`platform.vendors.review`) |
| `GET` | `/api/v1/admin/vendor-applications/{uuid}/` | Retrieve full application, docs & history | Admin RBAC (`platform.vendors.review`) |
| `POST` | `/api/v1/admin/vendor-applications/{uuid}/review/` | Move `SUBMITTED` -> `UNDER_REVIEW` | Admin RBAC (`platform.vendors.review`) |
| `POST` | `/api/v1/admin/vendor-applications/{uuid}/request-information/` | Request additional details (`INFO_REQUESTED`) | Admin RBAC (`platform.vendors.review`) |
| `POST` | `/api/v1/admin/vendor-applications/{uuid}/approve/` | Idempotent approval creating `Vendor` + `vendor_owner` | Admin RBAC (`platform.vendors.review`) |
| `POST` | `/api/v1/admin/vendor-applications/{uuid}/reject/` | Reject with required reason preserving history | Admin RBAC (`platform.vendors.review`) |
| `GET` | `/api/v1/admin/vendor-applications/{uuid}/documents/{doc_uuid}/download/` | Authorized private document download | Admin RBAC (`platform.vendors.review`) |
| `CRUD` | `/api/v1/admin/categories/`, `/brands/`, `/attributes/` | Manage category hierarchy, brands & attribute schemas | Admin RBAC |
| `POST` | `/api/v1/admin/products/{id}/moderate/` | Approve/reject/merge canonical products & offers | Admin RBAC |
| `CRUD` | `/api/v1/admin/homepage-sections/` | Configure marketplace homepage content & featured sections | Admin RBAC |
| `CRUD` | `/api/v1/admin/roles/` | Configure RBAC roles and permissions | Admin RBAC (`platform.rbac.manage`) |
| `GET` | `/api/v1/admin/settings/` | Retrieve baseline marketplace & unresolved `P-*` policy configuration | Admin RBAC (`platform.settings.manage`) |
| `GET` | `/api/v1/admin/audit-logs/` | Query immutable `AuditLog` entries (`?action=`, `?actor_email=`, `?target_type=`, `?q=`, `?created_after=`, `?created_before=`) | Admin RBAC (`platform.audit.view`) |
| `GET` | `/api/v1/health/` | Health/readiness check (PostgreSQL + Redis/Valkey) | Public |

---

## 4. Repository Structure & Development Conventions

```text
ClickBuy/
├── AGENTS.md                 # Persistent rules & constraints
├── PROJECT_CONTEXT.md        # Product scope & stack summary
├── PROJECT_STATUS.md         # Current phase, blockers & next task
├── DECISION_LOG.md           # Approved, proposed & pending decisions
├── backend/
│   ├── config/               # Django settings (base, local, prod), urls, wsgi/asgi, celery.py
│   ├── apps/                 # accounts, vendors, catalog, cart, orders, shipping
│   ├── common/               # Base models, permissions, exceptions, pagination, audit, i18n
│   ├── requirements/         # base.txt, dev.txt, prod.txt (pinned)
│   └── tests/                # Cross-app integration tests
├── frontend/
│   └── src/
│       ├── app/              # Next.js App Router pages/layouts (.js / .jsx)
│       ├── components/       # Reusable accessible UI primitives (.jsx)
│       ├── features/         # Feature modules (catalog, cart, checkout, vendor, account)
│       ├── lib/              # Centralized API client & i18n/format helpers (.js)
│       └── styles/           # Global CSS / CSS Modules
├── deploy/                   # Deferred Linux Dockerfiles & K8s manifests (Phase 6)
├── docs/
│   ├── PRD.md                    # Authoritative product requirements (v1.6)
│   ├── SYSTEM_DESIGN.md          # Technical design (this file)
│   ├── CATALOGUE_ARCHITECTURE.md # Phase 2 catalogue ER, constraints & API design
│   └── coding-standards/         # django.md & javascript.md reference standards
```

### Key Coding & Workflow Conventions
- **Django App Structure:** `models.py` (schema + DB constraints), `services.py` (atomic mutations), `selectors.py` (optimized ORM queries with `select_related`/`prefetch_related`), `serializers.py` (explicit `fields`, never `"__all__"`), `views.py` (thin), `permissions.py`, `tasks.py` (Celery), `tests/`.
- **API Responses & Errors:** Uniform error envelope via custom DRF exception handler; explicit `permission_classes` on every view; default permission `IsAuthenticated`.
- **Frontend JS/JSX Only:** `.jsx` for JSX components, `.js` for plain logic/API services; zero `.ts`/`.tsx`/`tsconfig.json`; all HTTP calls routed through `frontend/src/lib/`; explicit loading, empty, and error states; accessible semantic HTML.
- **Configuration & Secrets:** All secrets via environment variables; commit `.env.example` templates only; `.env*`, `.venv/`, `dump.rdb`, `*.sqlite3`, and media uploads remain gitignored.
- **Migrations & Testing:** Forward-only committed Django migrations; tests run against PostgreSQL (never SQLite) with mandatory tests for permissions, vendor isolation, inventory concurrency, and order/payment transitions.
- **Git Workflow:** Feature/phase branches off `main` (`feat/<domain>-<summary>`, `fix/...`, `docs/...`) with concise imperative commits (`phase1: initialize django and nextjs skeletons`).

---

## 5. Local Development Environment Plan

### 5.1 Verified Host & Local Environment Status
| Component | Status on Host | Notes |
|---|---|---|
| **Python / `.venv`** | `Python 3.15.2` + `backend/.venv` | Active with pinned requirements (`Django 6.1.4`, `DRF 3.18.3`, `Celery 5.7.0`, `Pillow 13.0.0`, `ruff 0.17.7`). |
| **Node.js / Frontend** | `Node v22.23.1`, `npm 11.7.0` | Next.js `16.5.1` + React `19.2.0` JS/JSX foundation initialized & building cleanly. |
| **PostgreSQL** | `psql 18.3` (running on `:5432`) | Local `clickbuy` DB (owner `clickbuy`) provisioned and migrated (22 migrations applied). |
| **Redis / Valkey** | `Valkey v9.1.4` | Installed locally; currently stopped (`D-22` keeps it optional in `local.py` with `THROTTLE_FAIL_OPEN=True`). Start before Celery worker/throttle verification. |
| **Docker / kubectl** | Deferred to Phase 6 | Not needed for local native development (`R-06`). |

### 5.2 Standard Local Commands
1. **Backend:** `cd backend && source .venv/bin/activate && python manage.py runserver` (and `celery -A config worker -l info` once Valkey is running).
2. **Frontend:** `cd frontend && npm run dev` (`NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1` in `.env.local`).
3. **Secrets & Env:** Never commit `.env*`, dumps, `backend/.venv/`, or `backend/private_media/`; commit `.env.example` templates only.

---

## 6. Eventual Deployment Target Notes (Deferred to Phase 6+)

- **Linux & Kubernetes:** Stateless `clickbuy-backend` (Gunicorn) + `clickbuy-frontend` (`next start`) + Celery worker/beat `Deployment`s behind Kubernetes `Ingress` (`/api/*` -> backend, `/*` -> frontend), using slim non-root Linux container images and `ConfigMap`/`Secret` 12-factor config.
- **Database, Migrations & Probes:** Managed PostgreSQL preferred; run `migrate --noinput` via a pre-release Kubernetes `Job` (not concurrently per replica); expose `/api/v1/health/` for `readinessProbe`/`livenessProbe`; use S3-compatible object storage for vendor-uploaded media and `whitenoise`/CDN for static assets.
