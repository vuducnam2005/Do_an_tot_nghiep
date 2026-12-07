# Tiến Độ Triển Khai — `CUSTOMER-38` (Prompt 31/45: Khách hàng, RFM và cohort)

- **Mã nhiệm vụ:** `CUSTOMER-38` (Thứ tự `31/45`, Mở đầu Đợt H — Khách hàng và nghiên cứu sâu)
- **Mục đối chiếu bản đồ chức năng:** `F7-01`, `F7-02`, `F7-03`, `F7-04`, `F13-03`
- **Trạng thái hiện tại:** `M0 DONE` → Đang thực hiện `M1`

---

## M0 — Khảo sát thực tế, xác minh phụ thuộc & ranh giới bảo vệ (`DONE`)

### 1. Đọc tài liệu, quy tắc & skills
- Đã đọc đầy đủ `AGENTS.md`, `docs/orchestration/prompts/v4/31-CUSTOMER-38-customer-analytics.md`, `PROMPT_RULES.md`, `PRODUCT_PLAN_V4.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `FEATURE_BACKLOG_V3.md` (§7, §13), `PROMPT_BACKLOG_V4.json`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`, ảnh tham chiếu `user-dashboard-reference.png` và các skills (`retail-analytics-engineering`, `retail-api-development`, `retail-dashboard-builder`, `retail-frontend-design`, `retail-quality-assurance`).

### 2. Xác minh 3 phụ thuộc bắt buộc bằng source/DB/contracts
1. **Prompt 05 — `ORG-45` (`READY_FOR_REVIEW`):**
   - `services/api/app/modules/organization/access.py` cung cấp `resolve_user_location_scope_from_session`, `assert_location_id_permitted`, `resolve_sales_channels_for_scope`.
   - DB canonical `retail_decision_ai` có `4` `org_locations` trong `student_retail_v2_1`.
2. **Prompt 28 — `SALES-30` (`READY_FOR_REVIEW`):**
   - `OperationalSaleOrder` (`services/api/app/modules/sales/models.py`) đã có `customer_mode IN ('ANONYMOUS', 'EXTERNAL_REF')`, `external_customer_ref`, `customer_display_label`, `net_revenue_amount`, `grand_total_amount`, `linked_sales_order_id`.
   - Lịch sử `sales_orders` (`41.136` đơn ở `student_retail_v2_1`) không có cột `customer_id` — 100% là giao dịch khách lẻ không định danh (`0` khách giả được phép tạo trong `student_retail_v2_1` / `default_retail`).
3. **Prompt 29 — `FINANCE-31` (`READY_FOR_REVIEW`):**
   - `SalesCustomerReturn` & `SalesCustomerReturnLine` (`services/api/app/modules/finance/models.py`) ghi nhận hoàn trả `POSTED` gắn `operational_sale_id` với `reversed_net_revenue_amount` và `total_returned_qty_sold` để khấu trừ chi tiêu ròng của khách hàng chính xác tới `1 VND`.

### 3. Trạng thái Baseline & Ranh giới bảo vệ trước khi sửa
- **Alembic Head hiện tại:** `20261126_0030`.
- **Canonical DB (`student_retail_v2_1`):** `41.136` `sales_orders`, `0` `operational_sale_orders`, `0` `sales_customer_returns`, `4` `org_locations`, `1` `admin` đang hoạt động.
- **4 SHA-256 Artifacts bảo vệ:**
  - `data/metadata/published_gold_manifest.json`: `671f2687d8f0df2937aba413c609af96d673132cff598913a05050a78a8a49e0`
  - `data/metadata/student_retail_v2_1/published_gold_manifest.json`: `5065d5d68732695ff38ae885aeed8d42853247598413bb2367bd26a2a59b632e`
  - `data/models/active_model.json`: `bc315e740ecf3594d8a8eb4f630b084f11820c979d41f3111fe8782bcf68b0af`
  - `data/models/student_retail_v2_1/active_model.json`: `6ccea152fd17233c029a784b55aca2ddbdbed9a2f7bba40a02bc55fb12a284af`
- **Tiến trình `9router` (`:20128`):** Giữ nguyên tuyệt đối không tác động.

---

## M1 — Chốt mô hình dữ liệu 3NF, migration `20261126_0031`, công thức & quyền riêng tư (`DONE`)

- Tạo `services/api/app/modules/customers/models.py` và migration `services/api/migrations/versions/20261126_0031_create_customer_analytics_and_privacy_tables.py` với 5 bảng chuẩn hóa 3NF (`customer_privacy_policies`, `customer_profiles`, `customer_pii_identities`, `customer_order_links`, `customer_privacy_events`), **0 cột thay đổi trên bảng lịch sử**.
- Cập nhật `services/api/migrations/env.py`, `services/api/app/modules/auth/schemas.py` (`customers:view`, `customers:manage`, `customers:view_pii`, `customers:privacy_admin`) và `services/api/app/core/errors.py`.
- Cập nhật `docs/UNCONFIRMED_REQUIREMENTS.md` (`§3.13`) đặc tả rõ ranh giới bán lẻ ẩn danh, tách kho PII, công thức RFM/Cohort/K-Means, thời hạn bảo lưu/ẩn danh hóa và kiểm định mua lại 30 ngày theo thời gian.

## M2 — Backend Service, Router `/api/v1/customers/*`, Research Pack & AI Firewall (`DONE`)
- Triển khai `services/api/app/modules/customers/schemas.py`, `service.py`, `router.py` (`10` operations dưới `/api/v1/customers/*`, `Cache-Control: private, no-store`) và đăng ký vào `app/main.py`.
- Xây dựng `scripts/datasets/generate_customer_research_pack.py` (`--seed 42` tái lập, `DEMO_SYNTHETIC_DATA`, từ chối ghi đè thư mục khác rỗng) và khóa cứng không cho phép gán lùi liên kết tổng hợp lên `student_retail_v2_1` / `default_retail` (`LEGACY_NAMESPACE_BACKFILL_FORBIDDEN`).
- Mở rộng Dashboard (`customer_analytics`, widget thứ `15`) và công cụ đọc không chứa PII `query_customer_segments_overview` + bộ lọc chặn trích xuất PII trong `app/ai/`.
- Kiểm thử `pytest tests/customers/test_customer_38_rfm_cohort_and_privacy.py -q` đạt `4 passed, 0 failed`.

## M3 & M4 — Giao diện `/customers`, Tích hợp `/dashboard` & `/sales` (`DONE`)
- Xây dựng `apps/web/src/app/customers/{layout,page}.tsx`, `apps/web/src/components/customers/{customers-view,customer-detail-drawer,customer-helpers}.tsx` và `apps/web/src/components/dashboard/customer-overview-card.tsx`.
- Tích hợp khối thứ `15` (`customer_analytics`) lên `/dashboard` (0 lượt gọi LLM thụ động khi mở trang) và liên kết tra cứu khách hàng từ `operational-sale-drawer.tsx` trên `/sales`.
- Kiểm chứng `npm run test:unit` (`107 passed, 0 failed`), `npm run lint` (`0 errors`) và `npm run typecheck` (`0 errors`).

## M5 — Kiểm thử Trình duyệt Cô lập 6 Khung hình & Cổng `scripts/check.ps1` (`DONE`)
- Playwright Chrome cô lập (`docs/orchestration/evidence/customer_38/qa_summary.json`): **`17/17 checks PASS`**, `6` ảnh chụp trực quan đã kiểm tra, `0px` tràn ngang trên cả `6` khung hình (`1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x1024`, `375x812`) & thu phóng `200%`, `0` lượt gọi AI trả phí thụ động khi mở `/dashboard` & `/customers`, `0` lỗi console/page/HTTP 5xx, `0` thuật ngữ kỹ thuật/giả lập bị cấm.
- Cổng kiểm chứng toàn dự án `.\scripts\check.ps1 -EnvFile .env.auth.local`: **ĐẠT (`exit 0`)** — `327` pytest Backend (`0 failed, 0 skipped`), `107` Web unit tests (`0 failed`), `eslint` (`0` lỗi), `tsc --noEmit` (`0` lỗi), `next build` (`31` routes biên dịch thành công).

## M6 — Nâng cấp CSDL Chuẩn `20261126_0031`, Khởi chạy Cổng `3000/8000` & Hồ sơ Bàn giao (`DONE`)
- Nâng cấp PostgreSQL chuẩn `retail_decision_ai` lên `alembic_version = "20261126_0031"` (`5` bảng `customer_*`), giữ nguyên `student_retail_v2_1` (`41.136` `sales_orders`, `0` hồ sơ khách giả, `360` `stock_balances` tổng `4.039 == 4.039`), `default_retail` (`0` hồ sơ khách giả, `360` balances tổng `8.537 == 8.537`), `1` `admin` hoạt động, `0` schema tạm còn sót, nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 bảo vệ.
- Khởi chạy lại `scripts/dev.ps1 -ApiEnvFile .env.auth.local`: Backend `:8000` (`/health` `200`, `/openapi.json` `200` — `284` paths / `323` operations), Web `:3000` (`/login` `200`, `/customers` `200`, `/dashboard` `200`, `/sales` `200`, `/finance` `200`), và tiến trình `9router` tại `http://localhost:20128/` hoạt động bình thường.
- Cập nhật đầy đủ `DECISIONS.md` (`ADR-041`), `ARCHITECTURE.md` (`§22`), `PROJECT_STATUS.md`, `PROGRESS_SUMMARY.md`, `TASK_BOARD.md`, `PROMPT_CATALOG_V4.md`, `PROMPT_BACKLOG_V4.json`, `handovers/CUSTOMER-38.md` và `evidence/CUSTOMER-38_RESULTS.json` (`READY_FOR_REVIEW`).
