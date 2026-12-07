# Tiến Độ Triển Khai — `FINANCE-31`: Trả hàng, giá vốn và lợi nhuận

> **Thứ tự v4:** `29 / 45` (Đợt G — Vòng nghiệp vụ cung ứng)  
> **Trạng thái hiện tại:** `READY_FOR_REVIEW` *(Hoàn thành đầy đủ M0–M6; chưa tự `USER_APPROVED`)*

---

## Nhật Ký Theo Mốc (`M0–M6`)

### M0 — Kiểm tra Baseline, Prerequisite & Khóa An Toàn
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Xác minh bằng mã nguồn, migration (`0027`, `0028`), OpenAPI (`258` paths / `293` operations) và kiểm thử thực tế của cả 2 phụ thuộc bắt buộc (`PURCHASE-29` và `SALES-30`).
  - Xác nhận nguyên vẹn CSDL chuẩn `retail_decision_ai`, `student_retail_v2_1` (`360` balances tổng `4.039 == 4.039`, `41.136` `sales_orders`), `default_retail` (`8.537 == 8.537`), `4/4` SHA-256 tệp Gold/model và tiến trình `9router` (`http://localhost:20128/`).

### M1 — Mô Hình Nghiệp Vụ Trả Hàng, Đảo Giá Vốn Lịch Sử & Báo Cáo Lợi Nhuận Gộp
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Chốt migration PostgreSQL `20261126_0029` với `3` bảng chuẩn hóa 3NF (`sale_line_cost_snapshots`, `sales_customer_returns`, `sales_customer_return_lines`) giữ nguyên cấu trúc cột các bảng lịch sử để tương thích 100% kiểm thử downgrade, đồng thời mở rộng `stock_ledger_entries` (`CUSTOMER_RETURN_RESTOCK`, `CUSTOMER_RETURN_DAMAGED_IN`, `CUSTOMER_RETURN_DAMAGE_WRITEOFF`, `CUSTOMER_RETURN`) và `operational_sale_events` (`CUSTOMER_RETURN_POSTED`).
  - Chốt quy tắc không trả vượt / không hoàn tiền vượt bằng phương pháp làm tròn lũy kế `VND_INTEGER_HALF_UP` khớp từng đồng `1 VND`, đảo đúng giá vốn lịch sử tại thời điểm xuất bán (không để giá nhập hiện tại sửa ngược lợi nhuận quá khứ), giữ nguyên `NULL` (không gán `0 VND`) cho các dòng thiếu giá vốn xác thực, và phân tách tường minh **lợi nhuận gộp vận hành** với lợi nhuận ròng/chuẩn kế toán doanh nghiệp.
  - Ghi nhận đầy đủ giả định nghiệp vụ tại [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md) mục `§3.11`.

### M2 — Backend Schema, Migration `20261126_0029`, Finance Service & Pytest
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Triển khai module `app/modules/finance/` (`models.py`, `schemas.py`, `service.py`, `router.py`, `7` paths / `8` operations dưới `/api/v1/finance/*`) gắn vào `app/main.py` (`265` paths / `301` operations).
  - Tích hợp khóa chụp giá vốn xuất bán (`SaleLineCostSnapshot`) trong `confirm_operational_sale`, mở khóa động + tự động quét quy tắc `RETURN_SPIKE_ALERT` trong `alerts/service.py`, và cấp `profit_overview` trực tiếp cho khối `D18` (`/api/v1/inventory/overview-summary`).
  - Vượt qua toàn bộ kiểm thử tích hợp PostgreSQL & nâng/hạ cấp Alembic `20261126_0029 <-> 20261126_0028` (`tests/finance/test_finance_31_returns_costing_and_gross_profit.py` và `tests/auth/test_auth_contract_and_guards.py`).

### M3 — Frontend `/finance`, Luồng Trả Hàng Trên `/sales` & BFF
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Cập nhật allowlist BFF (`bff.ts`, `redirect.ts`), thêm kiểu dữ liệu `types/finance.ts`, hàm client tại `lib/api/client.ts`, mục điều hướng `/finance` (`nav-items.ts`), và xây dựng màn hình `/finance` (`finance-view.tsx`, `customer-return-drawer.tsx`, `finance-helpers.ts`) sử dụng `@container min-w-0`.
  - Liên kết nút `"Lập phiếu trả hàng"` từ chi tiết đơn bán vận hành (`operational-sale-drawer.tsx`) sang `/finance?tab=returns&sale_id=...`.

### M4 — Tích hợp Khối `D18` Tổng Quan (`/dashboard`), Sổ Kho (`/inventory`) & Cảnh Báo (`RETURN_SPIKE_ALERT`)
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Nâng cấp `InventoryOperationsCard` (`D18`) trên `/dashboard` và `dashboard-snapshot-modal.tsx` hiển thị doanh thu thuần sau trả, lợi nhuận gộp vận hành, tỷ lệ trả hàng và độ phủ giá vốn kèm liên kết khoan sâu sang `/finance` (`0` lượt gọi AI thụ động).
  - Cập nhật `inventory-helpers.ts`, `inventory-view.tsx`, `inventory-balance-drawer.tsx` hiển thị đầy đủ 3 loại bút toán trả hàng (`CUSTOMER_RETURN_RESTOCK`, `CUSTOMER_RETURN_DAMAGED_IN`, `CUSTOMER_RETURN_DAMAGE_WRITEOFF`) và liên kết phiếu trả hàng.

### M5 — Quality Gate & Kiểm thử Trình Duyệt Thực Tế
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Sửa lỗi phụ thuộc `onClose` trong `CustomerReturnDrawer` và tinh chỉnh font chữ cho các ô nhãn tiếng Việt khi chưa có phiếu nhập.
  - Chạy `.\scripts\check.ps1 -EnvFile .env.auth.local` sau lần sửa mã cuối cùng: **320 pytest (0 fail, 0 skip, `498,71s`), 98 Web unit tests, ESLint 0 lỗi/0 cảnh báo, TypeScript 0 lỗi, `next build` 29 routes**.
  - Chạy kiểm thử trình duyệt Chrome cô lập (`18069`/`13069`): **23/23 checks `PASSED`**, `0px` tràn ngang qua cả 6 viewport (`1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x1024`, `375x812`) & zoom `200%`, `0` lỗi console/page/HTTP 5xx, `0` lượt LLM thụ động, kiểm tra trực quan đủ `6` ảnh tại `docs/orchestration/evidence/finance_31/`.

### M6 — Nâng cấp CSDL Chuẩn, Runtime & Bàn giao
- **Trạng thái:** `DONE`
- **Đã thực hiện:**
  - Nâng cấp CSDL chuẩn `retail_decision_ai` lên revision `20261126_0029`, xác minh toàn vẹn dữ liệu (`student_retail_v2_1`: `360` balances tổng `4.039 == 4.039`, `41.136` `sales_orders`, `0` dòng thử nghiệm; `default_retail`: `8.537 == 8.537`; `1` `admin`; `0` schema tạm còn sót; `4/4` SHA-256 nguyên vẹn), khởi chạy lại dịch vụ chuẩn trên `127.0.0.1:8000` & `http://127.0.0.1:3000` (`200 OK`, `265` paths / `301` operations) và giữ nguyên `9router` (`:20128`).
  - Hoàn tất [Handover FINANCE-31](../handovers/FINANCE-31.md), [FINANCE-31_RESULTS.json](../evidence/FINANCE-31_RESULTS.json), `ADR-039` trong `DECISIONS.md`, mục `§20` trong `ARCHITECTURE.md` và cập nhật bảng điều phối v4.
