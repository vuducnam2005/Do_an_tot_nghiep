# Tiến Độ Triển Khai — `PURCHASE-29`: Nhà cung cấp, mua và nhận hàng

> **Thứ tự v4:** `27 / 45` (Đợt G — Vòng nghiệp vụ cung ứng)  
> **Trạng thái hiện tại:** `READY_FOR_REVIEW` *(Hoàn thành M0–M6, chưa `git commit`/`git push`)*

---

## Nhật Ký Theo Mốc (`M0–M6`)

### M0 — Kiểm tra Baseline, Prerequisite & Khóa An Toàn
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Xác nhận prerequisite Prompt 26 (`STOCK-28`) đã hoàn thành và kiểm chứng: migration `20261126_0026`, `services/api/app/modules/inventory/` (`12` bảng sổ kho vận hành, `21` API operations, đồng bộ `InventoryLocationStock` / `InventoryItem`).
  - Xác minh toàn vẹn hash SHA-256 trước khi chỉnh sửa:
    - `data/metadata/published_gold_manifest.json`: `671f2687d8f0df2937aba413c609af96d673132cff598913a05050a78a8a49e0`
    - `data/metadata/student_retail_v2_1/published_gold_manifest.json`: `5065d5d68732695ff38ae885aeed8d42853247598413bb2367bd26a2a59b632e`
    - `data/models/active_model.json`: `bc315e740ecf3594d8a8eb4f630b084f11820c979d41f3111fe8782bcf68b0af`
    - `data/models/student_retail_v2_1/active_model.json`: `6ccea152fd17233c029a784b55aca2ddbdbed9a2f7bba40a02bc55fb12a284af`
  - Thiết lập cô lập: giữ nguyên `http://localhost:20128/` (`9router`), CSDL chuẩn và tiến trình runtime; thử nghiệm tích hợp và Playwright dùng schema `OwnedSchemaRegistry` trên `TEST_DATABASE_URL` và cổng tạm riêng.

### M1 — Mô Hình Nghiệp Vụ, Hợp Đồng Dữ Liệu & Giả Định Kỹ Thuật
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Chốt thiết kế `10` bảng vận hành cho phân hệ Mua hàng (`suppliers`, `supplier_product_terms`, `purchase_orders`, `purchase_order_lines`, `purchase_order_events`, `goods_receipts`, `goods_receipt_lines`, `purchase_vendor_returns`, `purchase_vendor_return_lines`, `purchase_cost_snapshots`) và mở rộng `stock_balances` / `stock_ledger_entries` trong migration `20261126_0027`.
  - Chốt bất biến nghiệp vụ và ghi vào [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md) mục `§3.9`:
    - Quy đổi đơn vị nhập (`unit_conversion_factor`) là số nguyên dương (`1..100000`) đơn vị tồn cơ bản cho mỗi đơn vị mua để bảo đảm sổ kho ghi nhận số lượng nguyên chính xác.
    - MOQ (`moq_purchase_units`), bội số đặt hàng (`order_multiple_purchase_units`), `lead_time_days` và `safety_stock_units` được cấu hình tường minh theo `(nhà cung cấp, sản phẩm)`, tuyệt đối không suy từ doanh thu.
    - Duyệt đơn mua hàng (`DRAFT -> SUBMITTED -> APPROVED`) chưa ghi biến động tăng tồn kho mà chỉ cộng `pending_po_inbound_quantity`; chỉ phiếu nhận hàng `POSTED` (`PNM-...`) mới đồng bộ nguyên tử `StockLedgerEntry(PURCHASE_RECEIPT)` + `StockBalance` + `PurchaseCostSnapshot` + bảng ảnh chụp tồn kho cũ.
    - Chính sách chặn nhận vượt (`STRICT_NO_OVER_RECEIPT`), hủy phần còn lại (`close` -> `CLOSED`) giữ nguyên lịch sử phiếu nhận/trả hàng, trả hàng nhà cung cấp (`THN-...`) đối soát tối đa phần đã nhận tốt trừ phần đã trả, và trạng thái công nợ thanh toán khóa cứng ở `UNTRACKED_NO_AP_SCOPE` (không đánh dấu `PAID` tùy tiện).

### M2 — Backend Schema, Migration `20261126_0027`, Module `purchasing` & Pytest
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Migration `20261126_0027_create_suppliers_purchase_orders_and_receipts_tables.py`: thêm `10` bảng vận hành cho phân hệ Mua hàng và mở rộng `stock_balances` / `stock_ledger_entries` (`PURCHASE_RECEIPT`, `VENDOR_RETURN_OUT`, `VERIFIED_RECEIPT_COST`), kiểm chứng upgrade/downgrade roundtrip qua Alembic.
  - Module `services/api/app/modules/purchasing/` (`models.py`, `schemas.py`, `service.py`, `router.py`, `21` API operations `/api/v1/purchasing/*`) + đồng bộ nguyên tử `StockLedgerEntry`, `StockBalance`, `PurchaseCostSnapshot` và bảng tồn kho cũ (`InventoryLocationStock`/`InventoryItem`).
  - Xử lý bug biên tế thực tế trong `apply_opening_cutover` (`inventory/service.py`) để bảo toàn `pending_po_inbound_quantity` khi có đơn mua duyệt trước kỳ mở sổ.
  - Tích hợp liên module: `dashboard_service.py` (`D18`), `alerts/service.py` (`PURCHASE_ORDER_OVERDUE` tự động mở khóa sang `AVAILABLE` khi có dữ liệu PO), `recommendations/` (bổ sung `pending_po_inbound_quantity` và điều khoản NCC ưu tiên mà giữ nguyên `suggested_order_quantity=None`).
  - Kiểm thử Backend PostgreSQL thật + hồi quy liên module (`pytest tests/purchasing tests/inventory tests/alerts tests/recommendations tests/analytics/test_dash_47_unit.py tests/analytics/test_dash_47_postgres.py tests/auth/test_auth_contract_and_guards.py -q`): **`38 passed`** (`0` fail, `0` skip).

### M3 — Frontend `/purchasing` & Next.js BFF
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Next.js BFF allowlist (`apps/web/src/lib/auth/bff.ts`, `redirect.ts`), typed contracts (`apps/web/src/types/{purchasing.ts, inventory.ts, recommendations.ts}`), API client helpers (`apps/web/src/lib/api/client.ts`), điều hướng sidebar (`apps/web/src/components/layout/nav-items.ts`).
  - Màn hình `/purchasing` (`apps/web/src/app/purchasing/{layout.tsx, page.tsx}` và `apps/web/src/components/purchasing/{purchasing-helpers.ts, purchasing-view.tsx, purchasing-orders-tab.tsx, purchasing-order-drawer.tsx, purchasing-receipts-returns-tab.tsx, purchasing-suppliers-terms-tab.tsx}`): 4 KPI tổng quan, thông báo trung thực chưa theo dõi công nợ/thanh toán, 4 tab (Đơn mua hàng, Phiếu nhận & trả NCC, Nhà cung cấp & điều khoản, Lịch sử giá nhập) và ngăn kéo chi tiết chứng từ.

### M4 — Tích hợp Dashboard `D18`, `/inventory`, `/decisions` & `/alerts`
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Cập nhật `/inventory` (`inventory-helpers.ts`, `inventory-view.tsx`, `inventory-balance-drawer.tsx`): phân biệt `PURCHASE_RECEIPT`, `VENDOR_RETURN_OUT`, nhãn độ phủ giá nhập xác thực, số lượng `Chờ nhập mua`, liên kết phiếu nhập NCC và nút chuyển nhanh sang `/purchasing`.
  - Cập nhật Dashboard `D18` (`inventory-operations-card.tsx`, `dashboard-snapshot-modal.tsx`, `dashboard-helpers.ts`) và `/decisions` (`decisions-view.tsx`): hiển thị tổng `Chờ nhập mua`, số đơn mua mở / quá hạn giao hàng và thông tin NCC ưu tiên mà không bịa `suggested_order_quantity`.
  - Kiểm thử Frontend (`apps/web`): `test:unit` **`94/94 passed`** (`purchasing-helpers`, `auth-bff`, `inventory-helpers`, `dashboard-helpers`, `plain-language`), `lint` `0` lỗi, `typecheck` `0` lỗi, `next build` `28/28` routes thành công.

### M5 — Quality Gate & Kiểm thử Trình Duyệt Thực Tế
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Kiểm thử E2E trình duyệt Chrome cô lập (`127.0.0.1:18067` / `127.0.0.1:13067`, schema tạm trên `TEST_DATABASE_URL`): **`22/22 checks PASSED`** (`docs/orchestration/evidence/purchase_29/qa_summary.json`), `0` lỗi console/page/HTTP 5xx, `0` lượt gọi AI thụ động trên `/dashboard`, `0px` tràn ngang qua `1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x1024`, `375x812` & zoom `200%`, `equation_all_balanced = true`, `single_source_match = true` (`24 == 24`), `all_pos_untracked_no_ap = true`, kiểm tra trực quan `6` ảnh chụp tại `docs/orchestration/evidence/purchase_29/`.
  - Chạy trọn vẹn cổng kiểm tra toàn kho `.\scripts\check.ps1 -EnvFile .env.auth.local` (exit `0`): **314 pytest passed (0 failed, 0 skipped, 3 warnings, `434,18s`)**, **94 Web unit tests passed**, **ESLint 0 lỗi**, **TypeScript 0 lỗi**, **`next build` 28/28 routes**.

### M6 — Nâng cấp CSDL Chuẩn, Runtime & Bàn giao
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Nâng cấp CSDL chuẩn `retail_decision_ai` lên `alembic_version = "20261126_0027"`, xác minh đủ `10` bảng mua hàng, `0` schema tạm còn sót trong cả `retail_decision_ai` và `retail_decision_ai_test`, bảo toàn `student_retail_v2_1` (`360` `stock_balances` tổng `4.039 == 4.039`, `41.136` `sales_orders`, `0` lệch phương trình), `default_retail` (`360` `stock_balances` tổng `8.537 == 8.537`) và `4/4` mã băm SHA-256 Gold/ML.
  - Khởi chạy lại `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local` và kiểm tra trực tiếp `:8000/health` (`200`), `:8000/openapi.json` (`200` — `250` paths / `283` operations), `:3000/login` (`200`), `:3000/purchasing` (`200`), `:3000/inventory` (`200`), `:3000/dashboard` (`200`) và cổng `:20128` (`9router` nguyên vẹn).
  - Cập nhật `ADR-037`, `ARCHITECTURE.md`, `PROJECT_STATUS.md`, `PROGRESS_SUMMARY.md`, `TASK_BOARD.md`, `PROMPT_CATALOG_V4.md`, `PROMPT_BACKLOG_V4.json`, [Handover PURCHASE-29](../handovers/PURCHASE-29.md) và [PURCHASE-29_RESULTS.json](../evidence/PURCHASE-29_RESULTS.json).
