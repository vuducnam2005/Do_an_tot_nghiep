# Handover — BASE-40 (Sửa lệch hiện trạng và chốt hợp đồng phát triển)

> **Task:** `BASE-40` (Prompt 01/45, Đợt A — v4) | **Ngày:** `2026-11-24` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện (A01–A06 & Hợp Đồng Dashboard)

### 1.1. Sửa status PostgreSQL & đối chiếu callers (`A01`)
- **Backend schema (`services/api/app/modules/analytics/schemas.py`):** Thay `LakehouseStatusResponse.operational_db_status: Literal["NOT_IMPLEMENTED"]` bằng `OperationalDbStatus = Literal["READY", "NOT_CONFIGURED", "SCHEMA_NOT_READY", "UNAVAILABLE"]` (mặc định `"NOT_CONFIGURED"` — không hardcode `"READY"`).
- **Backend probe (`services/api/app/modules/analytics/repository.py`):** Bổ sung `probe_operational_db_status(settings)` chạy đọc nhẹ theo `search_path`:
  - `DATABASE_URL` trống/sai driver/thiếu host/db → `"NOT_CONFIGURED"`.
  - Kết nối thành công và `to_regclass` tìm thấy 3 bảng lõi (`auth_users`, `sales_orders`, `products`) → `"READY"`.
  - Kết nối được nhưng thiếu bảng lõi → `"SCHEMA_NOT_READY"`.
  - Lỗi kết nối/truy vấn (`SQLAlchemyError`) → `"UNAVAILABLE"` (fail-closed, không trả HTTP 500, không lộ DSN/credentials).
- **Web callers (`apps/web/src/types/dashboard.ts`, `apps/web/src/components/quality/data-quality-view.tsx`):** Cập nhật type `OperationalDbStatus` và map đủ 4 nhãn tiếng Việt đời thường (`Đã kết nối`, `Chưa sẵn sàng dữ liệu`, `Mất kết nối`, `Chưa cấu hình`) kèm badge semantic (`success`/`warning`/`danger`/`neutral`), vượt qua `plain-language.test.mjs`.
- **Tests (`services/api/tests/test_lakehouse_operational_status.py`, `test_sales_postgres_integration.py`):** Kiểm thử đủ 4 trạng thái (kể cả isolated PostgreSQL schema `SCHEMA_NOT_READY -> READY` và kiểm không rò rỉ password trong DSN).

### 1.2. Chỉnh factual context & tài liệu diễn giải (`A01`, `A02`, `A03`, `A06`)
- **`AGENTS.md` §1:** Cập nhật tối thiểu phần factual context hiện hành (`PostgreSQL 18`, `Auth/RBAC 4 vai trò`, `Sales/Products/Reports/ML/AI`, lộ trình v4 `NOT_IMPLEMENTED`); **giữ nguyên 100% toàn bộ quy tắc kỹ thuật/bảo mật tại §§2–10**.
- **`docs/ARCHITECTURE.md` §4, `docs/DATA_ARCHITECTURE.md`, `docs/REPOSITORY_STRUCTURE.md`:** Đồng bộ trạng thái PostgreSQL và các phân hệ đã triển khai vs còn thiếu; ghi rõ `.github/workflows/ci.yml` chỉ cấu hình pytest/unit/lint/typecheck/build (chưa có job browser) và chưa có bằng chứng chạy remote CI live (`CI_REMOTE_LIVE: NOT_RUN / NOT_VERIFIED`).
- **`docs/acceptance/RESEARCH_LIMITATIONS.md` & `docs/acceptance/DEFENSE_WALKTHROUGH.md` (`A03`):** Đối chiếu trực tiếp `training.py`, `evaluation.py` và artifact `model_ridge_20261123_203921_168508_afaa92/latest_evaluation.json`:
  - Hiệu chuẩn khoảng tin cậy (`calibrate_prediction_intervals`) thực hiện trên **`14` origin Calibration (`X_cal/Y_cal`, `2026-10-13..2026-10-26`)**.
  - Độ phủ thực nghiệm **`85,71%` (`0,8571`)** (`evaluate_interval_coverage`) được đo trên **`14` origin Holdout Test (`X_test/Y_test`, `2026-11-03..2026-11-16`, `98` ô origin × bước gối đầu)**.
  - Không chỉnh sửa bất kỳ tệp evidence/artifact/audit lịch sử gốc nào.
- **`docs/AI_ASSISTANT.md` §6 & `RESEARCH_LIMITATIONS.md` (`A02`):** Ghi rõ `validate_provider_answer()` mới kiểm văn bản không rỗng và `<= 6.000` ký tự (`UNVERIFIED_LLM_OUTPUT`), chưa có numeric verifier; chốt hợp đồng `metric_references` cho `ASSISTANT-35` / `LLMOPS-60` (Prompt 20–21).

---

## 2. Baseline Read-Only & Thống Kê Namespace / Snapshot (Không Secret)

| Thành phần | Namespace / Phiên bản | Chỉ số & Fingerprint / SHA-256 |
|---|---|---|
| **HTTP Runtime** | `:8000` / `:3000` | `/health` `200`, `/openapi.json` `200` (**46 paths / 49 operations**), `/login` `200` |
| **PostgreSQL OLTP** | Alembic `20261123_0006` | `1` user (`admin`), `operational_db_status = READY` |
| **Active Env (`student_retail_v2_1`)** | `DEMO_SYNTHETIC_DATA`, `ANALYTICS_SOURCE_MODE=gold` | Sales: `41.136` đơn (`2024-11-24..2026-11-23`), `4.618.756.400 VND`; Catalog: `120` SP (`114 ACTIVE`); Tồn: `4.039` across `3` địa điểm (`360` dòng, `2026-11-23`) |
| **Active Gold Snapshot (`student_retail_v2_1`)** | `gold_20261123T203819603477Z_43ea0e64` (`snap_ace19adddebb442dca41`, v27) | Manifest SHA-256 `5065d5d68732695ff38ae885aeed8d42853247598413bb2367bd26a2a59b632e` |
| **Active Model (`student_retail_v2_1`)** | `model_ridge_20261123_203921_168508_afaa92` | `active_model.json` SHA-256 `6ccea152fd17233c029a784b55aca2ddbdbed9a2f7bba40a02bc55fb12a284af` |
| **Legacy (`default_retail`)** | `gold_20261123T071524846185Z_e6b47519` (`snap_22a77a49e9631574ab88`, v2) | Sales: `1.800` đơn (`667.340.000 VND`); `120` SP (`115 ACTIVE`); Tồn: `8.537`; Model `model_moving_average_20261123_144931_910677_b2fe70` (`bc315e74...`) |
| **Release ZIPs (`RELEASE-26`)** | `dist/retail-decision-ai-submission/` | Source ZIP `5d212257...`; Data ZIP `01122ef8...` (bảo toàn 100%) |

---

## 3. Hợp Đồng & Ranh Giới Cho Prompt 02 (`OVERVIEW-55`)

### 3.1. Nguồn dữ liệu thực có & quyền RBAC
- **`GET /api/v1/auth/me`:** Trả `role` (`admin|manager|analyst|viewer`) và `permissions[]`. Sidebar và widget **phải ẩn hoặc không prefetch** nguồn không đủ quyền:
  - `viewer` **KHÔNG có** `data_quality:view` và **KHÔNG có** `assistant:use` → không gọi `/api/v1/lakehouse/status` hoặc `/api/v1/ai/status` khi user là `viewer`.
- **`GET /api/v1/dashboard/summary` & `/revenue-trend` (`dashboard:view`):** Trả doanh thu, đơn hàng, sản lượng, dòng giao dịch, Top N sản phẩm và chuỗi ngày (`points[]`).
- **`GET /api/v1/analytics/overview` (`analytics:view` — cả 4 role):** Trả thêm `average_order_value`, `available_date_range`, `available_categories`, `category_breakdown[]`, `product_breakdown[]`, `source_fingerprint`. *(Prompt 02 có thể tái sử dụng trực tiếp hoặc bọc một read-only overview endpoint tái sử dụng `resolve_analytics_repository`, tuyệt đối không tự tính KPI/AOV trong React/UI).*
- **`GET /api/v1/forecast/{status,latest,evaluation}` (`forecasting:view`):** Chỉ áp dụng cho `scope="overall_revenue"`, `horizon=7` (`24/11–30/11/2026`, `44.407.062 ₫`), mức danh nghĩa `80%`, `WAPE=12,04%` (hiển thị là **sai số kỳ đánh giá**, **không** viết `100 - WAPE = 87,96%`). Nếu `SOURCE_MISMATCH` hoặc đang lọc theo danh mục → ẩn/khóa forecast.
- **`GET /api/v1/recommendations/overview?window_days=7` (`decisions:view`):** Cung cấp `R1..R3`, `inventory_summary`, `product_alerts[]` (không có xác suất `%` — dùng nhãn ưu tiên, không bịa `98%/95%/92%`).
- **`GET /api/v1/lakehouse/status` (`data_quality:view`):** Cung cấp `latest_quality_report` (`valid_row_count / input_row_count`, `rejected_row_count`, `rejection_rate`, `checked_at`) và `operational_db_status`.
- **`GET /api/v1/ai/status` (`assistant:use`):** Chỉ kiểm cấu hình cục bộ (`READY_WITH_API_KEY` != live verified); **tuyệt đối không gọi `POST /api/v1/ai/insights` tự động khi mở hoặc refresh dashboard**.

### 3.2. Ma trận sẵn sàng `D01–D20` cho Wave A (Prompt 02)
- **`READY_NOW` (làm ngay ở Prompt 02):** `D01` (Shell/Sidebar/Header theo `permissions`, giữ Retail Signal + `Be Vietnam Pro`, không menu rỗng), `D03` (Dải ngữ cảnh kỳ/nguồn/quy mô/cập nhật cuối), `D04` (**4 KPI: Doanh thu, Đơn hàng, Sản lượng, Giá trị đơn TB** — **chưa** dựng card Tăng trưởng khi chưa có comparison API), `D05` (Sai số dự báo WAPE đúng định nghĩa), `D06` (Biểu đồ xu hướng thực tế + dự báo 7 ngày + dải 80% đúng scope), `D07` (Top 5 sản phẩm), `D08` (Cơ cấu danh mục donut), `D10` (Khuyến nghị ưu tiên không % giả), `D11` (Tóm tắt chất lượng theo quyền `data_quality:view`), `D12` (Tóm tắt dự báo H=7), `D16` (Làm mới thủ công + `AbortController`).
- **`PARTIAL / GATED` (đợi Prompt 03–04):** `D02` (bộ lọc đa chiều & so kỳ — tiền tệ chỉ hiển thị nhãn tĩnh `VND`), `D14` (export từ overview gắn `snapshot_token`).
- **`NOT_READY` (cấm dựng UI/số giả ở Prompt 02):** `D09` (`Hiệu suất chi nhánh` — `SalesOrder` chưa có `store_id`, `A05`), `D13` (Anomaly/Notification inbox), `D15` (Dashboard builder/saved views), `D17` (Schedules/connectors), `D18` (Ledger/PO/COGS/profit), `D19` (Widget AI + numeric verifier), `D20` (Mục tiêu & kết quả quyết định).

---

## 4. Kiểm Thử Đã Chạy & Phạm Vi Chưa Chạy

- **`.\scripts\check.ps1 -EnvFile .env.auth.local` (sau sửa cuối):**
  - `pytest -v --strict-markers`: **`211 passed`** (`106,66s`, `0` failed, `0` skipped; gồm isolated PostgreSQL tests).
  - Frontend `npm.cmd run test:unit`: **`44 passed`** (`0` failed, `0` skipped).
  - Frontend `lint`, `typecheck`, `next build`: **`0` lỗi**, build sạch **`18/18 routes`**.
- **Runtime read-only & browser smoke:** `:8000/health` (`200`), `:8000/openapi.json` (`200`, `46` paths / `49` ops, schema `OperationalDbStatus` mới), `:3000/login` (`200`, `playwright-cli` `0` console errors).
- **Chưa chạy (`NOT_RUN` / `NOT_LIVE_VERIFIED`):**
  1. `CI_REMOTE_LIVE`: Chưa push/chạy GitHub Actions trên remote (`HEAD UNBORN`).
  2. Live authenticated Playwright walkthrough trên `/data-quality`: Chưa tạo/reset user trên DB chính; giữ nguyên tài khoản `admin`.
  3. Live Gemini generation call: Không thuộc phạm vi `BASE-40`.

---

## 5. Bước Tiếp Theo Đủ Điều Kiện

- **Prompt 02 (`OVERVIEW-55`):** `docs/orchestration/prompts/v4/02-OVERVIEW-55-dashboard-wave-a.md` đã đủ điều kiện triển khai dựa trên contract trong §3 của handover này và `docs/orchestration/API_CONTRACTS.md`.
- **Song song có thể chuẩn bị:** `Prompt 03 (METRIC-41)` sau `BASE-40`.
