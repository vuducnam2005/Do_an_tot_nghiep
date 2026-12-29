# SIÊU PROMPT — HỆ THỐNG NHẬP HÀNG & CHI TIỀN NHẬP KHO CHUẨN LOGIC TÀI CHÍNH · MINH BẠCH GIÁ NHẬP – GIÁ BÁN CHO ADMIN & QUẢN LÝ CƠ SỞ · KẾT NỐI KHÉP KÍN VỚI HỖ TRỢ QUYẾT ĐỊNH

<context>
Bạn là Principal ERP Retail Architect & Full-Stack Engineer (Python FastAPI + SQLAlchemy 2.0/Alembic + PostgreSQL + Next.js App Router + TypeScript strict) triển khai nâng cấp phân hệ **Nhập hàng, Quản lý Giá nhập – Giá bán & Dòng tiền Chi nhập kho** cho nền tảng **Bán Lẻ Thông Minh (`Retail Decision AI`)** tại `D:\luufilecode\DoAnTotNghiep`.

Mục tiêu cốt lõi của nhiệm vụ này là xây dựng một cơ chế **Nhập hàng – Tính giá vốn – Trừ tiền chi thực tế – Hiển thị Giá nhập & Giá bán** thật **logic, chuẩn mực kế toán bán lẻ, dễ hiểu ngay từ cái nhìn đầu tiên và có giao diện cực đẹp** dành cho **Chủ doanh nghiệp (`admin`)** và **Quản lý các cơ sở (`manager` / `branch_manager`)**.
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng & quy tắc hệ thống (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` (`server-pc`).
   - **TUYỆT ĐỐI KHÔNG** `git push` / `git push --force`. Nếu deploy lên `server-pc`, bắt buộc sao lưu PostgreSQL trước khi chạy `alembic upgrade head`.
   - Giao diện 100% tiếng Việt đúng chính tả, thẩm mỹ **Enterprise SaaS Dashboard** (`DESIGN.md` — sáng sủa, tương phản cao, chỉ tập trung vào Key Data thông thoáng, không rườm rà); **cấm tuyệt đối** mọi nhãn `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`.
2. **Kỷ Luật Logic Tài Chính Bất Khả Xâm Phạm (Tách Bạch "Lãi Gộp Bán Hàng" & "Dòng Tiền Chi Nhập Hàng"):**
   - **KHÔNG BAO GIỜ** lấy tổng tiền vừa nhập kho trừ thẳng vào `Doanh thu thuần` hay `Lãi gộp` của ngày hôm đó (vì hàng vừa nhập về kho là Tài sản tồn kho; chỉ khi bán từng đơn vị hàng cho khách mới trừ `Giá vốn bình quân gia quyền WAC` để tính `Lãi gộp = Doanh thu thuần − Giá vốn hàng đã bán`).
   - **KHI NHẬP HÀNG VÀ THANH TOÁN CHO NHÀ CUNG CẤP → TRỪ TIỀN NGAY LẬP TỨC VÀO "SỔ CHI NHẬP HÀNG & DÒNG TIỀN THUẦN (`Dòng tiền thuần = Tiền thực thu bán hàng − Tiền thực chi nhập hàng`)"!**
   - Mọi phép tính tiền tệ VND bắt buộc dùng `Decimal` (`ROUND_HALF_UP`), tuyệt đối không dùng `float` gây sai số làm tròn.
3. **Phân Quyền RBAC Chặt Chẽ Về Giá Nhập (`Giá vốn`):**
   - **Admin toàn chuỗi (`admin`)** và **Quản lý cơ sở (`manager`, `branch_manager` có quyền `finance:view_cost`)** được xem đầy đủ **`Giá nhập`**, **`Giá bán`**, **`Lãi gộp / đơn vị (% biên lãi)`**, lập phiếu nhập hàng và xem dòng tiền thu – chi trong phạm vi được phân quyền (Admin thấy toàn chuỗi + Kho tổng + mọi cơ sở; Quản lý cơ sở nào chỉ thấy và chỉ được nhập hàng/chi tiền cho đúng cơ sở mình phụ trách!).
   - **Nhân viên bán hàng không có quyền `finance:view_cost` (`branch_staff`, `viewer`) và toàn bộ khách hàng ngoài Storefront (`shop.ducnamdev.site`)** bị ẩn tuyệt đối `100%` giá nhập, biên lãi và chi phí nhập hàng từ tầng Backend API!
</strict_rules>

---

<architectural_blueprint>

## HẠNG MỤC 1 — CHUẨN HÓA LOGIC GIÁ NHẬP & GIÁ BÁN TOÀN HỆ THỐNG (100% HỢP LÝ, KHÔNG CÓ SẢN PHẨM THIẾU GIÁ VỐN HOẶC GIÁ VỐN VÔ LÝ)

1. **Rà soát & Đồng bộ Giá Nhập (`Giá vốn`) Hợp Lý So Với Giá Bán Trên Toàn Danh Mục:**
   - Xây dựng hàm/script đồng bộ an toàn & idempotent (`services/api/scripts/ensure_logical_product_costs.py` + gọi tự động an toàn hoặc chạy khi nâng cấp) kiểm tra toàn bộ sản phẩm `ACTIVE` trong namespace hiện hành:
     - Với bất kỳ sản phẩm nào đang thiếu giá vốn xác thực (`MISSING_COST` / `cost_price IS NULL` / chưa có `StockCostDeclaration` hoặc chưa có `SupplierProductTerm`) hoặc có dữ liệu giá nhập mẫu cũ bị lệch vô lý (`cost_price <= 0` hoặc `cost_price >= selling_price`):
       - Thiết lập giá nhập chuẩn hợp lý dựa trên `selling_price` theo đúng tỷ lệ biên lợi nhuận bán lẻ thực tế từng nhóm ngành hàng:
         - *Lương thực, Gạo, Dầu ăn, Gia vị, Sữa & Đồ uống:* `Giá nhập ≈ 75% – 82% Giá bán` (Biên lãi gộp `18% – 25%`).
         - *Thực phẩm tươi, Đồ đông lạnh, Bánh kẹo, Ăn sáng:* `Giá nhập ≈ 70% – 77% Giá bán` (Biên lãi gộp `23% – 30%`).
         - *Chăm sóc cá nhân, Răng miệng, Gội xả, Vệ sinh nhà cửa, Mẹ & Bé, Thú cưng:* `Giá nhập ≈ 64% – 73% Giá bán` (Biên lãi gộp `27% – 36%`).
       - Làm tròn giá nhập đẹp theo mệnh giá tiền Việt (`100 ₫` hoặc `500 ₫`), đảm bảo `0 < cost_price < selling_price`, ghi nhận đúng chuẩn qua cơ chế khai báo giá vốn xác thực / giá hợp đồng nhà cung cấp (`SupplierProductTerm.contract_unit_price`) và đồng bộ `Product.cost_price` để:
         1. `100%` sản phẩm trên trang **Sản phẩm & Tồn kho** đều hiển thị cặp **`Giá nhập`** – **`Giá bán`** – **`Lãi/ĐV (%)`** cực kỳ logic, chân thực!
         2. Khi Admin hoặc Quản lý cơ sở chọn bất kỳ sản phẩm nào để nhập hàng, ô **`Đơn giá nhập`** tự động điền sẵn ngay mức giá nhập chuẩn của sản phẩm đó!
2. **Rào Chắn Kiểm Soát Logic Giá Nhập – Giá Bán Thời Gian Thực:**
   - Khi nhập hàng hoặc chỉnh sửa giá sản phẩm:
     - Hệ thống tính trực tiếp trên từng dòng: `Lãi dự kiến / đơn vị = Giá bán hiện tại − Giá nhập mới` và `% Biên lãi = (Giá bán − Giá nhập) / Giá bán × 100%`.
     - Nếu `Giá nhập <= 0`: chặn lỗi `422` rõ ràng (*"Đơn giá nhập phải lớn hơn 0 ₫"*).
     - Nếu `Giá nhập >= Giá bán hiện tại` (bán dưới giá nhập!): hiển thị cảnh báo đỏ trực quan ngay trên dòng đó (*"Giá nhập đang cao hơn hoặc bằng giá bán hiện tại (32.000 ₫) — sẽ gây lỗ nếu không tăng giá bán!"*) và yêu cầu người dùng tích xác nhận chủ đích hoặc gợi ý cập nhật luôn **Giá bán mới hợp lý** ngay tại chỗ!

---

## HẠNG MỤC 2 — MIGRATION DATABASE & BACKEND SỔ CHI NHẬP HÀNG, CÔNG NỢ NHÀ CUNG CẤP & NHẬP KHO NHANH 1 BƯỚC

### 2.1. Migration Alembic An Toàn (`services/api/migrations/versions/`)
Kiểm tra `alembic heads` hiện tại (ví dụ `20270118_0076`) và tạo **1 migration additive & idempotent mới**:
1. **Mở rộng trạng thái thanh toán trên `purchase_orders` và `goods_receipts`:**
   - Gỡ bỏ 2 ràng buộc cũ khóa cứng `ck_purchase_orders_payment_untracked` và `ck_goods_receipts_payment_untracked` (`payment_settlement_status IN ('UNTRACKED_NO_AP_SCOPE')`), thay bằng ràng buộc mới cho phép:
     `payment_settlement_status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID', 'UNTRACKED_NO_AP_SCOPE')`.
   - Bổ sung trên `goods_receipts`:
     - `paid_amount_vnd`: `Numeric(18, 2)` `NOT NULL` `server_default='0'` (`CHECK (paid_amount_vnd >= 0)`).
     - `returned_credit_amount_vnd`: `Numeric(18, 2)` `NOT NULL` `server_default='0'` (`CHECK (returned_credit_amount_vnd >= 0)` — giảm trừ công nợ/hoàn tiền khi trả hàng lỗi lại cho Nhà cung cấp).
     - `payment_due_date`: `Date` `nullable=True`.
2. **Tạo bảng Sổ Chi Tiền Nhập Hàng `supplier_payment_disbursements` (Phiếu Chi Nhà Cung Cấp):**
   - `id`: `BigInteger` PK autoincrement.
   - `public_id`: `String(36)` unique `NOT NULL` (`spay_...`).
   - `source_namespace`: `String(64)` `NOT NULL`.
   - `disbursement_code`: `String(40)` `NOT NULL` (`PC-YYYYMMDD-XXXXXX`, unique theo `source_namespace`).
   - `supplier_id`: `BigInteger` `ForeignKey("suppliers.id", ondelete="RESTRICT")`, `NOT NULL`.
   - `goods_receipt_id`: `BigInteger` `ForeignKey("goods_receipts.id", ondelete="CASCADE")`, `nullable=True`.
   - `purchase_order_id`: `BigInteger` `ForeignKey("purchase_orders.id", ondelete="SET NULL")`, `nullable=True`.
   - `location_id`: `BigInteger` `ForeignKey("org_locations.id", ondelete="RESTRICT")`, `NOT NULL` (Kho tổng hoặc Cơ sở phát sinh khoản nhập hàng này — dùng để lọc dòng tiền chi theo từng cơ sở hoặc toàn chuỗi!).
   - `entry_type`: `String(24)` `NOT NULL` (`CHECK (entry_type IN ('DISBURSEMENT', 'VENDOR_REFUND'))`).
   - `payment_method`: `String(24)` `NOT NULL` (`CHECK (payment_method IN ('BANK_TRANSFER', 'CASH'))`).
   - `amount_vnd`: `Numeric(18, 2)` `NOT NULL` (`CHECK (amount_vnd > 0)`).
   - `reference_note`: `String(300)` `nullable=True`.
   - `paid_at`: `DateTime(timezone=True)` `NOT NULL`.
   - `recorded_by_user_id`: `BigInteger` `ForeignKey("auth_users.id", ondelete="RESTRICT")`, `NOT NULL`.
   - `idempotency_key`: `String(64)` `nullable=True`.
   - `created_at`: `DateTime(timezone=True)` `NOT NULL`.
   - Index trên `(source_namespace, paid_at)`, `(source_namespace, location_id, paid_at)` và `(goods_receipt_id)`.

### 2.2. Nghiệp Vụ Backend Chuẩn Xác & Nguyên Tử (`services/api/app/modules/purchasing/`)
1. **API Nhập Hàng & Chi Tiền Nhanh 1 Bước (`POST /api/v1/purchasing/quick-receipts`):**
   - Giúp Chủ doanh nghiệp & Quản lý cơ sở nhập hàng thực tế cực nhanh mà vẫn giữ chuẩn 100% dấu vết chứng từ sổ kho:
   - Trong **cùng 1 database transaction nguyên tử**:
     1. Kiểm tra phân quyền chi nhánh (`destination_location_id` phải thuộc quyền của `current_user`; Quản lý cơ sở chỉ được nhập vào đúng cơ sở mình quản lý).
     2. Tự động khởi tạo & duyệt `PurchaseOrder` + lập ngay `GoodsReceipt` (`PNM-...`) → cộng tồn kho thật vào `StockBalance` & `StockLedgerEntry`, tạo lô hạn dùng `InventoryLot` (`FEFO`), và tính lại **Giá vốn bình quân gia quyền (`WAC` / `PurchaseCostSnapshot`)** + cập nhật `Product.cost_price` (và tùy chọn cập nhật `selling_price` nếu Admin chọn điều chỉnh giá bán mới ngay khi giá nhập tăng!).
     3. **Xử lý Trừ Tiền Chi Thực Tế theo lựa chọn của người nhập:**
        - `settlement_mode == "PAY_FULL"` (*Thanh toán đủ ngay 100%*): Ghi ngay bản ghi `SupplierPaymentDisbursement` với `amount_vnd = total_actual_cost_amount`, đặt `paid_amount_vnd = total_actual_cost_amount`, `payment_settlement_status = "PAID"`. **Tiền chi bị trừ ngay lập tức!**
        - `settlement_mode == "PAY_PARTIAL"` (*Trả trước một phần `upfront_paid_vnd`*): Ghi `SupplierPaymentDisbursement` với đúng số tiền trả trước (`0 < upfront_paid_vnd < total_actual_cost_amount`), đặt `payment_settlement_status = "PARTIALLY_PAID"`, phần còn thiếu (`total_actual_cost_amount - upfront_paid_vnd`) tự động ghi nhận vào **Công nợ phải trả Nhà cung cấp**!
        - `settlement_mode == "CREDIT_PAY_LATER"` (*Nhập nợ trả sau*): `paid_amount_vnd = 0`, `payment_settlement_status = "UNPAID"`, toàn bộ giá trị nằm ở Công nợ phải trả.
     4. Hỗ trợ thanh toán cả trên luồng `post_goods_receipt` của Đơn mua hàng (PO) truyền thống!
2. **API Chi Trả Tiếp Công Nợ Nhà Cung Cấp (`POST /api/v1/purchasing/receipts/{grn_id}/payments`):**
   - Khi phiếu nhập đang ở trạng thái `UNPAID` hoặc `PARTIALLY_PAID`, bấm **`Chi trả nợ`** (trả hết hoặc trả một phần bằng Tiền mặt / Chuyển khoản) → khóa dòng `SELECT ... FOR UPDATE` chống trả lố số tiền còn nợ, ghi thêm `SupplierPaymentDisbursement` (trừ tiền vào ngày thực chi!) và tự động chuyển trạng thái phiếu sang `PARTIALLY_PAID` hoặc `PAID`.
3. **API Tổng Hợp Dòng Tiền Thu – Chi & Vốn Nhập Kho (`GET /api/v1/purchasing/cashflow-summary`):**
   - Nhận bộ lọc `start_date`, `end_date` (hỗ trợ `Hôm nay`, `7 ngày`, `30 ngày`, `Tháng này`, `Tùy chọn`) và `location_id` (Toàn chuỗi hoặc từng cơ sở, tuân thủ RBAC + `finance:view_cost`):
   - Trả về các chỉ số Key Data cực kỳ minh bạch:
     - `sales_cash_in_vnd`: Tổng tiền thực thu từ bán hàng (Online đã thanh toán + Offline tại quầy trừ hoàn tiền khách trả hàng) trong kỳ.
     - `purchase_cash_out_vnd`: **Tổng tiền thực tế đã chi ra để nhập hàng / trả nợ NCC trong kỳ** (tổng `DISBURSEMENT` trừ `VENDOR_REFUND`).
     - `net_operating_cashflow_vnd`: **`sales_cash_in_vnd - purchase_cash_out_vnd`** (*Dòng tiền thuần thực tế sau khi trừ tiền nhập hàng!*).
     - `purchase_goods_value_vnd`: Tổng giá trị hàng hóa đã nhập về kho trong kỳ.
     - `outstanding_payable_vnd`: Tổng công nợ hiện còn đang nợ các Nhà cung cấp.
     - `inventory_capital_value_vnd`: Tổng giá trị tiền vốn hiện đang nằm trong hàng tồn kho (`∑ on_hand_qty × WAC unit cost`).
     - `by_location`: Bảng phân rã theo từng Cơ sở & Kho tổng (Thu bán hàng · Chi nhập hàng · Công nợ NCC · Giá trị tồn kho).
     - `recent_disbursements`: Danh sách các phiếu chi tiền nhập hàng gần nhất.
4. **Cập nhật Đầy Đủ BFF Allowlist (`apps/web/src/lib/auth/bff.ts`):**
   - Mở đầy đủ toàn bộ các route mới (`purchasing/quick-receipts`, `purchasing/cashflow-summary`, `purchasing/disbursements`, `purchasing/receipts/{grn_id}/payments`, v.v.) để không bao giờ bị lỗi `404 ROUTE_NOT_ALLOWED`!

---

## HẠNG MỤC 3 — THIẾT KẾ GIAO DIỆN ĐẸP, TỐI GIẢN, TẬP TRUNG KEY DATA CHO ADMIN & QUẢN LÝ CƠ SỞ (`apps/web`)

### 3.1. Minh Bạch Cặp Đôi `Giá Nhập` & `Giá Bán` Trên Trang `Sản Phẩm & Tồn Kho` (`/products`)
Cập nhật `apps/web/src/components/products/products-table.tsx`, `product-detail-drawer.tsx` và `product-form-modal.tsx`:
- Khi người dùng có quyền xem giá vốn (`showCost === true` — tức là **Admin** và **Quản lý cơ sở**):
  - Trên bảng sản phẩm (tự động căn chỉnh đẹp ở mọi khung hình, `whitespace-nowrap tabular-nums`), hiển thị tách bạch cực kỳ rõ ràng:
    1. Cột **`Giá nhập (Vốn)`**: Hiển thị đậm vừa màu xám xanh chuyên nghiệp (VD: `24.500 ₫`).
    2. Cột **`Giá bán`**: Hiển thị đậm rõ màu chính `#132238` (VD: `32.000 ₫`).
    3. Cột **`Lãi gộp / ĐV`**: Hiển thị số tiền lãi trên mỗi sản phẩm kèm pill `%` màu sắc trực quan (VD: **`+7.500 ₫`** `[23,4%]` nền xanh ngọc khi lãi khỏe; cam khi lãi mỏng `< 15%`; đỏ nếu lỗ).
    4. Cột thao tác có nút gọn **`+ Nhập hàng`** (với tài khoản có quyền `inventory:adjust`) — bấm vào dẫn thẳng sang mở phiếu nhập sẵn đúng sản phẩm đó!
  - Trong Drawer chi tiết sản phẩm & Modal thêm/sửa sản phẩm: có thẻ đối chiếu trực quan **`Cấu trúc Giá nhập – Giá bán – Lãi mỗi đơn vị`** cập nhật tức thì khi gõ số.

### 3.2. Đưa Mục `Nhập hàng & Chi phí` Lên Thanh Menu Trái & Thiết Kế Lại Trang `/purchasing` Siêu Đẹp
1. Trong `apps/web/src/components/layout/nav-items.ts`:
   - Đưa mục **`Nhập hàng & Chi phí`** (`href: "/purchasing"`, icon `Warehouse` hoặc `Truck`, `section: "kinh_doanh"`, đặt ngay dưới `Sản phẩm & Tồn kho`, yêu cầu quyền `inventory:view`) hiển thị chính thức trên Sidebar cho Admin và Quản lý các cơ sở!
2. Thiết kế lại không gian trang `/purchasing` (`apps/web/src/components/purchasing/purchasing-view.tsx`) theo đúng tinh thần **Executive Key-Data First — Thoáng, Có Màu Sắc Phân Tầng Đẹp, Nhìn 2 Giây Hiểu Ngay**:
   - **Thanh Lọc Đỉnh Trang:** Chọn kỳ (`Hôm nay` · `7 ngày` · `30 ngày` · `Tháng này` · `Tùy chọn`) + Chọn phạm vi (`Toàn hệ thống` / `Kho tổng` / từng `Chi nhánh` — Quản lý cơ sở tự khóa đúng cơ sở mình) + Nút chính nổi bật **`+ Nhập hàng & Ghi phiếu chi`**.
   - **4 Thẻ Key Data Tài Chính Nhập Hàng Có Màu Sắc Trực Quan:**
     1. **Tiền thực chi nhập hàng** *(Tông Cam Hổ Phách / Đỏ gạch sang trọng — hiển thị số tiền đã trừ ra thanh toán nhập hàng trong kỳ, kèm dấu `−` dòng tiền ra rõ ràng)*.
     2. **Dòng tiền thuần (Thu bán − Chi nhập)** *(Tông Xanh Lục Bảo nếu dương / Cảnh báo nếu âm — hiển thị rõ dòng phụ: `Thu bán: XX tr − Chi nhập: YY tr`)*.
     3. **Công nợ còn nợ Nhà cung cấp** *(Tông Tím/Xanh Lam — tổng tiền hàng đã nhận nhưng chưa trả, kèm số phiếu chờ thanh toán)*.
     4. **Tổng vốn nằm trong Tồn kho** *(Tông Xanh Teal — tổng giá trị vốn hàng hóa đang nằm tại kho/cơ sở)*.
   - **3 Tab Nghiệp Vụ Gọn Sạch (Không rối rắm):**
     - **Tab 1 — `Phiếu nhập kho & Thanh toán` (Mặc định):** Bảng tự căn chỉnh hiển thị lịch sử nhập hàng, cột **Tổng tiền hàng**, **Đã chi trả**, **Còn nợ**, huy hiệu trạng thái (`Đã thanh toán đủ`, `Trả một phần`, `Đang nợ NCC`) và nút **`Chi trả nợ`** 1 chạm ngay trên dòng đang nợ!
     - **Tab 2 — `Sổ phiếu chi tiền nhập hàng`:** Nhật ký minh bạch từng khoản tiền đã trừ ra (`Mã phiếu chi PC-...`, Thời gian, Cơ sở, Nhà cung cấp, Hình thức Tiền mặt / Chuyển khoản, Số tiền `-XX.000.000 ₫`, Người chi).
     - **Tab 3 — `Nhà cung cấp & Đơn đặt hàng (PO)`:** Quản lý danh sách Nhà cung cấp, bảng giá nhập chuẩn và các đơn đặt hàng chờ giao.
   - **Modal / Drawer `+ Nhập hàng & Ghi phiếu chi` (Siêu Trực Quan):**
     - Tìm chọn nhanh nhiều sản phẩm; mỗi dòng hiển thị song song **`Giá nhập` (chỉnh được)** cạnh **`Giá bán hiện tại`** và **`Lãi dự kiến (+XX%)`** để người nhập kiểm soát lời lãi ngay lập tức!
     - Khối chọn thanh toán dưới chân có 3 thẻ rõ ràng: **`Trả đủ ngay (-XX.000.000 ₫)`** · **`Trả trước một phần`** · **`Ghi công nợ trả sau`** + chọn `Chuyển khoản` / `Tiền mặt`. Bấm xác nhận là thấy ngay **Tồn kho cộng lên + Tiền chi trừ ra trên thẻ KPI ngay lập tức**!

### 3.3. Khép Kín Vòng Lặp Với `Hỗ Trợ Quyết Định` (`/decisions`) & Hiển Thị Đối Chiếu Dòng Tiền Trên `Tổng Quan` / `Phân Tích Doanh Thu`
1. **Từ `Hỗ trợ quyết định` (`/decisions` & mục *Vấn đề cần giải quyết ngay* ở `/dashboard`):**
   - Với các cảnh báo hết hàng / sắp cạn tồn kho cần nhập thêm (`STOCKOUT` / `REPLENISH`), bổ sung nút thao tác nhanh **`Nhập hàng ngay →`** dẫn tới `/purchasing?quickReceipt=1&locationId=...&productId=...&qty=...` — trang `/purchasing` tự động mở sẵn Modal Nhập hàng nhanh điền sẵn đúng Cơ sở, Mặt hàng, Số lượng gợi ý và Giá nhập chuẩn!
2. **Hiển thị Khối Đối Chiếu Dòng Tiền Thực Tế Gọn Tinh Tế trên `Phân tích doanh thu` (`/analytics`) và `Tổng quan` (`/dashboard`):**
   - Với tài khoản có quyền `finance:view_cost` (Admin & Quản lý cơ sở): bổ sung một dải thẻ gọn đẹp **`Dòng tiền vận hành thực tế trong kỳ`** đặt hài hòa dưới hàng KPI hoặc khu vực tài chính:
     `Tiền thu bán hàng (+)` − `Tiền chi nhập hàng (−)` = **`Dòng tiền thuần`** *(kèm chú thích 1 dòng ngắn dễ hiểu: "Tiền chi nhập hàng được trừ vào dòng tiền thực chi; lãi gộp phía trên tính theo giá vốn của lượng hàng thực tế đã bán ra")*.

</architectural_blueprint>

---

<verification_checklist>
Bắt buộc chạy thực tế và quan sát PASS 100% các kiểm thử sau trước khi báo cáo:

1. **Kiểm thử Backend (`pytest`):**
   - Viết bộ test đầy đủ kiểm chứng:
     - Logic chuẩn hóa `Giá nhập < Giá bán` hợp lý và cảnh báo khi `Giá nhập >= Giá bán`.
     - Lập phiếu nhập nhanh `quick-receipts` với cả 3 chế độ:
       1. `PAY_FULL` (`10.000.000 ₫`) → Tồn kho cộng chuẩn xác, giá vốn bình quân `WAC` cập nhật đúng công thức, `purchase_cash_out_vnd` tăng đúng `+10.000.000 ₫`, `net_operating_cashflow_vnd` **trừ ra đúng `-10.000.000 ₫`**, `outstanding_payable_vnd` không tăng, và **`Doanh thu thuần` / `Lãi gộp bán hàng` không bị trừ sai**!
       2. `PAY_PARTIAL` (hàng `10.000.000 ₫`, trả trước `4.000.000 ₫`) → trừ tiền chi `4.000.000 ₫`, treo công nợ `6.000.000 ₫`; sau đó gọi API `Chi trả nợ` `6.000.000 ₫` → trừ nốt `6.000.000 ₫`, công nợ về `0 ₫`, trạng thái phiếu lên `PAID`, chống trả vượt số nợ (`HTTP 409/422`).
     - Kiểm chứng RBAC:
       - Tài khoản **`admin`** thấy Giá nhập – Giá bán toàn chuỗi & nhập hàng mọi kho/cơ sở.
       - Tài khoản **`manager` / `branch_manager` (Quản lý cơ sở)** thấy đầy đủ Giá nhập – Giá bán, Lãi/ĐV và nhập hàng/chi tiền của đúng cơ sở mình, bị chặn `403` nếu cố nhập hoặc xem phiếu chi của cơ sở khác!
       - Tài khoản không có `finance:view_cost` (`branch_staff`, `viewer`) bị ẩn hoàn toàn Giá nhập và Dòng tiền chi nhập hàng (`403` hoặc `null` theo chuẩn bảo mật).
2. **Kiểm thử Frontend Static Gates (`0 error`):**
   - Chạy `tsc --noEmit`, `eslint` và `next build` trên `apps/web` đạt **`0` lỗi**.
3. **Kiểm thử Trực Tiếp Trên Trình Duyệt Thật Bằng Playwright:**
   - Đăng nhập bằng cả tài khoản **Admin** và tài khoản **Quản lý cơ sở**:
     1. Vào **`Sản phẩm & Tồn kho` (`/products`)** → xác nhận cả Admin lẫn Quản lý cơ sở đều nhìn thấy rõ ràng cột **`Giá nhập (Vốn)`**, **`Giá bán`** và **`Lãi gộp / ĐV (%)`** cực kỳ hợp lý, đẹp mắt, không cắt chữ.
     2. Bấm vào mục mới **`Nhập hàng & Chi phí` (`/purchasing`)** trên Menu trái (và thử bấm nút **`Nhập hàng ngay`** từ một cảnh báo sắp hết hàng ở **Hỗ trợ quyết định**) → lập 1 phiếu nhập hàng chọn **`Thanh toán đủ ngay`** → xác nhận tồn kho sản phẩm tăng ngay, thẻ **`Tiền thực chi nhập hàng`** tăng lên và **`Dòng tiền thuần`** trừ tiền ra ngay lập tức!
     3. Xác nhận `0` lỗi Console, `0` HTTP `>= 400`.
4. **Triển Khai Lên Máy Chủ `server-pc` (nếu thực thi bao gồm deploy):**
   - Sao lưu PostgreSQL trước khi chạy migration, cập nhật an toàn container `api` và `web` dưới Compose project `infra` trên `server-pc` (bảo toàn tuyệt đối `tp-9router`, `order_sim_*`, `retail_ai_storefront` và dữ liệu hiện có), đồng bộ giá vốn hợp lý cho danh mục sản phẩm trên server và kiểm tra HTTPS thực tế tại **`https://retail.ducnamdev.site`**.
</verification_checklist>

---

<report_format>
Báo cáo kết quả ngắn gọn, trung thực bằng tiếng Việt gồm 6 mục:
1. **Đã làm gì** (chuẩn hóa logic Giá nhập – Giá bán, hiển thị cho Admin & Quản lý cơ sở, Nhập hàng nhanh 1 bước + Trừ tiền chi dòng tiền & Công nợ NCC, nối khép kín từ Hỗ trợ quyết định).
2. **Những file đã tạo/sửa** (kèm đường dẫn đầy đủ).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (`pytest`, `tsc/eslint/build`, kết quả kiểm thử trình duyệt thật với cả tài khoản Admin & Quản lý cơ sở).
5. **Những vấn đề còn tồn tại / Blocker** (nếu có).
6. **Bước tiếp theo được đề xuất**.
</report_format>
