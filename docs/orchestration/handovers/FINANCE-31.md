# Handover — `FINANCE-31`: Trả hàng, giá vốn và lợi nhuận

- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit`/`git push`)*
- **Ngày hoàn tất:** 2026-11-26
- **Thứ tự v4:** `29 / 45` (**Đợt G — Vòng nghiệp vụ cung ứng**)
- **Mã tính năng (`PROMPT_BACKLOG_V4.json`):** `F5-08`
- **Tài liệu liên quan:** [ADR-039](../../DECISIONS.md), [ARCHITECTURE.md](../../ARCHITECTURE.md), [PROJECT_STATUS.md](../../PROJECT_STATUS.md), [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md), [Tiến độ FINANCE-31](../progress/FINANCE-31.md), [Evidence JSON](../evidence/FINANCE-31_RESULTS.json)

---

## 1. Tóm tắt kiến trúc & bất biến nghiệp vụ đã triển khai

1. **Migration PostgreSQL `20261126_0029` & Chuẩn Hóa 3NF Tương Thích Downgrade (`services/api/app/modules/finance/`):**
   - Bổ sung `3` bảng chuẩn hóa 3NF trong PostgreSQL (`sale_line_cost_snapshots`, `sales_customer_returns`, `sales_customer_return_lines`) kèm ràng buộc `CheckConstraint` ở tầng CSDL và partial unique index cho `idempotency_key`, đồng thời mở rộng `stock_ledger_entries` (`CUSTOMER_RETURN_RESTOCK`, `CUSTOMER_RETURN_DAMAGED_IN`, `CUSTOMER_RETURN_DAMAGE_WRITEOFF`, `CUSTOMER_RETURN`) và `operational_sale_events` (`CUSTOMER_RETURN_POSTED`).
   - Giữ nguyên 100% cấu trúc cột của `operational_sale_lines` và `sales_orders` để tương thích tuyệt đối với mọi kiểm thử hạ cấp lịch sử (`0006`..`0028`).
   - Thực thi phân quyền chặt chẽ kết hợp cô lập chi nhánh `ORG-45` `UserLocationScope` (`403` chéo chi nhánh):
     - Báo cáo tổng hợp `/api/v1/finance/profitability` và `/api/v1/finance/cost-coverage` yêu cầu `analytics:view` + `inventory:view` (vai trò `viewer` đọc được tổng hợp mà không lộ mã đơn thô).
     - Danh sách/chi tiết phiếu trả `/api/v1/finance/{returnable-sales,returns/quote,returns,returns/{id}}` yêu cầu `sales:view` (`viewer` bị chặn `403`).
     - Ghi sổ phiếu trả và xác nhận chi hoàn thủ công yêu cầu `sales:operate` (`admin` và `manager`; `analyst` và `viewer` bị chặn `403`).

2. **Phiếu Khách Trả Hàng Một Phần / Toàn Phần (`THB-...`), Chống Trả Vượt / Hoàn Vượt & Hoàn Tiền Thủ Công:**
   - Chỉ cho phép lập phiếu trả gắn với dòng đơn bán vận hành đã chốt xuất kho (`CONFIRMED`; chặn `409 SALE_NOT_RETURNABLE` cho đơn nháp/hủy; đơn nhập tệp CSV lịch sử giữ nguyên không nhập lại tồn vật lý).
   - Hỗ trợ tách đồng thời `RESTOCKABLE` (hàng nguyên vẹn nhập lại tồn khả dụng) và `DAMAGED` (hàng hư hỏng xuất hủy không bán lại) trên cùng một dòng đơn bán trong cùng một phiếu trả.
   - Sử dụng làm tròn lũy kế `Decimal` `VND_INTEGER_HALF_UP` tới `1 VND` bảo đảm khi trả hết 100% dòng hàng thì tổng doanh thu đảo giảm và tổng trần hoàn tiền khớp chính xác từng đồng với dòng đơn bán gốc (`0 VND` sai lệch làm tròn); chặn cứng trả vượt số lượng còn lại (`409 RETURN_EXCEEDS_SOLD_QUANTITY`) và hoàn vượt trần (`409 OVER_REFUND_BLOCKED`, bao gồm trần `0 VND` cho đơn gốc `UNPAID_MANUAL`).
   - Khóa dòng nguyên tử `SELECT ... FOR UPDATE` trên `OperationalSaleOrder`, `SaleLineCostSnapshot` và `StockBalance` theo thứ tự tăng dần `(location_id, product_id)`; gửi lặp cùng `idempotency_key` trả `200 OK` (`idempotent_replay = True`) không nhập kho hai lần và không hoàn tiền hai lần (`409 IDEMPOTENCY_KEY_CONFLICT` nếu đổi nội dung).
   - Bản ghi hoàn tiền thủ công khóa cứng `refund_execution_mode = 'MANUAL_RECORD_ONLY_NO_LIVE_BANK'`, hỗ trợ chuyển trạng thái `PENDING_MANUAL -> REFUNDED_MANUAL` (`PATCH /api/v1/finance/returns/{return_id}/refund`) và chặn chi hoàn lần hai (`409 REFUND_ALREADY_SETTLED`).

3. **Bình Quân Gia Quyền Lúc Xuất Bán (`WEIGHTED_AVERAGE_AT_ISSUE`), Đảo Giá Vốn Lịch Sử & Định Giá Mở Sổ Chưa Xác Định:**
   - Ngay khi xác nhận đơn bán vận hành (`confirm_operational_sale`), hệ thống khóa chụp `unit_cost_base_at_issue` (`Numeric(18, 4)`) và `cogs_amount_at_issue` (`Numeric(18, 0)`) vào `SaleLineCostSnapshot`. Các phiếu nhận hàng mua sau đó dù làm thay đổi bình quân gia quyền hiện hành cũng **tuyệt đối không sửa ngược lợi nhuận quá khứ**.
   - Khi khách trả hàng `RESTOCKABLE`, hệ thống ghi `StockLedgerEntry(CUSTOMER_RETURN_RESTOCK)` (`+q`), đồng bộ `1:1` sang `InventoryLocationStock` & `InventoryItem`, và hoàn lại quỹ giá vốn `StockBalance.verified_cost_pool_amount` theo **đúng đơn giá vốn gốc lúc xuất bán** (`restocked_cogs_reversed_amount`).
   - Khi khách trả hàng `DAMAGED`, hệ thống ghi cặp bút toán đối ứng `CUSTOMER_RETURN_DAMAGED_IN (+q)` và `CUSTOMER_RETURN_DAMAGE_WRITEOFF (-q)` (`0` thay đổi tồn khả dụng), giữ nguyên `damaged_return_cost_amount` trong giá vốn ròng và không làm phồng giá trị kho.
   - Các giao dịch xuất từ tồn mở sổ chưa có hóa đơn nhập hoặc đơn lịch sử CSV giữ nguyên giá vốn `NULL` (**tuyệt đối không gán giá vốn `= 0`**); định giá tồn kho tại `/api/v1/finance/cost-coverage` gắn rõ `opening_valuation_status = 'UNVERIFIED_OPENING_COST_UNKNOWN'` (`total_inventory_value_vnd = None` khi còn đơn vị mở sổ chưa rõ giá vốn).

4. **Báo Cáo Lợi Nhuận Gộp Vận Hành, Tích Hợp Khối `D18` Tổng Quan & Mở Khóa `RETURN_SPIKE_ALERT`:**
   - Mọi chỉ số lợi nhuận trên `/finance` và khối `D18` công bố tường minh là **lợi nhuận gộp vận hành trước chi phí quản lý, bán hàng và tài chính** (`profit_metric_basis = 'GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED'`, `is_net_profit = False`, `is_enterprise_approved_accounting_standard = False`), chỉ trả `total_gross_profit_vnd` toàn phạm vi khi `cost_coverage_status == 'FULL_VERIFIED'` và phân tách rõ phần đủ giá vốn với phần chưa rõ giá vốn khi `PARTIAL_VERIFIED`.
   - Tích hợp `profit_overview` trực tiếp vào `GET /api/v1/inventory/overview-summary` và khối `D18` (`InventoryOperationsCard` + `DashboardSnapshotModal`) trên `/dashboard` với liên kết khoan sâu thật sang `/finance` (`0` lượt gọi LLM thụ động, giữ nguyên `VALID_DASHBOARD_WIDGET_IDS = 14` & `7` công cụ AI), đồng thời tự động mở khóa và quét quy tắc `RETURN_SPIKE_ALERT` sang `AVAILABLE` trên `/alerts`.

---

## 2. Danh sách tệp chính đã tạo/cập nhật

- **Backend & DB:**
  - `services/api/migrations/versions/20261126_0029_create_customer_returns_and_costing_tables.py`
  - `services/api/migrations/env.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/main.py`
  - `services/api/app/modules/finance/__init__.py`
  - `services/api/app/modules/finance/models.py`
  - `services/api/app/modules/finance/schemas.py`
  - `services/api/app/modules/finance/service.py`
  - `services/api/app/modules/finance/router.py`
  - `services/api/app/modules/sales/models.py`
  - `services/api/app/modules/sales/operational_schemas.py`
  - `services/api/app/modules/sales/operational_service.py`
  - `services/api/app/modules/inventory/models.py`
  - `services/api/app/modules/inventory/schemas.py`
  - `services/api/app/modules/inventory/service.py`
  - `services/api/app/modules/inventory/router.py`
  - `services/api/app/modules/analytics/dashboard_service.py`
  - `services/api/app/modules/alerts/service.py`
  - `services/api/tests/finance/__init__.py`
  - `services/api/tests/finance/test_finance_31_returns_costing_and_gross_profit.py`
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
- **Frontend Web & Unit Tests:**
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/lib/auth/redirect.ts`
  - `apps/web/src/types/finance.ts`
  - `apps/web/src/types/inventory.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/app/finance/layout.tsx`
  - `apps/web/src/app/finance/page.tsx`
  - `apps/web/src/components/finance/finance-helpers.ts`
  - `apps/web/src/components/finance/finance-view.tsx`
  - `apps/web/src/components/finance/customer-return-drawer.tsx`
  - `apps/web/src/components/sales/operational-sale-drawer.tsx`
  - `apps/web/src/components/inventory/inventory-helpers.ts`
  - `apps/web/src/components/inventory/inventory-view.tsx`
  - `apps/web/src/components/inventory/inventory-balance-drawer.tsx`
  - `apps/web/src/components/dashboard/inventory-operations-card.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx`
  - `apps/web/package.json`
  - `apps/web/tests/unit/finance-helpers.test.mjs`
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/inventory-helpers.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`

---

## 3. Kết quả kiểm chứng sau lần sửa mã cuối

- **Backend & Frontend Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`, exit `0`):**
  - Backend pytest: **320 passed, 0 failed, 0 skipped, 3 warnings** trong `498.71s` (gồm đầy đủ kiểm thử đơn vị, nâng/hạ cấp Alembic `0029 <-> 0028`, luồng trả hàng hỗn hợp/đảo giá vốn lịch sử/không sửa ngược lợi nhuận quá khứ/cạnh tranh song song `FOR UPDATE`/replay idempotent/RBAC/`ORG-45` `SCOPED` và `RETURN_SPIKE_ALERT`).
  - Web unit tests: **98 passed, 0 failed, 0 skipped**.
  - ESLint (`npm run lint`): **0 lỗi, 0 cảnh báo**.
  - TypeScript (`npm run typecheck`): **0 lỗi**.
  - Next.js production build (`npm run build`): **29 routes** biên dịch thành công (có `/finance`).
- **Playwright Chrome cô lập (`23/23 checks PASSED`, `docs/orchestration/evidence/finance_31/qa_summary.json`):**
  - Xác minh trực tiếp trên trình duyệt thật: phiếu nhập mua mới `45.000 ₫` không sửa ngược giá vốn quá khứ `270.000 ₫` và lợi nhuận gộp `140.000 ₫` của đơn bán trước đó; mặt hàng thiếu giá vốn hiển thị `"Chưa xác định giá vốn"` (tuyệt đối không hiển thị `0 ₫`); liên kết `"Lập phiếu trả hàng"` từ ngăn kéo đơn bán trên `/sales` sang `/finance?tab=returns&sale_id=...`; tạm tính và ghi sổ phiếu trả hỗn hợp (`1` lốc nguyên vẹn nhập lại kho + `1` lốc hư hỏng xuất hủy, đảo doanh thu `-273.333 ₫`, trần hoàn `300.666 ₫`, đảo đúng giá vốn lịch sử `90.000 ₫` thay vì `120.000 ₫`); chặn `409 RETURN_EXCEEDS_SOLD_QUANTITY` & `409 OVER_REFUND_BLOCKED`; xác nhận chi hoàn thủ công kèm mã chứng từ `CHI-QUAY-3101` và đóng ngăn kéo bằng `Escape`; tab định giá tồn kho khôi phục đúng quỹ xác thực `2.610.000 ₫` và gắn tổng tồn `"Chưa xác định (còn tồn mở sổ)"`; sổ cái `/inventory` khớp `66` đơn vị tồn với cả 3 bút toán trả hàng ở đơn giá vốn lịch sử `30.000 ₫`; khối `D18` trên `/dashboard` hiển thị đúng doanh thu sau trả `456.667 ₫`, lợi nhuận gộp phần đủ giá `-43.333 ₫`, `1 phiếu` trả và khoan sâu sang `/finance` với `0` lượt gọi AI trả phí; quy tắc `RETURN_SPIKE_ALERT` mở khóa `AVAILABLE` và phát cảnh báo thật; `analyst` chỉ đọc (`403` khi ghi), `viewer` đọc được tổng hợp lợi nhuận nhưng bị chặn `403` trên danh sách phiếu trả thô, tài khoản `SCOPED` Q1 bị chặn `403` trên Q7; `0px` tràn ngang qua cả 6 viewport (`1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x1024`, `375x812`) & thu phóng `200%`, `0` lỗi console/page/HTTP 5xx, `equation_all_balanced = true`, `single_source_match = true` (`6` ảnh chụp tại `docs/orchestration/evidence/finance_31/` đã kiểm tra trực quan).
- **CSDL chuẩn & Runtime trực tiếp:**
  - `alembic_version = "20261126_0029"`, đủ `3` bảng tài chính – trả hàng (`sale_line_cost_snapshots`, `sales_customer_returns`, `sales_customer_return_lines`), `0` schema thử nghiệm còn sót (`leftover_app_test_schemas = 0`, `leftover_test_db_schemas = 0`).
  - `student_retail_v2_1`: `stock_cutover_runs.status = 'APPLIED'`, `reconcile_status = 'RECONCILED_OK'`, `historical_sales_deducted = false`, `opening_cost_status = 'UNVERIFIED_OPENING_COST'`, `360` dòng `stock_balances` tổng `on_hand_quantity = 4.039` khớp 1:1 `inventory_items = 4.039` (`equation_mismatches = 0`), giữ nguyên `41.136` đơn `sales_orders`, `0` đơn vận hành/phiếu trả thử nghiệm và `1` `admin` hoạt động.
  - `default_retail`: `360` dòng `stock_balances` tổng `8.537` khớp `inventory_items = 8.537`.
  - Nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 tệp Gold/model bảo vệ.
  - Backend `:8000` (`/health` `200`, `/openapi.json` `200` — `265` paths / `301` operations), Web `:3000` (`/login` `200`, `/finance` `200`, `/sales` `200`, `/inventory` `200`, `/purchasing` `200`, `/dashboard` `200`) và tiến trình `9router` cổng `:20128` hoạt động bình thường.

---

## 4. Giới hạn trung thực & Bước tiếp theo

- Dữ liệu hiện tại thuộc nguồn `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`), chưa kết nối dữ liệu doanh nghiệp thật (`REAL_DATA`), chưa mở mobile app (`MOBILE-54`), và chưa xác nhận GitHub Actions CI live (`NOT_RUN`).
- Chỉ số lợi nhuận hiện hành là **lợi nhuận gộp vận hành trước chi phí quản lý, bán hàng và tài chính** (`GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED`), chưa bao gồm sổ cái kế toán chi phí vận hành hay kết nối hoàn tiền ngân hàng trực tuyến (`MANUAL_RECORD_ONLY_NO_LIVE_BANK`); các đơn bán lịch sử nhập từ CSV và số lượng tồn mở sổ đầu kỳ chưa có hóa đơn nhập ban đầu nên tiếp tục giữ trạng thái chưa xác định giá vốn.
- **Bước tiếp theo đủ điều kiện triển khai:** **Prompt 30 — `REPLENISH-34`: Đề xuất bổ sung và phân bổ hàng** (`docs/orchestration/prompts/v4/30-REPLENISH-34-replenishment-plans.md` — toàn bộ 5 phụ thuộc `16 FORECAST-33B`, `25 DECISION-50`, `26 STOCK-28`, `27 PURCHASE-29`, `29 FINANCE-31` đã đạt `READY_FOR_REVIEW`).
