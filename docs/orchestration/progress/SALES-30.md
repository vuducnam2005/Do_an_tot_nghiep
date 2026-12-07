# Tiến Độ Triển Khai — `SALES-30`: Đơn bán mới và xuất kho

> **Thứ tự v4:** `28 / 45` (Đợt G — Vòng nghiệp vụ cung ứng)  
> **Trạng thái hiện tại:** `READY_FOR_REVIEW` *(Hoàn thành đầy đủ M0–M6; chưa `USER_APPROVED`, chưa `git commit`/`git push`)*

---

## Nhật Ký Theo Mốc (`M0–M6`)

### M0 — Kiểm tra Baseline, Prerequisite & Khóa An Toàn
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Xác minh bằng mã nguồn, hợp đồng API và kết quả kiểm thử của cả 3 điều kiện tiên quyết (`PRODUCT-57`, `STOCK-28`, `PURCHASE-29`).
  - Xác nhận toàn vẹn `4/4` mã băm SHA-256 của Gold manifests và ML active models; giữ nguyên `9router` (`http://localhost:20128/`) và CSDL chuẩn trong suốt quá trình kiểm thử.

### M1 — Mô Hình Nghiệp Vụ, Chính Sách Chiết Khấu/Thuế/Làm Tròn & Hợp Đồng API
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Chốt migration `20261126_0028` với `3` bảng đơn bán vận hành (`operational_sale_orders`, `operational_sale_lines`, `operational_sale_events`) liên kết 1:1 qua khóa ngoại duy nhất `linked_sales_order_id` & `linked_import_batch_id` (tương thích 100% với mọi kiểm thử downgrade lịch sử `0006` / `0025`), mở rộng `stock_ledger_entries` (`SALE_ISSUE`, `OPERATIONAL_SALE`).
  - Ghi nhận đầy đủ giả định tại [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md) mục `§3.10`.

### M2 — Backend Schema, Migration `20261126_0028`, Operational Sales Service & Pytest
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Triển khai đầy đủ `operational_schemas.py`, `operational_service.py`, mở rộng `sales/{models,schemas,repository,router,worker}.py`, `inventory/{models,schemas}.py`, `data_pipeline/validation/rules.py`, `auth/schemas.py` (`sales:operate`), `core/errors.py`.
  - Bổ sung kiểm thử `tests/sales/test_sales_30_operational_sales_and_stock_issue.py` và mở rộng `tests/auth/test_auth_contract_and_guards.py`: PASS 100% (bao gồm roundtrip `0028 <-> 0027`, tranh chấp xuất kho đồng thời 2 luồng `[200, 409]`, bất biến đơn `CONFIRMED`, tách biệt nhập CSV lịch sử và đồng bộ Overview + tăng trưởng `METRIC-41` không lệch scope).

### M3 — Frontend `/sales` (Đơn bán mới, In hóa đơn, Tách lịch sử nhập) & BFF
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Cập nhật allowlist BFF `apps/web/src/lib/auth/bff.ts`, hợp đồng kiểu `types/sales.ts` & `types/inventory.ts`, client `lib/api/client.ts` và helper `sales-helpers.ts`.
  - Xây dựng `sales-operational-panel.tsx`, `operational-sale-drawer.tsx`, `operational-sale-receipt-modal.tsx` (`window.print()`), nâng cấp `sales-view.tsx`, `sales-orders-panel.tsx`, `order-detail-drawer.tsx`, `sales-import-history-panel.tsx`.

### M4 — Tích hợp Tổng quan (`/dashboard`), Sổ kho (`/inventory`) & Đối soát Gold Snapshot
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Bổ sung nhãn/bộ lọc `SALE_ISSUE` (`Xuất bán hàng`) và liên kết `Xem hóa đơn` từ `inventory-balance-drawer.tsx` / `inventory-view.tsx` sang `/sales?tab=operational&sale_id=...`.
  - Đảm bảo `npm run test:unit` (`95/95` PASS), `npm run lint` (0 lỗi), `npm run typecheck` (0 lỗi) và `npm run build` (`28/28` routes thành công).

### M5 — Quality Gate & Kiểm thử Trình Duyệt Thực Tế
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Chạy kiểm thử E2E trình duyệt Chrome cô lập (`18068`/`13068`, `SalesImportWorker` bật thật): đạt **23/23 checks `PASSED`** (`0px` tràn ngang trên `1920/1440/1280/768/720/375` & thu phóng `200%`, `0` console/page/HTTP 5xx, `0` lượt gọi AI trả phí khi tải `/dashboard`, `equation_all_balanced = true`, `single_source_match = true`, `6` ảnh chụp tại `docs/orchestration/evidence/sales_30/` đã kiểm tra trực quan).
  - Chạy cổng kiểm định toàn kho `.\scripts\check.ps1 -EnvFile .env.auth.local` sau lần sửa mã cuối: **317 pytest passed (0 failed, 0 skipped, 3 warnings, `498.83s`)**, **95 Web unit tests passed**, ESLint `0`, TypeScript `0`, `next build` `28/28` routes thành công (exit `0`).

### M6 — Nâng cấp CSDL Chuẩn, Runtime & Bàn giao
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Nâng cấp CSDL chuẩn `retail_decision_ai` lên `20261126_0028`, xác minh nguyên vẹn `student_retail_v2_1` (`360` balances tổng `4.039 == 4.039`, `41.136` `sales_orders`, `0` `operational_sale_orders`), `default_retail` (`360` balances tổng `8.537 == 8.537`), `1` `admin`, `0` schema thử nghiệm còn sót và `4/4` SHA-256 tệp Gold/model.
  - Khởi động lại và xác minh runtime trực tiếp `:8000` (`258` paths / `293` operations), `:3000` (`/login`, `/sales`, `/inventory`, `/purchasing`, `/dashboard`) và bảo toàn `:20128` (`9router`).
  - Hoàn thiện `ADR-038`, `ARCHITECTURE.md` §19, tài liệu điều phối, [Handover SALES-30](../handovers/SALES-30.md) và [Evidence JSON](../evidence/SALES-30_RESULTS.json).
