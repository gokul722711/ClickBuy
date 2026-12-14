# ClickBuy — Stage 2B: Product Data Extraction, Normalization & Media Staging

- **Stage:** 2B (Extraction Adapters, Rights Gating, Normalization, Conservative Deduplication & Image Staging)
- **Database Impact:** **Zero** (no database reads/writes to ClickBuy catalogue, vendors, offers, or provenance tables; `seed_demo_taxonomy` and DB imports belong to Stage 2C).

---

## 1. Versioned Staging Directory & Artifacts

Default output path:

```text
backend/apps/demo_data/staging/<batch_id>/v<manifest_version>/
```

For `clickbuy-demo-v1` (`v1.1.0`), `python manage.py stage_demo_products` produces 10 verified artifacts (gitignored under `backend/apps/demo_data/staging/`):

| Output Artifact | Format | Purpose |
|---|---|---|
| `products.jsonl` | JSON Lines | 700 validated canonical product definitions (`external_id`, `slug`, `category_slug`, `brand_slug`, `specifications`, `reference_price_inr`, `planned_offer_count`, `lifecycle_target`, `source_provenance`, `image_provenance`, `staged_media`) |
| `variants.jsonl` | JSON Lines | Canonical variant definitions (`external_id`, `product_external_id`, `sku_code`, `variant_attributes`, deterministic SHA-256 `attribute_signature`, single `is_default`, `planned_offer_count`) |
| `images/` | WebP (`>= 600x600`, `<= 5 MB`) | Pillow-verified local RGB WebP assets passing `apps.catalog.validators.validate_product_image()` (`<external_id>__<sha256[:12]>.webp`) |
| `asset_manifest.json` | JSON | Exact asset metadata: relative path, format, MIME, width/height, byte length, `original_sha256`, `normalized_sha256`, `source_id`, `image_license`, `image_approval_status`, `attribution_text` |
| `source_provenance_report.json` | JSON | Manifest planned allocations vs extracted vs synthetic substitution counts and exclusion explanations |
| `attribution_and_licence_report.json` | JSON | Metadata vs image license evaluations, `allow_image_download` gating, staged image license counts, and preserved ODbL + CC BY-SA attribution notices |
| `category_brand_reconciliation_report.json` | JSON | Per-root, per-leaf (`26` leaves), per-brand, lifecycle (`660` approved + `15` pending_review + `10` changes_requested + `5` draft + `6` rejected + `4` suspended), and planned-offer (`440x1 + 140x2 + 40x3 + 40x4 = 1000`) counts |
| `product_review.csv` | CSV | Spreadsheet-friendly catalogue review listing of all 700 products |
| `rejected_records.csv` | CSV | Explicit rejection log capturing any invalid extracted items, deduplication drops, or failed/corrupt image validations |
| `extraction_validation_summary.json` | JSON | Deterministic summary totals and SHA-256 checksums for all output files |

---

## 2. Source & Licensing Gates Implemented

1. **Synthetic Generator & Pillow Studio WebP Renders (`synthetic_and_pillow_studio`):** `verified` for both metadata and images (`SYNTHETIC DEMO STUDIO RENDER` watermark, deterministic INR pricing across all 26 leaf categories, zero fabricated GTINs/MPNs).
2. **DummyJSON (`dummyjson_products`):** Metadata-only adapter (`conditional`); `cdn.dummyjson.com` images remain disabled (`allow_image_download=false`) and use Pillow studio renders.
3. **Open Food Facts (`open_food_facts`) & Open Beauty Facts (`open_beauty_facts`):** `conditional` metadata (`ODbL 1.0` / `DbCL 1.0`) and `CC BY-SA 3.0` contributor photos with mandatory attribution strings stored per record and aggregated in `attribution_and_licence_report.json`.
4. **Open Icecat (`open_icecat`):** Optional and disabled unless credentials + sponsoring-brand verification are explicitly enabled; unconfigured slots are fulfilled via synthetic replacements.
5. **Kaggle Fashion (`kaggle_fashion_product_images`) & Amazon Reviews 2023 (`amazon_reviews_2023`):** Strictly excluded in Stage 2B until asset redistribution rights are cleared; zero files downloaded; Kaggle quota (`110` planned records) transparently substituted by `synthetic_and_pillow_studio` and logged in `source_provenance_report.json`.
