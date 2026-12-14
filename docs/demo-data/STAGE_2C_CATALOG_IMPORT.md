# ClickBuy — Stage 2C: Taxonomy Seeding & Canonical Catalogue Import

- **Stage:** 2C (Curated Taxonomy Seeding + Canonical `Product` / `ProductVariant` / `ProductMedia` / `CatalogModerationLog` Import)
- **Source Staging Bundle:** `backend/apps/demo_data/staging/clickbuy-demo-v1/v1.1.0/`
- **Scope Exclusions Preserved:** Zero vendors, vendor applications, offers, inventory, stock movements, customers, carts, or orders are created in Stage 2C.

---

## 1. Database Safety Controls (`verify_demo_database_identity`)

Before any catalog write executes (`import_demo_catalog`):
1. Blocks `config.settings.prod` (`DJANGO_SETTINGS_MODULE`).
2. Verifies PostgreSQL engine, local safe host (`127.0.0.1` / `localhost`), and active `SELECT current_database(), current_user` matching `clickbuy` (or `test_clickbuy*` under Django's test runner).
3. Requires `--confirm-demo-import` (when `--dry-run` is not passed).
4. Leaves existing QA entities (`qa-electronics`, `qa-soundcore`, and existing QA products/vendors/offers) untouched.

---

## 2. Lifecycle State Handling via ClickBuy Services

- **`approved` (`660` products):** Created with `create_admin_product(..., publish=True)`, extra variants added via `add_product_variant()`, WebP uploaded & verified via `upload_product_media()`.
- **`draft` (`5` products):** Created with `create_admin_product(..., publish=False)`.
- **`changes_requested` (`10` products):** Transitioned via `moderate_product(..., action="request_changes")`.
- **`rejected` (`6` products):** Transitioned via `moderate_product(..., action="reject")` (`is_active=False`).
- **`suspended` (`4` products):** Created published then suspended via `moderate_product(..., action="suspend")` (`is_active=False`).
- **`pending_review` (`15` products):** Validated against `validate_category_attribute_values(..., check_required_specs=True)` + required variant checks, transitioned to `ModerationStatus.PENDING_REVIEW`, and logged in `CatalogModerationLog` (no vendors needed in Stage 2C).

All `40` lifecycle-only products are ineligible for `create_vendor_offer()`.

---

## 3. Mutable Model Digests, Recovery & Media Rollback

- Registered `compute_product_digest`, `compute_variant_digest`, and `compute_media_digest` in `safety.py` and `cleanup.py`'s `DIGEST_COMPUTERS`.
- Per-product `transaction.atomic()` checkpoints immediately persist `DemoImportRecord` rows (`PRODUCT`, `PRODUCT_VARIANT`, `PRODUCT_MEDIA`, `CATALOG_MODERATION_LOG`) so interrupted imports resume cleanly without duplicating previously committed items.
- Any media file written to `MEDIA_ROOT` inside a rolling-back per-product transaction is immediately unlinked from disk in the rollback exception handler (`_cleanup_disk_media_list`).
