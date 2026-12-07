# Handover — `CUSTOMER-38`: Khách hàng, RFM và cohort

- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit`/`git push`)*
- **Ngày hoàn tất:** 2026-11-26
- **Thứ tự v4:** `31 / 45` (**Mở đầu Đợt H — Khách hàng, chiến dịch, gợi ý & phương pháp nghiên cứu**)
- **Mã tính năng (`PROMPT_BACKLOG_V4.json`):** `F7-01`, `F7-02`, `F7-03`, `F7-04`, `F13-03`
- **Tài liệu liên quan:** [ADR-041](../../DECISIONS.md), [ARCHITECTURE.md](../../ARCHITECTURE.md), [PROJECT_STATUS.md](../../PROJECT_STATUS.md), [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md), [Tiến độ CUSTOMER-38](../progress/CUSTOMER-38.md), [Evidence JSON](../evidence/CUSTOMER-38_RESULTS.json)

---

## 1. Tóm tắt kiến trúc & bất biến nghiệp vụ đã triển khai

1. **Migration PostgreSQL `20261126_0031`, Chuẩn Hóa 3NF Tách Kho PII & Phân Quyền 4 Cấp (`services/api/app/modules/customers/`):**
   - Bổ sung `5` bảng chuẩn hóa 3NF trong PostgreSQL (`customer_privacy_policies`, `customer_profiles`, `customer_pii_identities`, `customer_order_links`, `customer_privacy_events`) kèm ràng buộc `CheckConstraint` ở tầng CSDL và `Cache-Control: private, no-store` trên toàn bộ `8` đường dẫn / `10` thao tác `/api/v1/customers/*`.
   - Giữ nguyên 100% cấu trúc cột của mọi bảng lịch sử (`sales_orders`, `operational_sale_orders`, `sales_customer_returns`) để tương thích tuyệt đối với toàn bộ kiểm thử hạ cấp Alembic (`0006`..`0030`).
   - Cô lập hoàn toàn họ tên, số điện thoại, thư điện tử và khu vực cư trú trong `customer_pii_identities`; che giấu mặc định trên danh bạ (`pii_masked = True`). Chỉ tài khoản có `customers:view_pii` (`admin`, `manager`) mới được truyền `?reveal_pii=true` trên hồ sơ chi tiết và mỗi lần mở xem đều ghi bất biến sự kiện `PII_REVEALED`.
   - Thực thi RBAC kết hợp cô lập chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh):
     - `admin`: `customers:view`, `customers:manage`, `customers:view_pii`, `customers:privacy_admin`.
     - `manager`: `customers:view`, `customers:manage`, `customers:view_pii` (được tạo/cập nhật hồ sơ và ghi nhận `OPT_OUT_ANALYTICS` / `OPT_IN_ANALYTICS` trong phạm vi chi nhánh; bị chặn `403` khi gọi `ANONYMIZE_PII` hoặc sửa chính sách toàn cục).
     - `analyst`: `customers:view` (chỉ đọc phân tích tổng hợp và danh bạ đã che giấu PII; bị chặn `403` khi gọi `?reveal_pii=true` hoặc thao tác ghi).
     - `viewer`: không có quyền `customers:*` (`403` trên toàn bộ endpoint khách hàng và tự động lọc bỏ khối `customer_analytics` khi xem bản chụp chia sẻ trên `/dashboard`).

2. **Không Suy Diễn Danh Tính Từ Tên, Bảo Vệ Namespace Chuẩn Lịch Sử & Tách Bạch Đơn Khách Lẻ Ẩn Danh:**
   - **Tuyệt đối không suy diễn hay gom nhóm khách hàng từ `customer_display_label`** (ví dụ hai đơn `ANONYMOUS` có cùng nhãn hiển thị vẫn được giữ nguyên là giao dịch khách lẻ độc lập).
   - Khóa cứng `409 LEGACY_NAMESPACE_BACKFILL_FORBIDDEN` từ chối mọi yêu cầu nhập liên kết khách hàng tổng hợp vào các `source_namespace` vận hành chuẩn gốc (`student_retail_v2_1`, `default_retail`).
   - Toàn bộ đơn khách lẻ ẩn danh vẫn hoạt động 100% và được bóc tách mẫu số minh bạch khỏi đơn có mã khách (`total_orders_in_window = identified_orders_in_window + anonymous_orders_in_window`; `coverage_status` phân biệt `NO_TRANSACTIONS | ANONYMOUS_ONLY | PARTIAL_IDENTIFIED | HIGH_IDENTIFIED`).
   - Xây dựng công cụ sinh gói dữ liệu nghiên cứu khách hàng tái lập `scripts/datasets/generate_customer_research_pack.py` (`--seed 42`, `DEMO_SYNTHETIC_DATA`, `is_demo = True`, gồm đơn khách lẻ xen kẽ đơn định danh, hồ sơ từ chối phân tích và tệp đơn lịch sử đến muộn để kiểm chứng dịch chuyển kỳ mua đầu, từ chối ghi đè thư mục khác rỗng).

3. **RFM Trung Điểm Đồng Hạng, Phân Cụm Hành Vi, Ma Trận Cohort & Kiểm Định Mua Lại 30 Ngày Không Giả CLV:**
   - Luồng đơn hàng hợp nhất không đếm trùng: kết hợp `SalesOrder` độc lập (`id NOT IN linked_sales_order_id`) và `OperationalSaleOrder(status='CONFIRMED')` đã trừ doanh thu đảo từ `SalesCustomerReturn` (`FINANCE-31`). Khách hàng trả lại 100% giá trị mua (`realized_net_spend_vnd == 0`) được tách riêng vào `RETURNED_ONLY`, không xếp vào nhóm khách hàng giá trị cao.
   - **RFM (`rfm-midpoint-quintile-v1.0`):** tính điểm `1..5` theo thứ hạng trung điểm bất biến với thứ tự đầu vào khi có nhiều giá trị đồng hạng (`F = 1`), tự động hạ về ngưỡng cố định khi `< 5` khách đủ điều kiện (`SMALL_SAMPLE_FIXED_THRESHOLD`) hoặc `NO_ELIGIBLE_CUSTOMERS` khi tập rỗng.
   - **Phân cụm hành vi (`kmeans-log-rfm-v1.0`):** biến đổi `log1p` trên `(recency_days, effective_orders, realized_net_spend_vnd)`, chuẩn hóa `StandardScaler` và phân cụm `KMeans(random_state=42, n_init=10)` khi đủ mẫu và được chính sách riêng tư cho phép.
   - **Ma trận duy trì theo tháng mua đầu (`Cohort Retention`):** `cohort_month` neo theo đơn hiệu lực sớm nhất toàn thời gian của khách định danh (tự động dịch lùi chính xác khi nhập bổ sung đơn lịch sử đến muộn); các tháng tương lai chưa quan sát (`target_month > as_of_month`) mang `is_observed = False, retention_pct = None` (hiển thị `"—"` trên giao diện, tuyệt đối không hiển thị `0,0%`).
   - **Kiểm định tách mốc thời gian 30 ngày khả năng mua lại (`repurchase-logreg-temporal-v1.0`):** cắt nghiêm ngặt đặc trưng `<= T_cut` và nhãn mua lại trong `(T_cut, T_end]`, đối sánh `LogisticRegression` với đối chứng cơ sở `Recency <= 30 ngày` bằng `Brier score` & `Log-loss`, đồng thời gắn cờ cứng `is_predictive_clv = False` (công bố rõ chi tiêu hiển thị là tổng chi tiêu thuần thực tế lịch sử, không phải giá trị trọn đời dự phóng).

4. **Quyền Từ Chối Phân Tích, Xóa Ẩn Danh Vĩnh Viễn, Quét Bảo Lưu & Tường Lửa PII Cho AI:**
   - Hỗ trợ `OPT_OUT_ANALYTICS` (loại hồ sơ khỏi tính điểm hành vi/phân cụm/dự báo mua lại), `OPT_IN_ANALYTICS`, và `ANONYMIZE_PII` (xóa vật lý dòng `CustomerPiiIdentity`, thay `external_customer_ref` bằng mã băm một chiều `ANON-...`, khóa vĩnh viễn `409 CUSTOMER_ALREADY_ANONYMIZED` trước mọi thao tác sửa lại nhưng vẫn giữ nguyên vẹn doanh thu đơn hàng lịch sử).
   - `POST /api/v1/customers/privacy-policy/run-retention` hỗ trợ cả xem trước (`dry_run = True`) và thực thi xóa ẩn danh các hồ sơ không hoạt động vượt quá `inactive_pii_retention_days`.
   - Mở rộng `VALID_DASHBOARD_WIDGET_IDS` từ `14 -> 15` (`customer_analytics` — `CustomerOverviewCard` trên `/dashboard`, `0` lượt LLM thụ động) và bổ sung công cụ đọc thứ `8` chỉ trả số liệu tổng hợp cấp nhóm không chứa PII (`query_customer_segments_overview`) cùng quy tắc tiền kiểm chặn trích xuất SĐT/email/họ tên/địa chỉ và bộ lọc ẩn mã `CUST-/KH-/SYN-CUST-` trong `app/ai/`.

---

## 2. Danh sách tệp chính đã tạo/cập nhật

- **Backend, Research Pack & DB:**
  - `services/api/migrations/versions/20261126_0031_create_customer_analytics_and_privacy_tables.py`
  - `services/api/migrations/env.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/main.py`
  - `services/api/app/modules/auth/schemas.py`
  - `services/api/app/modules/customers/__init__.py`
  - `services/api/app/modules/customers/models.py`
  - `services/api/app/modules/customers/schemas.py`
  - `services/api/app/modules/customers/service.py`
  - `services/api/app/modules/customers/router.py`
  - `services/api/app/modules/analytics/dashboard_schemas.py`
  - `services/api/app/modules/analytics/dashboard_service.py`
  - `services/api/app/ai/conversational_schemas.py`
  - `services/api/app/ai/verifier.py`
  - `services/api/app/ai/llmops_service.py`
  - `services/api/app/ai/tools.py`
  - `scripts/datasets/generate_customer_research_pack.py`
  - `services/api/tests/customers/__init__.py`
  - `services/api/tests/customers/test_customer_38_rfm_cohort_and_privacy.py`
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
  - `services/api/tests/analytics/test_dash_47_unit.py`
  - `services/api/tests/analytics/test_dash_47_postgres.py`
  - `services/api/tests/ai/test_assistant_35_conversational_bi.py`
- **Frontend Web & Unit Tests:**
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/lib/auth/redirect.ts`
  - `apps/web/src/types/customers.ts`
  - `apps/web/src/types/dashboard-builder.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/app/customers/layout.tsx`
  - `apps/web/src/app/customers/page.tsx`
  - `apps/web/src/components/customers/customer-helpers.ts`
  - `apps/web/src/components/customers/customers-view.tsx`
  - `apps/web/src/components/customers/customer-detail-drawer.tsx`
  - `apps/web/src/components/dashboard/customer-overview-card.tsx`
  - `apps/web/src/components/dashboard/dashboard-helpers.ts`
  - `apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/src/app/dashboard/page.tsx`
  - `apps/web/src/components/sales/operational-sale-drawer.tsx`
  - `apps/web/package.json`
  - `apps/web/tests/unit/customer-helpers.test.mjs`
  - `apps/web/tests/unit/auth-bff.test.mjs`

---

## 3. Kết quả kiểm chứng sau lần sửa mã cuối

- **Backend & Frontend Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`, exit `0`):**
  - Backend pytest: **327 passed, 0 failed, 0 skipped, 23 warnings** trong `589.94s` (gồm đầy đủ kiểm thử tính điểm RFM đồng hạng, tính tái lập bộ sinh nghiên cứu `seed=42`, nâng/hạ cấp Alembic `0031 <-> 0030` không biến đổi cột bảng lịch sử, không suy diễn danh tính từ `customer_display_label`, chặn `409 LEGACY_NAMESPACE_BACKFILL_FORBIDDEN` trên `student_retail_v2_1` & `default_retail`, khấu trừ trả hàng `FINANCE-31` & tách `RETURNED_ONLY`, phân cụm K-Means, ma trận Cohort không gán `0%` cho tháng tương lai, dịch chuyển kỳ mua đầu khi có đơn lịch sử đến muộn, kiểm định tách mốc thời gian 30 ngày mua lại vs đối chứng độ trễ, che giấu/mở xem PII có kiểm toán, từ chối/xóa ẩn danh vĩnh viễn, quét bảo lưu và tường lửa 0 rò rỉ PII sang LLM).
  - Web unit tests: **107 passed, 0 failed, 0 skipped**.
  - ESLint (`npm run lint`): **0 lỗi, 0 cảnh báo**.
  - TypeScript (`npm run typecheck`): **0 lỗi**.
  - Next.js production build (`npm run build`): **31 routes** biên dịch thành công (có `/customers`).
- **Playwright Chrome cô lập (`17/17 checks PASS`, `docs/orchestration/evidence/customer_38/qa_summary.json`):**
  - Xác minh trực tiếp trên trình duyệt thật: trạng thái khách lẻ ẩn danh `ANONYMOUS_ONLY` (`336` đơn khách lẻ, `0` hồ sơ suy diễn dù có 2 đơn POS trùng tên hiển thị); nhập liên kết nghiên cứu hạt giống `42` (`48` hồ sơ, `209` đơn) + đăng ký trực tiếp `KH-VIP-001` + bán tại quầy `600.000 ₫` & trả hàng `150.000 ₫` -> ngăn kéo phản ánh đúng `450.000 ₫` chi tiêu thuần sau trả; liên kết `Tra cứu hồ sơ khách hàng` từ `/sales` nhảy thẳng sang `/customers?tab=directory&q=KH-VIP-001`; biểu đồ & bảng phân nhóm sức mua, `4` cụm hành vi tự động, kiểm định mua lại 30 ngày (`Sai số hồi quy đa biến 0,1787` thắng đối chứng `0,2630`) và ghi chú phi CLV; ma trận kỳ mua đầu hiển thị `"—"` trên toàn bộ `56` ô tháng tương lai chưa quan sát; mở xem liên hệ ghi sự kiện kiểm toán, từ chối phân nhóm, xóa ẩn danh vĩnh viễn (`anonymized_profiles_with_remaining_pii = 0`) giữ nguyên `450.000 ₫` lịch sử; rà soát thử & thực thi xóa ẩn danh quá hạn `120` ngày (`4` hồ sơ); thẻ `CustomerOverviewCard` trên `/dashboard` hiển thị độ phủ & tỷ lệ quay lại với `0` lượt gọi AI trả phí thụ động; vai trò `analyst` bị ẩn nút PII & nhận `403` trên `?reveal_pii=true`, `viewer` bị chặn `403`, quản lý `SCOPED` Quận 7 bị chặn `403` khi truy cập Quận 1; `0px` tràn ngang qua cả 6 viewport (`1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x1024`, `375x812`) & thu phóng `200%`, `0` lỗi console/page/HTTP 5xx (`6` ảnh chụp tại `docs/orchestration/evidence/customer_38/` đã kiểm tra trực quan).
- **CSDL chuẩn & Runtime trực tiếp:**
  - `alembic_version = "20261126_0031"`, đủ `5` bảng `customer_*`, `0` schema thử nghiệm còn sót (`leftover_app_test_schemas = 0`, `leftover_test_db_schemas = 0`).
  - `student_retail_v2_1`: giữ nguyên `41.136` đơn `sales_orders`, **`0` hồ sơ khách giả (`customer_profiles = 0`, `customer_order_links = 0`)**, `360` dòng `stock_balances` tổng `4.039 == 4.039` (`equation_mismatches = 0`), và `1` `admin` hoạt động.
  - `default_retail`: `0` hồ sơ khách giả, `360` dòng `stock_balances` tổng `8.537 == 8.537`.
  - Nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 tệp Gold/model bảo vệ.
  - Backend `:8000` (`/health` `200`, `/openapi.json` `200` — `284` paths / `323` operations), Web `:3000` (`/login` `200`, `/customers` `200`, `/dashboard` `200`, `/sales` `200`, `/finance` `200`) và tiến trình `9router` cổng `:20128` hoạt động bình thường.

---

## 4. Giới hạn trung thực & Bước tiếp theo

- Tập dữ liệu chuẩn gốc `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA`) là giao dịch khách lẻ không có mã khách hàng định danh nên hiển thị trung thực ở chế độ `ANONYMOUS_ONLY` (`41.136` đơn khách lẻ tách riêng, không tự bịa mã khách lịch sử). Khi cần thử nghiệm định lượng sâu RFM/Cohort/mua lặp lại trên không gian tách biệt, sử dụng `scripts/datasets/generate_customer_research_pack.py` (`--seed 42`).
- Hệ thống chỉ ước lượng xác suất mua lặp lại 30 ngày có đối chứng tách mốc thời gian, không tự nhận là mô hình dự phóng giá trị vòng đời khách hàng có chiết khấu dòng tiền (`is_predictive_clv = False`), chưa gửi tin nhắn/thư điện tử tiếp thị ra ngoài, chưa kết nối dữ liệu doanh nghiệp thật (`REAL_DATA`), và chưa chạy GitHub Actions CI từ xa (`NOT_RUN`).
- **Bước tiếp theo đủ điều kiện triển khai:** **Prompt 32 — `MARKETING-62`: Khuyến mãi, chiến dịch và phân tích** (`docs/orchestration/prompts/v4/32-MARKETING-62-campaign-analytics.md` — toàn bộ phụ thuộc `06 PRODUCT-57`, `29 FINANCE-31`, `31 CUSTOMER-38` đã đạt `READY_FOR_REVIEW`).
