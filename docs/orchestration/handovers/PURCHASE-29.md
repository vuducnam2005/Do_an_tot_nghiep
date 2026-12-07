# Handover — `PURCHASE-29`: Nhà cung cấp, mua và nhận hàng

- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit`/`git push`)*
- **Ngày hoàn tất:** 2026-11-26
- **Thứ tự v4:** `27 / 45` (**Đợt G — Vòng nghiệp vụ cung ứng**)
- **Mã tính năng (`PROMPT_BACKLOG_V4.json`):** `F6-06`, `F6-07`
- **Tài liệu liên quan:** [ADR-037](../../DECISIONS.md), [ARCHITECTURE.md](../../ARCHITECTURE.md), [PROJECT_STATUS.md](../../PROJECT_STATUS.md), [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md), [Tiến độ PURCHASE-29](../progress/PURCHASE-29.md), [Evidence JSON](../evidence/PURCHASE-29_RESULTS.json)

---

## 1. Tóm tắt kiến trúc & bất biến nghiệp vụ đã triển khai

1. **Migration PostgreSQL `20261126_0027` & Domain Mua hàng (`services/api/app/modules/purchasing/`):**
   - Triển khai `10` bảng vận hành mua hàng trong PostgreSQL: `suppliers`, `supplier_product_terms`, `purchase_orders`, `purchase_order_lines`, `purchase_order_events`, `goods_receipts`, `goods_receipt_lines`, `purchase_vendor_returns`, `purchase_vendor_return_lines`, `purchase_cost_snapshots`.
   - Mở rộng `stock_balances` (`pending_po_inbound_quantity`, `verified_costed_quantity`, `verified_cost_pool_amount`, `latest_verified_unit_cost`) và `stock_ledger_entries` (`PURCHASE_RECEIPT`, `VENDOR_RETURN_OUT`, `VERIFIED_RECEIPT_COST`) kèm ràng buộc `CheckConstraint` ở tầng CSDL và các partial unique index chống ghi trùng `idempotency_key`.

2. **Điều khoản cung ứng & Vòng đời Đơn mua hàng (`PO-...`):**
   - Thiết lập điều khoản theo cặp `(supplier_id, product_id)`: hệ số quy đổi nguyên dương `unit_conversion_factor` (`1..100000` đơn vị tồn cơ bản cho mỗi đơn vị mua), `lead_time_days` (`0..365`), số lượng đặt tối thiểu `moq_purchase_units`, bội số đặt hàng `order_multiple_purchase_units`, `safety_stock_units` và cờ nhà cung cấp ưu tiên `is_preferred` (tuyệt đối không suy từ doanh thu).
   - Chu trình PO `DRAFT -> SUBMITTED -> APPROVED -> PARTIALLY_RECEIVED | RECEIVED | CLOSED | CANCELLED`: duyệt PO (`APPROVED`) **tuyệt đối không cộng `on_hand_quantity` hay ghi `StockLedgerEntry`**, chỉ cộng `StockBalance.pending_po_inbound_quantity`. Đồng thời cập nhật `apply_opening_cutover` trong `inventory/service.py` để bảo toàn `pending_po_inbound_quantity` khi có PO được duyệt trước thời điểm áp dụng Mở sổ đầu kỳ.
   - Toàn bộ PO công bố trung thực `payment_settlement_status = 'UNTRACKED_NO_AP_SCOPE'` (không bịa trạng thái `PAID` hay công nợ phải trả khi chưa mở phạm vi kế toán thanh toán).

3. **Phiếu nhận hàng (`PNM-...`), Giá vốn thực tế, Đóng phần còn lại & Trả hàng NCC (`THN-...`):**
   - Chỉ phiếu nhận hàng `POSTED` mới ghi nguyên tử trong cùng giao dịch dưới khóa dòng `SELECT ... FOR UPDATE` tăng dần: `GoodsReceipt` + `StockLedgerEntry(PURCHASE_RECEIPT)` + `StockBalance` (tăng tồn khả dụng, giảm số lượng chờ nhập mua, tích lũy quỹ giá vốn xác thực) + `PurchaseCostSnapshot` + đồng bộ `1:1` sang `InventoryLocationStock` & `InventoryItem`.
   - Cưỡng bức chính sách không nhận vượt số lượng đặt (`STRICT_NO_OVER_RECEIPT` -> `409 PO_OVER_RECEIPT_BLOCKED`: `accepted_base_qty + close_discrepancy_qty <= remaining_open_base_qty`), hỗ trợ nhận hàng nhiều đợt (`PARTIALLY_RECEIVED -> RECEIVED`), ghi nhận hàng giao thiếu/hỏng tại bãi (`shortage_base_qty`, `damaged_at_dock_base_qty`), và đóng phần chưa giao còn lại (`POST /orders/{po_id}/close` -> `CLOSED`) bảo toàn nguyên vẹn 100% lịch sử phiếu nhận và phiếu trả hàng.
   - Xuất trả nhà cung cấp (`POST /receipts/{receipt_id}/vendor-returns` -> `THN-...`, `VENDOR_RETURN_OUT`) kiểm soát trần `accepted_base_qty - returned_base_qty` và chặn âm tồn khả dụng (`409 INSUFFICIENT_STOCK`), đồng thời ghi nhận bút toán đảo quỹ giá vốn tương ứng trong `PurchaseCostSnapshot`. Thực thi đầy đủ RBAC (`inventory:view`, `inventory:adjust`) và `ORG-45` `UserLocationScope` (`403` chéo chi nhánh).

4. **Giao diện `/purchasing` & Tích hợp liên module (`/inventory`, `/dashboard` `D18` & `D10`, `/decisions`, `/alerts`):**
   - Mở `17` đường dẫn / `21` API operations dưới `/api/v1/purchasing/*` và nối qua Next.js Same-Origin BFF (`apps/web/src/lib/auth/bff.ts`).
   - Xây dựng trang `/purchasing` 4 phân mục tiếng Việt đời thường (`Đơn mua hàng` kèm ngăn kéo chi tiết chứng từ/nhận hàng từng đợt/trả NCC, `Phiếu nhận & trả NCC`, `Nhà cung cấp & điều khoản`, `Lịch sử giá nhập`).
   - Đồng bộ sang `/inventory` (nhãn `PURCHASE_RECEIPT`/`VENDOR_RETURN_OUT`, độ phủ giá nhập xác thực, số lượng `Chờ nhập mua`, liên kết chứng từ trong drawer số dư), khối `D18` & `D10` trên `/dashboard` (`0` lượt LLM thụ động, giữ `VALID_DASHBOARD_WIDGET_IDS = 14` & `7` công cụ AI), `/decisions` (hiển thị `Chờ nhập mua` và điều khoản NCC ưu tiên mà giữ nguyên `suggested_order_quantity = None` chờ `REPLENISH-34`), và mở khóa động quy tắc `PURCHASE_ORDER_OVERDUE` sang `AVAILABLE` trên `/alerts` khi có PO trong `source_namespace`.

---

## 2. Danh sách tệp chính đã tạo/cập nhật

- **Backend & DB:**
  - `services/api/migrations/env.py`
  - `services/api/migrations/versions/20261126_0027_create_suppliers_purchase_orders_and_receipts_tables.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/modules/purchasing/__init__.py`
  - `services/api/app/modules/purchasing/models.py`
  - `services/api/app/modules/purchasing/schemas.py`
  - `services/api/app/modules/purchasing/service.py`
  - `services/api/app/modules/purchasing/router.py`
  - `services/api/app/modules/inventory/models.py`
  - `services/api/app/modules/inventory/schemas.py`
  - `services/api/app/modules/inventory/service.py`
  - `services/api/app/modules/analytics/dashboard_service.py`
  - `services/api/app/modules/alerts/service.py`
  - `services/api/app/modules/recommendations/schemas.py`
  - `services/api/app/modules/recommendations/repository.py`
  - `services/api/app/modules/recommendations/service.py`
  - `services/api/app/main.py`
  - `services/api/tests/purchasing/test_purchase_29_suppliers_pos_and_receipts.py`
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
- **Frontend Web & Unit Tests:**
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/lib/auth/redirect.ts`
  - `apps/web/src/types/purchasing.ts`
  - `apps/web/src/types/inventory.ts`
  - `apps/web/src/types/recommendations.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/app/purchasing/layout.tsx`
  - `apps/web/src/app/purchasing/page.tsx`
  - `apps/web/src/components/purchasing/purchasing-helpers.ts`
  - `apps/web/src/components/purchasing/purchasing-view.tsx`
  - `apps/web/src/components/purchasing/purchasing-orders-tab.tsx`
  - `apps/web/src/components/purchasing/purchasing-order-drawer.tsx`
  - `apps/web/src/components/purchasing/purchasing-receipts-returns-tab.tsx`
  - `apps/web/src/components/purchasing/purchasing-suppliers-terms-tab.tsx`
  - `apps/web/src/components/inventory/inventory-helpers.ts`
  - `apps/web/src/components/inventory/inventory-view.tsx`
  - `apps/web/src/components/inventory/inventory-balance-drawer.tsx`
  - `apps/web/src/components/dashboard/inventory-operations-card.tsx`
  - `apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx`
  - `apps/web/src/components/dashboard/dashboard-helpers.ts`
  - `apps/web/src/components/decisions/decisions-view.tsx`
  - `apps/web/package.json`
  - `apps/web/tests/unit/purchasing-helpers.test.mjs`
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/inventory-helpers.test.mjs`
  - `apps/web/tests/unit/dashboard-helpers.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`

---

## 3. Kết quả kiểm chứng sau lần sửa mã cuối

- **Backend & Frontend Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`, exit `0`):**
  - Backend pytest: **314 passed, 0 failed, 0 skipped, 3 warnings** trong `434.18s` (trong đó bộ chuyên đề `tests/purchasing`, `tests/inventory`, `tests/alerts`, `tests/recommendations`, `tests/analytics/test_dash_47_*`, `tests/auth/test_auth_contract_and_guards.py`: **38 passed, 0 failed**).
  - Web unit tests: **94 passed, 0 failed, 0 skipped**.
  - ESLint (`npm run lint`): **0 lỗi, 0 cảnh báo**.
  - TypeScript (`npm run typecheck`): **0 lỗi**.
  - Next.js production build (`npm run build`): **28 routes** biên dịch thành công (gồm `/purchasing`).
- **Playwright Chrome cô lập (`22/22 checks PASSED`, `docs/orchestration/evidence/purchase_29/qa_summary.json`):**
  - Xác minh trực tiếp quy trình thiết lập nhà cung cấp & điều khoản (`MOQ`, quy đổi đơn vị, `lead_time`), tạo/gửi/duyệt PO (`Chờ nhập mua: +24`, chưa tăng tồn khả dụng, nhãn trung thực chưa theo dõi công nợ), phím `Escape` đóng ngăn kéo sạch sẽ, đồng bộ lên `/dashboard` khối `D18` & `D10` (`0` lượt gọi AI trả phí) + `/decisions` + mở khóa động `PURCHASE_ORDER_OVERDUE` trên `/alerts`, chặn nhận vượt `409 PO_OVER_RECEIPT_BLOCKED`, nhận hàng từng phần (`264.000 đ`) + xuất trả NCC (`44.000 đ`) + bản chụp giá vốn xác thực (`22.000 đ`) đồng bộ sang drawer `/inventory`, `viewer` chỉ đọc (`403`), `SCOPED` Q1 bị chặn `403` trên PO Q7, `0px` tràn ngang qua cả 6 viewport (`1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x1024`, `375x812`) & zoom `200%`, `0` console/page/HTTP 5xx, `equation_all_balanced = true`, `single_source_match = true` (`24 == 24`), `all_pos_untracked_no_ap = true` (`6` ảnh chụp tại `docs/orchestration/evidence/purchase_29/` đã kiểm tra trực quan).
- **CSDL chuẩn & Runtime trực tiếp:**
  - `alembic_version = "20261126_0027"`, đủ `10` bảng mua hàng, `0` schema thử nghiệm còn sót (`leftover_app_test_schemas = 0`, `leftover_test_db_schemas = 0`).
  - `student_retail_v2_1`: `stock_cutover_runs.status = 'APPLIED'`, `reconcile_status = 'RECONCILED_OK'`, `historical_sales_deducted = false`, `opening_cost_status = 'UNVERIFIED_OPENING_COST'`, `360` dòng `stock_balances` tổng `on_hand_quantity = 4.039` khớp 1:1 `inventory_items = 4.039` (`equation_mismatches = 0`), giữ nguyên `41.136` đơn `sales_orders` và `1` `admin` hoạt động.
  - `default_retail`: `360` dòng `stock_balances` tổng `8.537` khớp `inventory_items = 8.537`.
  - Nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 tệp Gold/model bảo vệ.
  - Backend `:8000` (`/health` `200`, `/openapi.json` `200` — `250` paths / `283` operations), Web `:3000` (`/login` `200`, `/purchasing` `200`, `/inventory` `200`, `/dashboard` `200`) và tiến trình `9router` cổng `:20128` hoạt động bình thường.

---

## 4. Giới hạn trung thực & Bước tiếp theo

- Dữ liệu hiện tại thuộc nguồn `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`), chưa kết nối dữ liệu doanh nghiệp thật (`REAL_DATA`), chưa mở mobile app (`MOBILE-54`), và chưa xác nhận GitHub Actions CI live (`NOT_RUN`).
- Công nợ phải trả/thanh toán nhà cung cấp được gắn nhãn trung thực `UNTRACKED_NO_AP_SCOPE` (không gán trạng thái `PAID` giả); xuất kho đơn bán mới (`SALES-30`), hạch toán giá vốn hàng bán/trả hàng khách/biên lợi nhuận (`FINANCE-31`) và tính toán lượng đặt mua đề xuất (`REPLENISH-34`) thuộc các bước Đợt G kế tiếp.
- **Bước tiếp theo đủ điều kiện triển khai:** **Prompt 28 — `SALES-30`: Đơn bán mới và xuất kho** (`docs/orchestration/prompts/v4/28-SALES-30-operational-sales.md`).
