# Tiến độ METRIC-41 — Tầng chỉ số dùng chung và so kỳ có định nghĩa

- **Task:** `METRIC-41` (Prompt 03/45, Đợt A — v4)
- **Ngày thực hiện:** `2026-11-24` (Asia/Saigon)
- **Trạng thái hiện tại:** **`READY_FOR_REVIEW`** (hoàn thành `M0`–`M6`, chưa tự `USER_APPROVED` hay `commit`/`push`)

---

## M0 — Kiểm tra điều kiện tiên quyết & Khảo sát nguồn hiện tại (`DONE`)

- Xác minh `BASE-40` (`READY_FOR_REVIEW`) qua `handovers/BASE-40.md`, `API_CONTRACTS.md` và source (`schemas.py`, `repository.py`).
- Khảo sát toàn bộ consumer tính chỉ số hiện hành: `analytics/service.py`, `analytics/repository.py` (`CsvDemoAnalyticsRepository` & `GoldDuckDbAnalyticsRepository`), `analytics/reports_service.py` (`daily_revenue`, `product_performance`), và `ai/context_builder.py` / `ai/schemas.py`.
- Xác nhận schema thực tế của `silver_valid_parquet` (`student_retail_v2_1`, `snap_ace19adddebb442dca41`) và `data/demo_sales.csv`: có đầy đủ cột `order_id`, `order_date`, `product_id`, `product_name`, `category`, `channel` (`Giao hàng`, `Trực tuyến`, `Tại cửa hàng`), `quantity`, `unit_price`, `line_revenue`.

## M1 — Thiết kế Semantic Metric Registry, Query API & Hợp đồng đồng nhất (`DONE`)

- Chốt 4 chỉ số chuẩn `registry_version = "1.0.0"` (`gross_revenue`, `distinct_orders`, `units_sold`, `average_order_value`) với đơn vị, tiền tệ (`VND`), grain (`day | week | month | year`), chính sách null/zero denominator (`ZERO_WHEN_EMPTY` / `NULL_WHEN_ZERO_DENOMINATOR`) và chính sách ngày thiếu.
- Thiết kế `POST /api/v1/metrics/query` và `GET /api/v1/metrics/definitions` (quyền tối thiểu `analytics:view`), không eval biểu thức tự do, bảo đảm `COUNT(DISTINCT order_id)` không cộng gộp qua nhóm chồng lấn, hỗ trợ `previous_period` & `same_period_last_year` kèm phát hiện `PARTIAL_COVERAGE` / `INSUFFICIENT_HISTORY` / `ZERO_DENOMINATOR`.

## M2 — Triển khai Backend & Nối Dashboard / Analytics / Reports / AI Context (`DONE`)

- Tạo `services/api/app/modules/metrics/` (`schemas.py`, `registry.py`, `service.py`, `router.py`), thêm `InvalidMetricQueryError` (`422`) và đăng ký `metrics_router` tại `services/api/app/main.py`.
- Nối `analytics/service.py` (`channel`), `analytics/repository.py` (`compute_average_order_value_int`), `analytics/reports_service.py` (`compute_average_order_value_int`) và `ai/schemas.py` + `ai/context_builder.py` (`metric_registry_version` + `metric_references` cho cả Analytics và Sales Reports).
- Viết bộ contract tests `services/api/tests/analytics/test_metrics_api.py` (8 test cases kiểm tra parity giữa `/api/v1/metrics/query`, `/analytics/overview`, `/reports/preview`, `build_ai_context_*`, không cộng dồn đơn qua nhóm chồng lấn, zero denominator, missing days, channel/product filter, từ chối expression tùy ý).

## M3 — Frontend Typed Client & UI "Định nghĩa chỉ số" (`DONE`)

- Mở allowlist BFF (`"metrics/definitions": ["GET"]`, `"metrics/query": ["POST"]`) tại `apps/web/src/lib/auth/bff.ts` kèm unit test `auth-bff.test.mjs`.
- Tạo `apps/web/src/types/metrics.ts`, `fetchMetricDefinitions` / `postMetricQuery` trong `apps/web/src/lib/api/client.ts`, và drawer `apps/web/src/components/metrics/metric-definitions-drawer.tsx` tiếng Việt đời thường (không raw DSL).
- Tích hợp nút `"Định nghĩa chỉ số"` lên cả `/dashboard` (`dashboard-view.tsx`) và `/analytics` (`analytics-view.tsx`), đồng thời bổ sung kiểm tra `plain-language.test.mjs`.

## M4 — Kiểm thử trình duyệt thật & Đối chiếu BFF trực tiếp (`DONE`)

- Chạy `playwright-cli` trên schema PostgreSQL tạm (`auth_test_*` trong `retail_decision_ai_test`) + `:18056`/`:13056`:
  - Kiểm tra drawer `"Định nghĩa chỉ số"` trên `/dashboard` (`1440×900`), mobile (`375×812`) và `/analytics` (`1440×900`), phím `Escape` đóng mượt, `overflowX: false`, `hasBannedText: false`.
  - Gọi trực tiếp qua BFF phiên `analyst`: `POST /api/v1/metrics/query` (`month`, `compare_mode="previous_period"`, `2026-10-01..2026-10-31`) khớp tuyệt đối (`revEqual`, `ordersEqual`, `unitsEqual`, `aovEqual` đều `true`) với `/api/v1/analytics/overview` và `/api/v1/reports/preview?report_type=daily_revenue` trên `snap_ace19adddebb442dca41`, `comparison_status="READY"`.
  - Lưu 3 ảnh thật + `browser_qa_report.json` tại `docs/orchestration/evidence/metric_41/` và kiểm tra trực quan bằng `read_file`.

## M5 — Chạy Gate toàn dự án & Đối chiếu bảo toàn Baseline (`DONE`)

- `.\scripts\check.ps1 -EnvFile .env.auth.local`: **219 pytest passed (`114,51s`, `0` skipped)**, **49/49 Web unit tests**, **ESLint `0`**, **TypeScript `0`**, **`next build` `18/18` routes**.
- Kiểm tra runtime chuẩn `:8000/health` (`200`) & `:3000/login` (`200`), DB `retail_decision_ai` (`20261123_0006`, `1` user `admin`), Gold manifests & active model SHA-256 bảo toàn 100% so với `BASE-40`.

## M6 — Bàn giao (`DONE`)

- Hoàn thành `progress/METRIC-41.md`, `handovers/METRIC-41.md`, `evidence/METRIC-41_RESULTS.json` và cập nhật `PROJECT_STATUS.md`, `TASK_BOARD.md`, `PROGRESS_SUMMARY.md`, `PROMPT_CATALOG_V4.md`, `PROMPT_BACKLOG_V4.json`.
