# Tiến Độ Triển Khai — `REPLENISH-34`: Đề xuất bổ sung và phân bổ hàng

> **Thứ tự v4:** `30 / 45` (Hoàn tất Đợt G — Vòng nghiệp vụ cung ứng)  
> **Trạng thái hiện tại:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit`/`git push`)*

---

## Nhật Ký Theo Mốc (`M0–M6`)

### M0 — Kiểm tra Baseline, Prerequisite & Khóa An Toàn
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Xác minh trực tiếp bằng mã nguồn, hợp đồng schema, migration (`0016`, `0025`, `0026`, `0027`, `0029`) và bằng chứng kiểm thử của đủ 5 phụ thuộc bắt buộc:
    1. `16 FORECAST-33B` (`ScopedForecastRepository`, `target_metric='quantity'`, `unit_code='UNITS'`, `suite_20261125_015345_081834_325dda` nguyên vẹn).
    2. `25 DECISION-50` (`DecisionProposal`, `DecisionProposalVersion`, `DecisionOutcomeEvaluation` khóa `OBSERVATIONAL_BEFORE_AFTER_ONLY`, `decisions:propose` / `decisions:approve`).
    3. `26 STOCK-28` (`StockBalance`, `StockLedgerEntry`, `StockTransfer` `DRAFT -> IN_TRANSIT -> RECEIVED`).
    4. `27 PURCHASE-29` (`Supplier`, `SupplierProductTerm` với `unit_conversion_factor`, `lead_time_days`, `moq_purchase_units`, `order_multiple_purchase_units`, `safety_stock_units`; `PurchaseOrder` `DRAFT` không cộng tồn).
    5. `29 FINANCE-31` (`StockBalance` quỹ giá vốn bình quân xác thực, `SaleLineCostSnapshot`, OpenAPI `265` paths / `301` operations).
  - Khảo sát CSDL chuẩn `retail_decision_ai`: xác nhận trong `student_retail_v2_1` hiện có `3` kênh bán ở trạng thái `UNMAPPED` và `0` nhà cung cấp/điều khoản cung ứng — qua đó khóa chặt yêu cầu trung thực: ở cửa hàng chưa ánh xạ kênh hoặc thiếu điều khoản nhà cung cấp, hệ thống phải từ chối gợi ý số lượng (`ABSTAINED_MISSING_INPUTS`, `suggested_qty = None` -> `"Chưa đủ thông tin"`) thay vì bịa tham số.

### M1 — Mô Hình Vị Thế Tồn Kho, Phân Bổ Điều Chuyển vs Đặt Mua, Ràng Buộc Ngân Sách & Duyệt Nháp Idempotent
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Thiết kế migration PostgreSQL `20261126_0030` chuẩn hóa 3NF gồm `4` bảng mới (`replenishment_plans`, `replenishment_plan_versions`, `replenishment_plan_lines`, `replenishment_plan_events`), không chỉnh sửa cột bảng lịch sử để tương thích 100% kiểm thử downgrade Alembic.
  - Chốt công thức `replenish-policy-v1.0` có đơn vị tường minh (`UNITS`, `VND`, `DAYS`), không tính trùng `pending_po_inbound_quantity` hay `inbound_in_transit_quantity` (và không trừ hai lần `outbound_in_transit_quantity` tại kho xuất), chỉ dùng dự báo sản lượng cùng phạm vi (`UNITS`), giải thích chi tiết phần chênh làm tròn MOQ/bội số và rủi ro, phân bổ điều chuyển nội bộ từ kho dư trước khi mua ngoài (không phân bổ trùng lượng hàng dư), áp trần ngân sách theo điểm ưu tiên (`is_probability_of_success = False`), duyệt tạo `DRAFT` `PurchaseOrder` & `DRAFT` `StockTransfer` bất biến/idempotent (`NO AUTO-ORDER`), nối theo dõi kết quả phi nhân quả và nối thẻ `D10` (`PriorityRecommendationsCard`) trên `/dashboard`.
  - Ghi nhận đầy đủ giả định nghiệp vụ tại [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md) mục `§3.12`.

### M2 — Backend Schema, Migration `20261126_0030`, Replenishment Engine & Pytest
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Hoàn thiện `services/api/app/modules/replenishment/{models.py,schemas.py,service.py,router.py}` (`11` đường dẫn / `12` thao tác dưới `/api/v1/replenishment/*`), đăng ký tại `main.py`, migration `20261126_0030_create_replenishment_plan_tables.py` và bảo vệ phiên chụp dữ liệu trong `lakehouse/service.py` (`_collect_db_references`).
  - Chạy PASS kiểm thử Backend `tests/replenishment/test_replenish_34_plans_allocation_and_drafts.py` (`3/3`) và `tests/auth/test_auth_contract_and_guards.py` (`8/8`).

### M3 — Frontend `/replenishment`, Ngăn Kéo Xem Xét/Điều Chỉnh/Duyệt & BFF
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Mở allowlist BFF cùng origin (`apps/web/src/lib/auth/bff.ts`) và đường dẫn bảo vệ `"/replenishment"` (`redirect.ts`), thêm kiểu dữ liệu `types/replenishment.ts`, 12 hàm API tại `lib/api/client.ts`, mục điều hướng `Đề xuất bổ sung hàng` tại `nav-items.ts`, cùng giao diện `/replenishment` (`replenishment-helpers.ts`, `replenishment-view.tsx`, `replenishment-plan-drawer.tsx`) 100% tiếng Việt đời thường.

### M4 — Tích hợp Khối `D10` Tổng Quan (`/dashboard`), `/decisions` & Bảo Lưu Phiên Chụp (`/lakehouse`)
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Tích hợp `GET /api/v1/replenishment/overview-summary` vào `dashboard-view.tsx` và `PriorityRecommendationsCard` (`dashboard-side-widgets.tsx` — `dashboard-d10-replenishment-section`, `0` lượt gọi LLM thụ động, giữ nguyên `VALID_DASHBOARD_WIDGET_IDS = 14` & `7` công cụ AI), bổ sung liên kết chéo trên `/decisions`, `/purchasing`, `/inventory`, và kiểm thử đơn vị Frontend `replenishment-helpers.test.mjs` (`102/102` pass).

### M5 — Quality Gate & Kiểm thử Trình Duyệt Thực Tế
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Chạy kịch bản Chrome Playwright cô lập (`run_replenish34_qa.py` + `browser_qa_replenish34.mjs` trên cổng tạm `18070`/`13070` & schema PostgreSQL riêng): ĐẠT **15/15 checks** (`0px` tràn ngang qua cả 6 viewport `1920/1440/1280/768/720/375` & thu phóng `200%`, `0` lỗi console/page/HTTP 5xx, `paid_ai_calls_during_passive_load = 0`, kiểm tra trực quan đủ `6` ảnh tại `docs/orchestration/evidence/replenish_34/`).
  - Chạy cổng kiểm tra toàn dự án `.\scripts\check.ps1 -EnvFile .env.auth.local`: **323 passed, 0 failed, 0 skipped** (`619,36s`) cho Backend pytest; **102 passed, 0 failed** cho Web unit tests; ESLint `0` lỗi; TypeScript `0` lỗi; `next build` `30/30` routes thành công.

### M6 — Nâng cấp CSDL Chuẩn, Runtime & Bàn giao
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Nâng cấp CSDL chuẩn `retail_decision_ai` từ `20261126_0029` lên `20261126_0030`, khởi chạy `scripts/dev.ps1` tại `http://127.0.0.1:3000` và `127.0.0.1:8000` (giữ nguyên `9router` tại `:20128`), xác minh toàn bộ bất biến dữ liệu/SHA-256/HTTP `200` và lập đầy đủ hồ sơ bàn giao.
