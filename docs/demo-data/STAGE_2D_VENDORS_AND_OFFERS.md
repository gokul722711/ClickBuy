# ClickBuy — Stage 2D: Vendor Provisioning, Applications & Offer Import

- **Stage:** 2D (`100` Vendors, `6` Onboarding Applicants, `1,000` Vendor Offers, `1,000` Inventory & Stock Movements)
- **Batch Scope:** `clickbuy-demo-v1` (building on Stage 2A taxonomy + Stage 2C `700`-product catalogue)
- **Exclusions Preserved:** Zero synthetic customers, carts, checkouts, orders, payment attempts, shipments, returns, or refunds created in Stage 2D.

---

## 1. Provisioned Counts & State Reconciliation

- **Commercial Vendors (`100` exact):** Created via `create_vendor_application` -> `upload_application_document` (watermarked non-legal PDF in `PRIVATE_MEDIA_ROOT`) -> `submit_vendor_application` -> `start_application_review` -> `approve_vendor_application` + `upsert_vendor_shipping_profile`, then suspending `2` electronics vendors (`demo-vendor-049`, `demo-vendor-050`) via `suspend_vendor()` -> **`98` `approved`**, **`2` `suspended`**.
- **Onboarding-Only Applicants (`6` exact, `0` `Vendor` records):** `2` `submitted`, `1` `under_review`, `1` `info_requested` (`4` awaiting review) + `2` `rejected` with reasons and history.
- **Memberships & RBAC Isolation:** `100` active `vendor_owner` `VendorMembership` records; all vendor owner accounts strictly hold `registered_customer` + `vendor_owner` (`is_staff=False`, `is_superuser=False`, zero `platform`-scoped roles).
- **Vendor Offers (`1,000` exact via `create_vendor_offer`):**
  - Allocated `10` offers per vendor across `660` approved products (`440×1 + 140×2 + 40×3 + 40×4 = 1,000`; `0` offers on the `40` lifecycle-only products).
  - Final status split after suspending the `2` vendors' `20` offers via `moderate_vendor_offer(action="suspend")`: **`900` `active`** (`880` in-stock + `20` zero-stock), **`40` `paused`**, **`30` `draft`**, **`20` `suspended`**, **`10` `archived`**.
- **Inventory & Ledger:** `1,000` 1:1 `Inventory` records and `970` initial `RESTOCK` `StockMovement` rows (`880` active in-stock + `40` paused + `30` draft + `20` pre-suspension offers).
- **Interrupted Batch Recovery:** `import_demo_vendors_offers` permits resuming `BatchStatus.IN_PROGRESS` only when batch identity/manifest version+digest match strictly, completed Stage 2C summary and `700`/`1,145`/`700` catalogue records reconcile 1:1, and all existing owned Stage 2D registry records resolve cleanly to live database rows.
