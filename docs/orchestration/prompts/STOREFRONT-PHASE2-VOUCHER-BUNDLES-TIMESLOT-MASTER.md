# PROMPT GIAI ĐOẠN 2 — VÍ VOUCHER 1 CHẠM, THANH TIẾN ĐỘ BÙ ĐƠN, COMBO BỮA ĂN (CASCADE FLY), KHUNG GIỜ GIAO HÀNG & ĐIỂM THƯỞNG

> **Tên gói:** `STOREFRONT-PHASE2-VOUCHER-BUNDLES-TIMESLOT`
> **Điều kiện tiên quyết:** Đã hoàn tất Giai đoạn 1 (`CartMotionProvider`, `Fly-to-Cart`, `Mini-Cart Drawer`, `AnimatedVndCounter`, `Guest Cart`).
> **Đích bàn giao:** Cục bộ & Máy chủ chạy thật **`https://shop.ducnamdev.site`** + **`https://retail.ducnamdev.site`** (`server-pc`, giữ nguyên `tp-9router :20128`, TPONE, Cloudflare tunnels và `9router :20128` laptop).
> **Tác động schema DB:** 1 migration Alembic additive & idempotent sạch cho **Khung giờ giao hàng** (`delivery_slot_date`, `delivery_slot_code`, `delivery_slot_label_vi` trên `commerce_orders`) và **Sổ điểm thưởng hội viên** (`storefront_loyalty_accounts`, `storefront_loyalty_ledger`). Bắt buộc sao lưu PostgreSQL trước khi migrate!

---

## 1. Mục tiêu sản phẩm & Thẩm mỹ

Biến **`https://shop.ducnamdev.site`** thành một siêu thị trực tuyến có **động cơ tăng giá trị đơn hàng (AOV)** và **độ tinh xảo giao diện ngang tầm Shopee / AEON Eshop / WinMart**:

1. **Ví Voucher công khai & Tự chọn mã lợi nhất:** Khách không bao giờ phải tự nhớ hay gõ tay mã coupon — nhìn thấy ngay thẻ Voucher thiết kế dạng **cuống vé hiện đại (perforated ticket)**, bấm 1 chạm để lưu/áp dụng và có nhãn *"Tiết kiệm tốt nhất"* do server tính toán thật.
2. **Thanh tiến độ ưu đãi + Gợi ý bù đơn thông minh:** Thanh tiến độ xanh ngọc chạy mượt trong Mini-Cart và `/cart` báo chính xác còn thiếu bao nhiêu tiền để đạt ngưỡng giảm giá/ưu đãi, gắn nút gọi thẳng **Recommender lọc các món bổ trợ vừa tầm tiền thiếu**.
3. **Kệ "Đi chợ theo Bữa ăn & Chu trình" (Shoppable Bundles) kèm hiệu ứng Bay Liên Hoàn (`Cascade Fly-to-Cart`):** Mua trọn bộ 3–5 món bằng 1 chạm (cho phép bỏ tích món đã có sẵn ở nhà), khi bấm *Thêm cả bộ* các ảnh sản phẩm nhỏ nối đuôi nhau bay vào giỏ hàng cực kỳ sống động.
4. **Đơn giá quy đổi minh bạch (`/100g`, `/100ml`, `/chiếc`):** Tự động tính từ `pack_spec` để khách thấy ngay mua chai lớn/lốc/thùng hời hơn bao nhiêu %.
5. **Chọn Khung giờ giao hàng / nhận quầy (Delivery Time Slots)** tại `/checkout` với **viên thuốc trượt mượt (`Sliding Pill`)**.
6. **Hệ thống Điểm thưởng & Hạng hội viên minh bạch (Member Loyalty):** Tích điểm tự động từ đơn đã thanh toán (trừ hoàn trả), nâng hạng *Thành viên → Bạc → Vàng → Kim cương* và cho phép đổi điểm trừ tiền ngay tại `/checkout` (mọi số tiền do server tính & kiểm chứng, chống trừ âm / chống dùng trùng!).

---

## 2. Đặc tả chi tiết Thẩm mỹ & Chuyển động (Motion & UI Craft)

### 2.1. Thẻ Voucher Cuống Vé & Hiệu Ứng Đóng Dấu (`Voucher Ticket Stamp`)
- Thiết kế thẻ Voucher nền sáng `#FFFFFF`, viền trái dày `#15803D` (hoặc `#D97706` cho Flash Voucher) có **2 vết khuyết bán nguyệt đối xứng ở hai mép** tạo dáng cuống vé siêu thị sang trọng, đường nét đứt `border-dashed border-[#CBEAD6]` chia phần giá trị giảm (`-20K`, `-10%`) và điều kiện (`Đơn từ 250.000 ₫ · HSD 31/12`).
- **Micro-animation khi bấm `Áp dụng`:**
  - Nút chuyển sang huy hiệu `✓ Đã áp dụng` với hiệu ứng đóng dấu đàn hồi (`scale(1.18) -> scale(0.96) -> scale(1)` trong `260ms`).
  - Viền thẻ phát sáng nhẹ 1 nhịp (`box-shadow` xanh ngọc tan trong `500ms`), và tổng thanh toán lập tức cuộn giảm bằng `AnimatedVndCounter` kèm pill `Bạn tiết kiệm thêm X ₫`.

### 2.2. Thanh Tiến Độ Ưu Đãi Chảy Mượt (`Liquid Threshold Progress Bar`)
- Đặt ở đầu Mini-Cart Drawer và đầu khung *Tóm tắt thanh toán* ở `/cart`:
  - Thanh bar nền `#E9F7EE`, lõi fill gradient `#16A34A -> #22C55E` co giãn mượt bằng `transform: scaleX(ratio)` (`transform-origin: left; transition: transform 420ms cubic-bezier(0.22, 1, 0.36, 1)`) kèm vệt sáng lướt dịu (`shimmer` 2.4s khi chưa đạt mốc).
  - Khi tiến độ chạm `100%`: thanh chuyển xanh đậm `#15803D`, icon `CheckCircle2` bật nảy và dòng trạng thái chuyển mượt: *"Tuyệt vời! Đơn của bạn đã đủ điều kiện giảm [X ₫]"*.
  - Khi chưa đủ `100%`: hiện rõ *"Thêm **[Y ₫]** nữa để nhận ưu đãi **[Tên ưu đãi]**"* + nút **`+ Chọn món bù đơn`** mở nhanh ngăn kéo/kệ ngang gồm 4 món bổ trợ (từ `storefront_recommender.py`) có giá gần `Y ₫` (bấm `+ Thêm` chạy ngay *Fly-to-Cart*!).

### 2.3. Hiệu Ứng Bay Liên Hoàn cho Combo (`Cascade Fly-to-Cart`)
- Mở rộng `CartMotionProvider` thêm hàm `triggerCascadeFlyToCart(items: { imageUrl, sourceElement }[])`:
  - Phóng tối đa 4 ảnh thu nhỏ nối tiếp nhau với độ trễ `90ms` giữa mỗi món (`0ms`, `90ms`, `180ms`, `270ms`), độ cong đỉnh parabol lệch nhẹ nhau `±18px` để tạo hiệu ứng dải sóng đẹp mắt thay vì đè khít lên nhau.
  - Khi món cuối cùng chạm đích, icon Giỏ hàng bật zoom mạnh hơn nhẹ (`scale(1.32)`) và nhảy số lượng tăng đúng tổng số món vừa thêm!

### 2.4. Viên Thuốc Trượt Chọn Khung Giờ (`Sliding Time-Slot Selector`)
- Tại Bước 2 của `/checkout`: các thẻ khung giờ (vd: *Giao nhanh trong 2 giờ*, *Hôm nay · 16:00–19:00*, *Sáng mai · 08:00–11:00*, *Chiều mai · 14:00–17:00*) có hiệu ứng chọn mượt (`ring-2 ring-[#15803D] bg-[#ECFDF5]`), vô hiệu hóa rõ ràng các khung giờ đã quá `order_cutoff_hhmm` của chi nhánh theo giờ Việt Nam (`UTC+7`) kèm nhãn nhỏ *"Đã qua khung giờ"*.

### 2.5. Vòng Tiến Độ Hạng Hội Viên (`Loyalty Tier Ring`)
- Trong `/account`: thẻ hội viên tối giản sang trọng (màu theo hạng: Xanh lá *Thành viên*, Xám ánh bạc *Bạc*, Vàng ấm *Vàng*, Ngọc lục bảo đậm *Kim cương*) với thanh tiến độ hạng cuộn mượt khi tải trang (`stroke-dashoffset` / `scaleX` `600ms`), hiển thị rõ điểm khả dụng, lịch sử cộng/trừ từng đơn hàng.

---

## 3. Thiết kế Backend & API chi tiết (Security-First)

1. **Ví Voucher công khai (`GET /api/v1/storefront/vouchers`):**
   - Đọc từ `marketing_campaigns` + `marketing_coupons` đang `ACTIVE`, trong khung ngày `start_date <= today_vn <= end_date`, kênh `ONLINE_STOREFRONT`/`OMNICHANNEL`, còn lượt sử dụng (`usage_limit_total` chưa đầy).
   - Hỗ trợ query tùy chọn `subtotal_vnd` & `location_id` để gắn cờ `is_eligible`, `amount_needed_vnd`, `estimated_discount_vnd` và sắp xếp **mã tiết kiệm tốt nhất lên đầu** (`is_best_choice: true`).
   - Khai báo `"vouchers": ["GET"]` trong `apps/storefront/src/lib/bff.ts`.
2. **Gợi ý bù đơn (`POST /api/v1/storefront/recommendations/cart` mở rộng tùy chọn `max_price_vnd`):**
   - Thêm trường tùy chọn `max_price_vnd: int | None = Field(default=None, ge=1000, le=50_000_000)` vào `PublicCartRecommendationsRequest`: khi có `max_price_vnd`, ưu tiên các sản phẩm bổ trợ có `selling_price_vnd <= max_price_vnd * 1.25` sắp gần ngưỡng bù đơn nhất!
3. **Shoppable Bundles (`GET /api/v1/storefront/bundles?location_id=...`):**
   - Xây dựng `services/api/app/modules/commerce/bundle_service.py`: định nghĩa 6–8 bộ nhu cầu bán lẻ tiêu biểu (*Nồi Lẩu Thái Gia Đình*, *Bữa Sáng Granola Sữa Chua Hy Lạp*, *Trọn Bộ Chăm Sóc Răng Miệng*, *Bộ Gội – Xả – Ủ Tóc Mượt*, *Bữa Mì Ý Chuẩn Vị*, *Bộ Chăm Sóc Bé Sơ Sinh*), tự động giải mã sang các sản phẩm **đang hoạt động, có ảnh xác minh và còn tồn thật tại `location_id`** bằng `catalog_service` pricing engine (chỉ hiển thị bộ còn ≥ 3 món khả dụng).
   - Khai báo `"bundles": ["GET"]` trong `apps/storefront/src/lib/bff.ts`.
4. **Đơn giá quy đổi (`apps/storefront/src/lib/unit-price.ts`):**
   - Hàm thuần (deterministic, có unit test) phân tích dung tích/khối lượng từ `pack_spec`/`product_name` (`640g`, `500ml`, `1.8L`, `hộp 10 quả`, `lốc 6 lon`) → trả về chuỗi gọn như `~24.800 ₫ / 100g` hoặc `~3.600 ₫ / quả` (chỉ hiển thị khi parse chắc chắn, tuyệt đối không đoán mò).
5. **Khung giờ giao hàng & nhận quầy (`GET /api/v1/storefront/stores/{location_id}/time-slots` + lưu vào `commerce_orders`):**
   - Tính danh sách khung giờ hợp lệ theo giờ Việt Nam (`UTC+7`), `open_time_hhmm`, `close_time_hhmm`, `order_cutoff_hhmm` và `prep_time_minutes` của cơ sở.
   - `CheckoutPreviewRequest` & `CheckoutCreateOrderRequest` nhận tùy chọn `delivery_slot_date` & `delivery_slot_code`; Backend xác thực khung giờ còn mở trước khi tạo đơn và lưu snapshot vào `commerce_orders` (hiển thị cả trên `/orders/[orderId]` lẫn `/website-admin` đơn hàng!).
6. **Sổ điểm hội viên (`storefront_loyalty_accounts` & `storefront_loyalty_ledger`):**
   - **Tích điểm (Server-side only):** Chỉ cộng điểm khi đơn chuyển `PAID` / `COMPLETED` (tính theo `1 điểm = 1.000 ₫` trên mỗi `100.000 ₫` thực thu hàng hóa, tức tỷ lệ quy đổi 1%, hoặc cấu hình rõ ràng), có `idempotency_key` chống cộng trùng, tự thu hồi điểm tương ứng nếu đơn bị hoàn tiền (`REFUNDED` / `PARTIALLY_REFUNDED`).
   - **Đổi điểm tại Checkout:** Thêm `redeem_points: int = Field(default=0, ge=0)` trong `CheckoutPreviewRequest` & `CheckoutCreateOrderRequest`; server khóa dòng `storefront_loyalty_accounts` bằng `SELECT ... FOR UPDATE`, giới hạn trần đổi tối đa (ví dụ ≤ 20% giá trị hàng hóa và ≤ số dư điểm khả dụng), không cho âm điểm, hoàn trả lại điểm ngay nếu đơn chưa thanh toán bị hủy hoặc hết hạn giữ chỗ!
   - Mở `GET /api/v1/storefront/account/loyalty` (khai báo trong `apps/storefront/src/lib/bff.ts`).

---

## 4. Quy tắc bắt buộc & Tiêu chí nghiệm thu

- **Migration an toàn:** Bắt buộc sao lưu PostgreSQL (Local và `server-pc`) trước khi chạy `alembic upgrade head`; migration phải additive, không sửa/xóa bảng hay dữ liệu cũ.
- **Bảo mật:** Không tin số điểm hay giá giảm gửi từ client; mọi phép tính tiền dùng `Decimal` + `ROUND_HALF_UP`; kiểm tra truy cập chéo tài khoản trên `/account/loyalty` và mã giảm giá.
- **Kiểm thử `pytest`:** Viết `services/api/tests/commerce/test_vouchers_bundles_slots_loyalty.py` kiểm chứng:
  - Ví voucher lọc đúng chiến dịch active/hết hạn/hết lượt và xếp hạng mã tiết kiệm nhất.
  - Bundle chỉ trả hàng còn tồn và đúng giá bán.
  - Khung giờ từ chối slot quá giờ cắt đơn.
  - Sổ điểm: tích điểm khi thanh toán (idempotent không cộng 2 lần), đổi điểm có khóa đồng thời chống trừ âm, tự hoàn điểm khi hủy đơn chưa thanh toán, tự thu hồi điểm khi hoàn tiền.
- **Build & Trình duyệt thật (`https://shop.ducnamdev.site`):** `tsc` `0`, `eslint` `0`, `next build` `0`; xác minh Desktop `1440×900` & Mobile `390×844` với `0` lỗi Console, `0` HTTP `>= 400`, `0` ảnh vỡ, hiệu ứng cuống vé Voucher, thanh tiến độ ưu đãi, Cascade Fly-to-Cart khi thêm Combo, và Sliding Time-Slot tại Checkout mượt ở cả Light & Dark mode. Giữ nguyên `9router :20128` và cập nhật `docs/PROJECT_STATUS.md`.
