# Handover — `SALES-30`: Đơn bán mới và xuất kho

- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit`/`git push`)*
- **Ngày hoàn tất:** 2026-11-26
- **Thứ tự v4:** `28 / 45` (**Đợt G — Vòng nghiệp vụ cung ứng**)
- **Mã tính năng (`PROMPT_BACKLOG_V4.json`):** `F5-01`, `F5-02`, `F5-04`
- **Tài liệu liên quan:** [ADR-038](../../DECISIONS.md), [ARCHITECTURE.md](../../ARCHITECTURE.md), [PROJECT_STATUS.md](../../PROJECT_STATUS.md), [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md), [Tiến độ SALES-30](../progress/SALES-30.md), [Evidence JSON](../evidence/SALES-30_RESULTS.json)

---

## 1. Tóm tắt kiến trúc & bất biến nghiệp vụ đã triển khai

1. **Migration PostgreSQL `20261126_0028` & Chuẩn Hóa 3NF Tương Thích Lịch Sử (`services/api/app/modules/sales/`):**
   - Triển khai `3` bảng vận hành đơn bán mới trong PostgreSQL (`operational_sale_orders`, `operational_sale_lines`, `operational_sale_events`) và mở rộng `stock_ledger_entries` (`movement_type = 'SALE_ISSUE'`, `reference_doc_type = 'OPERATIONAL_SALE'`) kèm ràng buộc `CheckConstraint` ở tầng CSDL và partial unique indexes cho `create_idempotency_key` & `confirm_idempotency_key`.
   - Liên kết 1:1 giữa đơn bán vận hành đã chốt với `SalesOrder` phân tích và lô xuất bản nội bộ qua hai khóa ngoại duy nhất `linked_sales_order_id` & `linked_import_batch_id` (kèm `.correlate(...)` tường minh trên truy vấn con `EXISTS` trong `sales/repository.py`), giữ nguyên 100% cấu trúc cột của `sales_orders`/`sales_import_batches` để tương thích tuyệt đối với mọi kiểm thử downgrade lịch sử (`20261123_0006`, `20261126_0025`).
   - Bổ sung quyền `sales:operate` cho vai trò `admin` và `manager` (`analyst` chỉ đọc qua `sales:view`, `viewer` bị chặn `403`) và thực thi nghiêm ngặt `ORG-45` `UserLocationScope` (`403` khi truy cập/lập đơn ở cửa hàng ngoài phạm vi).

2. **Vòng Đời Đơn Bán (`HDB-...`), Chụp Bất Biến Bảng Giá & Thu Tiền Thủ Công:**
   - Chu trình `DRAFT -> CONFIRMED | CANCELLED`: bản nháp `DRAFT` cho phép chỉnh sửa/hủy và **tuyệt đối chưa trừ tồn kho vật lý**.
   - Chụp bất biến tại thời điểm lập đơn: cửa hàng (`OrgLocation`), sản phẩm (`Product`), biến thể (`ProductVariant`, `unit_conversion_factor_snapshot`, đơn vị bán vs đơn vị tồn cơ sở) và nguồn giá hiệu lực qua `resolve_effective_price` (`LOCATION_PRICE_LIST | CHANNEL_PRICE_LIST | GLOBAL_PRICE_LIST | VARIANT_CATALOG_PRICE | BASE_CATALOG_PRICE | MANUAL_OVERRIDE`).
   - Phương thức thu tiền thủ công (`CASH_MANUAL` có tính tiền thừa trả khách, `BANK_TRANSFER_MANUAL`, `CARD_POS_MANUAL`, `EWALLET_MANUAL`; trạng thái `UNPAID_MANUAL | PAID_MANUAL`) khóa cứng `payment_execution_mode = 'MANUAL_RECORD_ONLY_NO_LIVE_BANK'` (không gọi giao dịch ngân hàng trực tuyến).

3. **Xuất Kho Nguyên Tử `SALE_ISSUE`, Bất Biến Đơn Đã Chốt, Hóa Đơn In & Tách Biệt Nhập CSV Lịch Sử:**
   - Xác nhận đơn (`POST /api/v1/sales/operational-orders/{sale_id}/confirm`) khóa dòng `OperationalSaleOrder` và `StockBalance` theo thứ tự tăng dần `(location_id, product_id)` (`SELECT ... FOR UPDATE`), kiểm tra `sellable_quantity >= issued_base_qty` (`409 INSUFFICIENT_STOCK` rollback toàn bộ nếu thiếu), ghi nguyên tử `StockLedgerEntry(SALE_ISSUE)` + cập nhật `StockBalance` (chỉ gán `VERIFIED_WEIGHTED_AVG` khi `opening_quantity == 0` và `verified_costed_quantity >= on_hand_quantity`, ngược lại giữ `PARTIAL_OPENING_UNVERIFIED` / `UNVERIFIED_OPENING_ONLY` không bịa giá vốn mở sổ) + đồng bộ `1:1` sang `InventoryLocationStock` & `InventoryItem` + tạo `SalesOrder` + xếp hàng `SalesImportJob(job_type='PUBLISH_ONLY')` đánh thức `SalesImportWorker`.
   - Đơn `CONFIRMED` hoàn toàn bất biến (`409 OPERATIONAL_SALE_IMMUTABLE` khi sửa, hủy hoặc gọi xác nhận lại với khóa khác; gửi lặp đúng `confirm_idempotency_key` trả `200 OK` `idempotent_replay = True` không trừ kho lần hai).
   - Lịch sử nhập tệp CSV/Excel (`GET /api/v1/sales/imports`) tách biệt hoàn toàn với lô xuất bản nội bộ của đơn bán mới và **tuyệt đối không tự động xuất lại tồn kho**.
   - Hỗ trợ xem trước và in hóa đơn bán lẻ tiếng Việt (`GET /api/v1/sales/operational-orders/{sale_id}/receipt` + `OperationalSaleReceiptModal` `window.print()`).

4. **Chính Sách Chiết Khấu, Thuế GTGT, Làm Tròn Đồng Nguyên & Đồng Bộ Tổng Quan Không Lệch Phạm Vi:**
   - Toàn bộ phép tính tiền tệ dùng `Decimal` theo chính sách `VND_INTEGER_HALF_UP` tới `1 VND` (chặn `float`/`bool` ở schema): tính chiết khấu dòng trước, phân bổ chiết khấu toàn đơn theo tỷ lệ doanh thu sau chiết khấu dòng và bù phần dư vào dòng dương cuối cùng (`SUM(allocated_order_discount) == order_discount_amount`); ghi nhận `net_revenue_amount` trước thuế vào `SalesOrder` & Gold snapshot (mở rộng `rules.py` & `worker.py` bảo toàn `line_revenue` chính xác `1 VND`), tách riêng `tax_amount` (`TAX_EXEMPT_OR_EXCLUDED | VAT_EXCLUSIVE` `0..20%`, `grand_total_amount = net_revenue_amount + tax_amount`).
   - Hỗ trợ khách lẻ ẩn danh (`ANONYMOUS` -> `Khách lẻ tại quầy`) và mã tham chiếu khách hàng/chiến dịch ngoài (`external_customer_ref`, `external_campaign_code`) chuẩn bị sẵn sàng cho `CUSTOMER-38` / `MARKETING-62` mà không tạo module rỗng.
   - Tự động bảo đảm `OrgChannelLocationMapping` `VERIFIED` cho cửa hàng xuất bán (không chiếm dụng kênh lịch sử chưa ánh xạ) để sau khi xuất bản Gold snapshot, `/dashboard` Overview, `/analytics`, `/org/branch-performance` và tăng trưởng so kỳ `METRIC-41` cập nhật đồng nhất không lệch phạm vi (`0` lượt gọi LLM thụ động, giữ nguyên `VALID_DASHBOARD_WIDGET_IDS = 14` & `7` công cụ AI).

---

## 2. Danh sách tệp chính đã tạo/cập nhật

- **Backend & DB:**
  - `services/api/migrations/versions/20261126_0028_create_operational_sales_and_stock_issue_tables.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/modules/auth/schemas.py`
  - `services/api/app/modules/inventory/models.py`
  - `services/api/app/modules/inventory/schemas.py`
  - `services/api/app/data_pipeline/validation/rules.py`
  - `services/api/app/modules/sales/models.py`
  - `services/api/app/modules/sales/schemas.py`
  - `services/api/app/modules/sales/operational_schemas.py`
  - `services/api/app/modules/sales/operational_service.py`
  - `services/api/app/modules/sales/repository.py`
  - `services/api/app/modules/sales/worker.py`
  - `services/api/app/modules/sales/router.py`
  - `services/api/tests/sales/test_sales_30_operational_sales_and_stock_issue.py`
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
- **Frontend Web & Unit Tests:**
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/types/sales.ts`
  - `apps/web/src/types/inventory.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/app/sales/page.tsx`
  - `apps/web/src/components/sales/sales-helpers.ts`
  - `apps/web/src/components/sales/sales-view.tsx`
  - `apps/web/src/components/sales/sales-operational-panel.tsx`
  - `apps/web/src/components/sales/operational-sale-drawer.tsx`
  - `apps/web/src/components/sales/operational-sale-receipt-modal.tsx`
  - `apps/web/src/components/sales/sales-orders-panel.tsx`
  - `apps/web/src/components/sales/order-detail-drawer.tsx`
  - `apps/web/src/components/sales/sales-import-history-panel.tsx`
  - `apps/web/src/components/inventory/inventory-helpers.ts`
  - `apps/web/src/components/inventory/inventory-view.tsx`
  - `apps/web/src/components/inventory/inventory-balance-drawer.tsx`
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/sales-helpers.test.mjs`
  - `apps/web/tests/unit/inventory-helpers.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`

---

## 3. Kết quả kiểm chứng sau lần sửa mã cuối

- **Backend & Frontend Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`, exit `0`):**
  - Backend pytest: **317 passed, 0 failed, 0 skipped, 3 warnings** trong `498.83s` (trong đó bộ chuyên đề `tests/sales`, `tests/inventory`, `tests/purchasing`, `tests/organization`, `tests/auth`, `tests/metrics`, `tests/test_data_pipeline.py`: **61 passed, 0 failed**).
  - Web unit tests: **95 passed, 0 failed, 0 skipped**.
  - ESLint (`npm run lint`): **0 lỗi, 0 cảnh báo**.
  - TypeScript (`npm run typecheck`): **0 lỗi**.
  - Next.js production build (`npm run build`): **28 routes** biên dịch thành công.
- **Playwright Chrome cô lập (`23/23 checks PASSED`, `docs/orchestration/evidence/sales_30/qa_summary.json`):**
  - Xác minh trực tiếp tạm tính bảng giá ưu đãi theo cửa hàng (`450.000 ₫`) + biến thể `Lốc 6 gói` + chiết khấu dòng `5%` + chiết khấu toàn đơn `7.000 ₫` + thuế GTGT `8%` (`1.077.840 ₫`) + tiền thừa trả khách (`22.160 ₫`), lưu `DRAFT` không trừ tồn kho (`69` đơn vị), phím `Escape` đóng ngăn kéo, xác nhận xuất kho đồng bộ trực tiếp sang Gold (`Đã đồng bộ Tổng quan`), chặn sửa/hủy/xác nhận lại đơn đã chốt (`409 OPERATIONAL_SALE_IMMUTABLE`), hộp thoại in hóa đơn bán lẻ tiếng Việt, chặn thiếu tồn trên cả giao diện lẫn API (`409 INSUFFICIENT_STOCK`), nhập CSV lịch sử `ORD-3004` tách biệt không trừ tồn kho (`54 == 54`), sổ cái `SALE_ISSUE` kèm đơn giá vốn xác thực `30.000 ₫` và liên kết `Xem hóa đơn` trên `/inventory`, đồng bộ `/dashboard` Overview (`2.038.000 ₫`, `5` đơn, `28` sản lượng, `0` lượt gọi AI trả phí), `analyst` chỉ đọc (`403`), `viewer` bị chặn `403`, `SCOPED` Q1 bị chặn `403` trên đơn Q7, `0px` tràn ngang qua cả 6 viewport (`1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x1024`, `375x812`) & thu phóng `200%`, `0` console/page/HTTP 5xx, `equation_all_balanced = true`, `single_source_match = true` (`6` ảnh chụp tại `docs/orchestration/evidence/sales_30/` đã kiểm tra trực quan).
- **CSDL chuẩn & Runtime trực tiếp:**
  - `alembic_version = "20261126_0028"`, đủ `3` bảng đơn bán vận hành + `10` bảng mua hàng + `12` bảng sổ kho, `0` schema thử nghiệm còn sót (`leftover_app_test_schemas = 0`, `leftover_test_db_schemas = 0`).
  - `student_retail_v2_1`: `stock_cutover_runs.status = 'APPLIED'`, `reconcile_status = 'RECONCILED_OK'`, `historical_sales_deducted = false`, `opening_cost_status = 'UNVERIFIED_OPENING_COST'`, `360` dòng `stock_balances` tổng `on_hand_quantity = 4.039` khớp 1:1 `inventory_items = 4.039` (`equation_mismatches = 0`), giữ nguyên `41.136` đơn `sales_orders`, `0` `operational_sale_orders` thử nghiệm và `1` `admin` hoạt động.
  - `default_retail`: `360` dòng `stock_balances` tổng `8.537` khớp `inventory_items = 8.537`.
  - Nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 tệp Gold/model bảo vệ.
  - Backend `:8000` (`/health` `200`, `/openapi.json` `200` — `258` paths / `293` operations), Web `:3000` (`/login` `200`, `/sales` `200`, `/inventory` `200`, `/purchasing` `200`, `/dashboard` `200`) và tiến trình `9router` cổng `:20128` hoạt động bình thường.

---

## 4. Giới hạn trung thực & Bước tiếp theo

- Dữ liệu hiện tại thuộc nguồn `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`), chưa kết nối dữ liệu doanh nghiệp thật (`REAL_DATA`), chưa mở mobile app (`MOBILE-54`), và chưa xác nhận GitHub Actions CI live (`NOT_RUN`).
- Các giao dịch thu tiền được ghi nhận thủ công tại quầy (`MANUAL_RECORD_ONLY_NO_LIVE_BANK`, không kết nối ngân hàng/cổng thanh toán trực tuyến); hoàn trả hàng khách gắn dòng đơn bán gốc, đảo giá vốn lịch sử, tính giá vốn hàng bán (`COGS`) và lợi nhuận gộp (`FINANCE-31`) cùng đề xuất bổ sung hàng (`REPLENISH-34`) thuộc các bước kế tiếp của Đợt G.
- **Bước tiếp theo đủ điều kiện triển khai:** **Prompt 29 — `FINANCE-31`: Trả hàng, giá vốn và lợi nhuận** (`docs/orchestration/prompts/v4/29-FINANCE-31-returns-and-costing.md`).
