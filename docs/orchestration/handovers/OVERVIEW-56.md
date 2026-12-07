# Handover — OVERVIEW-56 (Dashboard bộ lọc chung và biểu đồ so sánh)

> **Task:** `OVERVIEW-56` (Prompt 04/45, Đợt A — v4) | **Ngày:** `2026-11-24` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện

### 1.1. Backend API & Parity (`metrics`, `analytics`, `reports`)
- **`POST /api/v1/metrics/query` (`services/api/app/modules/metrics/{schemas,service}.py`):**
  - Bổ sung `comparison_series: list[MetricSeriesPoint]` trả chuỗi theo từng bucket của `comparison_period` khi `compare_mode != "none"` và có giao dữ liệu trong tập nguồn, giữ nguyên cùng `grain` và các bộ lọc (`category`, `product_id`, `channel`).
- **`GET /api/v1/analytics/overview` (`services/api/app/modules/analytics/{schemas,router,repository}.py`):**
  - Mở rộng `product_id` và `channel` (cả `GoldDuckDbAnalyticsRepository` lẫn `CsvDemoAnalyticsRepository`, fail-closed `422` nếu nguồn thiếu cột `channel`) cùng `available_channels: list[str]`.
  - Tách `BusinessAnalyticsFilterState(AnalyticsFilterState)` với `@field_validator("applied_filters", mode="before")` trên `BusinessAnalyticsResponse` để không làm đổi schema 3 trường của `AI` (`grounded_metrics.applied_filters`) và giữ tương thích ngược với caller cũ (`recommendations`).
- **`GET /api/v1/reports/preview` & `export.csv` (`services/api/app/modules/analytics/{reports_schemas,reports_router,reports_service}.py`):**
  - Hỗ trợ `channel` và `product_id` cho `daily_revenue` và `product_performance`, gắn vào `_compute_snapshot_token` (xung đột filter/snapshot trả `409 REPORT_SNAPSHOT_CHANGED`), và từ chối fail-closed `422` trên `current_inventory` / `revenue_forecast_7d`.

### 1.2. Frontend Tổng Quan Wave A2 (`apps/web/src/components/dashboard/` & `/analytics`)
- **Thanh lọc toàn cục & đồng bộ URL (`dashboard-view.tsx`, `dashboard-helpers.ts`):**
  - Đầy đủ 7 điều khiển thật (`Từ ngày`, `Đến ngày`, `Danh mục`, `Sản phẩm`, `Kênh bán hàng`, `Mức thời gian` `day|week|month|year`, `So sánh kỳ` `none|previous_period|same_period_last_year`), nút `Áp dụng` & `Đặt lại`, cảnh báo ngày bắt đầu > ngày kết thúc không gọi server.
  - Đồng bộ hai chiều với URL `searchParams` hỗ trợ bookmark và nút Back/Forward trình duyệt; không thêm selector chi nhánh (`ORG-45` Prompt 05) hay selector tiền tệ giả (`VND` duy nhất).
  - Bảo vệ chống race condition khi lọc nhanh bằng `AbortController` kết hợp bộ đếm tuần tự (`coreRequestSeqRef`).
- **6 thẻ chỉ số & phân rã so sánh (`D04`, `D05`, `kpi-card.tsx`):**
  - 6 thẻ (`Tổng doanh thu` Hero Navy, `Số đơn hàng`, `Số lượng đã bán`, `Giá trị đơn TB` hiển thị `"Không xác định"` khi không có đơn hợp lệ, `Biến động doanh thu` lấy trực tiếp từ Semantic Metric API xử lý `READY` / `PARTIAL_COVERAGE` / `ZERO_DENOMINATOR` / `INSUFFICIENT_HISTORY`, và `Sai số dự báo` WAPE `12,04%` tự chuyển `"Không áp dụng"` khi đang lọc hoặc khác mức `day`). Với user thiếu quyền dự báo, hiển thị 5 thẻ.
- **Biểu đồ đa lớp & Tương tác Drilldown (`revenue-trend-chart.tsx`, `category-breakdown-card.tsx`, `top-products-table.tsx`):**
  - Vẽ chuỗi `Thực tế` (Cobalt `#2457D6`), chuỗi `Kỳ đối chiếu` (nét đứt Slate `#64748B`, đánh dấu điểm gọn khi `<= 12` điểm, hiển thị ngày gốc của kỳ đối chiếu trong tooltip), và lớp phủ `Dự báo 7 ngày + khoảng 80%` (Teal `#0F766E`) **chỉ khi** `metric === "revenue"` & `grain === "day"` & không có bộ lọc scope.
  - Nhấn lát cắt/chú thích Donut để lọc theo `category`, nhấn tên sản phẩm trong Top 5 để lọc theo `product_id`, nút `Xuất báo cáo` truyền đầy đủ toàn bộ bộ lọc + `snapshot_token`, và liên kết `Xem chi tiết` / `Phân tích` chuyển tiếp tham số sang `/analytics` (`useSearchParams` trong `<Suspense>`).
  - Mỗi khối (`analytics`, `metrics`, `forecast`, `decisions`, `quality`) giữ trạng thái `loading` / `ready` / `empty` / `error` / `not-applicable` độc lập.

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `docs/orchestration/progress/OVERVIEW-56.md`
  - `docs/orchestration/handovers/OVERVIEW-56.md`
  - `docs/orchestration/evidence/OVERVIEW-56_RESULTS.json`
  - `docs/orchestration/evidence/overview_56/` (`9` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `services/api/app/modules/metrics/schemas.py`, `services/api/app/modules/metrics/service.py`
  - `services/api/app/modules/analytics/schemas.py`, `router.py`, `repository.py`
  - `services/api/app/modules/analytics/reports_schemas.py`, `reports_router.py`, `reports_service.py`
  - `services/api/tests/analytics/test_metrics_api.py`, `services/api/tests/analytics/test_reports_api.py`
  - `apps/web/src/types/dashboard.ts`, `metrics.ts`, `reports.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/dashboard/kpi-card.tsx`, `dashboard-helpers.ts`, `revenue-trend-chart.tsx`, `top-products-table.tsx`, `category-breakdown-card.tsx`, `dashboard-view.tsx`
  - `apps/web/src/app/analytics/page.tsx`, `apps/web/src/components/analytics/analytics-view.tsx`
  - `apps/web/tests/unit/dashboard-helpers.test.mjs`
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local` (`exit_code = 0`):**
   - Backend `pytest`: **`222 passed`** (`0` failed, `0` skipped — gồm PostgreSQL integration gate và các test `OVERVIEW-56` mới).
   - Frontend `test:unit`: **`51 passed`** (`0` failed, `0` skipped — gồm test URL sync, grain/forecast gate, growth edge cases và plain-language check).
   - Frontend `lint`: **`0` lỗi**; `typecheck`: **`0` lỗi**; `next build`: **`18/18` routes**.
2. **Playwright Real-Browser QA cô lập (`playwright-cli` trên `auth_test_*` + `:18057`/`:13057`):**
   - `1920x1080`, `1440x900`, `1280x800`, `768x1024`, `375x812`, `640x800` (zoom 200%): **`0` tràn ngang**, **`0` từ cấm**, **`0` console/page/unexpected HTTP errors**.
   - Kiểm tra đầy đủ: 6 KPI unfiltered (`4.618.756.400 đ`, `Chưa bật`, `12,04%`), bộ lọc + `previous_period`, chuyển grain `Tháng`/`Năm` (kèm thao tác nhanh race guard), Donut + Top 5 drilldown, Back/Forward + Reset, xuất CSV theo bộ lọc (`bao-cao-doanh-thu-theo-ngay-20261124.csv`), drilldown sang `/analytics?start_date=...`, và `viewer` RBAC.
3. **Runtime & Baseline Preservation:**
   - `:8000/health` (`200`), `:3000/login` (`200`), `alembic_version = 20261123_0006` (`1` user `admin`), Gold manifests & active models SHA-256 bảo toàn 100%.

---

## 4. Bước Tiếp Theo Được Đề Xuất

- Chuẩn bị thực hiện **Prompt 05 — `ORG-45`: Đơn vị, cửa hàng, lịch và quyền dữ liệu** (mở rộng bảng `store_id` & phạm vi chi nhánh có dữ liệu hợp lệ trước khi bật bộ lọc chi nhánh trên `/dashboard`).
