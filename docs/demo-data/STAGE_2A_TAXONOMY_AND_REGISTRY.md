# ClickBuy — Stage 2A Implementation: Provenance Registry, Manifest Validation & Curated Taxonomy

- **Stage:** 2A (Provenance Registry, Manifest Validator, Safe Cleanup, Curated Taxonomy Seed)
- **Branch Baseline:** `main`
- **Django Module:** `apps.demo_data` (`LOCAL_APPS` in `backend/config/settings/base.py`)

---

## 1. Provenance Registry (`apps/demo_data/models.py`)

Added without altering any core ClickBuy domain model (`User`, `Vendor`, `Category`, `Brand`, `Product`, `VendorOffer`, `Order`):

- **`DemoImportBatch` (`demo_data_import_batch`):** Tracks `batch_id` (unique `^[a-z0-9-]+$`), `manifest_version`, `manifest_sha256` (64-char SHA-256 hex), `status` (`in_progress`, `partial`, `completed`, `failed`, `rolled_back`), `started_at`, `completed_at`, `summary_json`, and `metadata_json`.
- **`DemoImportRecord` (`demo_data_import_record`):** Tracks `(batch, entity_type, external_id)` uniqueness across all Stage 2A, Stage 2B/2C, and Stage 3 entities via `(target_app_label, target_model, target_pk, target_public_id)`, `is_owned_by_batch`, `classification`, `source_name`, `source_url`, `metadata_license`, `image_license`, `attribution_text`, `media_relative_path`, and `payload_sha256`.

---

## 2. Manifest Draft 2020-12 Validation (`apps/demo_data/manifest.py`)

- Added `jsonschema==4.26.0` exclusively to `backend/requirements/dev.txt` (loaded lazily inside `manifest.py` so production startup remains isolated).
- Extracts the formal Draft 2020-12 schema and Section 3 taxonomy table directly from [`DEMO_DATA_INGESTION_ARCHITECTURE.md`](../DEMO_DATA_INGESTION_ARCHITECTURE.md) and enforces:
  - Full Draft 2020-12 schema checks (`required`, `types`, `enum`, `const`, `additionalProperties: false`, regex `pattern`, numeric ranges, array lengths, `$defs/$ref`).
  - `100` commercial vendors (`98` remaining + `2` post-creation suspended QA, `0` offers on `6` onboarding-only applications) across `8` roots and `26` leaves.
  - `700` canonical products (`660` approved offer-bearing + `40` non-offer moderation/lifecycle) and `1,000` offers (`900` active including `20` active out-of-stock + `100` non-active).
  - Exact Section 3 slug & vendor/offer parity + strict `allow_image_download=false` enforcement whenever `image_approval_status` is `pending_review` or `excluded`.

---

## 3. Curated Taxonomy & Brands Seeded (`apps/demo_data/taxonomy.py`)

- **8 Root Categories (`depth=0`, `allows_products=False`):** `electronics`, `clothing-apparel`, `footwear`, `beauty-cosmetics`, `home-kitchen`, `sports-fitness`, `watches-bags-accessories`, `grocery-lifestyle`.
- **26 Sellable Leaf Categories (`depth=1`, `allows_products=True`):** Exact 10 electronics + 16 non-electronics slugs defined in Section 3.
- **21 Category Attributes & 31 Attribute Options:** Defined across root inheritance (`inherit_to_children=True`) and smartphone specifics (`warranty_months`, `weight_grams`, `color` [`obsidian_black`, `glacier_silver`, `midnight_blue`], `storage_gb` [`128`, `256`, `512`], `battery_mah`, `supports_5g`, plus apparel/footwear sizes, material, beauty volume/skin type, home warranty, sports weight, watch warranty, grocery weight/shelf life).
- **4 Documented Synthetic Brands:** `aethertech` (`AetherTech`), `voltpeak` (`VoltPeak`), `loomcraft` (`LoomCraft`), `purebotanics` (`PureBotanics`).
- QA fixtures (`qa-electronics`, `qa-soundcore`) are untouched and excluded from batch provenance.

---

## 4. Management Commands & Safety Guarantees

- **`python manage.py seed_demo_taxonomy [--dry-run] [--batch <id>] [--manifest <path>] [--allow-manifest-upgrade]`:**
  - Refuses execution against `config.settings.prod`.
  - Runs `--dry-run` inside a rolled-back `transaction.atomic()` savepoint with suppressed `connection.on_commit` and Celery task `.delay`/`.apply_async` mocks, ephemeral `TemporaryDirectory` media storage, and `locmem` email backend.
  - Preserves manually edited records (`payload_sha256` comparison), refuses silent manifest digest/version upgrades, and reports pre-existing diverging records in `conflicts` without overwriting.
- **`python manage.py cleanup_demo_dataset --batch <id> [--execute --confirm-batch <id>] [--include-manually-modified]`:**
  - Defaults to read-only dry-run mode.
  - Requires `--execute --confirm-batch <exact batch_id>`.
  - Inspects `is_owned_by_batch`, cross-batch ownership ambiguity, `payload_sha256` manual-edit protection, Django reverse relation `_meta.related_objects` external reference blocking (propagated iteratively from leaves up to ancestors), shared media path retention checks (`ProductMedia` / `VendorApplicationDocument`), and strict 11-tier reverse FK deletion order honoring all `PROTECT` constraints.

---

## 5. Recorded Licensing Governance Decisions for Later Stages

1. Procedural Pillow-generated studio WebP renders and verified `CC0` / Public Domain assets are **permitted** (`verified`).
2. **Open Food Facts** and **Open Beauty Facts** metadata (`ODbL 1.0`/`DbCL`) and images (`CC BY-SA 3.0`) may be used **only** when database attribution, image author/source credit, and share-alike obligations are preserved (`conditional`).
3. **Kaggle Fashion Product Images** embedded `<id>.jpg` images remain **disabled** (`pending_review`, `allow_image_download: false`) until redistribution rights are independently cleared.
4. **DummyJSON** CDN product images (`cdn.dummyjson.com`) remain **disabled** (`pending_review`, `allow_image_download: false`) until third-party image rights are independently cleared.
5. **Open Icecat** is **optional** (`conditional`, not required for Stage 2A/2B) and requires verified sponsoring-brand credentials and asset rights checks before any use.
6. Synthetic electronics specifications are **permitted** when clearly classified as `synthetic` under fictional house brands (never fabricating specifications for unverified real OEM models).
