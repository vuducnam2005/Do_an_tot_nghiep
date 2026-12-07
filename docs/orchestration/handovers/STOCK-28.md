# Handover — `STOCK-28`: Sổ kho, kiểm kê và chuyển kho

- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit`/`git push`)*
- **Ngày hoàn tất:** 2026-11-26
- **Thứ tự v4:** `26 / 45` (**mở đầu Đợt G — Vòng nghiệp vụ cung ứng**)
- **Mã tính năng (`PROMPT_BACKLOG_V4.json`):** `F6-01`, `F6-02`, `F6-03`, `F6-04`, `F6-05`
- **Tài liệu liên quan:** [ADR-036](../../DECISIONS.md), [ARCHITECTURE.md](../../ARCHITECTURE.md), [PROJECT_STATUS.md](../../PROJECT_STATUS.md), [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md), [Tiến độ STOCK-28](../progress/STOCK-28.md), [Evidence JSON](../evidence/STOCK-28_RESULTS.json)

---

## 1. Tóm tắt kiến trúc & bất biến nghiệp vụ đã triển khai

1. **Migration PostgreSQL `20261126_0026` & Domain Sổ kho (`services/api/app/modules/inventory/`):**
   - Triển khai `12` bảng sổ kho vận hành trong PostgreSQL: `stock_cutover_runs`, `stock_cutover_lines`, `stock_balances`, `stock_ledger_entries` (chỉ thêm mới), `stocktake_sessions`, `stocktake_lines`, `stock_transfers`, `stock_transfer_lines`, `stock_transfer_receipts`, `stock_transfer_receipt_lines`, `stock_adjustment_docs`, `stock_adjustment_doc_lines`.
   - Khóa cứng toàn vẹn dữ liệu ở tầng CSDL bằng `CheckConstraint`: `opening_quantity + posted_movements_net = on_hand_quantity`, `on_hand_quantity >= 0`, không vượt quá số lượng xuất đi khi đối soát nhận chuyển kho (`received_qty + returned_to_source_qty + transit_loss_qty <= dispatched_qty`), và các partial unique index chống ghi trùng `idempotency_key` dưới tải đồng thời.

2. **Mở sổ đầu kỳ (`Opening Cutover`) hai bước `STAGED -> APPLIED`:**
   - Giai đoạn đối soát (`POST /api/v1/inventory/cutover/stage`) đối chiếu từng bản ghi `InventoryLocationStock` với `InventoryItem`: khớp tổng mới cho `RECONCILED_OK` và áp dụng (`POST /api/v1/inventory/cutover/{cutover_id}/apply`), lệch sẽ đánh dấu `MISMATCH_BLOCKED` và chặn áp dụng với HTTP `409 STOCK_CUTOVER_RECONCILE_FAILED`.
   - Bảo toàn nguyên vẹn lịch sử và tính trung thực nguồn: **không trừ lùi đơn bán hàng lịch sử** (`historical_sales_deducted = False`), tên kho chưa ánh xạ được gom tường minh vào nhóm hệ thống `UNKNOWN` (`is_system_unknown = True`) thay vì tạo đơn vị giả trong `org_locations`, và giữ trống giá vốn mở sổ (`unit_cost = NULL`, `opening_cost_status = 'UNVERIFIED_OPENING_COST'`) cho tới khi có chứng từ nhập hàng có giá vốn thực ở `PURCHASE-29`.

3. **Chuyển kho hai bước, kiểm kê, chứng từ hủy hỏng & đồng bộ một nguồn:**
   - **Điều chuyển nội bộ:** `DRAFT -> IN_TRANSIT -> PARTIALLY_RECEIVED | RECEIVED`. Hàng đang vận chuyển (`inbound_in_transit_quantity` / `outbound_in_transit_quantity`) bị loại khỏi tồn khả dụng/bán (`sellable_quantity`) để chống chi vượt tại cả hai đầu, không cộng phồng tổng hàng sở hữu (`total_owned = total_on_hand + total_in_transit`), và hỗ trợ nhận nhiều đợt (`PNK-...`) kèm xử lý chênh lệch (`WRITE_OFF_TRANSIT_LOSS` hoặc `RETURN_TO_SOURCE`).
   - **Kiểm kê & Chứng từ:** `StocktakeSession` (`KK-...`) chặn chốt sổ khi tồn sách thay đổi sau thời điểm đếm với `409 STOCKTAKE_BOOK_CHANGED` (chỉ ghi sổ khi `refresh_book_if_changed = True`); chứng từ `DAMAGE_WRITE_OFF` / `DISCREPANCY_ADJUSTMENT` / `REVERSAL` (`DB-...`) chặn đảo trùng bằng `409 STOCK_DOC_ALREADY_REVERSED`, mọi biến động âm vượt tồn khả dụng đều rollback nguyên tử (`409 INSUFFICIENT_STOCK`).
   - **Đồng bộ đồng nhất (`_sync_legacy_projections_for_products_in_tx`):** giữ `InventoryLocationStock` và `InventoryItem` khớp `1:1` với `StockBalance.on_hand_quantity` sau mọi thao tác qua sổ kho cũng như qua `/api/v1/products`, `/api/v1/inventory/adjustments` và `/api/v1/inventory/imports/{id}/commit`, cập nhật trực tiếp sang `Products`, `Reports` (`current_inventory`) và `Recommendations` (`sellable_quantity`, `in_transit_inbound_quantity`). Thực thi đầy đủ RBAC (`inventory:view`, `inventory:adjust`) và `ORG-45` `UserLocationScope` (`403`).

4. **Giao diện `/inventory`, Dashboard `D18`, `D10` & Liên kết chéo:**
   - Mở `21` API operations mới dưới `/api/v1/inventory/*` và nối qua Next.js Same-Origin BFF (`apps/web/src/lib/auth/bff.ts`).
   - Xây dựng màn hình `/inventory` 4 phân mục (`Tồn theo địa điểm` + drawer đối soát phương trình/nhật ký/lịch sử chụp/phiếu nhận hàng, `Sổ cái nhập xuất`, `Chuyển kho & nhận hàng`, `Kiểm kê, hủy hỏng & mở sổ`), mở rộng `VALID_DASHBOARD_WIDGET_IDS` từ `13 -> 14` với khối `D18` (`inventory_operations`, `0` lượt LLM thụ động, giữ `7` công cụ AI), hiển thị `"Đang chuyển đến"` trên `D10` & `/decisions`, và bổ sung liên kết từ `/products`.

---

## 2. Danh sách tệp chính đã tạo/cập nhật

- **Backend & DB:**
  - `services/api/migrations/env.py`
  - `services/api/migrations/versions/20261126_0026_create_stock_ledger_stocktakes_and_transfers_tables.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/modules/inventory/__init__.py`
  - `services/api/app/modules/inventory/models.py`
  - `services/api/app/modules/inventory/schemas.py`
  - `services/api/app/modules/inventory/service.py`
  - `services/api/app/modules/inventory/router.py`
  - `services/api/app/modules/products/schemas.py`
  - `services/api/app/modules/products/service.py`
  - `services/api/app/modules/recommendations/schemas.py`
  - `services/api/app/modules/recommendations/repository.py`
  - `services/api/app/modules/recommendations/service.py`
  - `services/api/app/modules/analytics/dashboard_schemas.py`
  - `services/api/app/modules/analytics/dashboard_service.py`
  - `services/api/app/main.py`
  - `services/api/tests/inventory/test_stock_28_ledger_transfers_and_cutover.py`
  - `services/api/tests/analytics/test_dash_47_unit.py`
  - `services/api/tests/analytics/test_dash_47_postgres.py`
- **Frontend Web & Unit Tests:**
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/types/inventory.ts`
  - `apps/web/src/types/recommendations.ts`
  - `apps/web/src/types/dashboard-builder.ts`
  - `apps/web/src/types/products.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/components/inventory/inventory-helpers.ts`
  - `apps/web/src/components/inventory/inventory-balance-drawer.tsx`
  - `apps/web/src/components/inventory/inventory-transfers-tab.tsx`
  - `apps/web/src/components/inventory/inventory-stocktakes-docs-tab.tsx`
  - `apps/web/src/components/inventory/inventory-view.tsx`
  - `apps/web/src/app/inventory/page.tsx`
  - `apps/web/src/components/dashboard/inventory-operations-card.tsx`
  - `apps/web/src/components/dashboard/dashboard-helpers.ts`
  - `apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/src/app/dashboard/page.tsx`
  - `apps/web/src/components/decisions/decisions-view.tsx`
  - `apps/web/src/components/products/products-view.tsx`
  - `apps/web/package.json`
  - `apps/web/tests/unit/inventory-helpers.test.mjs`
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/dashboard-helpers.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`

---

## 3. Kết quả kiểm chứng sau lần sửa mã cuối

- **Backend & Frontend Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`, exit `0`):**
  - Backend pytest: **312 passed, 0 failed, 0 skipped, 3 warnings** trong `421.89s` (trong đó bộ chuyên đề `tests/inventory`, `tests/analytics/test_dash_47_*`, `tests/products`, `tests/recommendations`, `tests/organization`: **43 passed, 0 failed**).
  - Web unit tests: **90 passed, 0 failed, 0 skipped**.
  - ESLint (`npm run lint`): **0 lỗi, 0 cảnh báo**.
  - TypeScript (`npm run typecheck`): **0 lỗi**.
  - Next.js production build (`npm run build`): **27 routes** biên dịch thành công (gồm `/inventory`).
- **Playwright Chrome cô lập (`18/18 checks PASS`, `docs/orchestration/evidence/stock_28/qa_summary.json`):**
  - Xác minh trực tiếp quy trình Mở sổ đầu kỳ (`42` đơn vị, `5` đơn vị `UNKNOWN`, không trừ lùi bán hàng lịch sử), Drawer chi tiết số dư (`Khớp phương trình sổ`), tạo & xuất chuyển kho `IN_TRANSIT` (`34` khả dụng / `8` đang chuyển / `42` sở hữu), đồng bộ tức thì lên `/dashboard` khối `D18` (`34/8/42`, `0` LLM call) & `D10` + `/decisions` (`Đang chuyển đến: 8`), nhận hàng kèm xử lý hao hụt đường đi `PNK-...`, kiểm kê + xuất hủy + đảo bút toán trên `Sổ cái nhập xuất`, đồng bộ sang `/products?tab=inventory`, `viewer` chỉ đọc, `SCOPED` bị chặn `403` chéo kho, `0px` tràn ngang qua cả 6 viewport (`1920x1080`, `1440x900`, `1280x720`, `768x1024`, `720x900`, `375x812`), `0` console/page/HTTP 5xx và `single_source_match = true` (`6` ảnh chụp tại `docs/orchestration/evidence/stock_28/` đã kiểm tra trực quan).
- **CSDL chuẩn & Runtime trực tiếp:**
  - `alembic_version = "20261126_0026"`, `0` schema thử nghiệm còn sót (`leftover_app_test_schemas = 0`, `leftover_test_db_schemas = 0`).
  - `student_retail_v2_1`: `stock_cutover_runs.status = 'APPLIED'`, `reconcile_status = 'RECONCILED_OK'`, `historical_sales_deducted = false`, `opening_cost_status = 'UNVERIFIED_OPENING_COST'`, `360` dòng `stock_balances` có tổng `on_hand_quantity = 4.039` khớp 1:1 `inventory_items = 4.039` (`equation_mismatches = 0`), giữ nguyên `41.136` đơn `sales_orders` và `1` `admin` hoạt động.
  - `default_retail`: `360` dòng `stock_balances` tổng `8.537` khớp `inventory_items = 8.537`.
  - Nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 tệp Gold/model bảo vệ.
  - Backend `:8000` (`/health` `200`, `/openapi.json` `200` — `233` paths / `262` operations), Web `:3000` (`/login` `200`, `/inventory` `200`, `/dashboard` `200`) và tiến trình `9router` cổng `:20128` hoạt động bình thường.

---

## 4. Giới hạn trung thực & Bước tiếp theo

- Dữ liệu hiện tại thuộc nguồn `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`), chưa kết nối dữ liệu doanh nghiệp thật (`REAL_DATA`), chưa mở mobile app (`MOBILE-54`), và chưa xác nhận GitHub Actions CI live.
- Giá vốn mở sổ được giữ trống (`UNVERIFIED_OPENING_COST`), chỉ số vòng quay tồn kho (`AWAITING_VERIFIED_COST_AND_SALES_LEDGER`) và nghiệp vụ nhập hàng từ nhà cung cấp/đơn mua hàng PO (`DEFERRED_TO_PURCHASE_29`) chờ các bước Đợt G kế tiếp để bảo đảm không bịa số liệu tài chính/nhập hàng.
- **Bước tiếp theo đủ điều kiện triển khai:** **Prompt 27 — `PURCHASE-29`: Nhà cung cấp, mua và nhận hàng** (`docs/orchestration/prompts/v4/27-PURCHASE-29-suppliers-and-receipts.md`).
