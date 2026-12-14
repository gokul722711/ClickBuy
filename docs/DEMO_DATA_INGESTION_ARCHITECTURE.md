# ClickBuy — Stage 1.1: Demo Data Ingestion Architecture & Repository Audit

- **Status:** Stage 1.1 Architecture Corrections (Design Only — Pending Approval Before Stage 2A)
- **Target Baseline:** ClickBuy Modular Monolith (`Django 6.1` + `DRF` + `PostgreSQL`) & `Next.js 16` (`JavaScript/JSX` only)
- **Scope:** Authoritative taxonomy, exact product/offer reconciliation (`700` canonical products / `1,000` offers), safe synthetic vendor provisioning, separated metadata/image licensing, full provenance & FK-safe cleanup, formal JSON Schema validation, and zero-side-effect dry-run/idempotency behavior.

---

## 1. Current Repository Architecture Findings

Inspection of `backend/apps/` and `backend/common/` confirms that ClickBuy is a **modular monolith** built around a shared `accounts.User` identity, PostgreSQL `BigAutoField` internal primary keys paired with `PublicUUIDModel.public_id` UUIDs (`R-01`), locale-map `JSONField` fields (`R-04`), and request-scoped `R-08` vendor authorization.

### A. Vendor Architecture (`backend/apps/vendors/`, `backend/apps/shipping/`, `backend/common/`)
- **Core Entities:**
  - `Vendor` (`vendors_vendor`, [`apps/vendors/models.py`](../../backend/apps/vendors/models.py)): `public_id`, `name`, `slug` (unique), `status` (`pending`, `approved`, `suspended`, `rejected`), `legal_name`, `business_email`, `business_phone`, `country`, `state`, `city`, `address_line`, `postal_code`, `description`.
  - `VendorMembership` (`vendors_vendor_membership`): Joins `user` + `vendor` (`uq_vendors_membership_user_vendor`) to a `vendor`-scoped `accounts.Role` with `status` (`invited`, `active`, `suspended`), `is_default`, and `invited_by`.
  - `VendorApplication`, `VendorApplicationDocument`, `VendorApplicationHistory` ([`apps/vendors/services.py`](../../backend/apps/vendors/services.py)): Lifecycle `draft -> submitted -> under_review -> info_requested -> approved / rejected`. Submission strictly enforces `applicant.is_email_verified == True` and 11 `REQUIRED_SUBMISSION_FIELDS`. Private documents use `PRIVATE_MEDIA_ROOT` (`storages["private"]`) via `validate_uploaded_document` (5 MB max; `pdf`, `png`, `jpg`, `jpeg`). Approval via `approve_vendor_application()` atomically provisions `Vendor` (`status="approved"`) + `vendor_owner` `VendorMembership`.
  - `VendorShippingProfile` (`shipping_vendor_profile`, [`apps/shipping/models.py`](../../backend/apps/shipping/models.py)): `OneToOneField` (`on_delete=models.CASCADE`) with `Vendor`, holding `default_carrier_name`, `handling_time_days`, `estimated_delivery_min_days`, `estimated_delivery_max_days`, origin city/state/postal/country (`IN`), `support_email`, `support_phone`, `shipping_instructions`, and `is_active`.
- **Authorization (`R-08`):** Protected vendor endpoints under `/api/v1/vendors/{vendor_uuid}/...` validate active membership and permission codes via `IsVendorMemberWithPermission`, checking `vendor_uuid` and optional `X-Vendor-ID`.

### B. Catalogue Architecture (`backend/apps/catalog/`)
- **Categories (`Category`, `catalog_category`):** Materialized path hierarchy (`parent` with `on_delete=models.PROTECT`, `slug`, `path`, `depth`, `name` JSONB, `description` JSONB, `allows_products`, `is_active`, `display_order`). Products can only be assigned to active categories where `allows_products=True`.
- **Dynamic Attributes (`CategoryAttribute`, `AttributeOption`):** Defined per `Category` with `code`, localized `labels`, `data_type` (`text`, `integer`, `decimal`, `boolean`, `date`, `select`, `multi_select`), `unit`, `validation_rules`, `is_required`, `is_searchable`, `is_filterable`, `is_displayable`, `is_variant_axis`, and `inherit_to_children`. `validate_category_attribute_values()` strictly rejects any unknown key in `specifications` or `variant_attributes`, and blocks variant axes inside `specifications` and vice versa.
- **Canonical Products (`Product`, `catalog_product`):** Vendor-independent entities (`category` `PROTECT`, optional `brand` `SET_NULL`, `proposed_by_vendor` `SET_NULL`, `slug`, `title` JSONB, auto-maintained `normalized_title`, `specifications` JSONB, `gtin`, `mpn`, `moderation_status` [`draft`, `pending_review`, `changes_requested`, `approved`, `rejected`, `suspended`], `is_active`, `merged_into`, `search_vector` GIN).
- **Purchasable Variants (`ProductVariant`, `catalog_product_variant`):** `product` (`CASCADE`), `sku_code`, `title_suffix` JSONB, `variant_attributes` JSONB, deterministic SHA-256 `attribute_signature` (`uq_catalog_var_prod_attr_sig`), `is_default` (`uq_catalog_var_single_default`), `is_active`, unique non-empty `gtin` (`uq_catalog_var_gtin_nonempty`).
- **Public Media (`ProductMedia`, `catalog_product_media`):** `product` (`CASCADE`), optional `variant` (`CASCADE`), validated via `validate_product_image()` (`jpg/jpeg/png/webp`, max `5 MB`, Pillow verified), stored under `MEDIA_ROOT/catalog/products/{product.public_id}/{uuid}.{ext}`, max 1 active primary image per product and per variant.
- **Moderation (`CatalogModerationLog`):** Append-only audit log for product & offer moderation actions.

### C. Vendor Offer, Inventory & Order Architecture (`catalog`, `cart`, `orders`, `shipping`)
- **VendorOffer (`catalog_vendor_offer`):** `vendor` (`PROTECT`) + `product_variant` (`PROTECT`), `vendor_sku` (`uq_cat_offer_vendor_sku`), `(vendor, product_variant)` (`uq_cat_offer_vendor_var`), `price > 0`, `compare_at_price >= price`, vendor `status` (`draft`, `active`, `paused`, `suspended`, `archived`), platform `moderation_status` (`approved`, `pending_review`, `rejected`, `suspended`).
  - Note: `OfferStatus` does **not** define an `out_of_stock` status value; `is_out_of_stock` / `is_in_stock` is derived live from `Inventory.quantity_available <= 0` in serializers (`InventoryReadSerializer`, `VendorOfferReadSerializer`, `PublicOfferSerializer`).
- **Inventory & Ledger (`catalog_inventory`, `catalog_stock_movement`):** Strict 1:1 with `VendorOffer` (`CASCADE`), auto-created in `create_vendor_offer()`. Tracks `quantity_on_hand >= quantity_reserved >= 0`, `low_stock_threshold`, and immutable `StockMovement` entries (`restock`, `adjustment`, `reserve`, `release`, `commit`, `return_restock`).
- **Customer & Commerce Graph (`accounts`, `cart`, `orders`, `shipping`):** `User` (`uq_accounts_user_email_ci`) -> `CustomerProfile`, `UserPreference`, `Address`, `UserRole`; `Cart` -> `CartItem`; `CheckoutSubmission` -> `Order` (`PROTECT` on `checkout_submission` & `user`) -> `VendorOrder` (`PROTECT` on `vendor`) -> `OrderItem` (`PROTECT` on `vendor_offer`) + `OrderStatusHistory` + `PaymentAttempt` + `Shipment` (`PROTECT` on `vendor`) -> `ShipmentEvent` + `ReturnRequest` (`PROTECT` on `user`) -> `ReturnItem` (`PROTECT` on `order_item`) + `ReturnStatusHistory` + `RefundRecord` (`PROTECT` on `order` & `vendor_order`).

### D. Analytics Capabilities (`common/superadmin_views.py`, `apps/vendors/reporting.py`)
- **Admin Dashboard (`GET /api/v1/admin/dashboard/`):** Live totals for `Vendor`, `VendorApplication`, `CustomerProfile`, `Product`, `VendorOffer`, `Order`, and `RefundRecord`.
- **Vendor Reports (`GET /api/v1/vendors/{uuid}/reports/{summary,sales,orders,products,finance}/`):** Live per-vendor operational sales, SKU rankings, order/delivery distributions, and refund breakdowns.

---

## 2. Vendor, Brand, Product & Offer Relationship Diagram

```mermaid
erDiagram
    User ||--o| CustomerProfile : has
    User ||--o{ VendorMembership : belongs_to
    User ||--o{ VendorApplication : submits
    VendorApplication }o--o| Vendor : approves_to
    Vendor ||--o{ VendorMembership : has_team
    Vendor ||--o| VendorShippingProfile : configures
    Vendor ||--o{ VendorOffer : publishes
    Category ||--o{ Category : parent_of
    Category ||--o{ CategoryAttribute : defines
    CategoryAttribute ||--o{ AttributeOption : constrains
    Category ||--o{ Product : classifies
    Brand ||--o{ Product : brands
    Product ||--o{ ProductVariant : has_variations
    Product ||--o{ ProductMedia : displays
    ProductVariant ||--o{ ProductMedia : optional_variant_media
    ProductVariant ||--o{ VendorOffer : offered_via
    VendorOffer ||--|| Inventory : tracks
    Inventory ||--o{ StockMovement : audits
```

---

## 3. Authoritative Category Taxonomy (Verified vs. Proposed)

### Repository Verification Status
Inspection of `backend/apps/catalog/migrations/` (`0001_initial.py` through `0003_catalogmoderationlog_target_type_and_more.py`) confirms there is **no category or brand seed migration** in the repository (only `accounts/migrations/0002_seed_initial_rbac.py` uses `RunPython` for RBAC). Inspecting the live local development database confirms only test/QA fixture rows currently exist:
- **Verified Existing in Local Repository/DB (QA fixtures only):** `Category(slug="qa-electronics")`, `Brand(slug="qa-soundcore")`. **Do not delete or overwrite QA fixtures.**
- **Proposed Marketplace Demo Taxonomy (To Be Created in Stage 2A):** `8` top-level container categories (`depth=0`, `allows_products=false`) and `26` sellable leaf categories (`depth=1`, `allows_products=true`), totaling **`34` proposed categories**. All product imports must strictly reference one of the `26` leaf category slugs below, and both this document and [`dataset-manifest.example.json`](demo-data/dataset-manifest.example.json) share **100% identical slugs**.

| Root Slug (`depth=0`, `allows_products=false`) | Leaf Slug (`depth=1`, `allows_products=true`) | Leaf Display Name | Vendors | Offers |
|---|---|---|---:|---:|
| `electronics` | `electronics-smartphones-accessories` | Smartphones & Accessories | 7 | 70 |
| `electronics` | `electronics-laptops-notebooks` | Laptops & Notebooks | 6 | 60 |
| `electronics` | `electronics-tablets-ereaders` | Tablets & E-Readers | 4 | 40 |
| `electronics` | `electronics-televisions-monitors` | Televisions & Monitors | 5 | 50 |
| `electronics` | `electronics-audio-headphones-speakers` | Audio, Headphones & Speakers | 6 | 60 |
| `electronics` | `electronics-cameras-photography` | Cameras & Photography | 4 | 40 |
| `electronics` | `electronics-computer-peripherals` | Computer Peripherals | 6 | 60 |
| `electronics` | `electronics-home-appliances` | Home Appliances | 4 | 40 |
| `electronics` | `electronics-networking-smart-home` | Networking & Smart Home | 4 | 40 |
| `electronics` | `electronics-gaming-consoles-gear` | Gaming Consoles & Gear | 4 | 40 |
| `clothing-apparel` | `clothing-mens-apparel` | Men's Apparel | 5 | 50 |
| `clothing-apparel` | `clothing-womens-apparel` | Women's Apparel | 5 | 50 |
| `clothing-apparel` | `clothing-kids-apparel` | Kids' Apparel | 2 | 20 |
| `footwear` | `footwear-running-sports` | Running & Sports Shoes | 4 | 40 |
| `footwear` | `footwear-casual-sneakers` | Casual Sneakers | 2 | 20 |
| `footwear` | `footwear-formal-ethnic` | Formal & Ethnic Footwear | 2 | 20 |
| `beauty-cosmetics` | `beauty-skincare` | Skincare | 4 | 40 |
| `beauty-cosmetics` | `beauty-haircare-fragrance` | Haircare & Fragrance | 4 | 40 |
| `home-kitchen` | `home-kitchen-appliances` | Kitchen Appliances | 4 | 40 |
| `home-kitchen` | `home-cookware-living` | Cookware & Home Living | 4 | 40 |
| `sports-fitness` | `sports-fitness-equipment` | Fitness Equipment | 3 | 30 |
| `sports-fitness` | `sports-outdoor-team` | Outdoor & Team Sports | 3 | 30 |
| `watches-bags-accessories` | `accessories-watches` | Watches & Timepieces | 2 | 20 |
| `watches-bags-accessories` | `accessories-bags-luggage` | Bags, Backpacks & Luggage | 2 | 20 |
| `grocery-lifestyle` | `grocery-pantry-beverages` | Pantry & Beverages | 2 | 20 |
| `grocery-lifestyle` | `grocery-snacks-staples` | Snacks & Daily Staples | 2 | 20 |
| **8 Root Nodes** | **26 Leaf Nodes** | **Exact Authoritative Taxonomy Total** | **100** | **1,000** |

*(Correction check: Electronics has 10 leaves + 16 non-electronics leaves across 7 verticals = **26 sellable leaf nodes** + **8 root containers** = **34 total proposed categories**; verified consistently across both tables and manifest.)*

---

## 4. Database Constraints & Exact Canonical Product / Offer Reconciliation

### Exact Allocation: 700 Canonical Products and 1,000 Vendor Offers
Every `VendorOffer` created during Stage 2 MUST satisfy `offer_services.create_vendor_offer()`:
1. `vendor.status == VendorStatus.APPROVED` (verified at offer creation time).
2. `product.moderation_status == ModerationStatus.APPROVED` and `product.is_active == True` and `product.merged_into_id is None`.
3. `product_variant.is_active == True`.
4. Unique `(vendor, vendor_sku)` and unique `(vendor, product_variant)`.

To meet `700` canonical products, `1,000` vendor offers, and active moderation/onboarding workflows **without violating any eligibility rule**:

#### A. Canonical Product Reconciliation (Total = `700` exact)
1. **Group A — Offer-Bearing Approved Canonical Products (`660` products -> `1,000` offers):**
   - **Exclusive Single-Vendor Approved Products (`440` products):** `440 × 1 = 440` offers.
   - **Shared Multi-Vendor Approved Products (`220` products -> `560` offers):**
     - `140` dual-vendor products × `2` competing offers each = `280` offers
     - `40` tri-vendor products × `3` competing offers each = `120` offers
     - `40` quad-vendor flagship products × `4` competing offers each = `160` offers
   - **Group A Sum:** `440 + 140 + 40 + 40 = 660` canonical products; `440 + 280 + 120 + 160 = 1,000` offers.
2. **Group B — Non-Offer-Bearing Lifecycle / Moderation Queue Products (`40` products -> `0` offers):**
   - `15` `pending_review` (vendor-proposed canonical products awaiting admin moderation) -> `0` offers
   - `10` `changes_requested` (vendor proposals with moderator feedback) -> `0` offers
   - `5` `draft` (unsubmitted admin/vendor product drafts) -> `0` offers
   - `6` `rejected` (moderation rejections with `rejection_reason` + `CatalogModerationLog`) -> `0` offers
   - `4` `suspended` (`is_active=False`, suspended from marketplace) -> `0` offers
   - **Group B Sum:** `15 + 10 + 5 + 6 + 4 = 40` canonical products (`0` offers).
3. **Combined Canonical Total:** `660 + 40 = 700` exact canonical products.

#### B. Vertical Product & Offer Allocation Matrix
| Vertical | Vendors | Approved Products (With Offers) | Queue / Moderation Products (`0` Offers) | Total Canonical Products | Expected Variants | Total Offers |
|---|---:|---:|---:|---:|---:|---:|
| Electronics (10 leaf categories) | 50 | 305 | 20 | 325 | 440 | 500 |
| Clothing & Apparel | 12 | 82 | 4 | 86 | 172 | 120 |
| Footwear | 8 | 54 | 3 | 57 | 114 | 80 |
| Beauty & Cosmetics | 8 | 55 | 4 | 59 | 74 | 80 |
| Home & Kitchen | 8 | 58 | 3 | 61 | 72 | 80 |
| Sports & Fitness | 6 | 42 | 3 | 45 | 58 | 60 |
| Watches, Bags & Accessories | 4 | 32 | 2 | 34 | 40 | 40 |
| Grocery & Lifestyle | 4 | 32 | 1 | 33 | 36 | 40 |
| **Total** | **100** | **660** | **40** | **700** | **1,006** | **1,000** |

#### C. Offer Status & Out-of-Stock Clarification (Total = `1,000` exact)
Because ClickBuy models out-of-stock at the `Inventory` layer (`quantity_available <= 0`) rather than as an `OfferStatus` enum value (`draft`, `active`, `paused`, `suspended`, `archived`), **out-of-stock active offers are INCLUDED IN the 900 `active` offer count, NOT additional to 1,000**:

| `VendorOffer.status` | `moderation_status` | Inventory Condition | Count |
|---|---|---|---:|
| `active` | `approved` | **In-stock** (`quantity_available > 0`, incl. ~60 low-stock `<= threshold`) | 880 |
| `active` | `approved` | **Out-of-stock** (`quantity_on_hand = 0`, `is_in_stock = False`) | 20 |
| **Subtotal `active`** | `approved` | *(880 in-stock + 20 out-of-stock)* | **900** |
| `paused` | `approved` | Positive stock (`quantity_on_hand > 0`), paused by vendor | 40 |
| `draft` | `approved` | Draft offers not yet published | 30 |
| `suspended` | `suspended` | Platform-suspended offers (`CatalogModerationLog` recorded; includes `20` offers on `2` post-creation suspended vendors) | 20 |
| `archived` | `approved` | Retired vendor SKUs | 10 |
| **Total Vendor Offers** | — | **Strictly `<= 1,000` reconciled total** | **1,000** |

#### D. Vendor Count & Onboarding Queue Reconciliation (`100` Vendors -> `1,000` Offers)
- All **100 marketplace seller `Vendor` records** (10 offers each = `1,000` offers) are created as `VendorStatus.APPROVED` during offer creation so every `create_vendor_offer()` call obeys eligibility.
- To test vendor suspension cleanly without creating invalid offers: `98` vendors remain `VendorStatus.APPROVED` (`980` offers), and `2` of the 100 vendors (`20` offers) are transitioned afterward via admin suspension (`suspend_vendor()` -> `VendorStatus.SUSPENDED`), with their `20` offers transitioning cleanly to `suspended` (included in the `20` suspended offers above).
- Separately, **`6` onboarding-only applicant records** (`4` pending/review: `2` `submitted`, `1` `under_review`, `1` `info_requested`; plus `2` `rejected` historical applications) are created in `VendorApplication` with **`0` `Vendor` rows and `0` `VendorOffer` rows** so the Admin Onboarding Queue UI displays active & rejected history realistically.

---

## 5. Safe Synthetic Vendor Provisioning (Zero Weakening of Real Onboarding)

### Verified Onboarding Contract (`backend/apps/vendors/`)
- **`BusinessType.choices`:** `individual`, `sole_proprietorship`, `partnership`, `llp`, `private_limited`, `public_limited`, `other`.
- **`VendorApplicationWriteSerializer`:** Validates `desired_slug` (`SlugField`), `business_email` (`EmailField`), and `business_type` (`ChoiceField`), allowing partial drafts.
- **`REQUIRED_SUBMISSION_FIELDS` (enforced by `submit_vendor_application()`):** `legal_name`, `store_name`, `business_type`, `business_email`, `business_phone`, `country`, `state`, `city`, `address_line`, `postal_code`, `applicant_designation`.
- **Service Gateways:**
  - `submit_vendor_application()` returns `403 email_verification_required` unless `applicant.is_email_verified is True`.
  - `upload_application_document()` validates `{"pdf", "png", "jpg", "jpeg"}` up to `5 MB` and writes privately to `PRIVATE_MEDIA_ROOT` (`DocumentType` choices: `business_registration`, `tax_certificate`, `identity_proof`, `address_proof`, `bank_proof`, `other`).
  - `approve_vendor_application()` requires `status in {submitted, under_review}`, atomically creates `Vendor` (`APPROVED`) + `VendorMembership` (`vendor_owner`, `ACTIVE`), appends `VendorApplicationHistory`, and sends an email via `send_mail()`.

### Strict Demo-Only Controls & Environment Restrictions
1. **Never Weaken Public Auth or Onboarding APIs:** HTTP endpoints (`/api/v1/auth/register/`, `/api/v1/vendors/applications/...`) remain untouched. Email verification, RBAC checks, and document validation are never bypassed in serializers, views, or production services.
2. **Environment Guard on Management Command:** Any Stage 2 CLI command (`load_demo_dataset`) MUST check at startup that `settings.DJANGO_SETTINGS_MODULE != "config.settings.prod"` and refuse execution in production environments unless explicitly running in local/development/staging demo mode. During bulk execution, the command configures `django.core.mail.backends.locmem.EmailBackend` in memory so `approve_vendor_application()` emails do not trigger external SMTP traffic.
3. **No Fabricated Legal/Tax Identifiers:**
   - Do **not** generate synthetic 15-character GSTINs, 10-character PANs, Aadhaar numbers, bank IFSC/account numbers, or real Indian corporate registry CINs.
   - `registration_number` must strictly use non-legal placeholder strings such as `DEMO-SYNTH-V001` through `DEMO-SYNTH-V100`.
   - Emails must strictly use RFC 2606 domains (`owner.001@vendor.clickbuy.example`, `support.001@vendor.clickbuy.example`).
   - Synthetic uploaded `VendorApplicationDocument` PDFs (`business_registration` only, stored inside `PRIVATE_MEDIA_ROOT`) must visibly render `"CLICKBUY SYNTHETIC DEMO PLACEHOLDER — NO LEGAL OR KYC VALIDITY"` inside the document body.
4. **Provisioning Flow:** Each of the 100 synthetic vendor owners is created via CLI user bootstrap (with `is_email_verified=True` set **only inside the CLI demo seeder**), granted `registered_customer` role + `CustomerProfile`, then processed through `create_vendor_application()` -> `upload_application_document()` -> `submit_vendor_application()` -> `start_application_review()` -> `approve_vendor_application()` -> `VendorShippingProfile` configuration, and assigned **only** `vendor`-scoped `VendorMembership` (never `platform` RBAC or `is_staff`/`is_superuser`).

---

## 6. External Data-Source Matrix: Separated Metadata vs. Image Licensing

Under ClickBuy's licensing policy: **a repository's MIT License applies ONLY to software/compilation metadata explicitly created by that author — NEVER automatically to third-party retail product photos, brand logos, or scraped CDN images.** No asset whose commercial demo redistribution permission is unverified may be downloaded or imported.

| Source | Approval Status | Metadata Licence | Image / Media Licence | Unresolved Risk & Attribution Obligations | Demo Usage Rule |
|---|---|---|---|---|---|
| **Self-Authored Synthetic Data + Pillow Studio Renders / Verified CC0 Photos** | **`verified`** | Internal synthetic generation (`ClickBuy`) | Internal Pillow procedural studio WebP renders or individually verified `CC0` / Public Domain assets | Zero copyright/trademark encumbrance; strictly fictional brands (`AetherTech`, `VoltPeak`, `LoomCraft`, `PureBotanics`, etc.) | **Default fallback & primary choice** whenever external image rights cannot be proven |
| **Open Food Facts** ([world.openfoodfacts.org](https://world.openfoodfacts.org)) | **`conditional`** | **ODbL 1.0** (database) / **DbCL 1.0** (contents) | **CC BY-SA 3.0** (contributor photos only; filter out any restricted/proprietary tags) | Mandatory ODbL notice (*"Contains data from Open Food Facts, available under ODbL"*) + CC BY-SA author/source credit stored in `DemoImportRecord` & docs; share-alike applies to derivative modified images | Permitted for **`grocery-lifestyle`** (~33 canonical products) when metadata/image attribution fields are populated and completeness filters pass |
| **Open Beauty Facts** ([world.openbeautyfacts.org](https://world.openbeautyfacts.org)) | **`conditional`** | **ODbL 1.0** (database) / **DbCL 1.0** (contents) | **CC BY-SA 3.0** (contributor photos) | Mandatory ODbL database notice + CC BY-SA image attribution stored in `DemoImportRecord`; must pair missing technical specs synthetically | Permitted for **`beauty-cosmetics`** (~40 records) when attribution metadata is stored |
| **Open Icecat** ([icecat.com](https://icecat.com)) | **`conditional`** | **Open Icecat Open Content License** (free account registration required; strictly limited to participating sponsoring brands) | **Open Icecat Open Content License** (sponsoring-brand manufacturer images only; Full Icecat brands paywalled/excluded) | Requires active registered Open Icecat account & runtime verification that each brand/MPN belongs to the free Open Icecat feed | Permitted for **`electronics`** only if Open Icecat credentials are supplied and brand participation is verified; otherwise **skip** and use `verified` synthetic items |
| **Kaggle Fashion Product Images (`paramaggarwal`)** ([kaggle.com](https://www.kaggle.com/datasets/paramaggarwal/fashion-product-images-dataset)) | **Metadata: `conditional` · Images: `pending_review` (Excluded unless cleared)** | **MIT License** (covers Kaggle CSV/JSON structural metadata & compilation) | **Unverified third-party retail photography (`images/<id>.jpg`)** — photographer/brand redistribution rights **not** granted by MIT file license | Many bundled JPGs show branded retail footwear/apparel (`Nike`, `Puma`, `Adidas` trademarks/studio shots); commercial demo asset redistribution is unverified | Structured color/article-type/season **metadata** may inform synthetic/derived apparel attributes with fictionalized titles, but **bundled `<id>.jpg` files MUST NOT be imported** unless licensing is cleared; use Pillow studio cards or `CC0` photos instead |
| **DummyJSON Products API** ([dummyjson.com/products](https://dummyjson.com/products)) | **Metadata: `conditional` · CDN Images: `pending_review` (Excluded unless cleared)** | **MIT License** (applies to DummyJSON software project/mock schemas) | **Unverified external URLs (`cdn.dummyjson.com`)** containing depictions of trademarked third-party hardware/goods; sandbox API forbids abusive scraping | No explicit image-redistribution license is documented for third-party retail photos served by DummyJSON CDN | Mock numeric templates (weight, dimensions, warranty structure) may seed **synthetic fictionalized items** from a single local JSON snapshot; **do NOT download or import unverified `cdn.dummyjson.com` photos** |
| **Amazon Reviews 2023 Metadata (`McAuley-Lab`)** | **`excluded`** | Academic / non-commercial research use only | External Amazon retail CDN URLs (copyrighted / non-commercial excluded) | Explicitly restricted to research benchmarks; no commercial or live public marketplace demo redistribution grant | **Strictly excluded** from extraction, staging, and seeding |

> **Golden Verification Rule for Stage 2B Image Staging:** Any external image lacking an unambiguous license record (`CC BY-SA` with attribution, `CC0` / Public Domain, or verified `Open Icecat` sponsoring-brand asset) is **blocked from download/import**; the normalizer automatically substitutes a `verified` Pillow procedural WebP card so 100% of imported media has provable reuse status.

---

## 7. Complete Provenance, Foreign-Key Dependencies & Safe Cleanup Design

### A. Full Entity Scope Recorded in `DemoImportRecord`
Every Stage 2 and Stage 3 persisted object gets a corresponding `DemoImportRecord` (`batch`, `entity_type`, `external_id`, `target_app_label`, `target_model`, `target_public_id`, `target_pk`, `classification`, `source_name`, `source_url`, `metadata_license`, `image_license`, `attribution_text`, `payload_sha256`, `media_relative_path`, `created_at`):

| Provisioning Stage | Exact Database Entities Tracked | Media / Side Files Tracked |
|---|---|---|
| **Stage 2A (Taxonomy)** | `Category`, `CategoryAttribute`, `AttributeOption`, `Brand` | — |
| **Stage 2C (Vendors)** | `User`, `CustomerProfile`, `UserPreference`, `UserRole`, `VendorApplication`, `VendorApplicationDocument`, `VendorApplicationHistory`, `Vendor`, `VendorMembership`, `VendorShippingProfile`, `AuditLog` (if created during admin actions) | Private PDF path under `PRIVATE_MEDIA_ROOT` (`VendorApplicationDocument.file`) |
| **Stage 2C (Catalogue & Offers)** | `Product`, `ProductVariant`, `ProductMedia`, `CatalogModerationLog`, `VendorOffer`, `Inventory`, `StockMovement`, `Notification` (if low-stock triggered) | Public WebP/JPG path under `MEDIA_ROOT` (`ProductMedia.image`) |
| **Stage 3 (Commerce Simulation)** | `User`, `CustomerProfile`, `UserPreference`, `UserRole`, `Address`, `Cart`, `CartItem`, `CheckoutSubmission`, `Order`, `VendorOrder`, `OrderItem`, `OrderStatusHistory`, `PaymentAttempt`, `Shipment`, `ShipmentEvent`, `ReturnRequest`, `ReturnItem`, `ReturnStatusHistory`, `RefundRecord` | — |

### B. Verified Foreign-Key `PROTECT` Chains & Exact Reverse Deletion Order
Based on inspected `models.py` definitions, PostgreSQL **`on_delete=models.PROTECT`** constraints enforce this exact cleanup order (skipping an ancestor causes `ProtectedError`):

1. **`RefundRecord`** (`order` -> `PROTECT`, `vendor_order` -> `PROTECT`)
2. **`ReturnRequest`** (cascades `ReturnItem`, `ReturnStatusHistory`; **MUST precede `OrderItem` & `User`** because `ReturnItem.order_item` and `ReturnRequest.user` are `PROTECT`)
3. **`Shipment`** (cascades `ShipmentEvent`; **MUST precede `Vendor`** because `Shipment.vendor` is `PROTECT`)
4. **`Order`** (cascades `VendorOrder`, `OrderItem`, `OrderStatusHistory`, `PaymentAttempt`; **MUST precede `CheckoutSubmission`, `User`, `Vendor`, `VendorOffer`** due to `PROTECT`)
5. **`CheckoutSubmission`** (**MUST precede `Cart` and `User`** due to `PROTECT`)
6. **`Cart`** (cascades `CartItem`)
7. **`StockMovement` -> `Inventory` -> `VendorOffer`** (`VendorOffer.vendor` and `VendorOffer.product_variant` are `PROTECT`)
8. **`ProductMedia` -> `ProductVariant` -> `CatalogModerationLog` -> `Product`** (delete `Product` only after `VendorOffer` is cleared; handle `merged_into` self-FK safely by nulling `merged_into` within batch first)
9. **`VendorShippingProfile` -> `VendorApplicationDocument` -> `VendorApplicationHistory` -> `VendorApplication` -> `VendorMembership` -> `Vendor`** (`previous_application` on `VendorApplication` nulled before delete)
10. **`Notification` -> `Address` -> `UserPreference` -> `UserRole` -> `CustomerProfile` -> `User`** (clear `User` last among customer/vendor actors; delete `AuditLog` / `CatalogModerationLog` entries referencing actor or null actor where non-batch)
11. **`Brand` -> `Category` (leaf `depth=1` before root `depth=0`)** (`CategoryAttribute` & `AttributeOption` cascade from `Category`, `Product.category` and `Category.parent` are `PROTECT`)

### C. Shared-Media Protection & Cross-Reference / Manual-Edit Safety Guards
1. **Shared-Media Protection:** Before unlinking any file path (`ProductMedia.image.name` or `VendorApplicationDocument.file.name`) from disk storage, `cleanup_demo_dataset` queries ALL remaining `ProductMedia` / `VendorApplicationDocument` rows **outside** the target deletion set sharing that exact relative storage path (`exists()` check). If another retained row references the file, the DB row is removed but the underlying disk file is **preserved**.
2. **Unrelated Cross-Reference Guard (Zero Orphan/Breakage Guarantee):**
   - If a demo `Category`, `Brand`, `Product`, `ProductVariant`, `Vendor`, or `VendorOffer` is referenced by **any non-batch object** (e.g., a manually created QA `VendorOffer` referencing a demo `ProductVariant`, a manual `Product` inside a demo `Category`, or a manual `Order` referencing a demo `VendorOffer`), `cleanup_demo_dataset` **refuses to delete** that shared entity and logs a clear `"protected_by_external_reference"` warning.
3. **Manual Modification Detection:**
   - Each `DemoImportRecord` stores a deterministic `payload_sha256` computed from key editable fields at seed time. Before overwriting (on re-import) or deleting (on cleanup), the command checks whether the current live DB state diverges from `payload_sha256` (or `updated_at > seeded_at + 1s`).
   - By default, manually edited records are **protected and skipped** (overridable only via an explicit `--include-manually-modified` CLI flag documented in the dry-run summary).
4. **Mandatory Dry-Run Preview & Confirmation Gate:**
   - Executing `cleanup_demo_dataset --batch clickbuy-demo-v1` defaults to **read-only dry-run mode**, emitting exact planned deletion counts per entity type, blocked external references, manually edited records to be skipped, and disk media paths slated for removal.
   - Destructive deletion requires **both** `--execute` AND an explicit typed confirmation (`--confirm-batch clickbuy-demo-v1` or interactive prompt typing the exact batch ID).

---

## 8. Manifest JSON Schema & Authoritative Payload Examples

All manifests must validate against the **formal JSON Schema (Draft 2020-12)** below prior to extraction or import:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://clickbuy.local/schemas/demo-dataset-manifest.schema.json",
  "title": "ClickBuy Demo Dataset Manifest Schema",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "$schema",
    "manifest_version",
    "dataset_batch_id",
    "status",
    "description",
    "locale_defaults",
    "data_classifications",
    "vendor_distribution",
    "catalogue_targets",
    "data_sources",
    "excluded_sources",
    "idempotency_and_provenance_policy",
    "future_simulation_targets"
  ],
  "properties": {
    "$schema": { "type": "string", "minLength": 1 },
    "manifest_version": { "type": "string", "pattern": "^[0-9]+\\.[0-9]+\\.[0-9]+$" },
    "dataset_batch_id": { "type": "string", "pattern": "^[a-z0-9-]+$", "minLength": 3, "maxLength": 64 },
    "status": { "type": "string", "enum": ["proposed_example_only", "approved_draft", "locked_release"] },
    "description": { "type": "string", "minLength": 10 },
    "locale_defaults": {
      "type": "object",
      "additionalProperties": false,
      "required": ["country", "currency", "language", "timezone"],
      "properties": {
        "country": { "type": "string", "const": "IN" },
        "currency": { "type": "string", "const": "INR" },
        "language": { "type": "string", "const": "en" },
        "timezone": { "type": "string", "const": "Asia/Kolkata" }
      }
    },
    "data_classifications": {
      "type": "object",
      "additionalProperties": false,
      "required": ["real_public_source", "public_dataset_derived", "synthetic"],
      "properties": {
        "real_public_source": { "type": "string", "minLength": 5 },
        "public_dataset_derived": { "type": "string", "minLength": 5 },
        "synthetic": { "type": "string", "minLength": 5 }
      }
    },
    "vendor_distribution": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "total_vendors",
        "target_offers_per_vendor",
        "total_target_offers",
        "vendor_status_mix",
        "onboarding_queue_demo_applicants",
        "vertical_allocation"
      ],
      "properties": {
        "total_vendors": { "type": "integer", "const": 100 },
        "target_offers_per_vendor": { "type": "integer", "const": 10 },
        "total_target_offers": { "type": "integer", "const": 1000 },
        "vendor_status_mix": {
          "type": "object",
          "additionalProperties": false,
          "required": ["approved_remaining", "approved_then_suspended_qa"],
          "properties": {
            "approved_remaining": { "type": "integer", "minimum": 0 },
            "approved_then_suspended_qa": { "type": "integer", "minimum": 0 }
          }
        },
        "onboarding_queue_demo_applicants": {
          "type": "object",
          "additionalProperties": false,
          "required": ["submitted_or_under_review_or_info_requested", "rejected_history", "offers_created"],
          "properties": {
            "submitted_or_under_review_or_info_requested": { "type": "integer", "minimum": 0 },
            "rejected_history": { "type": "integer", "minimum": 0 },
            "offers_created": { "type": "integer", "const": 0 }
          }
        },
        "vertical_allocation": {
          "type": "array",
          "minItems": 8,
          "maxItems": 8,
          "items": {
            "type": "object",
            "additionalProperties": false,
            "required": ["root_category_slug", "vendor_count", "target_offers", "subcategories"],
            "properties": {
              "root_category_slug": { "type": "string", "pattern": "^[a-z0-9-]+$" },
              "vendor_count": { "type": "integer", "minimum": 1 },
              "target_offers": { "type": "integer", "minimum": 10 },
              "subcategories": {
                "type": "array",
                "minItems": 2,
                "items": {
                  "type": "object",
                  "additionalProperties": false,
                  "required": ["slug", "vendors", "target_offers", "verified_in_repo_before_stage2"],
                  "properties": {
                    "slug": { "type": "string", "pattern": "^[a-z0-9-]+$" },
                    "vendors": { "type": "integer", "minimum": 1 },
                    "target_offers": { "type": "integer", "minimum": 10 },
                    "verified_in_repo_before_stage2": { "type": "boolean" }
                  }
                }
              }
            }
          }
        }
      }
    },
    "catalogue_targets": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "canonical_products_total",
        "approved_offer_bearing_products",
        "moderation_queue_zero_offer_products",
        "canonical_variants_estimated",
        "vendor_offers_total",
        "multi_vendor_overlap_strategy",
        "product_moderation_status_mix",
        "offer_status_and_stock_mix"
      ],
      "properties": {
        "canonical_products_total": { "type": "integer", "const": 700 },
        "approved_offer_bearing_products": { "type": "integer", "const": 660 },
        "moderation_queue_zero_offer_products": { "type": "integer", "const": 40 },
        "canonical_variants_estimated": { "type": "integer", "minimum": 700 },
        "vendor_offers_total": { "type": "integer", "const": 1000 },
        "multi_vendor_overlap_strategy": {
          "type": "object",
          "additionalProperties": false,
          "required": [
            "exclusive_single_vendor_approved",
            "dual_vendor_approved",
            "tri_vendor_approved",
            "quad_vendor_approved",
            "non_offer_moderation_pool"
          ],
          "properties": {
            "exclusive_single_vendor_approved": { "$ref": "#/$defs/poolBucket" },
            "dual_vendor_approved": { "$ref": "#/$defs/poolBucket" },
            "tri_vendor_approved": { "$ref": "#/$defs/poolBucket" },
            "quad_vendor_approved": { "$ref": "#/$defs/poolBucket" },
            "non_offer_moderation_pool": { "$ref": "#/$defs/poolBucket" }
          }
        },
        "product_moderation_status_mix": {
          "type": "object",
          "additionalProperties": false,
          "required": ["approved", "pending_review", "changes_requested", "draft", "rejected", "suspended"],
          "properties": {
            "approved": { "type": "integer", "const": 660 },
            "pending_review": { "type": "integer", "minimum": 0 },
            "changes_requested": { "type": "integer", "minimum": 0 },
            "draft": { "type": "integer", "minimum": 0 },
            "rejected": { "type": "integer", "minimum": 0 },
            "suspended": { "type": "integer", "minimum": 0 }
          }
        },
        "offer_status_and_stock_mix": {
          "type": "object",
          "additionalProperties": false,
          "required": [
            "out_of_stock_included_inside_active",
            "active_in_stock",
            "active_out_of_stock",
            "paused",
            "draft",
            "suspended",
            "archived"
          ],
          "properties": {
            "out_of_stock_included_inside_active": { "type": "boolean", "const": true },
            "active_in_stock": { "type": "integer", "minimum": 1 },
            "active_out_of_stock": { "type": "integer", "minimum": 0 },
            "paused": { "type": "integer", "minimum": 0 },
            "draft": { "type": "integer", "minimum": 0 },
            "suspended": { "type": "integer", "minimum": 0 },
            "archived": { "type": "integer", "minimum": 0 }
          }
        }
      }
    },
    "data_sources": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "source_id",
          "name",
          "url",
          "metadata_approval_status",
          "image_approval_status",
          "metadata_license",
          "image_license",
          "attribution_required",
          "allow_image_download",
          "classification",
          "target_verticals",
          "expected_canonical_records",
          "notes"
        ],
        "properties": {
          "source_id": { "type": "string", "pattern": "^[a-z0-9_]+$" },
          "name": { "type": "string", "minLength": 3 },
          "url": { "type": ["string", "null"] },
          "metadata_approval_status": { "type": "string", "enum": ["verified", "conditional", "pending_review", "excluded"] },
          "image_approval_status": { "type": "string", "enum": ["verified", "conditional", "pending_review", "excluded"] },
          "metadata_license": { "type": "string", "minLength": 2 },
          "image_license": { "type": "string", "minLength": 2 },
          "attribution_required": { "type": "boolean" },
          "allow_image_download": { "type": "boolean" },
          "classification": { "type": "string", "enum": ["real_public_source", "public_dataset_derived", "synthetic"] },
          "target_verticals": { "type": "array", "minItems": 1, "items": { "type": "string" } },
          "expected_canonical_records": { "type": "integer", "minimum": 0 },
          "notes": { "type": "string" }
        }
      }
    },
    "excluded_sources": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["source_id", "name", "url", "approval_status", "reason"],
        "properties": {
          "source_id": { "type": "string", "pattern": "^[a-z0-9_]+$" },
          "name": { "type": "string" },
          "url": { "type": ["string", "null"] },
          "approval_status": { "type": "string", "const": "excluded" },
          "reason": { "type": "string", "minLength": 10 }
        }
      }
    },
    "idempotency_and_provenance_policy": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "demo_marker_strategy",
        "vendor_email_domain",
        "customer_email_domain",
        "natural_upsert_keys",
        "changed_manifest_policy",
        "manual_edit_policy",
        "partial_import_resume_policy",
        "dry_run_isolation_policy",
        "cleanup_confirmation_policy"
      ],
      "properties": {
        "demo_marker_strategy": { "type": "string", "minLength": 10 },
        "vendor_email_domain": { "type": "string", "pattern": "\\.(example|invalid)$" },
        "customer_email_domain": { "type": "string", "pattern": "\\.(example|invalid)$" },
        "natural_upsert_keys": { "type": "object", "additionalProperties": { "type": "string" } },
        "changed_manifest_policy": { "type": "string", "minLength": 5 },
        "manual_edit_policy": { "type": "string", "minLength": 5 },
        "partial_import_resume_policy": { "type": "string", "minLength": 5 },
        "dry_run_isolation_policy": { "type": "string", "minLength": 5 },
        "cleanup_confirmation_policy": { "type": "string", "minLength": 5 }
      }
    },
    "future_simulation_targets": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "stage",
        "synthetic_customers",
        "simulated_parent_orders",
        "target_vendor_sub_orders",
        "time_horizon_days",
        "payment_outcomes",
        "fulfilment_outcomes",
        "notes"
      ],
      "properties": {
        "stage": { "type": "string" },
        "synthetic_customers": { "type": "integer", "minimum": 1 },
        "simulated_parent_orders": { "type": "integer", "minimum": 1 },
        "target_vendor_sub_orders": { "type": "string" },
        "time_horizon_days": { "type": "integer", "minimum": 1 },
        "payment_outcomes": { "type": "object", "additionalProperties": { "type": "number", "minimum": 0, "maximum": 1 } },
        "fulfilment_outcomes": { "type": "object", "additionalProperties": { "type": "number", "minimum": 0, "maximum": 1 } },
        "notes": { "type": "string" }
      }
    }
  },
  "$defs": {
    "poolBucket": {
      "type": "object",
      "additionalProperties": false,
      "required": ["canonical_products", "offers_per_product", "total_offers"],
      "properties": {
        "canonical_products": { "type": "integer", "minimum": 0 },
        "offers_per_product": { "type": "integer", "minimum": 0 },
        "total_offers": { "type": "integer", "minimum": 0 }
      }
    }
  }
}
```

### Canonical Record Payload Snippets (Aligned with Serializers & Section 3 Slugs)
- **Vendor Record (`vendors.jsonl`):** Uses `"registration_number": "DEMO-SYNTH-V001"` (never real GSTIN/PAN), `owner_user.email`: `"owner.001@vendor.clickbuy.example"`, `business_type`: `"private_limited"` (`BusinessType`), and 11 `REQUIRED_SUBMISSION_FIELDS` matching `VendorApplicationWriteSerializer`.
- **Taxonomy (`taxonomy.json`):** Leaf `"slug": "electronics-smartphones-accessories"` under `"parent_slug": "electronics"`, matching Section 3 exactly.
- **Canonical Product (`products.jsonl`):** `"category_slug": "electronics-smartphones-accessories"`, `"brand_slug": "aethertech"` (fictional synthetic brand), `"specifications"` strictly containing non-variant category attributes (`warranty_months`, `weight_grams`, `battery_mah`, `supports_5g`), `"variants"` strictly containing variant-axis attributes (`color`, `storage_gb`).
- **Vendor Offer (`offers.jsonl`):** References active `"product_variant"` under an `APPROVED` vendor & `APPROVED` product, setting `"price"`, `"compare_at_price"`, `"currency": "INR"`, `"initial_quantity"`, `"low_stock_threshold"`.

---

## 9. Idempotency, Failure Resume & Zero-Side-Effect Dry-Run Behavior

### A. Ingestion Lifecycle Scenarios
1. **Unchanged Existing Batch (`status == "completed"`, identical `manifest_sha256`):** Default re-run is a strict idempotent skip; logs existing `DemoImportRecord` counts without duplicating users, vendors, products, offers, or `StockMovement` entries.
2. **Changed `manifest_version` or `manifest_sha256` on Existing `batch_id`:** Blocked by default (`ManifestConflictError` / non-zero CLI exit) to protect batch reproducibility. Requires either bumping `dataset_batch_id` (e.g., `clickbuy-demo-v2`) for clean version isolation, or passing `--allow-manifest-upgrade` for additive/safe updates.
3. **Manually Modified Seeded Records:** Detected by comparing current live DB field digests against `DemoImportRecord.payload_sha256`. Default mode (`--manual-edit-policy=preserve`) **skips** updating manually modified entities and emits warnings; overwriting requires `--manual-edit-policy=overwrite`.
4. **Partial / Interrupted Imports (`status == "partial"` or `"failed"`):** Each logical aggregate (one vendor+application+shipping profile, one product+variants+media, one offer+inventory) executes inside its own `transaction.atomic()` unit and writes its `DemoImportRecord` inside that same unit. Re-running queries `DemoImportRecord` first, skips already committed aggregates cleanly, retries only missing entities, and transitions batch `status` from `partial` -> `completed`.

### B. Zero-Side-Effect `--dry-run` Guarantee
Running `load_demo_dataset --dry-run` **MUST guarantee zero persistent side effects** across database, filesystem, cache/broker, and email:
1. **Database Rollback:** The entire command executes inside an outer `transaction.atomic()` savepoint with `transaction.set_rollback(True)` in a `finally` block (including rejecting/disabling any `transaction.on_commit()` hooks during dry-run).
2. **Ephemeral Media Isolation:** Both `MEDIA_ROOT` (`ProductMedia`) and `PRIVATE_MEDIA_ROOT` (`VendorApplicationDocument`) are temporarily overridden via `override_settings` to an ephemeral `tempfile.TemporaryDirectory()` cleaned up cleanly on exit — **zero files created** in live `media/` or `private_media/`.
3. **Zero Emails / Tasks / Notifications:** Uses `locmem.EmailBackend` and disables Celery dispatch (`emit_low_stock_alert.delay` patched to a no-op during `--dry-run`) so zero emails, Valkey tasks, or persistent notifications escape.

---

## 10. Stage 3 Simulation Plan, Analytics Reconciliation Gaps & Staged Roadmap

- **Stage 3 Simulation Plan (Unchanged Target Scope):** Simulate ~300 synthetic buyers (`buyer.<001..300>@customer.clickbuy.example`), realistic Indian addresses, multi-vendor carts/merges, ~600 parent orders / ~900–1,400 vendor sub-orders via real checkout/order/payment/shipment/return services (`~75%` `succeed`, `~10%` `pending` -> retry, `~15%` `fail`; `~6%` cancellations; `~8%` delivered sub-order return requests + admin simulated refunds), respecting DRF throttles cleanly in local/staging runs.
- **Analytics Reconciliation Summary:**
  - **Supported Now:** Admin overall totals (`GET /api/v1/admin/dashboard/`) and Vendor operational/sales/order/product/finance reports (`GET /api/v1/vendors/{uuid}/reports/...`).
  - **Persisted Data Ready, Endpoint Not Yet Built:** Admin GMV time-series, AOV, `PaymentAttempt` success/failure KPIs, return rates, and vendor/category leaderboards (`Order`, `PaymentAttempt`, `ReturnRequest`, `VendorOrder`, `OrderItem`).
  - **Not Modeled:** View impressions, page views, search CTR, conversion funnels, commissions/payouts.
- **Next Approved Implementation Order (After Explicit Sign-Off):**
  1. **Stage 2A:** `DemoImportBatch` & `DemoImportRecord` provenance tables, `cleanup_demo_dataset` (with dry-run + external reference + shared media + confirmation checks), JSON Schema validator CLI, and seeding the 34 curated categories (`8` root + `26` leaf), `CategoryAttribute`s, and synthetic `Brand`s.
  2. **Stage 2B:** Staging extractors for `verified`/`conditional` feeds (`Open Food Facts`, `Open Beauty Facts`, `Open Icecat` if licensed credentials supplied, `Kaggle Fashion` anonymized taxonomy metadata only, `DummyJSON` numeric schema only, plus `ClickBuy` synthetic generator + Pillow studio WebP renderer), enforcing `allow_image_download` license gates.
  3. **Stage 2C:** Idempotent `load_demo_dataset` (`--dry-run` zero-side-effect + batched execution for `100` vendors, `700` canonical products, `1,000` offers).
  4. **Stage 3:** Customer & commerce simulator + portal analytics reconciliation.
