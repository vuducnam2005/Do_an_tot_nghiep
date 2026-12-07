# Handover — ORG-45 (Đơn vị, cửa hàng, lịch và quyền dữ liệu)

> **Task:** `ORG-45` (Prompt 05/45, Đợt B — v4) | **Ngày:** `2026-11-24` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện

### 1.1. Backend Organization, Migration `0007` & Phân Quyền Đơn Vị
- **PostgreSQL Schema & Migration `20261124_0007` (`services/api/migrations/versions/20261124_0007_create_org_locations_calendar_memberships.py`):**
  - Tạo 6 bảng mới theo `source_namespace`: `organization_profiles`, `org_locations` (kèm bucket hệ thống `is_system_unknown = True` `"Chưa xác định đơn vị"`), `org_channel_location_mappings`, `org_business_calendar_days`, `user_location_memberships`, `user_org_preferences`; mở rộng `auth_users.location_access_mode` (`'ALL_LOCATIONS' | 'SCOPED'`, mặc định `'ALL_LOCATIONS'` cho `admin` và `'SCOPED'` cho các vai trò còn lại) và thêm quyền `org:view` (cả 4 vai trò), `org:manage` (`admin`, `manager`).
  - Backfill bảo thủ: chỉ khởi tạo đơn vị tồn kho cho namespace đã có `inventory_location_stocks`, KHÔNG coi `source_namespace` là tenant và KHÔNG tự gán kênh bán hàng chung (như `'Tại cửa hàng'`, `'Trực tuyến'`, `'Giao hàng'`) vào chi nhánh vật lý khi thiếu mã cửa hàng (`mapping_status = 'UNMAPPED'`, trỏ về bucket `UNKNOWN`).
  - Hỗ trợ `upgrade` / `downgrade` khép kín; bảo vệ concurrency bootstrap bằng `pg_advisory_xact_lock` trong `ensure_org_baseline_for_namespace` (xử lý dứt điểm race condition `503` khi Frontend gọi song song các API `/org/*`).
- **REST API `/api/v1/org/*` (`services/api/app/modules/organization/{models,schemas,access,service,router}.py`):**
  - Hồ sơ doanh nghiệp (`GET/PATCH /api/v1/org/profile` — giữ chính sách múi giờ IANA chuẩn & đơn vị tiền tệ duy nhất `VND`), danh sách/thêm/cập nhật đơn vị (`GET/POST /api/v1/org/locations`, `PATCH /api/v1/org/locations/{location_id}` — chặn vô hiệu hóa `UNKNOWN`), lịch ngày nghỉ/đóng cửa (`GET /api/v1/org/calendar`, `PUT /api/v1/org/calendar/days`, `DELETE /api/v1/org/calendar/days/{calendar_id}`), ánh xạ kênh (`GET /api/v1/org/channel-mappings`, `PUT /api/v1/org/channel-mappings/{mapping_id}`), phân quyền thành viên (`GET /api/v1/org/memberships`, `PUT /api/v1/org/memberships/{user_id}`), lựa chọn đơn vị mặc định (`GET/PUT /api/v1/org/preference`) và hiệu suất chi nhánh đối soát (`GET /api/v1/org/branch-performance`).

### 1.2. Thực Thi Phạm Vi Đơn Vị Xuyên Module (Deny-by-Default)
- **`UserLocationScope` (`organization/access.py`) áp dụng đồng bộ Backend:**
  - `metrics` (`POST /api/v1/metrics/query`, `GET /api/v1/metrics/definitions`), `analytics` (`GET /api/v1/analytics/overview`), `reports` (`daily_revenue`, `product_performance`, `current_inventory`, chặn `SCOPED` user xem `revenue_forecast_7d` toàn hệ thống), `products` & `inventory` (`get_product_detail`, `list_inventory`, `adjust_inventory`, `create/commit_inventory_import_preview`), và `ai` (`POST /api/v1/ai/insights` trên cả `reports`, `analytics`, `decisions`).
  - Tài khoản `SCOPED` có `0` đơn vị được gán hoặc cố tình truy cập đơn vị/sản phẩm/kênh/tệp CSV ngoài phạm vi đều bị từ chối với **`HTTP 403 LOCATION_ACCESS_DENIED`**.

### 1.3. Frontend `/organization`, BFF & Tích Hợp `D09` Trên `/dashboard`
- **Same-Origin BFF (`apps/web/src/app/api/v1/[...path]/route.ts`, `lib/auth/bff.ts`, `lib/auth/redirect.ts`):**
  - Bổ sung HTTP handlers `PUT` và `DELETE` (kèm hỗ trợ `204 No Content` & không đòi `Content-Type` JSON cho `DELETE`) vào Route Handler BFF, mở whitelist cho tất cả tuyến `/api/v1/org/*` và thêm `/organization` vào `ALLOWED_INTERNAL_PATHS`.
- **Màn hình `/organization` (`apps/web/src/app/organization/`, `components/organization/organization-view.tsx`, `nav-items.ts`):**
  - Bổ sung mục điều hướng **"Chi nhánh & cửa hàng"** (`org:view`) theo thiết kế Retail Signal tiếng Việt đời thường, 3 tab: **Đơn vị & Kho hàng** (chọn đơn vị làm việc mặc định, tạo mới/tạm ngưng đơn vị cho `org:manage`), **Hồ sơ & Lịch kinh doanh**, và **Ánh xạ kênh & Phân quyền** (`users:manage`).
- **Tích hợp `/dashboard` (`D09` — `branch-performance-card.tsx`, `dashboard-view.tsx`, `dashboard-helpers.ts`):**
  - Hiển thị thẻ **Hiệu suất theo chi nhánh (`D09`)**: trung thực trạng thái **"Chưa áp dụng"** (`0,0%` độ phủ) kèm liên kết `/organization` khi dữ liệu bán chưa có mã cửa hàng xác thực (như `student_retail_v2_1`), và tự động hiển thị phân rã từng chi nhánh + nhóm `"Chưa xác định đơn vị"` với kiểm tra cân đối `mapped_revenue + unmapped_revenue = total_revenue` khi có ánh xạ xác minh.
  - Thêm bộ lọc **Đơn vị / Chi nhánh** (`location_id`) đồng bộ URL, tự khôi phục/lưu `GET/PUT /api/v1/org/preference` theo tài khoản, truyền xuống `analytics`, `metrics` và `reports` CSV export.

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `services/api/migrations/versions/20261124_0007_create_org_locations_calendar_memberships.py`
  - `services/api/app/modules/organization/__init__.py`, `models.py`, `schemas.py`, `access.py`, `service.py`, `router.py`
  - `services/api/tests/organization/test_org_locations_and_access.py`
  - `apps/web/src/types/organization.ts`
  - `apps/web/src/app/organization/layout.tsx`, `page.tsx`
  - `apps/web/src/components/organization/organization-view.tsx`
  - `apps/web/src/components/dashboard/branch-performance-card.tsx`
  - `docs/orchestration/progress/ORG-45.md`, `handovers/ORG-45.md`, `evidence/ORG-45_RESULTS.json`
  - `docs/orchestration/evidence/org_45/` (`11` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `services/api/app/main.py`, `core/errors.py`, `migrations/env.py`
  - `services/api/app/modules/auth/{models,schemas,service}.py`
  - `services/api/app/modules/metrics/{schemas,router,service}.py`
  - `services/api/app/modules/analytics/{schemas,router,repository,reports_schemas,reports_router,reports_service}.py`
  - `services/api/app/modules/products/{router,repository,service}.py`
  - `services/api/app/modules/recommendations/{repository,service}.py`
  - `services/api/app/ai/router.py`
  - `services/api/tests/analytics/test_metrics_api.py`
  - `apps/web/src/app/api/v1/[...path]/route.ts`, `lib/auth/{bff,redirect}.ts`, `lib/api/client.ts`
  - `apps/web/src/types/{auth,metrics}.ts`, `components/layout/nav-items.ts`
  - `apps/web/src/app/dashboard/page.tsx`, `components/dashboard/{dashboard-view,dashboard-helpers}.ts`
  - `apps/web/tests/unit/{auth-bff,dashboard-helpers,plain-language}.test.mjs`
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/{TASK_BOARD,PROGRESS_SUMMARY,PROMPT_CATALOG_V4}.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local` (`exit_code = 0`):**
   - Backend `pytest`: **`224 passed`** (`0` failed, `0` skipped — gồm 2 test PostgreSQL mới `test_org_locations_and_access.py` kiểm `0007` backfill/downgrade, deny-by-default `403`, cross-location read/write/export/AI và đối soát chi nhánh).
   - Frontend `test:unit`: **`51 passed`** (`0` failed, `0` skipped — gồm BFF route allowlist `/org/*`, `location_id` URL sync và `plain-language` check trên các component mới).
   - Frontend `lint`: **`0` lỗi**; `typecheck`: **`0` lỗi**; `next build`: **`19/19` routes** (bao gồm `/organization`).
2. **Playwright Real-Browser QA cô lập (`run_org_45_qa.py` trên `auth_test_*` + `:18058`/`:13058`):**
   - Đã xác minh trên trình duyệt thật: `D09` `"Chưa áp dụng"` (`0,0%`), tạo mới đơn vị, lưu lịch kinh doanh, xác minh ánh xạ kênh & `D09` `"Độ phủ ánh xạ: 16,0%"` đối soát khớp `4.618.756.400 đ`, lưu `preference` đồng bộ `/dashboard`, manager `SCOPED` chỉ thấy `Cửa hàng An Bình`, viewer `0` đơn vị bị chặn `403 LOCATION_ACCESS_DENIED`, responsive `1920×1080`, `1280×800`, `768×1024`, `375×812`, `640×800` (zoom 200%) đạt **`0` tràn ngang**, **`0` từ cấm**, **`0` `consoleErrors`/`pageErrors`/`serverErrors5xx`**.
3. **Canonical DB & Baseline Preservation:**
   - Đã chạy `alembic upgrade head` lên `retail_decision_ai` (`20261124_0007`), bảo toàn `1` tài khoản `admin`, `42.936` `sales_orders`, `240` `products`, và toàn bộ SHA-256 của `published_gold_manifest.json` + `active_model.json`.

---

## 4. Bước Tiếp Theo Được Đề Xuất

- Chuẩn bị thực hiện **Prompt 06 — `PRODUCT-57`: Danh mục nâng cao, biến thể và lịch sử giá** (đã mở khóa phụ thuộc `05 ORG-45`), hoặc tiếp tục theo xác nhận của người dùng.
