# Handover — PRODUCT-57 (Danh mục nâng cao, biến thể và lịch sử giá)

> **Task:** `PRODUCT-57` (Prompt 06/45, Đợt B — v4) | **Ngày:** `2026-11-24` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện

### 1.1. Backend Catalog Tree, Variants, Price Lists & Migration `0008`
- **PostgreSQL Schema & Migration `20261124_0008` (`services/api/migrations/versions/20261124_0008_add_catalog_tree_variants_and_price_lists.py`):**
  - Mở rộng `product_categories`: bổ sung `public_id` (`cat_...`, backfill dữ liệu cũ), `parent_id`, `description`, `sort_order`, check `parent_id <> id`, index lọc cha-con; giữ nguyên tính tương thích với các fixture kiểm thử cũ qua `default` cho `public_id`.
  - Mở rộng `products`: bổ sung `purchase_unit` (`String(32)`) và `unit_conversion_factor` (`NUMERIC(18, 4) > 0`).
  - Tạo mới 4 bảng: `product_variants` (`var_...`, thuộc tính JSON, đơn vị bán/nhập, quy đổi `> 0`, giá bán/vốn `NUMERIC(18, 2)`), `product_price_lists` (`prl_...`, phạm vi `GLOBAL | CHANNEL | LOCATION`), `product_price_list_items` (`pli_...`, khoảng ngày `[effective_from, effective_to]`), và `product_price_audits` (`paud_...`, nhật ký thay đổi giá bất biến).
- **REST API `/api/v1/products/*` (`services/api/app/modules/products/{models,schemas,parser,repository,service,router}.py`):**
  - Cây danh mục phân cấp (`GET/POST /api/v1/products/categories`, `PATCH /api/v1/products/categories/{category_id}`): chặn vòng lặp DFS (`422`), đồng thời lọc danh mục cha tự động bao gồm các danh mục con cháu.
  - Biến thể sản phẩm (`POST /api/v1/products/{product_id}/variants`, `PATCH /api/v1/products/{product_id}/variants/{variant_id}`): giữ nguyên `var_*` qua các lần cập nhật và ghi audit giá.
  - Bảng giá & kiểm tra giá hiệu lực (`GET/POST /api/v1/products/price-lists`, `POST /api/v1/products/price-lists/{price_list_id}/items`, `GET /api/v1/products/{product_id}/effective-price`): thực thi dưới `pg_advisory_xact_lock`, kiểm tra quyền `ORG-45` `UserLocationScope` cho bảng giá `LOCATION`/`CHANNEL` (`403 LOCATION_ACCESS_DENIED`), chặn chồng lấn khoảng ngày `[effective_from, effective_to]` (`409 PRODUCT_CONFLICT`), và ưu tiên giải giá theo thứ tự `LOCATION > CHANNEL > GLOBAL > VARIANT_BASE > PRODUCT_BASE`.
  - Xuất CSV danh mục round-trip (`GET /api/v1/products/export.csv` dưới quyền `products:view`): UTF-8 BOM, chống Formula Injection (`sanitize_csv_cell`), `X-Content-Type-Options: nosniff`, độ chính xác `Decimal`; mở rộng parser/import hỗ trợ `parent_category`, `purchase_unit`, `unit_conversion_factor`.
  - Tuyệt đối không ghi đè tên/giá trên `sales_orders` / `sales_order_items` lịch sử và không tính lợi nhuận lịch sử từ `cost_price` hiện tại.

### 1.2. Frontend `/products`, Same-Origin BFF & Dashboard Top Products Link
- **Same-Origin BFF & API Client (`apps/web/src/lib/auth/bff.ts`, `lib/api/client.ts`, `types/products.ts`):**
  - Bổ sung allowlist cho `products/export.csv` (trên `isBinaryCsvDownloadRoute`), `products/categories*`, `products/price-lists*`, `products/*/variants*`, `products/*/effective-price`.
- **Giao diện `/products` & `/dashboard` (`products-view.tsx`, `catalog-tree-and-pricing-panels.tsx`, `product-form-modal.tsx`, `product-detail-drawer.tsx`, `product-helpers.ts`, `top-products-table.tsx`):**
  - Thêm nút **Xuất bảng tính** (CSV), đồng bộ lọc `?q=` từ URL, bổ sung tab **Cây danh mục** & **Bảng giá theo kỳ**, form thêm/sửa sản phẩm có đơn vị bán/nhập/hệ số quy đổi & lý do đổi giá, và drawer chi tiết (`refreshNonce`) hiển thị biến thể, tra cứu giá hiệu lực theo ngày/kênh/biến thể, cùng lịch sử thay đổi giá bất biến.
  - Thêm liên kết **Mở danh mục** (`/products?q=<product_id>`) ngay trên bảng `Sản phẩm bán chạy` (`TopProductsTable` — `D08`) tại `/dashboard`, không thay đổi logic KPI cũ.

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `services/api/migrations/versions/20261124_0008_add_catalog_tree_variants_and_price_lists.py`
  - `services/api/tests/products/test_catalog_tree_variants_pricing.py`
  - `apps/web/src/components/products/catalog-tree-and-pricing-panels.tsx`
  - `docs/orchestration/progress/PRODUCT-57.md`, `handovers/PRODUCT-57.md`, `evidence/PRODUCT-57_RESULTS.json`
  - `docs/orchestration/evidence/product_57/` (`5` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `services/api/app/modules/products/{models,schemas,parser,repository,service,router}.py`
  - `services/api/tests/products/test_products_parser_and_schemas.py`
  - `services/api/tests/organization/test_org_locations_and_access.py`
  - `apps/web/src/types/products.ts`, `lib/auth/bff.ts`, `lib/api/client.ts`
  - `apps/web/src/components/products/{products-view,product-form-modal,product-detail-drawer,product-helpers}.ts(x)`
  - `apps/web/src/components/dashboard/top-products-table.tsx`
  - `apps/web/tests/unit/{auth-bff,product-helpers,plain-language}.test.mjs`
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/{TASK_BOARD,PROGRESS_SUMMARY,PROMPT_CATALOG_V4}.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local` (`exit_code = 0`):**
   - Backend `pytest`: **`230 passed`** (`0` failed, `0` skipped — gồm 18 test trong `tests/products/` phủ migration `0008` downgrade/upgrade, cycle tree rejection, variants, price audit, bất biến `sales_order_items`, `ORG-45` cross-location `403`, concurrent `409` overlap, và CSV export -> re-import `DUPLICATE_SKIP`).
   - Frontend `test:unit`: **`52 passed`** (`0` failed, `0` skipped).
   - Frontend `lint`: **`0` lỗi**; `typecheck`: **`0` lỗi**; `next build`: **`19/19` routes**.
2. **Playwright Real-Browser QA cô lập (`run_product_57_qa.py` trên `auth_test_*` + `:18059`/`:13059`):**
   - Đã xác minh trên trình duyệt thật: Dashboard Top Product `"Mở danh mục"` -> `/products?q=...`, tạo sản phẩm với đơn vị/quy đổi, tạo biến thể & cập nhật giá -> lịch sử giá cập nhật ngay trên drawer, tạo cây danh mục & chặn vòng lặp (`422`), tạo bảng giá & chặn chồng lấn (`409`), tải tệp CSV UTF-8 BOM, kiểm tra responsive `1920/1440/1280/768/375` đạt **`0` tràn ngang (`overflowX: false`)**, **`0` từ cấm**, **`0` `consoleErrors`/`pageErrors`/`serverErrors5xx`**.
3. **Canonical DB & Baseline Preservation:**
   - Đã nâng cấp `retail_decision_ai` lên `20261124_0008`, bảo toàn `1` tài khoản `admin`, `42.936` `sales_orders`, `240` `products`, `24` `product_categories`, và toàn bộ SHA-256 của `published_gold_manifest.json` + `active_model.json`; `:8000/health` & `:3000/login` đều trả `HTTP 200`.

---

## 4. Bước Tiếp Theo Được Đề Xuất

- Chuẩn bị thực hiện **Prompt 07 — `IMPORT-43`: Nhập Excel/CSV và mapping cột** (phụ thuộc `03 METRIC-41` đã `READY_FOR_REVIEW`), hoặc tiếp tục theo xác nhận của người dùng.
