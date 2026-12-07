# Prompt 06 — PRODUCT-57 Progress Log

- **Task ID:** `PRODUCT-57` (Prompt 06/45, Wave B)
- **Started:** `2026-11-24`
- **Completed:** `2026-11-24`
- **Status:** **`READY_FOR_REVIEW`**
- **Owner:** Coding Agent

## M0: Prerequisite & Live Baseline Verification (Completed)
- Verified `ORG-45` (`READY_FOR_REVIEW`, 224 pytest, 51 Web unit) and `alembic_version = 20261124_0007`.
- Audited canonical operational tables (`product_categories`: 24 rows across `default_retail` + `student_retail_v2_1`; `products`: 240 rows with unit/selling_price/cost_price).

## M1–M2: Catalog Schema, Migration `0008`, Schemas & CSV Parser (Completed)
- Added migration `20261124_0008_add_catalog_tree_variants_and_price_lists.py` (`down_revision = "20261124_0007"`):
  - Extended `product_categories` with `public_id` (`cat_...`), `parent_id`, `description`, `sort_order`, self-parent check constraint, and parent index (backfilling pre-existing rows).
  - Extended `products` with `purchase_unit` and positive `unit_conversion_factor` (`NUMERIC(18, 4) > 0`).
  - Created `product_variants` (`var_...`), `product_price_lists` (`prl_...`), `product_price_list_items` (`pli_...`), and `product_price_audits` (`paud_...`).
- Updated `products/models.py`, `products/schemas.py`, and `products/parser.py` for hierarchical category parsing, purchase unit conversion validation (`Decimal > 0`), and `parent_category` cycle guards.

## M3–M4: Catalog Repository, Service, Router & Round-Trip CSV (Completed)
- Implemented category tree (`GET/POST /api/v1/products/categories`, `PATCH /api/v1/products/categories/{category_id}`) with DFS cycle rejection (`422`) and descendant-aware catalog filtering.
- Implemented variants (`POST /api/v1/products/{product_id}/variants`, `PATCH /api/v1/products/{product_id}/variants/{variant_id}`) with stable `var_*` IDs and audit logging.
- Implemented price lists (`GET/POST /api/v1/products/price-lists`, `POST /api/v1/products/price-lists/{price_list_id}/items`) under `pg_advisory_xact_lock`, enforcing `ORG-45` `UserLocationScope` (`403 LOCATION_ACCESS_DENIED`) and blocking overlapping `[effective_from, effective_to]` date ranges (`409 PRODUCT_CONFLICT`).
- Implemented effective price resolution (`GET /api/v1/products/{product_id}/effective-price`) and round-trip UTF-8 BOM CSV export (`GET /api/v1/products/export.csv` with `X-Content-Type-Options: nosniff` + formula neutralization) while preserving historical `SalesOrder` / `SalesOrderItem` rows untouched.

## M5: Frontend `/products`, BFF & Dashboard Top Products Drilldown (Completed)
- Updated `apps/web/src/types/products.ts`, `lib/auth/bff.ts` (`isBinaryCsvDownloadRoute` + allowlist for new catalog routes), and `lib/api/client.ts`.
- Upgraded `/products` (`products-view.tsx`, `catalog-tree-and-pricing-panels.tsx`, `product-form-modal.tsx`, `product-detail-drawer.tsx` with `refreshNonce`, `product-helpers.ts`):
  - Added CSV export button (`Xuất bảng tính`), `?q=` URL filter sync, purchase unit & conversion inputs, `Cây danh mục` tab, `Bảng giá theo kỳ` tab, drawer variants CRUD, effective-price checker, and immutable price audit history.
- Added `"Mở danh mục"` drilldown link on Dashboard `TopProductsTable` (`/products?q=<product_id>`).

## M6: Full Verification & Clean Handover (Completed)
- Applied migration `20261124_0008` cleanly to canonical `retail_decision_ai` (preserving `1` admin, `42.936` sales orders, `240` products, `24` categories, Gold/model SHA-256 checksums).
- Full gate `.\scripts\check.ps1 -EnvFile .env.auth.local`: **230 pytest (0 fail/skip)**, **52 Web unit**, **ESLint 0**, **TypeScript 0**, **`next build` 19/19 routes**.
- Isolated Playwright QA (`run_product_57_qa.py`, `:18059`/`:13059`, `4` screenshots + `browser_qa_report.json`): verified Top Products drilldown, product/unit/variant creation, price edit + drawer audit sync, category tree + cycle rejection (`422`), price list + overlap conflict rejection (`409`), CSV export (`utf8Bom: true`), responsive `1920/1440/1280/768/375` (`overflowX: false` across all), `0` banned copy, `0` `consoleErrors`/`pageErrors`/`serverErrors5xx`.
