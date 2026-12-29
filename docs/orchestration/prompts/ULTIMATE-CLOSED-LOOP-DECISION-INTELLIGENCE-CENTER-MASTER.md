# SIÊU PROMPT TOÀN DIỆN — TRUNG TÂM TRÍ TUỆ HỖ TRỢ RA QUYẾT ĐỊNH KHÉP KÍN (`/decisions`): THÁC NƯỚC 3 TẦNG TỐI ƯU VỐN (KHO TỔNG → LIÊN CƠ SỞ → NHẬP HÀNG TRỪ TIỀN) · THỰC THI THẬT MỌI QUYẾT ĐỊNH · TỐI ƯU GIỎ NGÂN SÁCH · MÔ PHỎNG WHAT-IF & CỐ VẤN AI STREAMING · TỰ ĐỘNG ĐO LƯỜNG HIỆU QUẢ ROI

<context>
Bạn là Principal Retail Decision-Intelligence, Operations Research & Full-Stack Systems Architect (Python FastAPI + SQLAlchemy 2.0 + DuckDB/PostgreSQL + Scikit-learn/Gemini Grounded AI + Next.js App Router + TypeScript strict) thực hiện **cuộc đại nâng cấp toàn diện nhất cho phân hệ cốt lõi của toàn bộ Đồ án Tốt nghiệp**: **Trung Tâm Hỗ Trợ Ra Quyết Định Kinh Doanh Bán Lẻ (`/decisions`)** cùng các cánh tay thực thi khép kín của nó (`/purchasing`, `/inventory`, `/products`, `/messages`, `/dashboard` và `shop.ducnamdev.site`) trong dự án **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`).

### Trọng tâm học thuật & thực tiễn của Đồ án
Tên đề tài là **"Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo"**. Vì vậy, phân hệ `/decisions` phải thể hiện đẳng cấp vượt trội cả về **chiều sâu toán học / thuật toán tối ưu nguồn vốn**, **khả năng thực thi khép kín tác động thật 100% lên dữ liệu vận hành – tiền mặt – trang bán hàng**, **mô phỏng What-if & tham mưu AI trực tiếp**, lẫn **tự động đo lường hiệu quả tài chính (ROI) sau quyết định**, đồng thời trình bày trên một **giao diện sáng, giàu sắc thái phân cấp, nhìn 3 giây hiểu ngay chỉ số cốt lõi (Key Data)**.
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cùng toàn bộ container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`. Nếu có migration Alembic, bắt buộc sao lưu PostgreSQL trên `server-pc` trước khi `alembic upgrade head`.
   - Giao diện 100% tiếng Việt chuẩn chính tả, rõ nghĩa kinh doanh; tuyệt đối không hiển thị bất kỳ nhãn cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
2. **Kỷ luật Trung Thực Khoa Học, Kế Toán Tiền – Hàng & Bảo Mật Phân Quyền (`AGENTS.md` Rules 6 & 8):**
   - Không gọi công thức trung bình/tham chiếu là mô hình AI: gắn nhãn phương pháp minh bạch (`"Dự báo nhu cầu ML"`, `"Nhịp bán thực tế"`, `"Ước tính chuẩn chuỗi / nhóm hàng"`), giữ `UNVERIFIED_LLM_OUTPUT` trong structured metadata API của lời khuyên LLM, nhưng **100% thẻ quyết định phải tính toán ra đầy đủ con số cụ thể, chấm dứt hoàn toàn dấu gạch ngang trống `—`!**
   - **Toàn vẹn tiền bạc & tồn kho:** Điều chuyển nội bộ (`Kho tổng → Cơ sở` hoặc `Cơ sở dư → Cơ sở thiếu`) tốn **`0 ₫` tiền mua hàng mới** (không trừ quỹ mua hàng). Chỉ khi duyệt **Nhập hàng từ Nhà cung cấp** mới ghi nhận `SupplierPaymentDisbursement` trừ tiền thực chi ngay trên hệ thống!
   - Áp dụng chặt chẽ phân quyền RBAC & phạm vi chi nhánh (`UserLocationScope`, `finance:view_cost`, `decisions:approve`, `inventory:write`, `products:write`) tại tầng Backend cho mọi API đọc và thực thi.
</strict_rules>

---

<architectural_blueprint>

## TRỤ CỘT 1 — BỘ NÃO TÍNH TOÁN 100% CHỈ SỐ, THÁC NƯỚC BÙ HÀNG 3 TẦNG TỐI ƯU VỐN & QUY ĐỔI GIÁ TRỊ TIỀN MẶT (`VND IMPACT`)

Nâng cấp toàn diện `services/api/app/modules/recommendations/policy_rows.py`, `policy_cards.py`, `policy_schemas.py` và `services/api/app/modules/replenishment/service.py`:

### 1.1. Chấm Dứt Hoàn Toàn Dấu `—` & Lỗi Thiếu Điều Khoản Cung Ứng
1. **Đồng bộ tự động Điều khoản Nhà cung cấp (`SupplierProductTerm`) & Giá vốn tham chiếu:**
   - Đảm bảo 100% sản phẩm `ACTIVE` trong danh mục (bao gồm toàn bộ 50+ sản phẩm mới) đều có `SupplierProductTerm` ưu tiên hợp lệ gắn với `Supplier` đúng nhóm ngành hàng và `unit_cost` chuẩn xác (`< selling_price`). Không còn bất kỳ thẻ thiếu hàng nào bị kẹt vô lý ở trạng thái *"Chưa đủ cấu hình / Chưa chốt được số lượng"*.
2. **Động cơ Tính Sức Bán 3 Tầng Minh Bạch (`daily_units > 0` cho 100% mặt hàng):**
   - **Tầng 1 (`FORECAST`):** Tốc độ dự báo sản lượng từ mô hình ML khi đủ chuỗi quan sát.
   - **Tầng 2 (`RECENT_SALES`):** Sản lượng bán thực tế tại cơ sở (gộp cả đơn quầy `SalesOrder`, đơn vận hành `OperationalSaleOrder` và đơn trực tuyến `CommerceOrder` đã xác nhận) chia cho số ngày mở bán thực tế (cửa sổ tối thiểu `7` ngày để món mới không bị chia loãng cho 30 ngày).
   - **Tầng 3 (`BENCHMARK`):** Khi cơ sở chưa phát sinh đơn trong kỳ cho mặt hàng mới, tự động lấy nhịp bán bình quân mỗi cơ sở của mặt hàng đó trên toàn chuỗi hoặc nhịp quay vòng chuẩn từ định mức `reorder_level` (`max(round(minimum_stock / 7, 1), 1.0)`), gắn nhãn rõ `"Sức bán ước tính"`.
   - Từ đó **mọi thẻ luôn tính đầy đủ:** `Sức bán/ngày`, `Đủ bán trong (ngày)`, `Mức tồn an toàn mục tiêu (target_stock_units)` và `Số lượng thiếu cần bù (required_units)`.

### 1.2. Thác Nước Bù Hàng 3 Tầng Tiết Kiệm Tiền Mặt Tuyệt Đối (`Kho Tổng` → `Cơ Sở Dư Thừa` → `Nhập Mới NCC`)
Khi một cơ sở bán lẻ thiếu `required_units > 0`, thuật toán bắt buộc phân bổ nguồn hàng theo đúng thứ tự tối ưu dòng tiền của doanh nghiệp (có khấu trừ tồn đã phân bổ theo thứ tự ưu tiên khẩn cấp để không lấy trùng 1 thùng hàng cho 2 nơi):
1. **Ưu tiên số 1 — Rút từ `Kho tổng` (`TRANSFER_FROM_CENTRAL`, chi tiền mới = `0 ₫`):**
   - Nếu `Kho tổng` có tồn khả dụng `central_transferable > 0`, lấy tối đa `transfer_central_qty = min(required_units, central_transferable)`.
2. **Ưu tiên số 2 — Luân chuyển chéo từ `Cơ sở anh em đang tồn ứ cao` (`TRANSFER_FROM_PEER_STORE`, chi tiền mới = `0 ₫`):**
   - Nếu sau khi rút Kho tổng mà vẫn còn thiếu (`rem = required_units - transfer_central_qty > 0`), tự động quét các Cơ sở bán lẻ khác có mặt hàng đó đang **dư thừa vượt mức an toàn (`days_of_cover >= 45 ngày` và `surplus = sellable - max(minimum_stock * 2, ceil(daily_rate * 21)) > 0`)**!
   - Nếu tìm thấy Cơ sở dư lớn nhất, đề xuất điều chuyển chéo `transfer_peer_qty = min(rem, peer_surplus)` từ Cơ sở dư sang Cơ sở thiếu — vừa cứu cháy hàng, vừa giải phóng hàng ế mà không tốn 1 đồng mua mới!
3. **Ưu tiên số 3 — Nhập mua mới từ `Nhà cung cấp` (`BUY_FROM_SUPPLIER`, trừ tiền thực chi `-VND`):**
   - Chỉ phần còn thiếu cuối cùng `buy_qty = required_units - transfer_central_qty - transfer_peer_qty > 0` (hoặc khi chính Kho tổng cần nhập dự trữ) mới đề xuất lập phiếu nhập hàng từ Nhà cung cấp với số tiền dự kiến `buy_qty * unit_cost_vnd`!
- **Hiển thị rành mạch ngay trên Thẻ `/decisions` (`PolicyDecisionCard`):**
  - Khi **Kho tổng / Cơ sở khác đủ hàng (`buy_qty == 0`)**: Thẻ mang sắc **Xanh Dương Điều Chuyển**, ghi rõ *"Kho tổng đang sẵn **740 gói** → Điều chuyển **20 gói** về cơ sở (**Chi tiền mới: 0 ₫** · Tiết kiệm **X ₫** vốn nhập hàng)"*, nút chính là **`🚚 Điều chuyển từ Kho tổng (20 gói) →`** — **tuyệt đối ẩn nút chính giục mua ngoài!**
  - Khi **Kết hợp Điều chuyển + Nhập thêm phần thiếu (`transfer_qty > 0` và `buy_qty > 0`)**: Ghi tách bạch 2 nguồn và hiện rõ cặp nút thực thi từng bước.
  - Khi **Kho tổng & nội bộ đã hết (`transfer_qty == 0, buy_qty > 0`)**: Thẻ mang sắc **Đỏ / Cam Khẩn**, ghi rõ *"Kho tổng đã hết (**0** đơn vị) → Cần nhập mới **B** đơn vị từ **[Tên NCC]** · Tổng chi dự kiến: **-Y ₫** (Lãi gộp lô hàng dự kiến: **+L ₫**)"*, nút chính là **`📦 Nhập hàng ngay (-Y ₫) →`**.

### 1.3. Huy Hiệu Quy Đổi Giá Trị Bằng Tiền (`VND Impact Badge`) & Tín Hiệu Khách Hàng Online Trên Mọi Thẻ
Mở rộng `PolicyCard` trả về `financial_impact_vnd: int`, `financial_impact_label_vi: str`, `capital_saved_vnd: int`, `online_waiting_customers: int`:
- **Thẻ Bù hàng / Điều chuyển:** `💰 Bảo vệ ~1.850.000 ₫ doanh thu (7 ngày)` (+ `Tiết kiệm 1.200.000 ₫ tiền nhập mới` nếu điều chuyển).
- **Thẻ Xả cận hạn / Tồn cao:** `🛡️ Thu hồi ~960.000 ₫ tiền hàng trước khi hết hạn`.
- **Thẻ Rà soát giá bán lỗ / Biên mỏng:** `🩸 Ngăn thất thoát ~420.000 ₫ lãi gộp / kỳ`.
- **Tín hiệu trực tuyến từ Shop:** Nếu mặt hàng có khách bấm *"Báo khi có hàng"*, tìm kiếm nhiều hoặc giỏ hàng chờ trên `shop.ducnamdev.site`, gắn huy hiệu nổi **`🔥 X khách đang chờ mua online`** và đẩy độ ưu tiên lên đầu!

---

## TRỤ CỘT 2 — THỰC THI KHÉP KÍN THẬT 100% CHO TẤT CẢ CÁC LOẠI QUYẾT ĐỊNH (`TRUE CLOSED-LOOP EXECUTION`)

Biến mọi nút bấm trên `/decisions` thành hành động nghiệp vụ thực tế thay đổi tồn kho, dòng tiền, giá bán, khuyến mãi Shop và thông báo nội bộ ngay lập tức:

### 2.1. Nhảy Sang Mẫu Nhập Hàng Điền Sẵn 100% (`/purchasing`) · Tự Điều Chỉnh · Ấn "Duyệt" Trừ Tiền Hệ Thống Ngay
1. **Xóa sổ hoàn toàn lỗi Race Condition mở mẫu trống** trong `apps/web/src/components/purchasing/purchasing-view.tsx` và `quick-receipt-modal.tsx`:
   - Chờ `workspace` (`products`, `locations`, `suppliers`) sẵn sàng rồi tự động điền đầy đủ 100%: **Cơ sở/Kho nhận**, **Nhà cung cấp ưu tiên** (luôn có sẵn từ `SupplierProductTerm`), **Mặt hàng**, **Số lượng cần nhập `buy_qty`**, **Đơn giá nhập**, **Chế độ chi trả đủ 100% (`PAY_FULL`)**.
2. **Cho phép tự do chỉnh sửa & Hiển thị Bảng Đối Chiếu Dòng Tiền Trước → Sau Khi Trừ:**
   - Ở đầu mẫu có khung **Căn cứ từ Hỗ trợ quyết định** (ghi rõ tồn cơ sở, tồn Kho tổng, sức bán; nếu người dùng cố mở nhập mới khi Kho tổng vẫn còn hàng thì hiện nút nhắc màu xanh chuyển nhanh sang *Điều chuyển `0 ₫`*).
   - Người dùng chỉnh sửa thoải mái Số lượng (`- / +`, chip *Đủ 7/14/30 ngày*, gõ số), Đơn giá nhập, Giá bán mới, Nhà cung cấp, thêm sản phẩm khác.
   - **Bảng Đối Chiếu Tiền Mặt Trực Tiếp (`tabular-nums`):** Hiển thị rõ **`Dòng tiền vận hành hiện có (A ₫)` − `Tiền trừ cho phiếu nhập này (B ₫)` = `Dòng tiền còn lại sau duyệt (A − B ₫)`** cùng **`Tồn kho cơ sở: Trước → Sau`**.
   - Ấn **`✓ Duyệt Nhập Hàng & Trừ Tiền Ngay (-B ₫)`**: Ghi sổ nhập kho + tạo phiếu thực chi `SupplierPaymentDisbursement` trừ tiền ngay trên `/purchasing` & `/dashboard`, cộng tồn kho, phát xung Real-Time và gỡ thẻ thiếu hàng khỏi `/decisions`!

### 2.2. Nhảy Sang Mẫu Điều Chuyển Kho Điền Sẵn 100% (`/inventory?tab=transfers`) & Ấn "Duyệt Điều Chuyển" 1 Chạm (`0 ₫`)
1. Bổ sung endpoint **`POST /api/v1/inventory/transfers/quick-execute`** (và đăng ký vào `apps/web/src/lib/auth/bff.ts`):
   - Thực thi nguyên tử `SELECT ... FOR UPDATE`, chọn lô chuẩn **FEFO**, trừ tồn `Kho xuất` (Kho tổng hoặc Cơ sở dư), cộng tồn `Cơ sở nhận`, ghi sổ `StockMovement` 2 chiều với **chi phí mua mới = `0 ₫`**!
2. Trên `/inventory?tab=transfers`: đọc đầy đủ query `fromDecision=1&sourceId=...&destinationId=...&productId=...&qty=...`, điền sẵn đúng Kho xuất, Cơ sở nhận, Sản phẩm và **đúng Số lượng đề xuất** (cho phép tự chỉnh sửa), hiện rõ đối chiếu tồn 2 kho Trước → Sau & `Chi tiền mua mới: 0 ₫`, chỉ cần ấn **`✓ Duyệt & Điều Chuyển Ngay`** là hoàn tất trong 1 chạm!

### 2.3. Thực Thi Thật Quyết Định Giá Bán (`REVIEW_PRICE`), Xả Lô / Kích Cầu (`CLEAR_STOCK`) & Nâng Ngưỡng Tồn (`RAISE_MIN_STOCK`)
Thay thế cơ chế cũ chỉ ghi văn bản trong `policy_actions.py` bằng **thực thi vận hành thật có kiểm soát** (kèm endpoint thực thi chính sách khép kín đăng ký đầy đủ vào BFF):
1. **Khi Duyệt Thẻ `Rà Soát Giá Bán` (`REVIEW_PRICE`):**
   - Trong hộp duyệt trên `/decisions`, hiển thị Giá vốn · Giá bán hiện tại · **Ô nhập Giá bán mới điền sẵn** (cho phép Chủ doanh nghiệp tự chỉnh giá, xem trực tiếp Biên lãi gộp mới `%` và `+₫/đơn vị`).
   - Khi ấn **`✓ Duyệt & Cập Nhật Giá Bán Mới`**, Backend **cập nhật thật `Product.selling_price`**, ghi `ProductPriceAudit` (lưu giá cũ để có thể bấm *Hoàn tác giá* nếu cần), xóa cache catalog để giá mới hiện ngay ngoài `shop.ducnamdev.site` & POS, đồng thời bắn thông báo Chính sách giá vào `/messages` cho Quản lý cơ sở!
2. **Khi Duyệt Thẻ `Xả Lô Cận Hạn / Giải Phóng Tồn Cao` (`CLEAR_STOCK`):**
   - Trong hộp duyệt, điền sẵn `% ưu đãi đề xuất` (cho phép tự chỉnh `% giảm`, luôn hiển thị rõ *Giá sau giảm* so với *Giá vốn* để người chủ biết đang còn lãi hay xả thu hồi vốn) và cho phép tích chọn kênh kích cầu thực tế:
     - `[x] Mở ưu đãi Xả cận hạn / Khuyến mãi giảm giá trực tiếp trên Website Bán Hàng (shop.ducnamdev.site)` *(tự động tạo/duyệt `CommerceExpiryMarkdownOffer` cho lô cận hạn hoặc tạo chiến dịch khuyến mãi/Voucher theo sản phẩm thật trên Shop!)*
     - `[x] Ban hành Chỉ đạo Chính sách xả tồn xuống Quản lý cơ sở tại quầy` *(gửi thông báo chính sách có nút xác nhận thi hành vào mục `Trao đổi nội bộ -> Kế hoạch & Chính sách` của Quản lý cơ sở đó!)*.
3. **Khi Duyệt Thẻ `Nâng Ngưỡng Tồn Tối Thiểu` (`RAISE_MIN_STOCK`):**
   - Cho phép tự chỉnh mức tồn tối thiểu mới và khi ấn **`✓ Duyệt & Áp Dụng Định Mức Mới`**, **cập nhật thật `StockBalance.reorder_level`** của mặt hàng tại cơ sở đó trong DB!

---

## TRỤ CỘT 3 — BỘ TỐI ƯU GIỎ QUYẾT ĐỊNH THEO NGÂN SÁCH TIỀN MẶT & DUYỆT GỘP 1 CHẠM (`SMART BUDGET-CONSTRAINED BATCH OPTIMIZER`)

Xây dựng tính năng đắt giá bậc nhất cho Chủ doanh nghiệp bận rộn và cực kỳ ấn tượng về mặt thuật toán khi bảo vệ đồ án:
1. **Backend Endpoint `POST /api/v1/decisions/policy-board/optimize-batch` & `POST /api/v1/decisions/policy-board/execute-batch` (đăng ký vào `apps/web/src/lib/auth/bff.ts`):**
   - Đầu vào `optimize-batch`: `budget_vnd: int`, `location_id: str | None`, `horizon_days`, `include_zero_cost_actions: bool = True`.
   - Thuật toán tối ưu hóa đa mục tiêu:
     - **Nhóm 0 ₫ (Không tốn ngân sách tiền mặt):** Gom toàn bộ các lệnh *Điều chuyển từ Kho tổng / Liên cơ sở*, *Sửa giá bán dưới giá vốn* và *Xả lô cận hạn khẩn cấp*.
     - **Nhóm Cần Chi Tiền Nhập Hàng (`buy_qty > 0`):** Tính điểm hiệu quả trên mỗi đồng vốn `priority_score = (urgency_weight * protected_gross_profit_vnd) / max(estimated_buy_cost_vnd, 1)`, giải bài toán phân bổ ngân sách để chọn ra danh sách mặt hàng nhập tối ưu sao cho **`Σ estimated_buy_cost_vnd <= budget_vnd`** mà bảo vệ được doanh thu & lãi gộp lớn nhất!
   - Đầu vào `execute-batch`: Danh sách các mục Chủ doanh nghiệp đã rà soát/tích chọn (cho phép sửa số lượng từng dòng trước khi chốt) → Thực thi nguyên tử: gom các dòng nhập mua cùng Nhà cung cấp & Nơi nhận thành các phiếu nhập kho nhanh (trừ đúng tổng tiền vào dòng tiền hệ thống), thực thi các phiếu điều chuyển nội bộ `0 ₫`, cập nhật giá/xả tồn và gửi thông báo chính sách xuống các cơ sở!
2. **Giao diện `⚡ Lập Phương Án Tối Ưu Theo Ngân Sách` ngay trên `/decisions`:**
   - Thanh thẻ thông minh gọn đẹp trên đầu bảng quyết định: hiển thị **Dòng tiền vận hành hiện có**, ô nhập nhanh **Ngân sách chi nhập hàng đợt này** (kèm các chip nhanh `10 triệu`, `20 triệu`, `50 triệu`, `Tối đa theo dòng tiền`) và nút **`⚡ Tính phương án tối ưu`**.
   - Mở ra Bảng Phương Án Tối Ưu Rõ Ràng (chia 2 phần: *Hành động 0 ₫ tiết kiệm vốn* & *Danh mục nhập hàng tối ưu trong ngân sách*), hiện rõ **Tổng tiền sẽ trừ hệ thống · Tổng vốn tiết kiệm nhờ điều chuyển · Tổng doanh thu bảo vệ được**, cho phép bỏ tích / chỉnh số lượng bất kỳ dòng nào và ấn **`✓ Duyệt Thực Thi Gộp Toàn Bộ`**!

---

## TRỤ CỘT 4 — MÔ PHỎNG `WHAT-IF` TỨC THÌ & CỐ VẤN AI STREAMING TRỰC TIẾP TRÊN THẺ QUYẾT ĐỊNH

Nâng cấp ngăn **`PolicyEvidenceDrawer` (`Xem căn cứ & Tham mưu AI`)** của mọi thẻ quyết định:
1. **Thanh Kéo Mô Phỏng `What-If` Thời Gian Thực (`Inline What-If Simulator` — 0 độ trễ, tính toán tức thì trên client khớp công thức chuẩn):**
   - Với thẻ *Bù hàng / Điều chuyển / Nhập hàng*: Kéo thanh Số lượng bổ sung → xem ngay biểu đồ & 4 con số động: **Số ngày đủ bán mới · Tiền mặt cần chi (`0 ₫` nếu trong tầm Kho tổng, `-X ₫` cho phần vượt Kho tổng phải mua ngoài!) · Lãi gộp dự kiến thu về · Cảnh báo rủi ro tồn quá 45 ngày**.
   - Với thẻ *Xả tồn / Rà soát giá*: Kéo thanh `% Ưu đãi` hoặc `Giá bán mới` → xem ngay: **Giá bán thực tế · Lãi/Lỗ trên mỗi sản phẩm (`₫` & `%`) · Sản lượng hòa vốn cần bán · Tổng tiền mặt thu hồi được**.
   - Nút **`Áp dụng con số vừa mô phỏng →`** truyền thẳng con số người dùng vừa kéo ưng ý sang biểu mẫu Nhập hàng / Điều chuyển / Đổi giá!
2. **Khối `🤖 Cố Vấn AI Phân Tích Nhanh Quyết Định Này` (Streaming từng chữ mượt mà):**
   - Tạo endpoint streaming **`POST /api/v1/decisions/policy-board/ai-advise/stream`** (kèm Next.js unbuffered SSE/stream route trong `apps/web/src/app/api/v1/decisions/policy-board/ai-advise/stream/route.ts`):
     - Grounded 100% trên hồ sơ số liệu thật của mặt hàng & cơ sở đang mở (tồn cơ sở, tồn Kho tổng, tồn các cơ sở anh em, chuỗi bán 14 ngày, lô hạn dùng, giá nhập – giá bán, số khách chờ mua & đánh giá trên Shop).
     - Khi người chủ bấm **`🤖 Nhờ AI phân tích sâu`**, chữ chảy ra trực tiếp đến đâu hiển thị đến đấy (3 mục ngắn gọn, sắc bén: *1. Chẩn đoán cốt lõi · 2. Phương án tối ưu dòng tiền · 3. Rủi ro cần lưu ý*), có fallback phân tích định lượng chuẩn xác nếu gateway LLM tạm bận.

---

## TRỤ CỘT 5 — BẢNG ĐIỂM TỰ ĐỘNG ĐO LƯỜNG HIỆU QUẢ SAU QUYẾT ĐỊNH (`AUTO-ROI OUTCOME SCOREBOARD`) & THÔNG BÁO CHÍNH SÁCH XUỐNG QUẢN LÝ CƠ SỞ

1. **Tự Động Đo Lường Hiệu Quả Không Cần Nhập Tay (`/decisions?tab=outcomes` & `GET /api/v1/decisions/policy-board/auto-outcomes`):**
   - Xây dựng bảng tổng kết **Hiệu Quả Ra Quyết Định Tự Động** ngay đầu khu *Thực thi & Kết quả sau áp dụng*:
     - Tự động quét các phiếu Điều chuyển, Phiếu nhập hàng từ quyết định, Lịch sử đổi giá/xả lô và Chính sách đã duyệt trong `7 / 30 ngày` qua để đối chiếu tự động dữ liệu bán hàng & tồn kho **Trước vs Sau khi quyết định**:
       1. **Tổng số quyết định đã thực thi hoàn tất**
       2. **Tổng vốn tiền mặt tiết kiệm được nhờ điều chuyển nội bộ (`+VND`)**
       3. **Doanh thu thực tế phát sinh trên các mặt hàng sau khi được bù hàng / xả cận hạn (`+VND`)**
       4. **Số mặt hàng đã thoát nguy cơ đứt hàng / thoát bán lỗ thành công**.
2. **Liên Thông Tức Thì Với Quản Lý Các Cơ Sở Qua `Trao Đổi Nội Bộ -> Kế Hoạch & Chính Sách` (`/messages`):**
   - Mỗi khi Admin / Chủ doanh nghiệp duyệt một quyết định áp dụng cho một cơ sở (Điều chuyển hàng về cơ sở, Đổi giá bán, Mở đợt xả lô cận hạn, Nâng định mức tồn), hệ thống tự động tạo/cập nhật thông báo rõ ràng trong phần **Kế hoạch & Chính sách** của `/messages` gửi tới Quản lý cơ sở đó (kèm phát xung Real-Time nhảy badge thông báo ngay trên màn hình Quản lý cơ sở!).

---

## TRỤ CỘT 6 — THIẾT KẾ GIAO DIỆN `/decisions` ĐẸP, GIÀU MÀU SẮC PHÂN CẤP & TẬP TRUNG 100% VÀO KEY DATA

- Thiết kế lại diện mạo trang `/decisions` sáng sủa, hiện đại, chuyên nghiệp chuẩn **Enterprise Decision Command Center**:
  - **Thanh KPI Tổng Quan Quyết Định Ở Đầu Trang (4 Thẻ Màu Sắc Trực Quan):**
    1. **Cần bù hàng khẩn (`Đỏ/Cam`):** Tổng mặt hàng sắp đứt + Doanh thu có nguy cơ mất nếu không bù.
    2. **Có thể điều chuyển `0 ₫` ngay (`Xanh Dương`):** Số mặt hàng Kho tổng / Cơ sở khác đang sẵn hàng + Số tiền vốn tiết kiệm được.
    3. **Cần xả cận hạn & Sửa giá lỗ (`Vàng Hổ Phách / Tím`):** Số lô cận hạn / món bán lỗ + Số vốn có thể thu hồi.
    4. **Hiệu quả đã thực thi (`Xanh Ngọc Lục Bảo`):** Số quyết định đã xử lý trong kỳ + Vốn/Doanh thu đã bảo vệ.
  - **Thẻ Quyết Định (`PolicyDecisionCard`) Thông Thoáng, Nhìn 3 Giây Hiểu Ngay:**
    - Header phân màu rõ theo bản chất hành động (**Xanh Dương** = Điều chuyển `0 ₫` · **Đỏ/Cam** = Kho tổng hết, cần Nhập mua trừ tiền · **Hổ Phách** = Xả cận hạn/tồn cao · **Tím** = Sửa giá bán lỗ · **Lục Bảo** = Sức mua tăng vọt).
    - 4 ô chỉ số Key Data sắc nét (`Tồn tại cơ sở`, `Tồn Kho tổng / Cơ sở dư`, `Sức bán/ngày` kèm biểu đồ cột mini, `Đủ bán trong` kèm thanh tiến độ màu), **Huy hiệu Tiền Mặt Tác Động (`VND Impact`)**, câu Đề xuất in đậm giải thích rõ lý do và **1 Nút Hành Động Chính Đúng Nghiệp Vụ Nhất**!
  - Responsive hoàn hảo trên cả Desktop (`1440px`), Tablet (`768px`) và Mobile (`375px` — các dải chọn cơ sở cuộn ngang mượt, không tràn ngang `0px`).

---

## QUY TRÌNH KIỂM THỬ NGHIÊM NGẶT & DEPLOY LÊN PRODUCTION (`https://retail.ducnamdev.site` & `https://shop.ducnamdev.site`)

1. **Kiểm thử Backend (`pytest`):**
   - Viết bộ test đầy đủ kiểm chứng:
     1. Thác nước 3 tầng: Kho tổng còn hàng → `TRANSFER_FROM_CENTRAL` (`0 ₫`); Kho tổng = 0 nhưng Cơ sở khác dư lớn → `TRANSFER_FROM_PEER_STORE` (`0 ₫`); Cả hai đều hết → `BUY_FROM_SUPPLIER` (tính chuẩn tiền dự kiến trừ); `daily_units` và `days_of_cover` luôn có giá trị hợp lệ 100%.
     2. Thực thi khép kín cả 5 luồng: Nhập hàng nhanh trừ đúng `net_operating_cashflow_vnd`; Điều chuyển nhanh 1 bước (`quick-execute`) cập nhật đúng tồn 2 đầu `0 ₫` chi mới; Duyệt sửa giá cập nhật thật `Product.selling_price` + `ProductPriceAudit`; Duyệt xả lô bật ưu đãi thật trên Shop + gửi chỉ đạo chính sách sang `/messages`; Duyệt nâng định mức cập nhật thật `StockBalance.reorder_level`.
     3. Thuật toán `optimize-batch` không bao giờ vượt `budget_vnd` cho phần mua mới và luôn lấy tối đa các lệnh điều chuyển `0 ₫`; `auto-outcomes` trả về bảng điểm ROI tự động chính xác.
2. **Kiểm thử Frontend & Nghiệm thu Trình duyệt thật:**
   - Chạy `npm run lint`, `npx tsc --noEmit`, `npm run build` và BFF tests đạt **PASS 100%**.
   - Kiểm tra trực tiếp từng luồng bấm trên trình duyệt để chắc chắn biểu mẫu Nhập hàng & Điều chuyển luôn điền sẵn 100% không bao giờ trống, sửa được mọi ô, ấn Duyệt trừ tiền / chuyển kho ngay lập tức, thanh kéo `What-if` mượt, Cố vấn AI stream từng chữ và bảng điểm ROI hiển thị số liệu thật rõ ràng.
3. **Deploy lên `server-pc` (`https://retail.ducnamdev.site` & `https://shop.ducnamdev.site`):**
   - Sao lưu PostgreSQL (nếu có migration), đồng bộ code lên `server-pc`, rebuild `api`, `web` (và `storefront` nếu có thay đổi liên quan) trong project `infra`.
   - Kiểm tra trực tiếp HTTPS trên `https://retail.ducnamdev.site/decisions`, `/purchasing`, `/inventory`, `/messages` và `https://shop.ducnamdev.site`; xác nhận `9router` (`localhost:20128`) và toàn bộ container `tp-*` trên `server-pc` nguyên vẹn 100%.
</architectural_blueprint>
