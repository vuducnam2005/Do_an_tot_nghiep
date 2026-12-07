# Handover — OVERVIEW-55 (Nâng AppShell và Tổng quan theo ảnh — bản đầu)

> **Task:** `OVERVIEW-55` (Prompt 02/45, Đợt A — v4) | **Ngày:** `2026-11-24` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện (`D01–D12`, `D16`)

### 1.1. AppShell & Điều hướng (`D01`)
- **[apps/web/src/components/layout/app-shell.tsx](../../../apps/web/src/components/layout/app-shell.tsx):**
  - Giữ nhận diện Navy `#102A43` (`bg-navy-900`) và `BrandLogo` (*Retail Decision AI — Hiểu dữ liệu. Vững quyết định.*), không thêm menu placeholder.
  - Bổ sung nút thu gọn/mở rộng sidebar trên desktop (`260px` ↔ `76px` kèm tooltip/aria-label khi thu gọn), tinh chỉnh khoảng cách dọc để hiển thị đủ toàn bộ 9 mục menu từ `Tổng quan` đến `Cài đặt` ở độ cao `800px`.
  - Giữ mobile drawer focus-trap với phím `Escape` và `Tab`.
  - Tinh gọn Header: tiêu đề trang, trạng thái Trợ lý AI thực (chỉ hiển thị và gọi `GET /api/v1/ai/status` khi user có quyền `assistant:use`, không tự gọi Gemini), `ApiStatusBadge` và user chip liên kết trực tiếp tới `/settings`. Không dựng chuông thông báo giả (`D13`).

### 1.2. Giao diện Tổng quan Wave A (`/dashboard`)
- **Phân quyền ở Server Component ([apps/web/src/app/dashboard/page.tsx](../../../apps/web/src/app/dashboard/page.tsx)):** Đọc `getServerAuthState()` trong `<Suspense>` và truyền `canViewAnalytics`, `canViewForecast`, `canViewDecisions`, `canViewDataQuality` xuống `<DashboardView />`.
- **Dải ngữ cảnh & điều khiển thực (`D02` phần danh mục, `D03`, `D14` bản đầu, `D16`):**
  - Hiển thị kỳ dữ liệu thực tế (`24/11/2024 – 23/11/2026`), nguồn (`Dữ liệu phân tích`), quy mô (`126.465 dòng giao dịch`), đơn vị tĩnh `VND`, thời gian cập nhật.
  - Bộ lọc danh mục thật (`#dashboard-category-filter` + nút `Bỏ lọc`), nút `Tải lại` đồng bộ `AbortController` + `API_STATUS_REFRESH_EVENT`, nút `Xuất báo cáo` gọi `fetchReportPreview` lấy `snapshot_token` rồi tải `downloadReportCsv` (`daily_revenue` có guard `expected_snapshot_token`).
- **Dải KPI chính (`D04`, `D05`):**
  - **5 thẻ KPI khi có `forecasting:view`** (`4` thẻ khi không có quyền): `Tổng doanh thu` (Hero Navy `#102A43`), `Số đơn hàng`, `Số lượng đã bán`, `Giá trị đơn TB` (lấy từ `average_order_value` của Backend, không tính ở React), `Sai số dự báo` (lấy `WAPE` kỳ đánh giá = `12,04%`, **không** hiển thị `100 - WAPE` hay `97,4%`).
  - Khi lọc theo danh mục hoặc nguồn dự báo `SOURCE_MISMATCH`/`NOT_TRAINED`, thẻ `Sai số dự báo` tự động chuyển sang trạng thái trung tính (`Không áp dụng` / `Cần cập nhật` / `Chưa sẵn sàng`).
- **Biểu đồ xu hướng & Top 5 sản phẩm (`D06`, `D07`):**
  - **[revenue-trend-chart.tsx](../../../apps/web/src/components/dashboard/revenue-trend-chart.tsx):** Chuyển đổi số đo (`Doanh thu | Đơn hàng | Sản lượng`) và cửa sổ (`Toàn bộ kỳ | 90 ngày | 30 ngày | 7 ngày`). Chỉ ghép đường dự báo 7 ngày nét đứt và dải tin cậy `80%` (`CALIBRATED`) khi đang xem số đo `Doanh thu`, không lọc danh mục và forecast khớp nguồn.
  - **[top-products-table.tsx](../../../apps/web/src/components/dashboard/top-products-table.tsx):** Bổ sung liên kết `Xem chi tiết -> /analytics` và tối ưu độ rộng cột để hiển thị trọn vẹn doanh thu trên `1280×800`.
- **Phân bổ danh mục & Khối vận hành độc lập (`D08`, `D10`, `D11`, `D12`):**
  - **[category-breakdown-card.tsx](../../../apps/web/src/components/dashboard/category-breakdown-card.tsx):** Biểu đồ Donut cơ cấu doanh thu theo danh mục kèm danh sách tương tác cho phép bấm chọn/bỏ chọn lọc danh mục.
  - **[dashboard-side-widgets.tsx](../../../apps/web/src/components/dashboard/dashboard-side-widgets.tsx):** `PriorityRecommendationsCard` (`D10`, nhãn ưu tiên tất định không `%` giả), `ForecastSummaryCard` (`D12`, tổng dự báo 7 ngày kèm mini sparkline), `DataQualitySummaryCard` (`D11`, tỷ lệ hợp lệ + trạng thái `Sổ đơn` từ `operational_db_status`, ẩn hoàn toàn với `viewer`).
  - Mỗi khối quản lý trạng thái Loading / Empty / Error / Retry độc lập: lỗi 1 widget không làm mất các KPI và biểu đồ chính.

### 1.3. Pure Helpers & Kiểm tra ngôn ngữ sản phẩm
- **[dashboard-helpers.ts](../../../apps/web/src/components/dashboard/dashboard-helpers.ts)** & **[dashboard-helpers.test.mjs](../../../apps/web/tests/unit/dashboard-helpers.test.mjs):** Kiểm tra `buildCombinedTrendSeries`, `getForecastErrorCardInfo`, `selectTopPriorityRecommendations`, `getQualitySummaryDisplay`, `getUserInitials`, `getAiStatusHeaderBadge`, `sliceTrendPointsByWindow`.
- **[plain-language.test.mjs](../../../apps/web/tests/unit/plain-language.test.mjs):** Đưa toàn bộ component/helper mới của Dashboard vào danh sách kiểm soát cấm từ ngữ kỹ thuật/demo.

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `apps/web/src/components/dashboard/dashboard-helpers.ts`
  - `apps/web/src/components/dashboard/category-breakdown-card.tsx`
  - `apps/web/src/components/dashboard/dashboard-side-widgets.tsx`
  - `apps/web/tests/unit/dashboard-helpers.test.mjs`
  - `docs/orchestration/progress/OVERVIEW-55.md`
  - `docs/orchestration/handovers/OVERVIEW-55.md`
  - `docs/orchestration/evidence/OVERVIEW-55_RESULTS.json`
  - `docs/orchestration/evidence/overview_55/` (`11` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `apps/web/src/components/layout/app-shell.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/src/components/dashboard/kpi-card.tsx`
  - `apps/web/src/components/dashboard/revenue-trend-chart.tsx`
  - `apps/web/src/components/dashboard/top-products-table.tsx`
  - `apps/web/src/app/dashboard/page.tsx`
  - `apps/web/tests/unit/plain-language.test.mjs`
  - `apps/web/package.json`
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local`:**
   - Backend `pytest -v --strict-markers`: **`211 passed`** (`91,90s`, `0` failed, `0` skipped; gồm isolated PostgreSQL tests).
   - Frontend `npm.cmd run test:unit`: **`48 passed`** (`0` failed, `0` skipped — gồm `dashboard-helpers.test.mjs` và `plain-language.test.mjs`).
   - Frontend `npm.cmd run lint`: **`0` lỗi**.
   - Frontend `npm.cmd run typecheck`: **`0` lỗi**.
   - Frontend `npm.cmd run build`: sạch **`18/18` routes**.
2. **Playwright Browser QA cô lập (`playwright-cli` trên schema `auth_test_*` + `:18055` / `:13055`):**
   - `6/6` viewport (`1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `zoom 200% 640×480`): `overflowX: false`, `hasBannedText: false`.
   - Tương tác thật: thu gọn sidebar, đổi số đo (`Doanh thu | Đơn hàng | Sản lượng`), đổi khoảng (`Toàn bộ kỳ | 90 ngày | 30 ngày | 7 ngày`), lọc danh mục `Bánh kẹo` & `Bỏ lọc`, tải lại, xuất CSV (`bao-cao-doanh-thu-theo-ngay-20261124.csv`), cô lập lỗi `503` forecast giữ nguyên `4.618.756.400 ₫`, và kiểm tra quyền `viewer` (`0` HTTP `403`, ẩn `Chất lượng dữ liệu` & badge `Trợ lý AI`).
   - `0` console error / page error / HTTP 5xx ngoài trường hợp giả lập có chủ đích.
   - Đã kiểm tra trực quan các ảnh chụp bằng `read_file`.
3. **Runtime & Baseline Preservation:**
   - `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:3000/login` (`200`).
   - DB `retail_decision_ai` (`20261123_0006`, `1` user `admin`), Gold manifests & active model SHA-256 khớp 100% baseline `BASE-40`.

---

## 4. Giới Hạn & Phạm Vi Chưa Triển Kai Trong Ticket Này

- `D09` (`Hiệu suất chi nhánh`), `D04_GROWTH` (so sánh tăng trưởng kỳ trước), `D02` (bộ lọc khoảng ngày/chi nhánh/đa chiều trên `/dashboard`), `D13` (Cảnh báo/thông báo), `D15`–`D20` giữ ngoài phạm vi `OVERVIEW-55` và sẽ mở khóa theo lộ trình `METRIC-41` (Prompt 03) → `OVERVIEW-56` (Prompt 04) → `ORG-45` (Prompt 05).
- Dữ liệu hiện hành vẫn giữ provenance `DEMO_SYNTHETIC_DATA`.
- Chưa tự gán `USER_APPROVED` hay `commit`/`push`/`deploy`.

---

## 5. Bước Tiếp Theo Đủ Điều Kiện

- **Prompt 03 (`METRIC-41`):** [Tầng chỉ số dùng chung và so kỳ có định nghĩa](prompts/v4/03-METRIC-41-semantic-metrics.md) — tạo Semantic Metric Engine dùng chung và API so kỳ có định nghĩa để nối tiếp vào Prompt 04 (`OVERVIEW-56`).
