# SIÊU PROMPT — TÁI CẤU TRÚC TRÍ TUỆ HỖ TRỢ QUYẾT ĐỊNH (`/decisions`): TÍNH TOÁN ĐẦY ĐỦ MỌI CHỈ SỐ · ƯU TIÊN ĐIỀU CHUYỂN TỪ KHO TỔNG KHI KHO CÒN HÀNG · NHẢY SANG BIỂU MẪU ĐIỀN SẴN 100% CHO PHÉP TỰ ĐIỀU CHỈNH & ẤN DUYỆT TRỪ TIỀN HỆ THỐNG MINH BẠCH 1 CHẠM

<context>
Bạn là Principal Retail Supply-Chain & Financial Systems Architect (Python FastAPI + SQLAlchemy 2.0 + DuckDB/PostgreSQL + Next.js App Router + TypeScript strict) thực hiện nâng cấp cốt lõi cho bộ não **Hỗ trợ quyết định (`/decisions`)**, **Nhập hàng & Chi phí (`/purchasing`)**, **Sổ kho & Điều chuyển (`/inventory`)** và **Dòng tiền Tổng quan (`/dashboard`)** của dự án **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`).

### Các lỗi logic nghiệp vụ nghiêm trọng hiện tại đã phát hiện trực tiếp từ mã nguồn & giao diện thực tế
Qua kiểm tra trực tiếp `services/api/app/modules/recommendations/policy_rows.py`, `policy_cards.py`, `services/api/app/modules/replenishment/service.py`, `apps/web/src/components/decisions/policy-card.tsx`, `apps/web/src/components/purchasing/purchasing-view.tsx`, `quick-receipt-modal.tsx` và `apps/web/src/components/inventory/inventory-transfers-tab.tsx`:
1. **Nghịch lý "Kho tổng còn 740 gói mà lại giục Nhập hàng mới":**
   - Hiện tại trên thẻ `/decisions`, dù **Tồn tại Kho tổng còn tới `740 gói` hay `649 hộp`** còn cơ sở chỉ thiếu `20` đơn vị, thẻ vẫn hiện tiêu đề cam `"Nhập hàng · Cần bù hàng"` và nút chính màu xanh nổi bật **`Nhập hàng ngay →`** (do `policy-card.tsx` dòng 269 render cứng nút `Nhập hàng ngay →` cho mọi thẻ `STOCKOUT`/`RESTOCK`/`TRANSFER`, và khi mặt hàng mới chưa đủ 14 ngày bán hoặc thiếu `SupplierProductTerm`, `policy_cards.py` bỏ qua hoàn toàn số tồn `central_units` của Kho tổng!).
2. **Sức bán & Đủ bán trong bị trống `—` và ghi chú bất lực `"Chưa đủ lịch sử bán để chốt số lượng đặt hàng"`:**
   - Nhiều mặt hàng (đặc biệt 50+ mặt hàng mới) chưa có `SupplierProductTerm` hoặc có dưới 14 ngày bán tại riêng 1 cơ sở bị trả về `daily_units = None`, `days_of_cover = None` (`— gói/ngày`, `—`), không tính toán nổi tốc độ tiêu thụ tham chiếu, số ngày đủ bán hay chi phí dự kiến!
3. **Lỗi Race Condition làm mẫu Nhập hàng mở ra bị TRỐNG RỖNG khi nhảy từ `/decisions` sang `/purchasing`:**
   - Trong `purchasing-view.tsx` (dòng 173) và `quick-receipt-modal.tsx` (dòng 107), khi người dùng bấm `Nhập hàng ngay →` chuyển tới `/purchasing?quickReceipt=1&productId=...&qty=...&locationId=...`, `QuickReceiptModal` mount ngay trong lúc `workspace` (`products`, `locations`, `suppliers`) chưa kịp fetch xong (`products = []`), mà `useState(() => products.find(...))` chỉ chạy 1 lần lúc mount nên **mẫu nhập hàng mở ra trắng trơn không có sản phẩm, không có nhà cung cấp, không có số tiền**!
   - Tương tự, bên `/inventory?tab=transfers`, bấm tạo phiếu điều chuyển hiện mới chỉ điền mã sản phẩm nhưng để cứng số lượng bằng `"1"` và bắt bấm 4 bước rời rạc (*Tạo nháp → Xuất kho → Chọn lô → Nhận kho*) thay vì điền sẵn đúng số lượng thiếu để Chủ doanh nghiệp chỉnh sửa và ấn **Duyệt 1 chạm**!
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cùng toàn bộ container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`.
   - Toàn bộ giao diện 100% tiếng Việt chuẩn xác, rõ nghĩa tài chính – kế toán kho; tuyệt đối không có nhãn cấm (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
2. **Kỷ luật Trung Thực Tính Toán & Toàn Vẹn Tiền – Hàng (`Accounting & Supply-Chain Integrity`):**
   - Không gọi phép tính trung bình/tham chiếu nhóm hàng là "Dự báo AI": phân biệt rõ nhãn căn cứ trên giao diện (`"Dự báo nhu cầu ML"`, `"Nhịp bán thực tế"`, `"Ước tính chuẩn toàn chuỗi / nhóm hàng"`), nhưng **LUÔN LUÔN tính ra con số cụ thể, hợp lý và có giải thích công thức minh bạch**, chấm dứt hoàn toàn tình trạng bỏ trống `—` trên thẻ quyết định!
   - **Tiền chi nhập hàng phải khớp từng đồng:** Chỉ khi thực sự **Nhập hàng từ Nhà cung cấp** (và chọn thanh toán ngay toàn bộ hoặc trả trước một phần) thì hệ thống mới ghi `SupplierPaymentDisbursement` **trừ trực tiếp vào Dòng tiền vận hành thực tế**. Khi **Điều chuyển nội bộ từ Kho tổng sang Cơ sở**, đó là luân chuyển tài sản hàng hóa đã mua sẵn trong doanh nghiệp → **Chi phí mua hàng mới = `0 ₫`** (không trừ tiền hai lần!).
   - Bảo mật phân quyền nghiêm ngặt: Các số liệu `Giá nhập`, `Tổng tiền chi nhập hàng`, `Dòng tiền` chỉ trả về và hiển thị cho tài khoản có quyền `finance:view_cost` (`admin`, `manager` / quản lý cơ sở theo đúng quyền đã cấp); kiểm tra phạm vi chi nhánh `UserLocationScope` ở mọi API ghi dữ liệu.
</strict_rules>

---

<architectural_blueprint>

## 1. BỘ NÃO TÍNH TOÁN TOÀN DIỆN & QUY TẮC THÁC NƯỚC "KHO TỔNG CÒN → ĐIỀU CHUYỂN TRƯỚC, KHO TỔNG HẾT → MỚI NHẬP THÊM" (`services/api/app/modules/recommendations/` & `replenishment/`)

### 1.1. Phủ Kín 100% Điều Khoản Cung Ứng & Giá Nhập Mặc Định (`SupplierProductTerm` & `cost_price`)
1. Viết hàm đồng bộ idempotent an toàn (chạy tự động khi khởi tạo/seed hoặc qua helper bảo đảm dữ liệu cung ứng trong `purchasing`/`replenishment`):
   - Mọi sản phẩm `ACTIVE` chưa có `SupplierProductTerm` ưu tiên sẽ được gắn tự động với một `Supplier` đang hoạt động phù hợp nhóm ngành hàng, sử dụng `unit_cost = Product.cost_price` (hoặc tỷ lệ giá vốn chuẩn hợp lý `< Product.selling_price` nếu sản phẩm mới chưa gán giá vốn), `lead_time_days = 2`, `moq_purchase_units = 1`, `order_multiple_purchase_units = 1`, `is_preferred = True`.
   - Nhờ vậy, **100% mặt hàng trong toàn hệ thống đều sẵn sàng đầy đủ Nhà cung cấp + Đơn giá nhập + Thời gian giao** khi cần lập phiếu nhập hàng!

### 1.2. Chuỗi Tính Toán Sức Bán & Số Ngày Đủ Bán Không Bao Giờ Bỏ Trống (`Multi-Tier Velocity Engine` trong `policy_rows.py`)
Đối với mọi cặp `(Cơ sở, Sản phẩm)` đang xét bổ sung hàng:
1. **Tính Tốc độ tiêu thụ mỗi ngày (`daily_units > 0`) theo 3 tầng ưu tiên minh bạch:**
   - **Tầng 1 (`FORECAST` — `"Dự báo sức bán"`):** Kết quả mô hình dự báo sản lượng ML cùng phạm vi khi đủ dữ liệu lịch sử.
   - **Tầng 2 (`RECENT_SALES` — `"Sức bán thực tế"`):** Tổng sản lượng bán thực tế của mặt hàng đó tại cơ sở (gộp cả `SalesOrder` đã chốt + `CommerceOrder` trực tuyến đang giữ/xác nhận chưa đồng bộ trùng) chia cho số ngày mở bán thực tế của mặt hàng tại cơ sở (tối thiểu `7` ngày, tối đa `30` ngày để mặt hàng mới bán vài ngày không bị chia loãng cho 30!).
   - **Tầng 3 (`BENCHMARK_ESTIMATE` — `"Sức bán ước tính"`):** Nếu mặt hàng mới tại cơ sở chưa phát sinh đơn trong 30 ngày qua, tự động lấy **tốc độ bán bình quân mỗi cơ sở của chính mặt hàng đó trên toàn chuỗi**, nếu toàn chuỗi cũng là món mới tinh thì ước tính bảo thủ từ `max(round(minimum_stock / 7, 1), 1.0)` (tương ứng chu kỳ quay vòng chuẩn của ngưỡng tồn tối thiểu `reorder_level`) và gắn `daily_basis = "BENCHMARK"` (hiển thị rõ nhãn `"Sức bán ước tính"`).
2. **Từ `daily_units` luôn dương, tính đầy đủ 100% các chỉ số cho mọi thẻ:**
   - **`days_of_cover` (`Đủ bán trong`):** `round(sellable_units / daily_units, 1)` ngày (nếu `sellable_units == 0` thì bằng `0` ngày — *"Đã hết hàng"*).
   - **`target_stock_units` (`Mức tồn mục tiêu cần đạt`):** `max(minimum_stock, ceil(daily_units * (horizon_days + lead_time_days) + safety_buffer))`!
   - **`required_units` (`Tổng số lượng cơ sở cần bù thêm`):** `max(0, target_stock_units - (sellable_units + inbound_units + open_draft_units))`.

### 1.3. Thuật Toán Thác Nước Phân Bổ Nguồn Bù Hàng (`Capital-Optimal Fulfillment Waterfall`)
Tính chính xác lượng tồn **Kho tổng có thể xuất điều chuyển (`central_transferable_units`)**:
- `central_sellable = tồn bán được thực tế tại Kho tổng`.
- Giữ lại lượng đã nằm trên các phiếu chuyển kho `DRAFT` khác xuất từ Kho tổng (để không phân bổ trùng cùng một thùng hàng ở Kho tổng cho quá khả năng tồn thật, hoặc phân bổ theo thứ tự mức độ khẩn cấp `sort_key` của các cơ sở thiếu hàng!).
- Với mỗi thẻ thiếu hàng `required_units > 0` tại một Cơ sở bán lẻ (`STORE`), mở rộng schema `PolicyCard` (`policy_schemas.py` & `types/policy-board.ts`) bổ sung khối **`fulfillment_plan`** tính toán rành mạch **3 Phương Án Tự Động**:

| Trường hợp tồn Kho tổng | `fulfillment_mode` trên `PolicyCard` | Phân bổ số lượng tự động | Tác động Tiền Mặt & Nội dung giải thích rõ trên Thẻ `/decisions` | Nút Hành Động Chính Trên Thẻ |
| :--- | :--- | :--- | :--- | :--- |
| **1. Kho tổng ĐỦ hàng** (`central_transferable >= required_units`) | **`TRANSFER_FROM_CENTRAL`** (`lane = "TRANSFER"`, tone **Xanh Dương**) | `transfer_qty = required_units`<br>`buy_qty = 0` | **Chi tiền mua mới: `0 ₫`**.<br>Ghi rõ: *"Kho tổng còn **740 gói** → Điều chuyển **20 gói** từ Kho tổng sang Cơ sở (Kho tổng còn **720 gói**, Cơ sở lên **25 gói** · Tiết kiệm **X ₫** tiền nhập mới)."* | **`🚚 Điều chuyển từ Kho tổng (20 gói) →`** *(nhảy thẳng sang mẫu điều chuyển điền sẵn)* |
| **2. Kho tổng CÒN MỘT PHẦN** (`0 < central_transferable < required_units`) | **`HYBRID_TRANSFER_AND_BUY`** (`lane = "RESTOCK"`, tone **Tím/Chàm**) | `transfer_qty = central_transferable`<br>`buy_qty = required_units - transfer_qty` | **Rút hết phần dư Kho tổng (`0 ₫`) + Chỉ chi tiền nhập phần còn thiếu (`buy_qty × unit_cost_vnd`)**.<br>Ghi rõ tách 2 dòng: *"1) Điều chuyển **A** từ Kho tổng (`0 ₫`) · 2) Nhập mua thêm **B** từ NCC (`-C ₫`)."* | Hiện rõ cặp nút: **`🚚 Điều chuyển A từ Kho tổng →`** + **`📦 Nhập thêm B (-C ₫) →`** |
| **3. Kho tổng ĐÃ HẾT HÀNG** (`central_transferable == 0`) *(hoặc thẻ nhập dự trữ cho chính Kho tổng)* | **`BUY_FROM_SUPPLIER`** (`lane = "RESTOCK"`, tone **Cam / Đỏ**) | `transfer_qty = 0`<br>`buy_qty = max(required_units, moq)` | **Tiền dự kiến trừ hệ thống: `buy_qty × unit_cost_vnd`**.<br>Ghi rõ: *"Kho tổng đã hết (**0** đơn vị) → Cần nhập mới **B** từ **[Tên NCC]** · Đơn giá nhập **X ₫** · Tổng chi **Y ₫** (Giá bán **Z ₫**, lãi gộp dự kiến **M%**)."* | **`📦 Nhập hàng ngay (-Y ₫) →`** *(nhảy thẳng sang mẫu nhập hàng điền sẵn)* |

*(Lưu ý: Ở Trường hợp 1 khi Kho tổng còn đủ hàng, **TUYỆT ĐỐI ẩn nút chính `Nhập hàng ngay →`**, chỉ để nút chính là **`🚚 Điều chuyển từ Kho tổng →`** và một link chữ phụ nhỏ `"Nhập mới từ NCC"` cho trường hợp ngoại lệ, đúng 100% logic người dùng yêu cầu!).*

---

## 2. NHẢY SANG TRANG NHẬP HÀNG (`/purchasing`) ĐIỀN SẴN MẪU 100% · CHO PHÉP TỰ ĐIỀU CHỈNH & ẤN "DUYỆT" TRỪ TIỀN HỆ THỐNG MINH BẠCH

Nâng cấp toàn diện `apps/web/src/components/purchasing/purchasing-view.tsx`, `quick-receipt-modal.tsx` và `apps/web/src/components/decisions/policy-card.tsx`:

### 2.1. Truyền Đầy Đủ Ngữ Cảnh Quyết Định Qua URL & Triệt Tiêu 100% Lỗi Mở Mẫu Trống
1. Khi bấm **`📦 Nhập hàng ngay →`** (hoặc **`Nhập thêm phần thiếu →`**) từ thẻ `/decisions`, điều hướng tới `/purchasing` với bộ tham số đầy đủ:
   - `quickReceipt=1&fromDecision=1&productId=<external_product_id>&locationId=<location_id>&qty=<buy_qty>&supplierId=<preferred_supplier_id>&unitCost=<unit_cost_vnd>&centralQty=<central_units>&branchQty=<sellable_units>&dailyRate=<daily_units>&transferFirstQty=<transfer_qty>`
2. **Sửa dứt điểm lỗi Race Condition trong `PurchasingView` & `QuickReceiptModal`:**
   - Trong `PurchasingView`, khi `quickReceipt === "1"`, nếu `workspace` hoặc `suppliers` đang tải lần đầu thì hiển thị khung chờ mượt `"Đang tải biểu mẫu nhập hàng điền sẵn…"` và **chỉ mount `QuickReceiptModal` sau khi `workspace.products` & `suppliers` đã có dữ liệu** (đồng thời trong `QuickReceiptModal` có `useEffect` đồng bộ `prefill` nếu `prefill` đổi!).
   - Tự động chọn sẵn:
     - **Kho / Cơ sở nhận hàng:** Đúng `locationId` từ thẻ quyết định (cho phép người dùng đổi sang nhập về `Kho tổng` hoặc cơ sở khác ngay trên dropdown).
     - **Nhà cung cấp:** Tự động điền sẵn `preferred_supplier_id` của sản phẩm (hoặc nhà cung cấp đang hoạt động đầu tiên phù hợp ngành hàng — không bao giờ để trống bắt chọn tay nếu hệ thống đã có NCC!).
     - **Dòng sản phẩm nhập:** Điền sẵn Sản phẩm, Số lượng đề xuất `qty`, Đơn giá nhập `unitCostVnd` (`preferred_contract_unit_cost` → `reference_cost_price`), Giá bán hiện tại & Lãi gộp dự kiến.
     - **Chế độ thanh toán mặc định:** Chọn sẵn **`Chi trả đủ ngay 100% (PAY_FULL)`** để khi ấn Duyệt là trừ tiền ngay và không sinh nợ treo (người dùng vẫn có thể tự đổi sang *Trả trước một phần* hoặc *Ghi nhận công nợ*).
     - **Ghi chú chứng từ tự động:** Điền sẵn *"Nhập bổ sung hàng theo Hỗ trợ quyết định cho [Tên cơ sở]"* (sửa được).

### 2.2. Trải Nghiệm Tự Điều Chỉnh Linh Hoạt & Bảng Đối Chiếu "Tiền Trừ Trên Hệ Thống" Rõ Ràng Từng Đồng
Thiết kế lại giao diện `QuickReceiptModal` (hoặc chế độ Phiếu Nhập Hàng Điền Sẵn rộng rãi, sang trọng, sắc nét trên cả Desktop & Mobile) với 3 khu vực trực quan:

1. **Khối Căn Cứ Từ Hỗ Trợ Quyết Định (Ở đầu biểu mẫu khi `fromDecision=1`):**
   - Hiển thị rõ vì sao hệ thống đề xuất mẫu này:
     - `Tồn hiện tại ở cơ sở`: **`5 hộp`** · `Tồn tại Kho tổng`: **`0 hộp (Đã hết — cần nhập mới)`** *(hoặc nếu người dùng chủ động mở nhập mới trong khi Kho tổng vẫn còn `> 0`, hiển thị hộp nhắc màu xanh rõ ràng: **"Kho tổng đang còn sẵn X đơn vị! Bạn có thể bấm [Chuyển sang Điều chuyển từ Kho tổng (0 ₫)] để tiết kiệm tiền mặt"**)* · `Sức bán`: **`3,5 hộp/ngày`**.
   - Các chip chỉnh nhanh lượng nhập 1 chạm: **`Theo đề xuất (X)`** · **`Đủ bán 7 ngày`** · **`Đủ bán 14 ngày`** · **`Đủ bán 30 ngày`**.
2. **Bảng Chi Tiết Hàng Nhập Cho Phép Tự Điều Chỉnh 100%:**
   - Người dùng tự do chỉnh sửa: **Cơ sở/Kho nhận**, **Nhà cung cấp**, **Số lượng nhập** (có nút `-` / `+` và ô nhập số trực tiếp), **Đơn giá nhập (`VND`)**, **Giá bán mới (nếu muốn điều chỉnh giá bán)**, **Phương thức chi tiền** (`Chuyển khoản ngân hàng` / `Tiền mặt tại quỹ`), và có thể **+ Thêm mặt hàng khác** vào chung phiếu nhập.
3. **Bảng Đối Chiếu Dòng Tiền & Tồn Kho Trước – Sau Khi Ấn Duyệt (`Live Financial & Stock Impact Box`):**
   - Tải trực tiếp số liệu dòng tiền hiện tại của kỳ/hôm nay từ `fetchPurchasingCashflowSummary` và tính toán nhảy số trực tiếp (`tabular-nums`) ngay khi người dùng gõ thay đổi Số lượng hoặc Đơn giá:
     - **Tiền thu bán hàng hiện có (trong kỳ):** `+ A ₫`
     - **Đã chi nhập hàng trước phiếu này:** `− C ₫`
     - **Dòng tiền vận hành ròng hiện tại (Trước khi duyệt):** **`= N_trước ₫`**
     - **Số tiền sẽ trừ hệ thống khi duyệt phiếu này:** **`− B ₫`** *(nổi bật, ghi rõ `SL × Đơn giá nhập`, hoặc số tiền trả trước nếu chọn trả 1 phần)*
     - **Dòng tiền vận hành ròng ngay sau khi duyệt:** **`= (N_trước − B) ₫`**
     - **Tồn kho tại nơi nhận sau khi duyệt:** **`5 hộp → (5 + SL) hộp`** *(Đủ bán khoảng **`K ngày`**)*.
4. **Nút Ấn Duyệt 1 Chạm & Phản Hồi Kết Quả Rõ Ràng:**
   - Nút chính nổi bật ở chân mẫu: **`✓ Duyệt Nhập Hàng & Trừ Tiền Ngay (-B ₫)`**!
   - Ngay khi ấn Duyệt:
     - Hệ thống ghi sổ nguyên tử phiếu nhập kho + trừ tiền thực chi `SupplierPaymentDisbursement` + cộng tồn kho ngay lập tức.
     - Cập nhật tức thì các con số trên **Thanh Dòng Tiền Vận Hành Thực Tế (`OperatingCashflowStrip`)** của trang `/purchasing`, phát xung Real-Time cập nhật `/dashboard`, `/products`, `/decisions`, và hiện thông báo xác nhận cực rõ:
       *"Đã duyệt phiếu nhập [Mã phiếu]: +[SL] [ĐVT] vào [Tên cơ sở] · Đã trừ [B ₫] chi nhập hàng (Dòng tiền ròng mới: [N_sau ₫])."*

---

## 3. KHI KHO TỔNG CÒN HÀNG: NHẢY SANG BIỂU MẪU ĐIỀU CHUYỂN ĐIỀN SẴN 100% & ẤN "DUYỆT ĐIỀU CHUYỂN NGAY" 1 CHẠM (`0 ₫` TIỀN CHI MỚI)

Nâng cấp Backend `services/api/app/modules/inventory/` và Frontend `apps/web/src/components/inventory/inventory-view.tsx` + `inventory-transfers-tab.tsx`:

1. **Backend Endpoint Duyệt Điều Chuyển Nhanh 1 Bước (`POST /api/v1/inventory/transfers/quick-execute` + Đăng ký vào `apps/web/src/lib/auth/bff.ts`):**
   - Dành cho Chủ doanh nghiệp / Quản lý có quyền điều phối (`inventory:write` và quyền hợp lệ trên kho xuất / kho nhận; lưu ý với `admin` toàn chuỗi có quyền ở cả Kho tổng lẫn mọi Cơ sở thì thực thi hoàn tất ngay 1 bước!):
   - Nhận `source_location_id` (Kho tổng), `destination_location_id` (Cơ sở nhận), `lines: [{ product_id, quantity }]`, `mode: "EXECUTE_IMMEDIATELY" | "DISPATCH_IN_TRANSIT"`, `note`, `idempotency_key`.
   - Trong **1 giao dịch DB nguyên tử (`SELECT ... FOR UPDATE`)**:
     - Kiểm tra tồn khả dụng thực tế tại Kho tổng (`>= quantity`).
     - Tự động chọn lô hàng theo chuẩn **FEFO (lô hết hạn sớm xuất trước)** nếu sản phẩm quản lý theo lô.
     - Khi `mode == "EXECUTE_IMMEDIATELY"`: Tạo `StockTransfer` (`COMPLETED`), xuất trừ tồn `Kho tổng`, cộng tồn ngay vào `Cơ sở nhận`, ghi đầy đủ bút toán `StockMovement` (`TRANSFER_OUT` & `TRANSFER_IN`) với giá trị vốn nội bộ chuẩn xác và **0 ₫ phát sinh phiếu chi tiền nhà cung cấp**! (Nếu tài khoản quản lý chi nhánh chỉ có quyền tạo yêu cầu từ cơ sở mình, hỗ trợ tạo phiếu yêu cầu/điều chuyển nháp điền sẵn chuẩn phân quyền).
     - Phát xung Real-Time `emit_realtime_pulse("inventory", "decisions_alerts", "products_pricing")` để thẻ thiếu hàng trên `/decisions` tự động biến mất / cập nhật ngay!
2. **Frontend Biểu Mẫu Điều Chuyển Điền Sẵn Trên `/inventory?tab=transfers`:**
   - Khi bấm **`🚚 Điều chuyển từ Kho tổng (20 gói) →`** từ `/decisions`, nhảy sang:
     `/inventory?tab=transfers&fromDecision=1&sourceId=<central_loc_id>&destinationId=<store_loc_id>&productId=<external_product_id>&qty=20&centralQty=740&branchQty=5&dailyRate=...`
   - Mở sẵn khung **Phiếu Điều Chuyển Từ Kho Tổng Điền Sẵn (Cho Phép Tự Chỉnh Sửa)** nổi bật ngay đầu trang:
     - Điền sẵn `Kho xuất = Kho tổng`, `Cơ sở nhận = Cơ sở đang thiếu`, `Sản phẩm`, **`Số lượng điều chuyển = 20`** (sửa hoàn toàn lỗi cũ để cứng số `"1"`!), cho phép người dùng tự tăng/giảm số lượng từ `1` tới tối đa tồn khả dụng của Kho tổng, hoặc thêm mặt hàng khác cùng chuyến xe.
     - Khung đối chiếu trực quan trước khi duyệt:
       - **Tồn Kho tổng:** `740 gói` → **`720 gói`** (`-20 gói`)
       - **Tồn tại Cơ sở nhận:** `5 gói` → **`25 gói`** (`+20 gói` · Đủ bán `~X ngày`)
       - **Tiền mặt phải chi thêm:** **`0 ₫`** *(Hàng sẵn trong Kho tổng — không trừ quỹ mua hàng)*
     - Nút chính 1 chạm cho Chủ doanh nghiệp / Admin: **`✓ Duyệt & Điều Chuyển Ngay (20 gói · 0 ₫)`** (kèm tùy chọn phụ *"Xuất kho đang vận chuyển — chờ cơ sở ký nhận"*).

---

## 4. HIỂN THỊ RÕ RÀNG SỐ LIỆU TIỀN TRỪ TRÊN `/dashboard` & `/purchasing`

- Trên **`/dashboard`** (Tổng quan kinh doanh) và **`/purchasing`** (Nhập hàng & Chi phí):
  - Đảm bảo khối **`Dòng tiền vận hành thực tế trong kỳ`** (`OperatingCashflowStrip` — hiển thị rõ 3 con số lớn: **`Tiền thu bán hàng` − `Tiền chi nhập hàng (đã trừ)` = `Dòng tiền vận hành ròng`**) luôn đồng bộ tức thì theo đúng kỳ đang chọn (`Hôm nay`, `7 ngày`, `30 ngày`, `Tháng này`).
  - Ngay khi Chủ doanh nghiệp vừa ấn **`✓ Duyệt Nhập Hàng & Trừ Tiền Ngay`**, con số **`Tiền chi nhập hàng`** tăng lên đúng bằng số tiền vừa duyệt và **`Dòng tiền vận hành ròng`** trừ giảm tương ứng ngay trước mắt không cần F5!

---

## 5. QUY TRÌNH KIỂM THỬ BẮT BUỘC & DEPLOY PRODUCTION (`https://retail.ducnamdev.site`)

1. **Kiểm thử tự động Backend (`pytest`):**
   - Viết test kiểm chứng đầy đủ 4 kịch bản cốt lõi:
     1. **Kho tổng còn đủ hàng (`central = 740`, cơ sở thiếu `20`):** Thẻ `/decisions` trả về `fulfillment_mode == "TRANSFER_FROM_CENTRAL"`, `transfer_qty == 20`, `buy_qty == 0`, `daily_units > 0` (không còn `None`), đề xuất ghi rõ điều chuyển từ Kho tổng, không giục mua ngoài.
     2. **Kho tổng còn một phần (`central = 8`, cơ sở thiếu `20`):** Thẻ `/decisions` trả về `HYBRID_TRANSFER_AND_BUY` (`transfer_qty == 8`, `buy_qty == 12`, tính đúng tiền dự kiến chi cho `12` đơn vị).
     3. **Kho tổng đã hết hàng (`central = 0`, cơ sở thiếu `20`):** Thẻ `/decisions` trả về `BUY_FROM_SUPPLIER` (`transfer_qty == 0`, `buy_qty >= 20`, tính rõ đơn giá nhập & tổng tiền dự kiến trừ).
     4. **Thực thi 1 chạm:** Gọi `quick-execute` điều chuyển kho → tồn Kho tổng giảm 20, tồn cơ sở tăng 20, chi tiền nhập hàng = `0 ₫`, thẻ thiếu hàng biến mất khỏi `/decisions`; gọi `quick-receipts` (`PAY_FULL`) → tồn kho tăng, `SupplierPaymentDisbursement` ghi nhận đúng số tiền thực chi, `net_operating_cashflow_vnd` giảm đúng từng đồng!
2. **Kiểm thử Frontend & Nghiệm thu Trình duyệt thật:**
   - Chạy `npm run lint`, `npx tsc --noEmit`, `npm run build` và BFF route tests trong `apps/web` đạt **PASS 100%**.
   - Kiểm tra trực tiếp luồng bấm từ `/decisions`:
     - Với mặt hàng Kho tổng còn tồn: thẻ hiện rõ **`Điều chuyển từ Kho tổng`**, bấm vào nhảy sang `/inventory?tab=transfers` đã điền sẵn đúng Kho tổng, Cơ sở, Mặt hàng, Số lượng `20`, sửa thử thành `25`, ấn **Duyệt & Điều chuyển ngay** → tồn 2 nơi nhảy đúng ngay lập tức!
     - Với mặt hàng Kho tổng đã hết (`0`): thẻ hiện rõ **`Kho tổng đã hết · Cần nhập mới`** kèm số tiền dự kiến, bấm **`Nhập hàng ngay →`** nhảy sang `/purchasing` mở ngay mẫu đã điền sẵn 100% (không bao giờ bị trống!), sửa thử số lượng, nhìn bảng **Dòng tiền Trước → Sau khi trừ** nhảy số khớp từng đồng, ấn **Duyệt Nhập Hàng & Trừ Tiền Ngay** → tiền trừ ngay trên hệ thống!
3. **Deploy lên `server-pc` (`https://retail.ducnamdev.site`):**
   - Sao lưu PostgreSQL nếu có migration/seed dữ liệu điều khoản NCC, đồng bộ code lên `server-pc`, rebuild `api` và `web` trong project `infra`.
   - Kiểm tra thực tế trên `https://retail.ducnamdev.site/decisions`, `/purchasing`, `/inventory` và `/dashboard`; xác nhận `9router` (`localhost:20128`) và toàn bộ container `tp-*` trên `server-pc` nguyên vẹn 100%.
</architectural_blueprint>
