# Handover Report — SALES-11: Nhập và Quản Lý Dữ Liệu Bán Hàng

## 1. Task & Trạng Thái
- **Task ID:** `SALES-11` (M0–M6 hoàn tất)
- **Ngày hoàn thành:** `2026-11-22` (Asia/Saigon)
- **Trạng thái bàn giao:** **`READY_FOR_REVIEW`** (chưa tự gán `USER_APPROVED`, `INTEGRATED`, hay `CLOSED`; chưa commit/push Git).

## 2. Hành Vi Trước và Sau Triển Khai

| Khu vực | Trước `SALES-11` | Sau `SALES-11` |
|---|---|---|
| Màn hình `/sales` | Trang placeholder thông báo đang phát triển (`implemented: false`) | Giao diện hoàn chỉnh theo Retail Signal: KPI tổng hợp khớp bộ lọc, bảng đơn tìm kiếm/lọc/phân trang server-side, drawer chi tiết đơn, wizard nhập CSV 3 bước (chọn tệp/tải mẫu -> xem trước & lỗi từng dòng -> theo dõi xử lý nền & liên kết `/dashboard`), tab Lịch sử nhập & `Retry`. |
| Cơ sở dữ liệu PostgreSQL | Chỉ có 2 bảng Auth (`auth_users`, `auth_sessions`) ở revision `20261122_0001` | Nâng cấp `20261122_0002` thêm 6 bảng (`sales_import_batches`, `sales_import_errors`, `sales_orders`, `sales_order_items`, `sales_import_jobs`, `sales_publish_state`), khóa ngoại & ràng buộc chống trùng toàn đơn/SKU/job. |
| Backend API & Worker | Chưa có module `sales`; không có worker nền | Thêm module `services/api/app/modules/sales/` với 8 REST endpoints `/api/v1/sales/*`, bảo vệ `require_business_user` / `require_admin_business_user`, worker bền `SalesImportWorker` gắn vào FastAPI `lifespan`. |
| Publish Gold & Consumers | `aggregation/gold.py` ghi đè từng file chung `gold/*.parquet`; `analytics`/`ml` đọc path cố định | Publish vào thư mục version bất biến `gold/versions/<gold_run_id>/`, kiểm tra đối chiếu chéo với snapshot PostgreSQL + SHA-256, hoán đổi nguyên tử **một** pointer `published_gold_manifest.json` (`v2`, vẫn đọc tương thích `v1`), và chặn `ForecastRepository` trả `503 FORECAST_SOURCE_MISMATCH` khi nguồn mới lệch model cũ. |
| Web Same-Origin BFF | Chưa mở route `/sales/*`, `request.text()` buffer không chặn theo stream | Allowlist chặt chẽ 8 route `/api/v1/sales/*` kèm regex ID (`ord_...` / `imp_...`), đọc stream chặn kích thước (`2,5 MiB` preview / `64 KiB` mutation) trước buffer, giữ nguyên kiểm tra `Origin` + `Content-Type: application/json` + cookie `HttpOnly`. |

## 3. Cây Thư Mục & Danh Sách File Tạo / Sửa

```text
apps/web/
├── public/templates/sales-import-template.csv          [MỚI] CSV mẫu chỉ gồm dòng tiêu đề
├── src/
│   ├── app/api/v1/[...path]/route.ts                   [SỬA] Đọc body theo stream + timeout 30s
│   ├── app/sales/page.tsx                              [SỬA] Render SalesView trong <Suspense> kèm isAdmin SSR
│   ├── components/layout/nav-items.ts                  [SỬA] Bật điều hướng /sales (implemented: true)
│   ├── components/sales/
│   │   ├── sales-helpers.ts                            [MỚI] Format Decimal VND, badge trạng thái trung tính, validate CSV
│   │   ├── order-detail-drawer.tsx                     [MỚI] Drawer chi tiết đơn hàng + Escape + items
│   │   ├── sales-import-wizard.tsx                     [MỚI] Wizard 3 bước Preview -> Confirm -> Tracking
│   │   ├── sales-orders-panel.tsx                      [MỚI] Bảng/Card đơn hàng tìm kiếm/lọc/phân trang thật
│   │   ├── sales-import-history-panel.tsx              [MỚI] Lịch sử batch (import_status vs publish_status) & Retry
│   │   └── sales-view.tsx                              [MỚI] Khung trang /sales, KPI tổng, banner liên kết Dashboard
│   ├── lib/api/client.ts                               [SỬA] Thêm 8 hàm gọi API /api/v1/sales/*
│   ├── lib/auth/bff.ts                                 [SỬA] Route allowlist Sales, dynamic regex, readBoundedRequestBody
│   └── types/sales.ts                                  [MỚI] Hợp đồng TypeScript đồng bộ Pydantic schemas
├── tests/
│   ├── unit/auth-bff.test.mjs                          [SỬA] Test allowlist, traversal, method, streaming cap cho Sales
│   ├── unit/sales-helpers.test.mjs                     [MỚI] Unit test helper & từ khóa UI sạch
│   └── e2e/sales-11-e2e.playwright.txt                 [MỚI] Kịch bản Playwright E2E đầy đủ trên stack cô lập
└── package.json                                        [SỬA] Bổ sung tests/unit/sales-helpers.test.mjs vào test:unit

services/api/
├── app/
│   ├── main.py                                         [SỬA] Gắn SalesImportWorker vào lifespan + đăng ký sales_router
│   ├── core/{config.py,errors.py}                      [SỬA] Config namespace/provenance/worker + 9 lỗi Sales/Forecast
│   ├── modules/auth/dependencies.py                    [SỬA] Thêm require_admin_business_user
│   ├── modules/analytics/repository.py                 [SỬA] Ghim 1 snapshot từ load_active_gold_snapshot, chặn fallback sai
│   ├── modules/sales/                                  [MỚI] profiles, models, schemas, parser, repository, service, router, worker
│   ├── data_pipeline/{config,schemas,ingestion/bronze,transformation/silver,aggregation/gold}.py [SỬA]
│   ├── data_pipeline/gold_manifest.py                  [MỚI] Đọc manifest v1/v2 an toàn, verify SHA-256 & chặn path traversal
│   └── ml/{dataset.py,repository.py}                   [SỬA] Đọc versioned daily_revenue & detect SOURCE_MISMATCH (503)
├── migrations/
│   ├── env.py                                          [SỬA] Đăng ký app.modules.sales.models
│   └── versions/20261122_0002_create_sales_import_and_orders.py [MỚI] Schema 6 bảng Sales
└── tests/
    ├── auth/{pg_test_guard.py,test_auth_contract_and_guards.py} [SỬA] Cho phép prefix sales_test_ & guard 8 route mới
    ├── {test_data_pipeline.py,test_phase03_mvp.py}     [SỬA] Kiểm tra qua load_active_gold_snapshot thay path cố định
    └── sales/{__init__.py,test_sales_parser_and_contract.py,test_sales_gold_versioned_publication.py,test_sales_postgres_integration.py,test_sales_worker_resilience.py} [MỚI]

docs/
├── SALES_IMPORT.md                                     [MỚI] Đặc tả ERD, quy tắc CSV, chống trùng/conflict & worker
├── UNCONFIRMED_REQUIREMENTS.md                         [SỬA] Bổ sung mục 3.1 giả định nghiệp vụ Sales V1
├── {DATA_DICTIONARY,REPOSITORY_STRUCTURE,ARCHITECTURE,DECISIONS,PROJECT_STATUS}.md [SỬA]
└── orchestration/
    ├── {API_CONTRACTS,PROJECT_CONTEXT,CURRENT_STATE,TASK_BOARD,PROGRESS_SUMMARY}.md [SỬA]
    ├── progress/SALES-11.md                            [MỚI] Nhật ký M0–M6
    ├── handovers/SALES-11.md                           [MỚI] Báo cáo bàn giao này
    └── evidence/{SALES_11_RESULTS.json,sales_11/*}     [MỚI] Kết quả kiểm thử, E2E JSON & 9 ảnh màn hình
```

## 4. Schema, Migration & API Mới

- **Migration `20261122_0002_create_sales_import_and_orders.py`:** Thêm 6 bảng `sales_import_batches`, `sales_import_errors`, `sales_orders`, `sales_order_items`, `sales_import_jobs`, `sales_publish_state` cùng khóa ngoại, `CHECK` trạng thái, unique `(source_namespace, external_order_id)`, unique `(order_id, product_id)`, và partial unique index `uq_sales_import_jobs_active_batch`.
- **8 Endpoints `/api/v1/sales/*`:**
  - `GET /api/v1/sales/orders` (`require_business_user`) — tìm kiếm `q`, lọc `date_from`/`date_to`/`channel`, sắp xếp whitelist, phân trang & tính tổng server-side.
  - `GET /api/v1/sales/orders/{order_id}` (`require_business_user`, `^ord_[0-9a-f]{16,24}$`).
  - `GET /api/v1/sales/imports` (`require_business_user`) — lịch sử phân trang tách `import_status` & `publish_status`.
  - `POST /api/v1/sales/imports/preview` (`require_admin_business_user`, JSON ≤ `2.621.440` bytes).
  - `GET /api/v1/sales/imports/{import_id}` (`require_business_user`, `^imp_[0-9a-f]{16,24}$`).
  - `GET /api/v1/sales/imports/{import_id}/errors` (`require_business_user`) — lỗi từng dòng phân trang an toàn.
  - `POST /api/v1/sales/imports/{import_id}/commit` (`require_admin_business_user` + khớp người tạo preview, JSON `{}` ≤ `65.536` bytes → `202`).
  - `POST /api/v1/sales/imports/{import_id}/retry` (`require_admin_business_user`, chỉ retry khi `COMMITTED` + `FAILED_PUBLISH` → `202` `PUBLISH_ONLY`).

## 5. Xử Lý Trùng, Conflict, Worker & Publish Bất Biến

1. **All-or-Nothing CSV V1:** Tệp UTF-8 (có hoặc không BOM), dấu phẩy `,`, ≤ `2 MiB` và ≤ `10.000` dòng; đơn giá VND `Decimal` nguyên đồng (giá `0` gắn cảnh báo, số lẻ hoặc ngoại tệ bị từ chối). Bất kỳ `1` lỗi dòng hoặc `1` xung đột khiến batch ở trạng thái `PREVIEW_INVALID` (chặn commit, không ghi một phần đơn).
2. **Chống trùng & Xung đột toàn đơn:** Tính `content_hash_sha256` chuẩn trên header `(source_namespace, external_order_id, order_date, channel, currency)` và danh sách item sắp theo `product_id`. Đơn mới hoàn toàn → `NEW`; trùng khớp 100% toàn đơn → `DUPLICATE_SKIP` (bỏ qua an toàn, báo rõ số lượng); trùng `order_id` nhưng khác bất kỳ giá/SL/ngày/kênh/tên hoặc thiếu dòng → `409 ORDER_CONFLICT` (từ chối toàn tệp, không ghi đè). Commit khóa hàng đợi + kiểm tra lại DB thực để chống stale preview race, double-click và request đồng thời.
3. **Worker hai checkpoint bền vững (`SalesImportWorker`):**
   - **Checkpoint 1 (`ENQUEUED` → `DB_COMMITTED`):** giữ `pg_advisory_xact_lock`, insert đơn mới trong 1 transaction, tăng `sales_publish_state.data_version`. Nếu crash trước commit → rollback sạch; nếu crash ngay sau commit → restart nhận lại lease hết hạn và chuyển thẳng sang publish mà không chèn lại đơn.
   - **Checkpoint 2 (`DB_COMMITTED` → `GOLD_PUBLISHED`):** giữ `active_publisher_lease_token`, đọc snapshot `REPEATABLE READ` **toàn bộ đơn đã nhập của nguồn (`Batch A + Batch B + ...`)**, đóng DB rồi chạy `Bronze -> Silver (0% reject) -> Gold` vào thư mục bất biến `gold/versions/<gold_run_id>/`, kiểm tra đối chiếu tổng số liệu & SHA-256, cuối cùng kiểm tra watermark `published_version` và swap một file `published_gold_manifest.json` duy nhất. Nếu Gold thất bại → đơn PostgreSQL còn nguyên, Gold cũ giữ nguyên, UI mở nút `Retry` (`PUBLISH_ONLY`).

## 6. Kết Quả Kiểm Thử Thực Chạy (Sau Lần Sửa Code Cuối Cùng)

| Kiểm thử | `cwd` | Lệnh | Exit | Kết quả quan sát thực tế |
|---|---|---|---|---|
| Full Gate (Backend + PG + Web Unit + Lint + Typecheck + Build) | `D:/luufilecode/DoAnTotNghiep` | `.\scripts\check.ps1 -EnvFile .env.auth.local` | `0` | **155 passed, 0 failed, 0 skipped** pytest (`134` suite nền + `21` test Sales gồm `4` gold versioned + `11` parser/contract + `2` PG integration + `3` worker resilience + `1` admin write guard); **29/29** Web unit tests (`22` cũ + `7` Sales BFF/helpers); **ESLint 0 lỗi/cảnh báo**; **TypeScript `tsc --noEmit` 0 lỗi**; **`next build` 16 routes đạt**. |
| Isolated Real-Browser E2E | `D:/luufilecode/DoAnTotNghiep` | `services/api\.venv\Scripts\python.exe tmp/sales-11-e2e/run_e2e_harness.py` (dùng `playwright-cli` + `apps/web/tests/e2e/sales-11-e2e.playwright.txt`, dọn sạch sau khi chạy) | `0` | **25/25 checks ĐẠT**, `consoleErrors=0`, `pageErrors=0`, `5xx=0`, `ISOLATED_SCHEMAS_REMAINING=0`. Lưu 9 ảnh tại `docs/orchestration/evidence/sales_11/`. |
| App DB Migration & Integrity Audit | `D:/luufilecode/DoAnTotNghiep/services/api` | Alembic `upgrade head` trên `DATABASE_URL` (`retail_decision_ai`) + kiểm tra SHA-256 `SALES_11_BASELINE.json` | `0` | `alembic_version=['20261122_0002']`, `0` bản ghi trong 6 bảng `sales_*`, user `admin` giữ nguyên vẹn, **26/26** protected data/model files khớp hash gốc. |
| Canonical Runtime Live Check | `D:/luufilecode/DoAnTotNghiep` | Khởi chạy `uvicorn :8000` (`.env.auth.local`) & `next start :3000` + probe HTTP | `0` | `:8000/health` `200`; `:3000/login` `200`; unauthenticated `:3000/api/v1/sales/orders` `401`; `/sales` không lộ đơn hàng và chuyển hướng `/login`. |

## 7. Kiểm Chứng Trình Duyệt & Ảnh Chụp Màn Hình
- Kịch bản `apps/web/tests/e2e/sales-11-e2e.playwright.txt` chạy trên PostgreSQL schema cô lập `sales_test_*`, thư mục Lakehouse tạm, cổng cô lập (`:13011` / `:18011`), user E2E riêng (tất cả đã xóa sạch sau kiểm thử):
  - Xác nhận luồng: Login → `/sales` trống (không số KPI giả) → CSV lỗi bị chặn (`01_preview_errors.png`) → Preview Batch A (`02_preview_valid.png`) → Confirm `202` + worker `PUBLISHED` (`03_published_status.png`) → Sổ đơn hàng, tìm kiếm/reset & Drawer chi tiết (`04_orders_and_drawer.png`) → Tab lịch sử nhập (`05_import_history.png`) → `/dashboard` đối chiếu Batch A `210.000 ₫` (`06_dashboard_batch_a.png`) → CSV Conflict bị chặn (`ORDER_CONFLICT`) → Re-upload Batch A bỏ qua 2 đơn trùng → Upload Batch B → `/dashboard` cộng dồn `350.000 ₫` (`07_dashboard_cumulative_ab.png`) → Logout & đăng nhập lại dữ liệu vẫn còn → Responsive Tablet `768x1024` (`08_sales_tablet_768.png`) & Mobile `375x812` (`09_sales_mobile_375.png`).

## 8. Nguồn Dữ Liệu, Cô Lập Kiểm Thử & Bảo Toàn Hệ Thống
- Chưa nạp file dữ liệu doanh nghiệp thật vào `retail_decision_ai`. Toàn bộ fixture trong test đều mang phân loại `DEMO_SYNTHETIC_DATA` trên schema `sales_test_*` và thư mục tạm; `0` dòng kiểm thử lọt vào `retail_decision_ai` hoặc `data/` gốc.
- User `admin` (`id=1`), mật khẩu đang dùng, `auth_sessions` và toàn bộ **26/26** file dữ liệu/model bảo vệ (`published_gold_manifest.json` SHA-256 `4dc2b815...`, 7 file model) được bảo toàn nguyên trạng.

## 9. Cách Truy Cập & Sử Dụng (`http://127.0.0.1:3000`)
1. Mở **`http://127.0.0.1:3000/login`** và đăng nhập bằng tài khoản quản trị hiện có (FastAPI chạy nội bộ tại `127.0.0.1:8000`, PostgreSQL tại `127.0.0.1:5433`).
2. Vào mục **Dữ liệu bán hàng** (`/sales`), bấm **Nhập dữ liệu**, tải tệp CSV mẫu hoặc chọn file UTF-8 của bạn để xem trước/kiểm tra lỗi, rồi bấm **Xác nhận nhập dữ liệu** và theo dõi đến khi đạt trạng thái `Đã cập nhật báo cáo`.
3. Mở **Tổng quan** (`/dashboard`), **Phân tích kinh doanh** (`/analytics`) hoặc drawer **Chi tiết** trên từng đơn để đối chiếu số liệu cộng dồn.

## 10. Giới Hạn Hiện Tại & Bước Tiếp Theo Đề Xuất
- **Giới hạn đã ghi rõ:** (1) Chưa nạp nguồn CSV doanh nghiệp được phê duyệt thật (`SALES_DEFAULT_CLASSIFICATION` vẫn là `DEMO_SYNTHETIC_DATA` cho đến khi doanh nghiệp xác nhận nguồn + cấu hình `SALES_PROVENANCE_CONFIRMED_BY`); (2) Các giả định V1 (1 namespace, nguyên đồng VND, 1 dòng/SKU/đơn, chưa gồm hoàn hủy/kho/giá vốn) đã ghi ở `docs/UNCONFIRMED_REQUIREMENTS.md` §3.1; (3) Khi nạp nguồn bán hàng mới từ PostgreSQL, `/forecasting` chủ động trả trạng thái `SOURCE_MISMATCH` cho tới khi huấn luyện lại mô hình ngoại tuyến trên dữ liệu mới đủ ≥30 ngày lịch sử.
- **Bước tiếp theo đề xuất:** Người dùng trực tiếp kiểm thử trên `http://127.0.0.1:3000/sales` bằng tệp CSV mẫu hoặc dữ liệu thực tế; sau khi xác nhận định nghĩa nghiệp vụ & nguồn dữ liệu chính thức, cấu hình `SALES_DEFAULT_CLASSIFICATION=REAL_DATA` + `SALES_PROVENANCE_CONFIRMED_BY` và triển khai các module kế tiếp (`/settings`, RBAC đa vai trò, tái huấn luyện ML nếu đủ ngày, Gemini live).
