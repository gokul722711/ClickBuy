# ClickBuy — System Design (`docs/SYSTEM_DESIGN.md`)

Authoritative technical design for **ClickBuy** Phase 0: system architecture, PostgreSQL data model & ER diagram, initial `/api/v1/` API contracts, repository conventions, and local development plan.

---

## 1. System Architecture

### 1.1 High-Level Topology (Modular Monolith)

```text
+-------------------------------------------------------------------+
|                   Client Browser (Desktop / Mobile)               |
+---------------------------------+---------------------------------+
                                  | HTTPS (Accept-Language, Auth)
                                  v
+-------------------------------------------------------------------+
|              Next.js Frontend (React, JS / JSX Only)              |
|     Central Marketplace UI  |  Vendor Portal  |  Account / Orders |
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
- **`cart`**: Unified customer `Cart` and `CartItem` referencing `VendorOffer` across multiple vendors.
- **`orders`**: Checkout orchestration, parent `Order`, per-vendor `VendorOrder`, `OrderStatusHistory`, immutable `OrderItem`, `PaymentAttempt` (simulated adapter with duplicate-callback safety), `ReturnRequest` / `ReturnItem` / `RefundRecord`.
- **`shipping`**: Vendor-managed `Shipment`, delivery estimate calculation inputs (customer PIN, vendor dispatch location, prep time, stock), and chronological `ShipmentEvent` tracking.
- **`common`**: Base timestamp/UUID helpers, DRF exception handler, centralized RBAC & portal context (`common.permissions`, `common.portals`, `PORTAL_SESSION_KEY`), rate-limiting helpers, upload validators, `HomepageSection`, `Notification`, `AuditLog`, i18n helpers.

### 1.3 Cross-App Boundaries & Async Workflows
- **In-process services/selectors:** Apps interact via `services.py` (mutations + `@transaction.atomic`), `selectors.py` (optimized reads), and `tasks.py` (Celery)—never arbitrary cross-app model writes.
- **Celery + Redis/Valkey:** Handles async notifications, account verification/password-reset emails, low-stock alerts, expired inventory reservation cleanup (`Beat`), and cache invalidation; Redis/Valkey also backs DRF rate limiting for sensitive endpoints.
- **Vendor Isolation:** Every `/vendor/` endpoint resolves the acting user's server-side portal session (`VendorMembership` role + RBAC permissions for `Vendor.public_id` UUID) via `resolve_vendor_context` / `IsVendorMemberWithPermission`, revalidates live DB status (`approved` vendor + `active` membership), and filters querysets by `vendor_id`—client-supplied vendor IDs are never trusted without authorization.
- **Internationalization (i18n):** Middleware/request context detects `Accept-Language`, falls back to platform default, applies persisted `UserPreference.language` for authenticated users, and keeps `language`, `currency`, `country`, `time_zone`, and `tax_jurisdiction` independent.
- **Future Phase 2 Storefront Readiness:** `Vendor.slug` and strict `VendorOffer` / `VendorOrder` scoping allow future `/stores/<slug>` branded storefronts to reuse the shared marketplace core without redesign.

---

## 2. Database Design & ER Diagram

### 2.1 Core vs. Deferred Entities

| Tier | Entities | Notes |
|---|---|---|
| **Core (Phase 1–3)** | `User`, `Role`, `Permission`, `UserRole`, `UserPreference`, `CustomerProfile`, `Address`, `Vendor`, `VendorApplication`, `VendorApplicationDocument`, `VendorApplicationHistory`, `VendorShippingProfile`, `VendorMembership`, `Category`, `Brand`, `CategoryAttribute`, `AttributeOption`, `Product`, `ProductVariant`, `VendorOffer`, `Inventory`, `StockMovement`, `ProductMedia`, `HomepageSection`, `Notification`, `AuditLog` | RBAC, vendor isolation, onboarding applications/docs/history, shipping profiles, hierarchical categories, brands, dynamic attributes, common product/variant vs. vendor offer/inventory separation, homepage config, notifications. |
| **Core (Phase 4–5)** | `Cart`, `CartItem`, `Order`, `VendorOrder`, `OrderItem`, `OrderStatusHistory`, `PaymentAttempt`, `Shipment`, `ShipmentEvent` | Unified multi-vendor checkout, parent/sub-order split, status history, simulated payment retries, vendor tracking. |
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

    User ||--o| Cart : owns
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

1. **Common Product & Variant vs. Vendor Offer (PRD 8.4 & 5.2):** `Product` holds canonical identity (`category_id`, `brand_id`, localized `title`, `slug`, `description`, `specifications` JSONB, `ProductMedia`) and owns canonical `ProductVariant` definitions (at least one default variant per product). `VendorOffer` (`vendor_id`, `product_variant_id`, `vendor_sku`, `price`, `status`, `handling_time_days`) represents each vendor's listing of a variant so multiple vendors can sell the exact same product/variant with distinct SKUs, prices, and stock. *(Moderation/creation rule tracked in `DECISION_LOG.md` `R-07`/`P-04`.)*
2. **Specifications vs. Variants:** `CategoryAttribute` flags `is_specification` (informational, stored on `Product.specifications`) vs. `is_variant_axis` (purchasable differentiators like Size/Color, stored on `ProductVariant.variant_attributes`).
3. **Dynamic Attributes & Inheritance (No Hardcoded Category Columns):** `Category` maintains a materialized `path` (or ancestor lookup) for fast inheritance; `CategoryAttribute` stores `code`, `data_type` (`text`, `number`, `boolean`, `select`, `multi_select`), `unit`, `validation_rules` JSONB, `labels` JSONB, `is_required`, `is_searchable`, `is_filterable`, `is_displayable`, `is_variant_axis`, `inherit_to_children`, and `display_order`.
4. **Key Constraints & Indexes:**
   - RBAC: unique `(user_id, role_id)` on `UserRole` and unique `(user_id, vendor_id)` on `VendorMembership`; `Role.scope` (`platform` vs. `vendor` vs. `customer`).
   - Catalogue: unique `(category_id, code)` on `CategoryAttribute`; unique `(attribute_id, value)` on `AttributeOption`; unique `(vendor_id, product_variant_id)` and `(vendor_id, vendor_sku)` on `VendorOffer`.
   - Discovery & Search: PostgreSQL **GIN indexes** on `Product.specifications` and `ProductVariant.variant_attributes` JSONB, `pg_trgm` / full-text `SearchVector` GIN index on `Product` searchable text, and B-tree indexes on `Product(category_id, status)` and `VendorOffer(status, price)`.
5. **Explicit Vendor Ownership:** `VendorOffer`, `VendorShippingProfile`, `VendorOrder`, `Shipment`, and `StockMovement` enforce `vendor_id` scoping.
6. **Transaction-Safe Inventory Reservation & Alerts:** `Inventory` (1:1 with `VendorOffer`) tracks `quantity_on_hand`, `quantity_reserved`, and `low_stock_threshold` (`CheckConstraint: quantity_on_hand >= 0`, `quantity_reserved >= 0`, `quantity_reserved <= quantity_on_hand`). Checkout locks `Inventory` rows in deterministic PK order (`order_by("id")` + `select_for_update()`) inside `@transaction.atomic` to prevent overselling and deadlocks, logs immutable `StockMovement` rows (`reserve`, `release`, `commit`, `restock`, `adjustment`), and triggers a Celery low-stock alert (`Notification`) when available stock drops to or below `low_stock_threshold`.
7. **Multi-Vendor Checkout, Parent/Sub-Orders & Cancellations:** `Cart` holds `CartItem`s (`(cart_id, vendor_offer_id)` unique) across vendors. Checkout creates one parent `Order` (shipping address snapshot, currency, totals, payment state) and groups items by `vendor_id` into `VendorOrder`s (`OrderItem` snapshots of title, SKU, variant attributes, unit price, quantity). Both `Order` and `VendorOrder` log `OrderStatusHistory` and support cancellation metadata (`cancelled_at`, `cancellation_reason`, `cancelled_by`) with `StockMovement('release')` on pre-dispatch cancellation.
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

#### 4. Vendor Management (`/api/v1/vendor/`)
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET/PATCH` | `/api/v1/vendor/profile/` | Manage vendor organization & business profile | Vendor RBAC (`Vendor Owner`/`Store Manager`) |
| `GET/POST` | `/api/v1/vendor/members/` | List or invite/add vendor team members | Vendor RBAC (`Vendor Owner`) |
| `PATCH/DELETE` | `/api/v1/vendor/members/{id}/` | Update role or remove member | Vendor RBAC (`Vendor Owner`) |
| `GET` | `/api/v1/vendor/reports/summary/` | Informational sales, order totals, payment status, basic refund summary | Vendor RBAC (`Vendor Owner`/`Finance Staff`) |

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

#### 6. Products, Offers & Variants
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET/POST` | `/api/v1/vendor/products/` | Search common products / propose product & variant definitions | Approved Vendor |
| `GET/POST` | `/api/v1/vendor/offers/` | List vendor offers or attach offer (`product_variant_id`, `vendor_sku`, `price`) | Approved Vendor (Owner) |
| `GET/PATCH/DELETE` | `/api/v1/vendor/offers/{id}/` | Manage vendor offer (`vendor_id` scoped) | Approved Vendor (Owner) |
| `POST` | `/api/v1/vendor/products/{id}/variants/` | Propose/define canonical variant (`variant_attributes`) on a product | Approved Vendor |
| `POST` | `/api/v1/vendor/media/` | Upload validated product/variant image | Approved Vendor |

#### 7. Inventory
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/vendor/inventory/` | List inventory levels & `low_stock_threshold` across vendor offers | Vendor Member |
| `POST` | `/api/v1/vendor/inventory/{offer_id}/adjust/` | Atomic stock adjustment creating `StockMovement` | Vendor RBAC (`Inventory Manager`/`Store Manager`/`Vendor Owner`) |
| `GET` | `/api/v1/vendor/inventory/{offer_id}/movements/` | Audit history of stock movements | Vendor Member |

#### 8. Product Discovery, Search & Filters
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/homepage/` | Configured marketplace homepage & featured sections | Public |
| `GET` | `/api/v1/products/` | Search & filter (`?q=`, `?category=`, `?brand=`, `?attr.<code>=`, `?min_price=`, `?max_price=`, `?sort=`) | Public |
| `GET` | `/api/v1/products/{slug}/` | Common product details, localized specs, active `VendorOffer`s, variants, stock & delivery estimates | Public |

#### 9. Cart & Checkout
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/cart/` | Retrieve unified cart grouped by vendor with live stock/price checks | Authenticated |
| `POST` | `/api/v1/cart/items/` | Add vendor offer (`vendor_offer_id`, `quantity`) to cart | Authenticated |
| `PATCH/DELETE` | `/api/v1/cart/items/{id}/` | Update quantity or remove cart line | Authenticated (Owner) |
| `POST` | `/api/v1/cart/validate/` | Revalidate stock availability, prices & delivery estimates before checkout | Authenticated |
| `POST` | `/api/v1/checkout/` | Validate cart, reserve stock (`select_for_update`), create `Order` + `VendorOrder`s + initial `PaymentAttempt` | Authenticated |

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
| `GET` | `/api/v1/orders/` | List customer's parent orders | Customer (Owner) |
| `GET` | `/api/v1/orders/{order_number}/` | Order detail with nested `vendor_orders`, items, payments, shipments | Customer (Owner) |
| `GET` | `/api/v1/vendor/orders/` | List vendor's `VendorOrder` sub-orders | Vendor Member (Scoped) |
| `GET/PATCH` | `/api/v1/vendor/orders/{id}/` | View sub-order or advance fulfillment status (`confirmed` -> `packing` -> `dispatched`) | Vendor (`owner`/`manager`) |

#### 11. Payments (Simulated)
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/orders/{order_number}/payments/` | List payment attempts for order | Customer (Owner) |
| `POST` | `/api/v1/orders/{order_number}/payments/retry/` | Create new simulated `PaymentAttempt` (`idempotency_key`, optional test outcome) | Customer (Owner) |

#### 12. Shipping & Tracking
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET/PATCH` | `/api/v1/vendor/shipping-profile/` | Manage vendor dispatch location, prep time & shipping estimate settings | Vendor RBAC (`Vendor Owner`/`Store Manager`) |
| `POST` | `/api/v1/vendor/orders/{id}/shipments/` | Create shipment (`carrier`, `tracking_number`) & mark dispatched | Vendor RBAC (`Order Manager`/`Store Manager`) |
| `POST` | `/api/v1/vendor/shipments/{id}/events/` | Append `ShipmentEvent` (`in_transit`, `out_for_delivery`, `delivered`) | Vendor RBAC (`Order Manager`/`Store Manager`) |
| `GET` | `/api/v1/orders/{order_number}/shipments/` | Customer view of shipments and tracking timeline | Customer (Owner) |

#### 13. Returns & Cancellations
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `POST` | `/api/v1/orders/{order_number}/cancel/` | Request cancellation of eligible order/sub-order | Customer (Owner) |
| `POST/GET` | `/api/v1/returns/` | Submit or list customer return requests | Customer (Owner) |
| `GET/PATCH` | `/api/v1/vendor/returns/{id}/` | Vendor review/approve/reject/mark-received for vendor sub-order returns | Vendor (`owner`/`manager`) |

#### 14. Administration (`/api/v1/admin/` + Django Admin)
| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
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
| `CRUD` | `/api/v1/admin/roles/` | Configure RBAC roles and permissions | Admin RBAC (`Super Administrator`) |
| `GET` | `/api/v1/admin/reports/summary/` | Basic operational marketplace reports | Admin RBAC |
| `GET` | `/api/v1/admin/audit-logs/` | Query immutable `AuditLog` entries | Admin RBAC |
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
│   ├── PRD.md                # Authoritative product requirements (v1.5)
│   ├── SYSTEM_DESIGN.md      # Technical design (this file)
│   └── coding-standards/     # django.md & javascript.md reference standards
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

### 5.1 Verified Host Inspection (Linux)
| Component | Status on Host | Notes |
|---|---|---|
| **Python / pip** | `Python 3.15.2`, `pip 26.1.2` | Installed. Verify wheel compatibility for Django/psycopg/Celery/Pillow in Phase 1 `.venv`. |
| **Node.js / npm** | `Node v22.23.1`, `npm 11.7.0` | Installed and ready for Next.js. |
| **PostgreSQL** | `psql 18.3` (running on `:5432`) | Installed and accepting local connections. |
| **Redis / Valkey** | `Valkey v9.1.4` (`redis-server`/`valkey-server`) | Installed, **currently stopped** on `127.0.0.1:6379`. |
| **Celery** | `5.6.3` (global CLI) | Will be pinned cleanly inside `backend/.venv`. |
| **Docker / kubectl** | Not installed | Not needed for Phase 0/1 local native development. |

### 5.2 Phase 1 Preparation & Env Conventions (Do Not Execute Until Phase 1 Approval)
1. **PostgreSQL role/DB (one-time, `CREATEDB` needed for Django test DBs):**
   `CREATE USER clickbuy WITH PASSWORD '<dev_password>' CREATEDB;` and `CREATE DATABASE clickbuy OWNER clickbuy;`
2. **Start Valkey/Redis service:** start local `valkey` / `redis` service on `127.0.0.1:6379`.
3. **Environment variables (`.env.example` committed; `.env*` gitignored):**
   - Backend: `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`
   - Frontend: `NEXT_PUBLIC_API_BASE_URL`
4. **Proposed Core Dependencies:**
   - Backend: `Django`, `djangorestframework`, `psycopg[binary]`, `celery`, `redis`, `django-cors-headers`, `django-filter`, `Pillow`, `gunicorn` (prod), `ruff` (dev), `drf-spectacular` (optional OpenAPI).
   - Frontend: `next`, `react`, `react-dom`, `eslint`, `eslint-config-next`.
5. **Local Workflow (Phase 1+):** create `backend/.venv`, `pip install -r requirements/dev.txt`, `migrate`, `runserver`, `celery -A config worker -l info`; in `frontend/`, `npm install` and `npm run dev`.

---

## 6. Eventual Deployment Target Notes (Deferred to Phase 6+)

- **Linux & Kubernetes:** Stateless `clickbuy-backend` (Gunicorn) + `clickbuy-frontend` (`next start`) + Celery worker/beat `Deployment`s behind Kubernetes `Ingress` (`/api/*` -> backend, `/*` -> frontend), using slim non-root Linux container images and `ConfigMap`/`Secret` 12-factor config.
- **Database, Migrations & Probes:** Managed PostgreSQL preferred; run `migrate --noinput` via a pre-release Kubernetes `Job` (not concurrently per replica); expose `/api/v1/health/` for `readinessProbe`/`livenessProbe`; use S3-compatible object storage for vendor-uploaded media and `whitenoise`/CDN for static assets.
