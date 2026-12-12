# ClickBuy — Catalogue Architecture & Database Design (`docs/CATALOGUE_ARCHITECTURE.md`)

- **Engineering Phase:** Phase 2 — Catalogue Management (`backend/apps/catalog/`, Implemented & Verified)
- **PRD Baseline:** [`docs/PRD.md`](PRD.md) (v1.6, Section 8)
- **Approved Architecture Decisions:** **`R-03`** (Hybrid Relational + `JSONB` GIN), **`R-07`** (Centralized Canonical Registry), **`P-04`** (Central Canonical Approval + Vendor-Managed Offers), **`R-08`** (Request-Scoped Vendor Authorization) in [`DECISION_LOG.md`](../DECISION_LOG.md)

---

## 1. Catalogue Domain Overview

ClickBuy's catalogue is built inside `backend/apps/catalog/` as part of the Django + DRF + PostgreSQL modular monolith (`D-01`). It must allow **multiple vendors to sell the exact same product at different prices, SKUs, and stock levels**, while supporting **arbitrary category hierarchies and configuration-driven attributes** without creating per-category SQL columns (`D-06`, `D-07`).

Core separation of concerns:
1. **Taxonomy & Schema (`Category`, `Brand`, `CategoryAttribute`, `AttributeOption`):** Defines where products live, how attributes are inherited, validated, localized, filtered, and searched, and which attributes define purchasable variants.
2. **Canonical Product Layer (`CanonicalProduct` / `Product`, `ProductVariant`, `ProductMedia`):** Shared customer-facing product identity, specifications, variant definitions, and reference imagery.
3. **Vendor Commercial Layer (`VendorOffer`, `Inventory`, `StockMovement`):** Vendor-owned SKU, price, selling conditions, stock quantities, and immutable movement audit trail.

---

## 2. Product Identity & Canonical Product Governance *(Pending `R-07`)*

Because multiple vendors can list the same physical item (e.g., an identical phone or branded shirt), canonical identity (`Product`) must never be owned exclusively by one seller once multiple vendors participate.

**Proposed Governance Model (`R-07` — Pending Approval):**
- **Search-First Offer Attachment:** When listing an item, a vendor first searches canonical `Product`s (by `GTIN`/`EAN`/`UPC`/`MPN`, brand, title, or category). If an approved canonical `Product` and matching `ProductVariant` already exist, the vendor attaches a `VendorOffer` directly—no duplicate product page is created.
- **Vendor Product Proposals:** If no canonical `Product` exists, an approved vendor submits a new canonical `Product` + initial `ProductVariant`(s) (`governance_state = draft -> pending_review`), linked via `created_by_vendor_id`.
- **Duplicate Control & Admin Merge:** Platform administrators (`platform.catalog.moderate`) can **Approve** the proposal as canonical or **Merge / Re-link** the vendor's `VendorOffer` onto an existing canonical `Product`/`ProductVariant`.
- **Edit Governance:** Single-vendor drafts are editable by the creating vendor; once canonical (`approved` or shared across offers), descriptive metadata/specifications are protected from silent single-vendor overwrites (admins edit directly; vendors submit change requests).
- **Future Storefront Readiness:** All `VendorOffer` and `ProductMedia` links preserve `vendor_id` attribution cleanly without hardcoding single-store assumptions.

---

## 3. Category Hierarchy

- **`Category`** models a self-referential tree (`parent_id` nullable FK to `self` with `on_delete=models.PROTECT`).
- **Materialized Ancestor Path:** Store `path` (e.g., `electronics/mobiles/smartphones` or dot/UUID path) and `depth` (`PositiveSmallIntegerField`) to resolve ancestor chains and subtree filters in one indexed query without recursive SQL CTEs on every request.
- **Localization (`R-04`):** `name` (`JSONB` locale map, e.g., `{"en": "Shirts", "hi": "शर्ट"}`) and `description` (`JSONB`), resolved through `common.i18n.resolve_locale_value`.
- **Leaf vs. Branch Constraint:** Optional `is_leaf` / `allows_products` boolean prevents listing products directly under broad top-level groupings unless allowed.

---

## 4. Dynamic Category Attributes *(Pending `R-03`)*

Instead of creating hardcoded columns like `ram_gb` or `fabric` on product tables (`D-07`), `CategoryAttribute` defines configurable metadata per category:

- **`code`:** Machine identifier unique within a category scope (e.g., `ram_gb`, `color`, `collar_type`).
- **`labels` (`JSONB`):** Localized display name (`{"en": "RAM"}`).
- **`data_type`:** Controlled choices: `text`, `integer`, `decimal`, `boolean`, `date`, `select`, `multi_select`.
- **`unit`:** Optional unit metadata (`GB`, `cm`, `kg`, `mAh`).
- **Role / Behavior Flags:**
  - `is_required` (enforced on publish/submission)
  - `is_specification` / `is_displayable` (shown in product spec table)
  - `is_filterable` (exposed as storefront facet filter)
  - `is_searchable` (indexed into full-text / keyword search document)
  - `is_variant_axis` (defines purchasable SKU axes on `ProductVariant`)
  - `inherit_to_children` (propagated down to descendant categories)
- **`validation_rules` (`JSONB`):** Optional declarative constraints (`min`, `max`, `max_length`, `regex`).
- **`AttributeOption`:** Controlled value list for `select` / `multi_select` attributes (`value`, localized `labels` JSONB, optional swatch `color_hex`, `display_order`, `is_active`).

- **Storage Model (`R-03` — Approved):**

Hybrid PostgreSQL approach combining **relational `CategoryAttribute` + `AttributeOption` definitions** with **validated `JSONB` payloads on `Product.specifications` and `ProductVariant.variant_attributes`** (indexed via PostgreSQL `GIN jsonb_path_ops`), plus optional extracted typed filter projection (`ProductFilterIndex` or expression B-tree indexes) for numeric ranges and fast facet counts.

---

## 5. Attribute Inheritance

- For any target `Category` with ancestor chain `[root, ..., parent, leaf]`:
  - Effective attributes = union of ancestor attributes where `inherit_to_children=True` plus the target category's own attributes.
  - **Override Semantics:** If a child category defines a `CategoryAttribute` with the same `code` as an ancestor (or via an explicit override record), the child definition overrides display order, `is_required`, or subset of allowed options without breaking ancestor validation compatibility.
  - **Deterministic Resolution:** Exposed via `GET /api/v1/categories/{slug}/attributes/` through a cached `selectors.py` resolver (invalidated via signals/services on attribute or category edits).

---

## 6. Product Specifications

- Descriptive properties shared across all variants and offers of a `Product` (e.g., `Brand`, `Fabric`, `Pattern`, `Collar Type`, `Display Size`, `Warranty Summary`).
- Populated from effective `CategoryAttribute`s where `is_variant_axis=False`.
- Stored on `Product.specifications` (`JSONB`, pending `R-03` final sign-off) keyed by attribute `code`, validated server-side against `data_type`, `AttributeOption`, `validation_rules`, and `is_required` on submit/publish.

---

## 7. Variant-Defining Attributes

- Purchasable differentiators that yield distinct inventory and pricing units (e.g., `Colour = Blue`, `Size = L`, `Storage = 256 GB`).
- Controlled by `CategoryAttribute.is_variant_axis=True`.
- **Mutual Separation Rule:** An attribute serving as a `variant_axis` for a product/category must populate `ProductVariant.variant_attributes` (not duplicate conflicting values inside `Product.specifications`).
- Supports non-variant products via **one canonical default variant** (`is_default=True`, `variant_attributes={}`) so `VendorOffer` always points uniformly to `ProductVariant` without special-case null handling in cart, checkout, or order models.

---

## 8. Product Variants

- **`ProductVariant`** belongs to one canonical `Product` (`product_id`) and represents a specific canonical configuration (`variant_attributes` JSONB + deterministic canonical `attribute_signature` / SHA-256 hash).
- Stores optional canonical identifiers (`gtin`, `mpn`), canonical display `sku_code`, `title_suffix` (`"Midnight Black / 256 GB"`), `is_default`, and `status` (`active`, `archived`).
- **Strict Variant Uniqueness:** Unique constraint `(product_id, attribute_signature)` guarantees two identical `Colour=Red, Size=M` variants cannot exist under the same product.

---

## 9. Vendor Offers / Listings

- **`VendorOffer`** links an approved `Vendor` (`vendor_id`) to a canonical `ProductVariant` (`product_variant_id`).
- Enables true multi-vendor price/stock competition (`docs/PRD.md` Section 8.4):
  - Multiple vendors can attach separate `VendorOffer` rows to the exact same `ProductVariant`.
  - Customers view the unified product detail page, pick a variant (`Blue / M`), and compare active offers (`Vendor A @ ₹999`, `Vendor B @ ₹1,049`).
- Captures vendor selling terms: `vendor_sku`, `price` (`DecimalField(max_digits=12, decimal_places=2)`), `compare_at_price` (nullable MRP), `currency` (default `"INR"`, `D-18`), `condition` (`new` / extensible), `handling_time_days`, `min_order_qty`, `max_order_qty` (nullable), `status` (`draft`, `active`, `paused`, `suspended`, `archived`), and `moderation_status` (`P-04`).

---

## 10. Vendor-Specific SKUs & Pricing

- **`vendor_sku`:** Strictly scoped per vendor via `UniqueConstraint(fields=["vendor", "vendor_sku"])`—Vendor A and Vendor B can use independent internal SKU schemes safely.
- **Pricing:** Stored exclusively on `VendorOffer` (never hardcoded on canonical `Product`), validated via `CheckConstraint(price > 0)` and `compare_at_price >= price` when provided.
- **Offer Uniqueness:** `UniqueConstraint(fields=["vendor", "product_variant"])` prevents a single vendor from accidentally creating duplicate active/competing offers for the exact same variant (future multi-condition/multi-warehouse extensions in Product-Release Phase 2 can widen this constraint with `warehouse_id` / `condition`).

---

## 11. Product Media & Images

- **`ProductMedia`** manages product and variant imagery (`product_id`, optional `product_variant_id`, optional `uploaded_by_vendor_id`, `image` `ImageField`, `alt_text` `JSONB` locale map, `sort_order`, `is_primary`, `moderation_status`, `created_at`).
- **Validation & Security:** Validate file size, extension (`jpg`, `jpeg`, `png`, `webp`), MIME type, and actual image header via `Pillow` (`Image.verify()`), generating random UUID storage keys (never client filenames). Store in public/CDN media storage (unlike private KYC documents in `vendors`), stripping EXIF metadata if needed on processing.
- **Primary Image Rule:** Partial unique constraint allowing at most one `is_primary=True` media item per `(product_id, product_variant_id)` scope.

---

## 12. Catalogue Moderation *(Pending `P-04`)*

- **Canonical `Product` & `ProductVariant` Moderation:**
  - Proposed lifecycle: `draft` -> `pending_review` -> `approved` / `changes_requested` / `rejected` / `suspended`.
  - Only `approved` canonical products paired with `approved` categories/brands and >=1 `active` approved `VendorOffer` appear on public customer discovery endpoints.
  - Platform moderators (`platform.catalog.moderate`) record `reviewed_by`, `reviewed_at`, `rejection_reason` / `moderation_notes`, plus an immutable `CatalogModerationLog` audit entry.
- **Post-Approval Canonical Edits:** Proposed edits either require admin action directly or are held in a pending revision payload so live customer PDP content never breaks mid-edit.

---

## 13. Vendor Offer Moderation *(Pending `P-04`)*

- Separates **canonical product approval** from **offer activation**:
  - Proposed default (`P-04` Option C): Once a canonical `ProductVariant` is `approved`, an approved vendor (`Vendor.status == APPROVED`) can publish a `VendorOffer` directly if SKU/price/inventory validations pass, OR platforms requiring strict offer gating can toggle pre-moderation (`pending_review`).
  - Administrators (`platform.catalog.moderate`) can suspend any `VendorOffer` (`status = suspended`, `moderation_status = suspended`) immediately—hiding it from storefront/cart/checkout—while recording an immutable moderation audit trail.
  - If a `Vendor` account itself is suspended (`VendorStatus.SUSPENDED`), storefront/cart selectors exclude all offers owned by that vendor dynamically (`vendor__status=VendorStatus.APPROVED`).

---

## 14. Inventory Integration Boundaries

Inventory lives logically adjacent to `VendorOffer` (`catalog.Inventory` + `catalog.StockMovement`) or in tight service coordination so commercial offer listing and stock locking maintain strict ACID boundaries:

- **1:1 `Inventory` per `VendorOffer`:** `vendor_offer_id` (unique FK), `vendor_id` (denormalized/checked for fast vendor-scoped queries), `quantity_on_hand` (`>= 0`), `quantity_reserved` (`>= 0`, `<= quantity_on_hand`), `low_stock_threshold` (`>= 0`). Derived property: `quantity_available = quantity_on_hand - quantity_reserved`.
- **Immutable `StockMovement` Ledger:** Records `movement_type` (`restock`, `adjustment`, `reserve`, `release`, `commit`, `return_restock`), signed/explicit delta, `reference_type`/`reference_id` (e.g., `order_item_id`), `actor_id`, `note`, `created_at`.
- **Overselling Prevention Boundary:** Exposed via `catalog.services` (`reserve_offer_stock`, `release_offer_stock`, `commit_reserved_stock`, `adjust_vendor_stock`). Checkout/cart (`cart` / `orders`) NEVER decrements `Inventory` directly—it invokes `catalog.services` inside `@transaction.atomic` with deterministic PK ordering (`Inventory.objects.select_for_update().order_by("id")`).
- **Low-Stock Alerts:** Service transitions dispatch Celery tasks (`tasks.py`) to emit `Notification` records when `quantity_available <= low_stock_threshold`.

---

## 15. Search & Filtering Considerations

- **Storefront Public Visibility Predicate (Shared Selector Rule):**
  `Product.moderation_status == 'approved'` AND `Product.is_active == True` AND `Category.is_active == True` AND `VendorOffer.status == 'active'` AND `VendorOffer.moderation_status == 'approved'` AND `VendorOffer.vendor.status == 'approved'`.
- **Keyword Search:** PostgreSQL `SearchVectorField` + `GIN` index updated on canonical product save (combining localized `title`, `brand.name`, `category.name`, `description`, and `is_searchable=True` attribute values) plus `pg_trgm` trigram similarity for typo tolerance and vendor product duplicate search.
- **Dynamic Facet Filtering (`?category=shirts&brand=levis&attr.color=blue&attr.size=m&min_price=500&max_price=2000&in_stock=true`):**
  - Price range aggregates `MIN(price)` / `MAX(price)` over visible `VendorOffer`s per canonical product.
  - Attribute filters match `Product.specifications` (`@>`) and `ProductVariant.variant_attributes` (`@>`), intersected with active/in-stock offers.
  - Sorting (`relevance`, `price_asc`, `price_desc`, `newest`) uses deterministic secondary key ordering (e.g., `, "id"`) to prevent pagination drift.

---

## 16. Implemented API Boundaries (`/api/v1/`)

| Domain Area | Method & Path | Purpose | Authorization |
|---|---|---|---|
| **Public Discovery** | `GET /api/v1/categories/` | Localized hierarchical category tree | `AllowAny` |
| **Public Discovery** | `GET /api/v1/categories/{slug}/attributes/` | Resolved inherited attributes, options, validation & filter schema | `AllowAny` |
| **Public Discovery** | `GET /api/v1/brands/` | List active platform brands | `AllowAny` |
| **Public Discovery** | `GET /api/v1/products/` | Search, category subtree filter, dynamic `?attr.<code>=` filters, price range & sort | `AllowAny` |
| **Public Discovery** | `GET /api/v1/products/{slug}/` | Canonical product details, localized specs, variants, active eligible offers & media | `AllowAny` |
| **Vendor Catalogue** | `GET /api/v1/vendors/{vendor_uuid}/products/search/` | Search existing approved canonical products (`q`, `gtin`, `category`) before proposing new | Approved Vendor (`vendor.products.manage`, `R-08`) |
| **Vendor Catalogue** | `GET/POST /api/v1/vendors/{vendor_uuid}/products/` | List vendor proposals or create `DRAFT` canonical proposal (`R-07`, `R-08`) | Approved Vendor (`vendor.products.manage`, `R-08`) |
| **Vendor Catalogue** | `GET/PATCH /api/v1/vendors/{vendor_uuid}/products/{product_uuid}/` & `/submit/` | Update editable proposal or submit for moderation | Approved Vendor (`vendor.products.manage`, `R-08`) |
| **Vendor Catalogue** | `POST /api/v1/vendors/{vendor_uuid}/products/{product_uuid}/variants/` & `/media/` | Add variants or media to vendor's editable proposal | Approved Vendor (`vendor.products.manage`, `R-08`) |
| **Vendor Offers** | `GET/POST /api/v1/vendors/{vendor_uuid}/offers/` | List vendor offers or attach offer (`product_variant_public_id`, `vendor_sku`, `price`) | Approved Vendor (`vendor.products.manage`, `R-08`) |
| **Vendor Offers** | `GET/PATCH/DELETE /api/v1/vendors/{vendor_uuid}/offers/{offer_uuid}/` | Update price/SKU/status or archive offer (`vendor_id` scoped) | Approved Vendor (`vendor.products.manage`, `R-08`) |
| **Vendor Inventory** | `GET /api/v1/vendors/{vendor_uuid}/inventory/` | List vendor stock (`on_hand`, `reserved`, `available`, `low_stock_threshold`) | Approved Vendor (`vendor.inventory.manage`, `R-08`) |
| **Vendor Inventory** | `POST /api/v1/vendors/{vendor_uuid}/inventory/{offer_uuid}/adjust/` | Atomic stock restock/adjustment creating `StockMovement` + low-stock notifications | Approved Vendor (`vendor.inventory.manage`, `R-08`) |
| **Vendor Inventory** | `GET /api/v1/vendors/{vendor_uuid}/inventory/{offer_uuid}/movements/` | Paginated `StockMovement` audit history | Approved Vendor (`vendor.inventory.manage`, `R-08`) |
| **Vendor Alerts** | `GET /api/v1/vendors/{vendor_uuid}/notifications/` | Low-stock & moderation notifications for vendor member | Approved Vendor (`IsVendorMemberWithPermission`, `R-08`) |
| **Platform Admin** | `GET/POST/PATCH/DELETE /api/v1/admin/categories/`, `/categories/{uuid}/effective-attributes/` | Manage category tree & retrieve effective inherited attributes (including inactive) | Platform RBAC (`platform.catalog.manage`) |
| **Platform Admin** | `GET/POST/PATCH /api/v1/admin/attributes/`, `/brands/` | Configure `CategoryAttribute`s, `AttributeOption`s & canonical brands | Platform RBAC (`platform.catalog.manage`) |
| **Platform Admin** | `GET/POST/PATCH /api/v1/admin/products/`, `/variants/`, `/media/` | Create/manage canonical products, variants & media | Platform RBAC (`platform.catalog.manage`) |
| **Platform Admin** | `GET /api/v1/admin/products/moderation/`, `POST /products/{uuid}/moderate/` | Moderate vendor proposals (`approve`, `request_changes`, `reject`, `suspend`, `merge`) | Platform RBAC (`platform.catalog.moderate`) |
| **Platform Admin** | `GET /api/v1/admin/offers/`, `POST /api/v1/admin/offers/{offer_uuid}/moderate/` | List offers & approve, suspend, or reactivate vendor offers with audit reason | Platform RBAC (`platform.catalog.moderate`) |

*(Note: Vendor endpoints resolve and enforce active vendor scope via `vendor_id` + live `VendorMembership` + `Vendor.status == APPROVED` per `R-08` request-scoped design.)*

---

## 17. Permission & Authorization Rules

Maps directly onto existing seeded RBAC permission codes in [`accounts/migrations/0002_seed_initial_rbac.py`](../backend/apps/accounts/migrations/0002_seed_initial_rbac.py):

- **Public Storefront (`AllowAny`):** Read-only access limited strictly to approved/active categories, brands, products, variants, and active offers of `APPROVED` vendors. Never leaks draft, rejected, paused, or suspended records, nor private cost/SKU drafts.
- **Vendor Product Management (`vendor.products.manage`):** Held by `vendor_owner`, `store_manager`, and `product_manager`. Querysets and mutations strictly filter `vendor_id == request.vendor.id`. A vendor can NEVER mutate or delete another vendor's `VendorOffer`, `vendor_sku`, or `Inventory`.
- **Vendor Inventory Management (`vendor.inventory.manage`):** Held by `vendor_owner`, `store_manager`, and `inventory_manager`. Cross-vendor inventory reads/adjustments return `404`.
- **Platform Taxonomy Management (`platform.catalog.manage`):** Held by `super_administrator` and `operations_administrator`.
- **Platform Catalogue Moderation (`platform.catalog.moderate`):** Held by `super_administrator` and `operations_administrator`. Required to approve/reject/merge canonical products or suspend vendor offers. Django `is_staff`/`is_superuser` remains excluded (`HasPlatformPermission`).

---

## 18. Entity-Relationship Design

### 18.1 Mermaid ER Diagram

```mermaid
erDiagram
    Category ||--o{ Category : parent_of
    Category ||--o{ CategoryAttribute : defines
    CategoryAttribute ||--o{ AttributeOption : allows
    Category ||--o{ Product : classifies
    Brand ||--o{ Product : brands
    Vendor ||--o{ Product : proposes

    Product ||--o{ ProductVariant : has_variants
    Product ||--o{ ProductMedia : has_media
    ProductVariant ||--o{ ProductMedia : variant_media

    ProductVariant ||--o{ VendorOffer : offered_via
    Vendor ||--o{ VendorOffer : owns
    VendorOffer ||--|| Inventory : tracks
    Inventory ||--o{ StockMovement : records
    Vendor ||--o{ StockMovement : scopes

    Product ||--o{ CatalogModerationLog : logs_product
    VendorOffer ||--o{ CatalogModerationLog : logs_offer
```

### 18.2 Conceptual Entity & Table Inventory

*(All tables inherit `BigAutoField` PK + `PublicUUIDModel` `public_id` + `TimeStampedModel` `created_at`/`updated_at` per `D-13`.)*

| Entity / Table | Key Columns | Cardinality / Ownership |
|---|---|---|
| `Category` (`catalog_category`) | `parent_id`, `slug`, `path`, `depth`, `name` JSONB, `description` JSONB, `allows_products`, `is_active`, `display_order` | Self-referential tree |
| `Brand` (`catalog_brand`) | `slug`, `name` JSONB, `logo_media_url`/image, `is_active` | Platform-managed brand registry |
| `CategoryAttribute` (`catalog_category_attribute`) | `category_id`, `code`, `labels` JSONB, `data_type`, `unit`, `validation_rules` JSONB, `is_required`, `is_searchable`, `is_filterable`, `is_displayable`, `is_variant_axis`, `inherit_to_children`, `display_order` | Belongs to `Category` |
| `AttributeOption` (`catalog_attribute_option`) | `attribute_id`, `value`, `labels` JSONB, `metadata` JSONB, `display_order`, `is_active` | Belongs to `CategoryAttribute` |
| `Product` (`catalog_product`) | `category_id`, `brand_id`, `created_by_vendor_id` (nullable), `merged_into_id` (nullable), `slug`, `title` JSONB, `short_description` JSONB, `description` JSONB, `specifications` JSONB, `gtin`, `mpn`, `moderation_status`, `is_active`, `search_vector` | Canonical shared product |
| `ProductVariant` (`catalog_product_variant`) | `product_id`, `sku_code`, `title_suffix` JSONB, `variant_attributes` JSONB, `attribute_signature`, `gtin`, `mpn`, `is_default`, `status` | Child of `Product` (`>=1` per product) |
| `ProductMedia` (`catalog_product_media`) | `product_id`, `product_variant_id` (nullable), `uploaded_by_vendor_id` (nullable), `image`, `alt_text` JSONB, `sort_order`, `is_primary`, `moderation_status` | Media for `Product` / `ProductVariant` |
| `VendorOffer` (`catalog_vendor_offer`) | `vendor_id`, `product_variant_id`, `vendor_sku`, `price`, `compare_at_price`, `currency`, `handling_time_days`, `min_order_qty`, `max_order_qty`, `status`, `moderation_status`, `moderation_note` | Strictly owned by `Vendor` |
| `Inventory` (`catalog_inventory`) | `vendor_offer_id` (1:1), `vendor_id`, `quantity_on_hand`, `quantity_reserved`, `low_stock_threshold` | Strictly 1:1 with `VendorOffer` |
| `StockMovement` (`catalog_stock_movement`) | `inventory_id`, `vendor_id`, `movement_type`, `quantity_delta`, `quantity_after_on_hand`, `quantity_after_reserved`, `reference_type`, `reference_id`, `actor_id`, `note` | Append-only audit trail (`Inventory`) |
| `CatalogModerationLog` (`catalog_moderation_log`) | `target_type` (`product`/`offer`), `product_id`, `vendor_offer_id`, `actor_id`, `from_status`, `to_status`, `reason`, `metadata` JSONB | Append-only moderation history |

---

## 19. Uniqueness & Integrity Constraints

- **Categories & Brands:** `UniqueConstraint(fields=["slug"])` (plus case-insensitive `Lower("slug")` / `Lower("name")`), `CheckConstraint(id != parent_id)` on `Category`.
- **Attributes & Options:** `UniqueConstraint(fields=["category", "code"])` on `CategoryAttribute`; `UniqueConstraint(fields=["attribute", "value"])` on `AttributeOption`.
- **Canonical Products & Variants:**
  - `UniqueConstraint(fields=["slug"])` on `Product`.
  - Partial unique `UniqueConstraint(fields=["gtin"], condition=Q(gtin__gt=""))` on `ProductVariant` (when standardized GTIN exists).
  - `UniqueConstraint(fields=["product", "attribute_signature"])` preventing duplicate attribute combinations on one product.
  - Partial unique `UniqueConstraint(fields=["product"], condition=Q(is_default=True))` guaranteeing at most one default variant per product.
- **Vendor Offers:**
  - `UniqueConstraint(fields=["vendor", "vendor_sku"])` (vendor-scoped SKU uniqueness).
  - `UniqueConstraint(fields=["vendor", "product_variant"])` (one offer per vendor per variant initially).
  - `CheckConstraint(price__gt=0)`, `CheckConstraint(Q(compare_at_price__isnull=True) | Q(compare_at_price__gte=F("price")))`, `CheckConstraint(handling_time_days__gte=0)`.
- **Inventory & Media:**
  - `CheckConstraint(quantity_on_hand__gte=0)`, `CheckConstraint(quantity_reserved__gte=0)`, `CheckConstraint(quantity_reserved__lte=F("quantity_on_hand"))`.
  - Partial unique primary image per `(product, product_variant)` where `is_primary=True`.

---

## 20. Indexing Strategy (PostgreSQL)

- **B-Tree Indexes:**
  - `Category(parent_id, is_active, display_order)` and `Category(path)` (`varchar_pattern_ops` / prefix lookup for subtree queries).
  - `Product(category_id, moderation_status, is_active)`, `Product(brand_id, moderation_status)`, `Product(created_by_vendor_id, moderation_status)`.
  - `VendorOffer(vendor_id, status, moderation_status)`, `VendorOffer(product_variant_id, status, moderation_status, price)` (fast lowest-price / offer listing lookup).
  - `Inventory(vendor_id, quantity_on_hand)` and `StockMovement(inventory_id, created_at)`.
- **GIN Indexes (`django.contrib.postgres.indexes.GinIndex`):**
  - `Product.specifications` (`opclasses=["jsonb_path_ops"]`) for fast attribute containment queries.
  - `ProductVariant.variant_attributes` (`opclasses=["jsonb_path_ops"]`) for variant filter lookups.
  - `Product.search_vector` (`GinIndex(fields=["search_vector"])`) for full-text search.
  - Optional `pg_trgm` `GinIndex` on localized title text extraction for duplicate canonical proposal suggestions (`R-07`).

---

## 21. Data Lifecycle & Deletion Considerations

- **No Hard Deletes for Referenced Commercial Entities:** `OrderItem` (Phase 4) snapshots offer metadata and references `VendorOffer` with `on_delete=models.PROTECT`. Therefore, `Product`, `ProductVariant`, `VendorOffer`, `Category`, and `Brand` must **never** cascade-delete after orders or active offers exist—use status transitions (`archived` / `suspended` / `is_active=False`).
- **Draft Cleanup:** Unapproved `draft` products/offers with zero inventory movements and zero cart/order references may be safely deleted (`DELETE`) by the owning vendor.
- **Category & Attribute Evolution:** Adding new `CategoryAttribute`s or `AttributeOption`s preserves backward compatibility for existing `Product`s; if an attribute is marked `is_required=True` later, existing approved products remain live while triggering validation upon their next edit (or surfaced in an admin compliance report). Deactivating an `AttributeOption` stops new selection while keeping historical product specifications readable.
- **Immutable Logs:** `StockMovement` and `CatalogModerationLog` override `save()` (like `VendorApplicationHistory`) to block post-insert updates.

---

## 22. Open Decisions, Trade-Offs & Recommended Implementation Sequence

### Approved Architectural Sequence (All Complete in Phase 2)
1. **Step 2A — Taxonomy & Attribute Schema (Complete):** `Category`, `Brand`, `CategoryAttribute`, `AttributeOption`, migrations, ancestor-inheritance `selectors.py`, attribute-validation service, admin taxonomy CRUD + effective-attributes & public discovery APIs, and PostgreSQL tests.
2. **Step 2B — Canonical Products, Variants & Media (Complete):** `Product`, `ProductVariant`, `ProductMedia`, `CatalogModerationLog`, attribute-validation enforcement, duplicate-detection/merge, `SearchVector`/GIN indexing, URL-scoped vendor proposal APIs (`/api/v1/vendors/{vendor_uuid}/...`), moderation APIs, and PostgreSQL tests.
3. **Step 2C — Vendor Offers, Inventory & Discovery APIs (Complete):** `VendorOffer`, `Inventory`, `StockMovement`, low-stock `Notification` + Celery task foundation, atomic stock reservation/adjustment services (`select_for_update`), offer moderation, concurrency/isolation tests, and public search/dynamic attribute/price/PDP offer APIs.
