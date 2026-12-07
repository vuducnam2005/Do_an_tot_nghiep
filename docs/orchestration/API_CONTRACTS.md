# Hợp đồng API cho đợt bàn giao đầu

Audit 2026-11-22, HEAD `UNBORN`. Contract hiện hành được đối chiếu từ routers/Pydantic, TypeScript và [OpenAPI snapshot](evidence/OPENAPI_SNAPSHOT.json). Không định nghĩa endpoint mới trong bootstrap. Khi source/schema đổi phải tạo snapshot mới và review consumer; file này không tự ghi đè schema runtime.

## Endpoint đang có

| GET | Query / validation | Response model |
|---|---|---|
| `/health` | Không | HealthResponse: status/service/version/environment/data_mode/auth_status/timestamp |
| `/api/v1/dashboard/summary` | `top_limit`: integer 1..20, mặc định 5 | DashboardSummaryResponse |
| `/api/v1/dashboard/revenue-trend` | `days`: integer 1..365 hoặc bỏ qua | RevenueTrendResponse |
| `/api/v1/analytics/overview` | ISO `start_date`, `end_date` optional, category <=120 ký tự; start<=end | BusinessAnalyticsResponse |
| `/api/v1/lakehouse/status` | Không | LakehouseStatusResponse |
| `/api/v1/lakehouse/gold/daily-revenue` | `days`: integer 1..365 hoặc bỏ qua | list[RevenueTrendPoint] |
| `/api/v1/lakehouse/gold/products` | `limit`: 1..100, mặc định 20 | list[TopProductItem] |
| `/api/v1/lakehouse/quality/latest` | Không | DataQualityReport |
| `/api/v1/ai/status` | Không; không gọi generate | AiProviderStatus |
| `/api/v1/forecast/status` | Không | ForecastStatusResponse |
| `/api/v1/forecast/latest` | Không | ForecastResponse |
| `/api/v1/forecast/models` | Không | list[BaselineComparison] |
| `/api/v1/forecast/evaluation` | Không | EvaluationDetailResponse |

Consumer chuẩn: [dashboard types](../../apps/web/src/types/dashboard.ts), [forecast types](../../apps/web/src/types/forecasting.ts), [API client](../../apps/web/src/lib/api/client.ts). Quy tắc limit lakehouse phải đối chiếu router/snapshot trước cài đặt.

## Success payload dùng trong hai task

Dashboard summary gồm metadata `data_mode`, `is_demo`, `source_label`, `source_name`, `source_layer`, `updated_at`, `currency`, `date_range`; KPI `total_revenue`, `total_orders`, `total_units_sold`, `total_records`; `top_products[]` có rank/product_id/product_name/category/units_sold/revenue.

Revenue trend có cùng metadata, `points[] = {date, revenue, orders_count, units_sold}`. **FE-01 phải truyền currency từ payload xuyên UI; không thay số hoặc quy đổi.** Hai response nên cùng currency; nếu lệch không được trình bày thành cùng một chuỗi tiền tệ.

Analytics overview có `available_date_range`, `available_categories`, `applied_filters`, KPI kể cả `average_order_value`, `daily_trend`, `category_breakdown`, `product_breakdown`. Lọc rỗng hợp lệ trả 200 với số 0/lists rỗng, không 404.

Forecast status có `status` string, `model_status` enum NOT_TRAINED/INSUFFICIENT_DATA/TRAINED/VALIDATED/RELEASED/FAILED, `data_readiness` NOT_READY/INSUFFICIENT_DATA/READY, active_model_id/type/name nullable, last_trained_at/training_data_days/active_mae/active_wape nullable, forecast_horizon, data_classification, message.

Forecast response có id/model/type/name/generated_at/cutoff/start/end/horizon/total/currency; `predictions[]` với step/date/predicted_revenue/lower_bound/upper_bound/confidence_level; `historical_context[]` date/actual_revenue; metrics_summary, data_classification, is_demo, disclaimer. Horizon hiện mặc định 7. Payload int revenue hiện tại không phải quyết định precision ngoại tệ trong tương lai.

BaselineComparison có model_type/display_name/mae/rmse/wape/mae_improvement_pct nullable/is_champion. EvaluationDetailResponse có model identity, comparison_table, step_metrics, evaluation_window, residual_analysis, limitations, disclaimer. WAPE là tỷ lệ (`0.247`), UI mới nhân 100 để hiển thị `%`; không đổi thành phần trăm trong BE-01.

## Error envelope và quyết định phạm vi BE-01

```json
{"error_code":"HTTP_ERROR","message":"Thông báo an toàn bằng tiếng Việt","details":null}
```

Đây là hình dạng chuẩn `ErrorResponse`; mã lỗi thực tế tùy exception. Query sai dùng 422 `VALIDATION_ERROR` hoặc 422 `HTTP_ERROR` với business validation. API client đọc `message`, `error_code`, không dùng `detail` FastAPI mặc định.

| Tình huống | Hành vi giữ/chốt cho BE-01 |
|---|---|
| Chưa có model/cache | `/status` 200 NOT_TRAINED + readiness thực; `/latest`, `/models`, `/evaluation` 404 HTTP_ERROR an toàn theo hành vi hiện có |
| Cache hợp lệ và model nhất quán | 200 cùng success schema, không thay field/name/type |
| Cache evaluation sai JSON/schema | 500 HTTP_ERROR, message cố định, không trả `str(err)`/input/path; log an toàn phía server nếu cần |
| Cần inference nhưng thiếu nguồn phù hợp | 503 DATA_SOURCE_UNAVAILABLE, không tự chọn dataset khác với model để trả dự báo |
| Model/hash/caches không nhất quán | Từ chối forecast không đáng tin, lỗi 503 an toàn; không training hoặc auto-release trong HTTP |
| Backend không truy cập được | UI ApiClientError BACKEND_UNREACHABLE, không có số giả fallback |

BE-01 không sửa success schema và không được xóa router forecast để test xanh. Readiness đủ cho training, interval, baseline, target split là ML-01; không tự mở rộng BE-01 thành refactor toàn pipeline.

## Hợp đồng song song

FE-01 chỉ dùng dashboard/revenue-trend success schema đang có và formatter; BE-01 chỉ sửa forecast failure paths/test fixture. Không endpoint chung bị sửa. Nếu cần sửa schema/currency precision: dừng phần phụ thuộc, đưa proposal về Codex và cập nhật brief cả hai phía; vẫn tiếp tục test độc lập được phép.

---

## Bổ sung SALES-11 — Hợp đồng Sales Operations (`/api/v1/sales/*`)

Cập nhật ngày `2026-11-22`. Bổ sung cộng thêm 8 endpoint nghiệp vụ dưới tiền tố `/api/v1` phục vụ nhập CSV bán hàng hai bước, tra cứu đơn hàng vận hành từ PostgreSQL và theo dõi/thử lại xử lý nền; giữ nguyên toàn bộ contract endpoint cũ.

| Method | Route | Quyền tối thiểu | Request / Validation | Response |
|---|---|---|---|---|
| `GET` | `/api/v1/sales/orders` | `require_business_user` | `q` (≤100), `date_from`/`date_to` ISO (`date_from <= date_to`), `channel` (≤120), `page` (1..10000), `page_size` (1..100), `sort` enum whitelist | `SalesOrderListResponse` (`200`) gồm `items`, `total`, `summary` (`total_orders`, `total_quantity`, `total_revenue` chuỗi nguyên VND, `currency`), `available_channels` |
| `GET` | `/api/v1/sales/orders/{order_id}` | `require_business_user` | `order_id` regex `^ord_[0-9a-f]{16,24}$` | `SalesOrderDetailResponse` (`200`), hoặc `404 SALES_ORDER_NOT_FOUND` |
| `GET` | `/api/v1/sales/imports` | `require_business_user` | `page` (1..10000), `page_size` (1..100) | `SalesImportListResponse` (`200`) tách biệt `import_status` và `publish_status` |
| `POST` | `/api/v1/sales/imports/preview` | `require_admin_business_user` (`is_admin=true`) | JSON ≤ `2.621.440` bytes: `{filename, csv_text (≤ 2 MiB UTF-8, ≤ 10.000 dòng), source_profile?}` | `SalesImportPreviewResponse` (`200`) — `PREVIEW_VALID` / `PREVIEW_INVALID`, `can_commit`, `preview_rows` (≤100), `errors_preview`, `warnings`; không ghi `sales_orders` |
| `GET` | `/api/v1/sales/imports/{import_id}` | `require_business_user` | `import_id` regex `^imp_[0-9a-f]{16,24}$` | `SalesImportDetailResponse` (`200`) kèm `latest_job` (`checkpoint`, `step_label`), hoặc `404 SALES_IMPORT_NOT_FOUND` |
| `GET` | `/api/v1/sales/imports/{import_id}/errors` | `require_business_user` | `import_id` strict regex, `page`, `page_size` | `SalesImportErrorListResponse` (`200`) phân trang lỗi an toàn, không rò path/raw payload |
| `POST` | `/api/v1/sales/imports/{import_id}/commit` | `require_admin_business_user` + `actor_id` khớp người tạo preview | JSON `{}` (`extra='forbid'`, body ≤ `65.536` bytes) | `SalesImportCommitResponse` (`202 Accepted`, idempotent replay trả `idempotent_replay=true` cùng `job_id`), hoặc `409 ORDER_CONFLICT` / `409 IMPORT_NOT_COMMITTABLE` / `403 IMPORT_ACTOR_MISMATCH` |
| `POST` | `/api/v1/sales/imports/{import_id}/retry` | `require_admin_business_user` | JSON `{}` (`extra='forbid'`, body ≤ `65.536` bytes) | `SalesImportCommitResponse` (`202 Accepted`, `job_type="PUBLISH_ONLY"` chỉ chạy lại Gold publish khi `import_status="COMMITTED"` & `publish_status="FAILED_PUBLISH"`), hoặc `409 IMPORT_NOT_RETRYABLE` |

### Quy ước dữ liệu & mã lỗi bổ sung
- **Tiền tệ Sales V1:** Giá trị `unit_price`, `line_revenue`, `total_revenue` serialize từ `Decimal` dạng chuỗi số nguyên chuẩn VND (`format_decimal_vnd`) kèm trường `currency="VND"`. Chưa hỗ trợ ngoại tệ khác VND hoặc phần thập phân lẻ (`422`/row error `UNSUPPORTED_CURRENCY` / `UNSUPPORTED_CURRENCY_PRECISION`).
- **Phân loại & bảo vệ:** Tầng Web BFF giữ nguyên `Origin` + `Content-Type: application/json` + `HttpOnly` cookie, chỉ mở allowlist chính xác 8 route trên với regex kiểm tra ID động và stream limit tại `readBoundedRequestBody`.
- **Mã lỗi mới:** `ADMIN_REQUIRED` (`403`), `IMPORT_ACTOR_MISMATCH` / `IMPORT_NAMESPACE_MISMATCH` (`403`), `SALES_ORDER_NOT_FOUND` / `SALES_IMPORT_NOT_FOUND` (`404`), `ORDER_CONFLICT` / `IMPORT_NOT_COMMITTABLE` / `IMPORT_NOT_RETRYABLE` (`409`), `PAYLOAD_TOO_LARGE` / `CSV_TOO_LARGE` (`413`), `UNSUPPORTED_MEDIA_TYPE` (`415`), `SALES_CONFIGURATION_ERROR` / `FORECAST_SOURCE_MISMATCH` (`503`).
- **ML Boundary khi đổi nguồn Gold:** Khi active Gold manifest thuộc nguồn vận hành mới (`source_origin="postgresql_sales"` hoặc lệch `data_classification`/`currency`/`source_checksum_sha256`), `GET /api/v1/forecast/status` trả `status="SOURCE_MISMATCH"`, `model_status="NOT_TRAINED"`, và `/latest`, `/models`, `/evaluation` trả `503 FORECAST_SOURCE_MISMATCH` (không phục vụ cache dự báo của bộ benchmark cũ cho dữ liệu bán hàng mới).

---

## Bổ sung `BASE-40` (2026-11-24) — Hợp đồng Status, Dashboard Wave A (`D01–D20`) & AI Guardrail Boundary

### 1. Cập nhật `LakehouseStatusResponse.operational_db_status` (A01)
- **Endpoint:** `GET /api/v1/lakehouse/status` (quyền `data_quality:view`: `admin`, `manager`, `analyst`; `viewer` nhận `403`).
- **Thay đổi contract:** Trường `operational_db_status` chuyển từ hằng tĩnh `"NOT_IMPLEMENTED"` sang enum động từ `probe_operational_db_status(settings)`:
  - `"READY"`: `DATABASE_URL` hợp lệ, kết nối PostgreSQL thành công và 3 bảng lõi (`auth_users`, `sales_orders`, `products`) tồn tại trong `search_path`.
  - `"NOT_CONFIGURED"`: `DATABASE_URL` rỗng hoặc không phải PostgreSQL DSN hợp lệ (chế độ test/offline).
  - `"SCHEMA_NOT_READY"`: kết nối PostgreSQL thành công nhưng thiếu bảng vận hành cốt lõi (chưa `alembic upgrade head`).
  - `"UNAVAILABLE"`: lỗi kết nối/truy vấn PostgreSQL (fail-closed, không trả 500, không lộ DSN).
- **Web caller:** `apps/web/src/types/dashboard.ts` (`OperationalDbStatus`) và `apps/web/src/components/quality/data-quality-view.tsx` hiển thị nhãn tiếng Việt đời thường tương ứng (`Đã kết nối`, `Chưa sẵn sàng dữ liệu`, `Mất kết nối`, `Chưa cấu hình`).

### 2. Hợp đồng Dashboard Overview, Bộ lọc & Ma trận sẵn sàng `D01–D20` cho `OVERVIEW-55` (Prompt 02)

#### Nguồn đọc hiện có (tái sử dụng từ Backend FastAPI, UI không tự tính KPI)
| Khối / Endpoint | Quyền tối thiểu | Dữ liệu hiện có & giới hạn |
|---|---|---|
| `GET /api/v1/auth/me` | Đăng nhập hợp lệ | `role`, `permissions[]` để ẩn/hiện nav và chặn prefetch widget không đủ quyền |
| `GET /api/v1/dashboard/summary?top_limit=5` | `dashboard:view` | `total_revenue`, `total_orders`, `total_units_sold`, `total_records`, `date_range`, `source_layer`, `updated_at`, `currency="VND"`, `top_products[]` |
| `GET /api/v1/dashboard/revenue-trend?days=...` | `dashboard:view` | Chuỗi ngày `points[] = {date, revenue, orders_count, units_sold}` (chưa có grain tuần/tháng, chưa có series so kỳ) |
| `GET /api/v1/analytics/overview?start_date&end_date&category` | `analytics:view` | `available_date_range`, `available_categories`, `applied_filters`, `average_order_value`, `category_breakdown[]`, `product_breakdown[]`, `source_fingerprint` |
| `GET /api/v1/lakehouse/status` | `data_quality:view` (không cấp cho `viewer`) | `latest_quality_report` (`input_row_count`, `valid_row_count`, `rejected_row_count`, `rejection_rate`, `quality_gate_passed`, `checked_at`), `published_manifest` |
| `GET /api/v1/forecast/{status,latest,evaluation}` | `forecasting:view` | Chỉ scope `overall_revenue`, `horizon=7`, `nominal_level=0.80` (`80%`), WAPE Holdout Test (`12,04%` trên `v2.1` — hiển thị là sai số, không tính `100-WAPE`), `SOURCE_MISMATCH` khóa khi lệch snapshot |
| `GET /api/v1/recommendations/overview?window_days=7` | `decisions:view` | Quy tắc tất định `R1..R3`, `inventory_summary`, `product_alerts[]` (không có `%` tin cậy ngẫu nhiên) |
| `GET /api/v1/ai/status` | `assistant:use` (không cấp cho `viewer`) | Trạng thái cấu hình cục bộ (`READY_WITH_API_KEY` != live verified); không gọi `POST /api/v1/ai/insights` khi mở/refresh dashboard |
| `GET /api/v1/reports/export.csv` | `analytics:view` (+ domain report) | Xuất CSV UTF-8 BOM có `snapshot_token` |

#### Ma trận sẵn sàng `D01–D20` tại BASE-40
- **`READY_NOW` (triển khai ngay ở Wave A — Prompt 02):** `D01` (Shell/Sidebar/Header theo `permissions`, giữ Retail Signal + `Be Vietnam Pro`, không menu rỗng), `D03` (dải ngữ cảnh kỳ/nguồn/quy mô/cập nhật cuối — không ghi auto-sync 15 phút), `D04` (4 thẻ **Doanh thu, Đơn hàng, Sản lượng, Giá trị đơn TB** từ Backend; chưa dựng card tăng trưởng nếu chưa có comparison API), `D05` (sai số dự báo WAPE theo kỳ đánh giá, không `100-WAPE`), `D06` (biểu đồ xu hướng thực tế + dự báo 7 ngày + dải 80% đúng scope `overall_revenue`), `D07` (Top 5 sản phẩm), `D08` (cơ cấu danh mục donut), `D10` (việc cần ưu tiên/khuyến nghị quy tắc không gắn % giả), `D11` (tóm tắt chất lượng theo đúng mẫu số cùng report & quyền `data_quality:view`), `D12` (tóm tắt dự báo H=7 theo ngày thật & mức 80%), `D16` (làm mới thủ công có `AbortController` chống stale response).
- **`PARTIAL / GATED_NEXT_WAVE` (Prompt 03–04):** `D02` (bộ lọc chung đa chiều + so kỳ + URL state; tiền tệ VND chỉ hiển thị nhãn tĩnh không dropdown giả), `D14` (export đồng bộ từ overview kèm snapshot token).
- **`NOT_READY` (chưa có nguồn/module, không dựng số giả hoặc nút giả ở Wave A):** `D09` (Hiệu suất chi nhánh/cửa hàng — chờ `ORG-45` chuẩn hóa `store_id`), `D13` (Bất thường/cảnh báo inbox — chờ `ANOMALY-49`/`ALERTS-36`), `D15` (Cá nhân hóa/saved views — chờ `DASH-47`), `D17` (Trung tâm lịch xử lý/connectors — chờ `JOBS-58`), `D18` (Sổ kho/PO/lợi nhuận — chờ `STOCK-28`..`REPLENISH-34`), `D19` (Trợ lý hỏi từ widget kèm citations & numeric verifier — chờ `ASSISTANT-35`/`LLMOPS-60`), `D20` (Mục tiêu & kết quả quyết định — chờ `ANALYTICS-32`/`DECISION-50`).

### 3. Hợp đồng giới hạn & `metric_references` cho AI Assistant (`A02`, `ASSISTANT-35` / `LLMOPS-60`)
- Hiện trạng: `validate_provider_answer()` (`services/api/app/ai/guardrails/validator.py`) chỉ kiểm tra văn bản không rỗng và `<= 6.000` ký tự; `AiInsightResponse.answer_verification_status` luôn trả `"UNVERIFIED_LLM_OUTPUT"`. Prompt hệ thống không phải bộ kiểm số học.
- Hợp đồng đề xuất cho AI task sau (`Prompt 20–21`):
  - Chuẩn hóa cấu trúc `metric_references` (danh sách cặp `{ref_id, metric_id, value, unit, currency, period_start, period_end, scope}`) gắn kèm `AiContextSummary` trước khi gọi LLM.
  - Bổ sung bộ đối chiếu số học tất định sau generation: trích xuất số/đơn vị tiền tệ/tỷ lệ từ câu trả lời, đối chiếu theo sai số cho phép với `metric_references` trong `grounded_metrics`, gán trạng thái kiểm chứng rõ (`VERIFIED_GROUNDED` / `PARTIAL_UNVERIFIED` / `NUMERIC_MISMATCH`) thay cho suy diễn từ prompt.
