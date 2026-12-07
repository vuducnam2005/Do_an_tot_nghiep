# Progress — ANALYTICS-32 (Phân tích chuyên sâu và drill-down)

> **Task:** `ANALYTICS-32` (Prompt 12/45, Đợt C — v4) | **Trạng thái:** **`READY_FOR_REVIEW`** | **Ngày:** `2026-11-25` (Asia/Saigon)

## Nhật ký M0–M6

- **M0 — Khảo sát & Xác minh điều kiện tiên quyết (`DONE`):**
  - Xác nhận đầy đủ 4 phụ thuộc bắt buộc trong source, CSDL và evidence:
    1. `04 OVERVIEW-56` (`services/api/app/modules/metrics/`, `apps/web/src/components/dashboard/dashboard-view.tsx`, `evidence/OVERVIEW-56_RESULTS.json`).
    2. `05 ORG-45` (`services/api/app/modules/organization/`, `UserLocationScope` & `get_branch_performance`, `evidence/ORG-45_RESULTS.json`).
    3. `06 PRODUCT-57` (`services/api/app/modules/products/`, cây danh mục, biến thể, bảng giá, `evidence/PRODUCT-57_RESULTS.json`).
    4. `11 QUALITY-42` (`services/api/app/modules/quality/`, migration `20261125_0013`, `255 pytest` pass, `evidence/QUALITY-42_RESULTS.json`).
  - Khảo sát hiện trạng `services/api/app/modules/analytics/{schemas,router,service,repository}.py`, `metrics/service.py`, `apps/web/src/components/analytics/analytics-view.tsx`, `sales-orders-panel.tsx` và các khối `D04`, `D07`, `D08`, `D09`, `D20` trên `/dashboard`.

- **M1 — Thiết kế Quyền, Mô hình Mục Tiêu / Bộ Lọc Đã Lưu & Migration `20261125_0014` (`DONE`):**
  - Bổ sung quyền `"analytics:manage_targets"` cho `admin` và `manager` (`services/api/app/modules/auth/schemas.py`).
  - Bổ sung mã lỗi miền `AnalyticsValidationError`, `BusinessTargetNotFoundError`, `BusinessTargetConflictError`, `AnalyticsSavedViewNotFoundError`, `AnalyticsSavedViewForbiddenError` (`services/api/app/core/errors.py`).
  - Tạo `services/api/app/modules/analytics/models.py` (`BusinessTarget` `btgt_...` với partial unique index chống chồng lấn chỉ tiêu active cùng kỳ/đơn vị/danh mục; `AnalyticsSavedView` `avw_...` cá nhân & chia sẻ nội bộ), đăng ký tại `services/api/migrations/env.py` và áp dụng migration `20261125_0014_create_analytics_targets_and_saved_views.py` lên `retail_decision_ai`.

- **M2 — Triển khai Backend Deep Analytics, Pareto ABC/XYZ, Cầu Nối Giá – Lượng, Mùa Vụ & Targets (`DONE`):**
  - Tạo `services/api/app/modules/analytics/deep_schemas.py` và `services/api/app/modules/analytics/deep_service.py`; gắn 7 endpoint dưới `/api/v1/analytics/{deep-dive,targets*,saved-views*}` thực thi chặt `ORG-45` `UserLocationScope`.
  - Đảm bảo đối chiếu tổng cùng phạm vi khớp 100%, `COUNT(DISTINCT order_id)` không bao giờ cộng trùng đơn đa mặt hàng qua danh mục/sản phẩm, và khóa cứng cảnh báo kỳ chưa trọn (`PARTIAL_BUCKET` -> `INCOMPLETE_CURRENT_BUCKET`, `comparison_pct_change = None`).
  - Công bố ngưỡng `abc-xyz-v1.0` (`A ≤ 80%`, `B 80–95%`, `C > 95%`; `XYZ ≥ 14 ngày`: `X CV ≤ 0,50 & ≥ 50% ngày có đơn`, `Y ≤ 1,00`, `Z > 1,00`), đối chiếu tồn kho vận hành hiện tại và nêu rõ cảnh báo `0 đơn bán ≠ hết hàng tồn kho`.
  - Xây dựng cầu nối Giá – Sản lượng – Cơ cấu mặt hàng theo Marshall-Edgeworth midpoint (`Decimal` làm tròn khớp chính xác `1 VND`: `previous + volume + price + new_items + dropped_items == current`) kèm nhãn `ARITHMETIC_ACCOUNTING_BRIDGE` tách biệt khỏi suy diễn nhân quả.
  - Tính chỉ số mùa vụ thứ trong tuần (`seasonal_index`), phân rã chuỗi ngày cộng tính (`actual = trend_7d + seasonal_dow + residual`) và chuẩn lịch sử nội bộ có dẫn chứng.

- **M3 — Mở rộng BFF, Trang `/analytics` 5 Tab, Đồng bộ `/sales` & Kết nối `/dashboard` (`DONE`):**
  - Mở allowlist BFF tại `apps/web/src/lib/auth/bff.ts`, typed client `apps/web/src/lib/api/client.ts` và kiểu dữ liệu `apps/web/src/types/analytics-deep.ts`.
  - Nâng cấp toàn diện `/analytics` (`apps/web/src/components/analytics/analytics-view.tsx`, `apps/web/src/app/analytics/page.tsx`) gồm 5 tab tiếng Việt đời thường (`Đa chiều & kỳ thời gian`, `Phân nhóm A/B/C – X/Y/Z`, `Cầu nối biến động & Giá – Lượng`, `Mùa vụ & chuẩn đối chiếu`, `Chỉ tiêu theo kỳ & đơn vị`), dải bộ lọc đã lưu và liên kết khoan thẳng sang `/sales`.
  - Đồng bộ tham số URL `q`, `date_from`, `date_to`, `channel` tại `apps/web/src/components/sales/sales-orders-panel.tsx`.
  - Kết nối hai chiều `/dashboard` (`dashboard-target-variance-cards.tsx`, `dashboard-view.tsx`, `top-products-table.tsx`, `category-breakdown-card.tsx`, `branch-performance-card.tsx`, `dashboard-helpers.ts`) cho `D07`, `D08`, `D09`, `D20` (`Tiến độ mục tiêu doanh thu`) và `Giải thích chênh lệch doanh thu`.

- **M4 — Kiểm thử Backend `pytest` & Web Unit / Lint / Typecheck / Build (`DONE`):**
  - Viết `tests/analytics/test_deep_analytics_unit.py` và `tests/analytics/test_targets_and_saved_views_postgres.py`; mở rộng `auth-bff.test.mjs`, `plain-language.test.mjs`, `dashboard-helpers.test.mjs`.
  - Chạy `.\scripts\check.ps1 -EnvFile .env.auth.local` sau lần sửa cuối cùng: **260 pytest passed (`0` failed, `0` skipped), 58 Web unit tests passed, 0 ESLint, 0 TypeScript, `next build` 22/22 routes ĐẠT**.

- **M5 — Kiểm thử Trình duyệt Playwright Độc lập & Nghiệm thu Trực quan (`DONE`):**
  - Phát hiện và sửa lỗi biểu mẫu tạo chỉ tiêu bị chặn bởi `stepMismatch` HTML5 (`min=1, step=100000` -> `noValidate` + `min=0, step=1000`), sau đó chạy lại trọn vẹn `check.ps1` và Playwright.
  - Kịch bản Playwright cô lập đạt **18/18 checks PASS**, `7` ảnh chụp bằng chứng tại `docs/orchestration/evidence/analytics_32/`, `0px` tràn ngang qua `1920`, `1440`, `1280`, `768`, `375`, `720`, kiểm chứng RBAC `admin`/`analyst`/`viewer`, `0` thuật ngữ cấm, `0` lỗi console/page/HTTP 5xx.

- **M6 — Khởi chạy lại Cổng Chuẩn, Xác minh Bất biến & Bàn giao (`DONE`):**
  - Khởi chạy lại `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local`: `:8000/health`, `:3000/login`, `:3000/analytics`, `:3000/dashboard` đều trả `200 OK`; OpenAPI đạt `113` paths / `127` operations.
  - Xác nhận CSDL chuẩn `retail_decision_ai` ở revision `20261125_0014`, `0` dòng thử nghiệm trong `business_targets`/`analytics_saved_views`, `0` schema test còn sót tại `retail_decision_ai_test`, bảo toàn `42.936` đơn, `240` sản phẩm, tài khoản `admin` và `4/4` SHA-256 baseline Gold/model.
