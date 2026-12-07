# Handover — METRIC-41 (Tầng chỉ số dùng chung và so kỳ có định nghĩa)

> **Task:** `METRIC-41` (Prompt 03/45, Đợt A — v4) | **Ngày:** `2026-11-24` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện

### 1.1. Semantic Metric Registry (`services/api/app/modules/metrics/registry.py` & `schemas.py`)
- Khai báo tĩnh `METRIC_REGISTRY_VERSION = "1.0.0"` cho 4 chỉ số chuẩn đầu tiên (tuyệt đối không `eval()` biểu thức tùy ý):
  1. `gross_revenue` (`v1.0.0`): Tổng doanh thu gộp (`VND`), `null_policy="ZERO_WHEN_EMPTY"`. Không đổi sang net revenue hay COGS khi chưa có nghiệp vụ hoàn trả/giá vốn.
  2. `distinct_orders` (`v1.0.0`): Số đơn hàng duy nhất (`đơn`), `COUNT(DISTINCT order_id)` trên tập dòng lọc — tuyệt đối không cộng gộp qua nhóm chồng lấn.
  3. `units_sold` (`v1.0.0`): Số lượng đã bán (`sản phẩm`), `null_policy="ZERO_WHEN_EMPTY"`.
  4. `average_order_value` (`v1.0.0`): Giá trị đơn trung bình (`VND`), `gross_revenue / distinct_orders` làm tròn nguyên đồng VND; trả `null` kèm `null_reason="ZERO_DENOMINATOR"` khi `distinct_orders == 0` trong Semantic Metric API (`compute_average_order_value_nullable`), giữ `0` ở schema không-nullable cũ (`compute_average_order_value_int`) để tương thích ngược `BusinessAnalyticsResponse` và `ReportSummaryMetrics`.

### 1.2. Metric Query & Definitions API (`services/api/app/modules/metrics/service.py` & `router.py`)
- **`GET /api/v1/metrics/definitions`** (`require_permission("analytics:view")`): Trả toàn bộ `MetricDefinition[]`, `registry_version`, `snapshot_id`, `available_date_range`, `available_categories` và `available_channels` từ nguồn đang kích hoạt.
- **`POST /api/v1/metrics/query`** (`require_permission("analytics:view")`):
  - `ConfigDict(extra="forbid")` chặn trường lạ / biểu thức tùy ý (`422`).
  - Lọc theo `start_date`, `end_date`, `category`, `product_id` và `channel` (fail closed `422 INVALID_METRIC_QUERY` nếu nguồn không có cột `channel`).
  - Hỗ trợ `grain = day | week | month | year` với `COUNT(DISTINCT order_id)` tính riêng trên từng bucket (`DATE_TRUNC` trên DuckDB / grouping Python trên CSV).
  - Hỗ trợ `fill_missing_days=true` ở mức `day` (giới hạn an toàn tối đa `1.461` ngày), đánh dấu `is_missing_day=true` và trả `average_order_value=null` cho ngày không có đơn.
  - Hỗ trợ `compare_mode = none | previous_period | same_period_last_year` kèm `expected_days`, `observed_days`, `coverage_ratio` và trạng thái rõ ràng (`READY`, `PARTIAL_COVERAGE`, `INSUFFICIENT_HISTORY`, `NO_DATA_IN_COMPARISON_PERIOD`, `ZERO_DENOMINATOR` — không bao giờ chia cho 0).
  - Trả kèm `snapshot_id`, `source_fingerprint` và `metric_references[]`.

### 1.3. Kết nối Dashboard, Analytics, Reports & AI Context (`metric_references`)
- **`analytics/service.py`:** Bổ sung `channel: str | None = None` vào `SalesRecord` / `_parse_row` giữ tương thích ngược CSV thiếu cột `channel`.
- **`analytics/repository.py` & `reports_service.py`:** Dùng chung `compute_average_order_value_int` từ `app.modules.metrics.registry` và bảo đảm cùng quy tắc `COUNT(DISTINCT order_id)` / làm tròn VND trên cả Gold Parquet và CSV.
- **`ai/schemas.py` & `ai/context_builder.py`:** Bổ sung `metric_registry_version` và `metric_references: list[MetricReference]` vào `AiContextSummary` cho cả `analytics`/`decisions` context và `daily_revenue`/`product_performance` report context (theo hợp đồng `BASE-40` tại `docs/orchestration/API_CONTRACTS.md` §3).

### 1.4. Frontend BFF, Typed Client & UI "Định nghĩa chỉ số"
- **`apps/web/src/lib/auth/bff.ts`:** Mở allowlist `"metrics/definitions": ["GET"]` và `"metrics/query": ["POST"]` (kiểm tra bằng `auth-bff.test.mjs`).
- **`apps/web/src/types/metrics.ts` & `lib/api/client.ts`:** Thêm `fetchMetricDefinitions()` và `postMetricQuery()`.
- **`apps/web/src/components/metrics/metric-definitions-drawer.tsx`:** Drawer trượt tiếng Việt đời thường (không raw DSL, vượt qua `plain-language.test.mjs`), có phím `Escape`, Loading/Error/Retry/Ready, nối vào nút `"Định nghĩa chỉ số"` trên cả `/dashboard` (`dashboard-view.tsx`) và `/analytics` (`analytics-view.tsx`).

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `services/api/app/modules/metrics/__init__.py`
  - `services/api/app/modules/metrics/schemas.py`
  - `services/api/app/modules/metrics/registry.py`
  - `services/api/app/modules/metrics/service.py`
  - `services/api/app/modules/metrics/router.py`
  - `services/api/tests/analytics/test_metrics_api.py`
  - `apps/web/src/types/metrics.ts`
  - `apps/web/src/components/metrics/metric-definitions-drawer.tsx`
  - `docs/orchestration/progress/METRIC-41.md`, `handovers/METRIC-41.md`, `evidence/METRIC-41_RESULTS.json`
  - `docs/orchestration/evidence/metric_41/` (`3` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `services/api/app/core/errors.py`, `services/api/app/main.py`
  - `services/api/app/modules/analytics/service.py`, `repository.py`, `reports_service.py`
  - `services/api/app/ai/schemas.py`, `context_builder.py`
  - `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`, `apps/web/src/components/analytics/analytics-view.tsx`
  - `apps/web/tests/unit/auth-bff.test.mjs`, `apps/web/tests/unit/plain-language.test.mjs`
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local`:**
   - Backend `pytest -v --strict-markers`: **`219 passed`** (`114,51s`, `0` failed, `0` skipped — gồm `8` test mới trong `test_metrics_api.py` và isolated PostgreSQL integration).
   - Frontend `npm.cmd run test:unit`: **`49 passed`** (`0` failed, `0` skipped).
   - Frontend `lint`: **`0` lỗi**; `typecheck`: **`0` lỗi**; `next build`: **`18/18` routes**.
2. **Playwright Browser QA cô lập (`playwright-cli` trên schema `auth_test_*` + `:18056`/`:13056`):**
   - Kiểm tra drawer `"Định nghĩa chỉ số"` trên `/dashboard` (`1440×900`, `375×812`) và `/analytics` (`1440×900`), đóng bằng `Escape`, `overflowX: false`, `hasBannedText: false`, hiển thị đủ kênh (`Giao hàng`, `Trực tuyến`, `Tại cửa hàng`).
   - Đối chiếu live qua BFF giữa `POST /api/v1/metrics/query` (`month`, `previous_period`, `2026-10-01..2026-10-31`), `GET /api/v1/analytics/overview` và `GET /api/v1/reports/preview?report_type=daily_revenue` trên `snap_ace19adddebb442dca41`: khớp tuyệt đối cả 4 chỉ số (`revEqual`, `ordersEqual`, `unitsEqual`, `aovEqual` đều `true`), `comparison_status="READY"`, `0` console/page/HTTP errors.
3. **Runtime & Baseline Preservation:**
   - `:8000/health` (`200`), `:3000/login` (`200`).
   - DB `retail_decision_ai` (`20261123_0006`, `1` user `admin`), Gold manifests & active model SHA-256 bảo toàn 100%.

---

## 4. Giới Hạn & Phạm Vi Chưa Triển Khai

- So sánh kỳ trên biểu đồ Dashboard và bộ lọc đa chiều (`D02`/`D04_GROWTH`) sẽ được nối trực tiếp vào UI ở **Prompt 04 (`OVERVIEW-56`)**.
- Bộ đối chiếu số học câu trả lời LLM sau generation (`numeric verifier`) giữ theo lộ trình `ASSISTANT-35` / `LLMOPS-60` (`Prompt 20–21`); hiện `AiInsightResponse` đã nhận `metric_references` sẵn sàng từ Backend.
- `CI_REMOTE_LIVE`: `NOT_RUN` (`HEAD UNBORN`). Chưa tự `USER_APPROVED`/`commit`/`push`/`deploy`.

---

## 5. Bước Tiếp Theo Đủ Điều Kiện

- **Prompt 04 (`OVERVIEW-56`):** [Dashboard bộ lọc chung và biểu đồ so sánh](prompts/v4/04-OVERVIEW-56-filters-and-comparison.md) (phụ thuộc `02 OVERVIEW-55` và `03 METRIC-41` — cả hai đã `READY_FOR_REVIEW`).
