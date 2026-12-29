# SIÊU PROMPT — LUỒNG VẬN CHUYỂN GIAO HÀNG TẬN NƠI CHUẨN SHOPEE · ĐỒNG BỘ REAL-TIME 2 CHIỀU GIỮA KHÁCH HÀNG & ADMIN/RETAIL · NÚT "ĐÃ NHẬN ĐƯỢC HÀNG" & PHIẾU ĐÁNH GIÁ CHẤT LƯỢNG DỊCH VỤ

<context>
Bạn là Principal E-Commerce Fulfillment & Real-Time Full-Stack Engineer (Python FastAPI + SQLAlchemy 2.0/Alembic + PostgreSQL + Next.js App Router + TypeScript strict) thực hiện tái thiết kế và đồng bộ thời gian thực toàn bộ **luồng Vận chuyển Giao hàng tận nơi (`DELIVERY`) sau thanh toán Online** xuyên suốt cả 3 mặt trận của hệ thống **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`):
1. **Giao diện Người mua (`apps/storefront` — `https://shop.ducnamdev.site`)**
2. **Giao diện Điều hành Đơn hàng trực tuyến của Retail & Quản lý cơ sở (`apps/web` `/orders` — `branch-orders-workspace.tsx` & `order-fulfillment-panel.tsx`)**
3. **Giao diện Quản trị Website / Admin Shop (`apps/web` `/website-admin` — `orders-panel.tsx` & `cskh-reviews-panel.tsx`)**

Mục tiêu cốt lõi là mang lại trải nghiệm theo dõi, giao nhận và đánh giá đơn hàng **mượt mà, trực quan, đồng bộ tức thì 2 chiều y hệt Shopee** ngay sau khi người mua đã thanh toán đơn giao tận nơi.
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` (`server-pc`).
   - **TUYỆT ĐỐI KHÔNG** `git push` / `git push --force`. Khi deploy lên `server-pc`, bắt buộc sao lưu PostgreSQL trước khi chạy `alembic upgrade head`.
   - Giao diện 100% tiếng Việt chuẩn xác, không hiển thị bất kỳ nhãn cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
2. **Toàn Vẹn Bảo Mật, Tiền Bạc & Tồn Kho (`Security-First`):**
   - Chỉ đơn hàng **đã được xác nhận thanh toán hợp lệ (`isPaidForDelivery`: `payment_status` đã thu đủ & `order_status == 'CONFIRMED'`)** mới được bước vào quy trình đóng gói & giao hàng.
   - Nút **`Đã nhận được hàng`** phía Khách hàng chỉ được phép gọi thành công khi: đúng chủ sở hữu tài khoản khách hàng của đơn đó (`order.customer_account_id == customer.id`), `fulfillment_mode == 'DELIVERY'`, đơn đã thanh toán hợp lệ, đã trừ xuất kho (`stock_deducted == True`) và đang ở trạng thái **`HANDED_TO_CARRIER` (`Đang giao hàng`)** — khóa dòng `SELECT ... FOR UPDATE` chống bấm trùng (idempotent nếu bấm lặp!).
   - Ngay khi khách hàng bấm **`Đã nhận được hàng`**, đơn hàng phải kích hoạt trọn vẹn chuỗi hoàn tất chuẩn của hệ thống (`_complete_order_in_tx`: chuyển `fulfillment_status = 'DELIVERED'`, `order_status = 'COMPLETED'`, cộng điểm thưởng hội viên, đẩy đồng bộ sổ doanh thu `SalesOrder` & đánh thức luồng doanh thu Real-Time `Hôm nay` trên trang Tổng quan!).
   - Giữ nguyên sự ổn định của các chế độ nhận tại quầy (`PICKUP_IN_STOCK`, `TRANSFER_PICKUP`, `PREORDER_PICKUP`) đang hoạt động tốt.
</strict_rules>

---

<architectural_blueprint>

## 1. CHUẨN HÓA MA TRẬN TRẠNG THÁI VẬN CHUYỂN 2 CHIỀU CHUẨN SHOPEE (KHỚP 100% ENUM `ck_com_orders_fstatus` HIỆN CÓ)

Tận dụng chính xác các giá trị `fulfillment_status` đã có trong `CheckConstraint("ck_com_orders_fstatus")` của bảng `commerce_orders` để ánh xạ thành **4 Chặng Tiến Độ Trực Quan Chuẩn Shopee** cho đơn `DELIVERY` đã thanh toán:

| Chặng sau khi đã thanh toán | `fulfillment_status` trong DB | Hiển thị trên Thanh Tiến Độ của Người Mua (`Storefront`) | Nút Thao Tác Tương Ứng Bên Phía Admin Shop & Retail (`apps/web`) |
| :--- | :--- | :--- | :--- |
| **Chặng 1: Đơn mới đã thanh toán đến cửa hàng** | `AWAITING_CONFIRMATION` | **Đang chờ đóng gói** *(Đơn đã thanh toán, chờ cửa hàng xác nhận đóng gói)* | Nút Bước 1 nổi bật: **`1. Xác nhận đóng gói đơn hàng`** *(gửi action `START_PREPARING`)* |
| **Chặng 2: Cửa hàng đang đóng gói** | `PREPARING` | **Đang đóng gói hàng** *(Cửa hàng đang soạn & đóng gói sản phẩm của bạn)* | Nút Bước 2 nổi bật: **`2. Đã đóng gói hàng`** *(gửi action `PACK_READY_TO_SHIP`)* |
| **Chặng 3: Đã đóng gói xong** | `PACKED_READY_TO_SHIP` | **Đã đóng gói** *(Kiện hàng đã đóng gói hoàn tất, chuẩn bị xuất giao)* | Nút Bước 3 nổi bật: **`3. Đang giao hàng`** *(gửi action `HAND_TO_CARRIER` — cho phép bấm giao ngay 1 chạm với mặc định `"Giao nhận cửa hàng"` hoặc mở rộng tùy chọn ghi Tên người giao / Mã vận đơn)* |
| **Chặng 4: Đang trên đường giao tới khách** | `HANDED_TO_CARRIER` | **Đang giao hàng** *(Đơn hàng đang trên đường giao đến bạn)* → **HIỆN NÚT LỚN NỔI BẬT: `✓ Đã nhận được hàng`** | Hiển thị trạng thái **`Đang giao hàng — Chờ khách xác nhận đã nhận`** *(vẫn giữ nút phụ nhỏ `Hỗ trợ xác nhận đã giao` / `Báo giao chưa thành công` cho nhân viên trong trường hợp ngoại lệ khách quên bấm)* |
| **Chặng 5: Hoàn tất nhận hàng & Đánh giá** | `DELIVERED` (`order_status = 'COMPLETED'`) | **Đã nhận hàng** → Tự động mở **Phiếu Nhận Xét & Đánh Giá Chất Lượng Dịch Vụ + Sản Phẩm** (hoặc nút `Đánh giá dịch vụ & sản phẩm`) | Tự động nhảy Real-Time sang **`Khách đã nhận hàng · Hoàn tất`** (hiển thị luôn số sao & nhận xét của khách ngay khi khách gửi phiếu đánh giá!) |

*(Lưu ý kỹ thuật quan trọng trong `fulfillment_service.py`: Đảm bảo ở bước `START_PREPARING` hoặc `PACK_READY_TO_SHIP` cho đơn `DELIVERY` đã thanh toán, hàng giữ `reservation` đã được kiểm tra/xuất kho chuẩn xác `stock_deducted = True` giống quy trình chuẩn hiện hành để khi khách bấm `Đã nhận được hàng` ở bước `HANDED_TO_CARRIER`, `_complete_order_in_tx` luôn hoàn tất trơn tru 100% không bao giờ vướng lỗi `STOCK_NOT_ISSUED`!).*

---

## 2. ĐỒNG BỘ REAL-TIME 2 CHIỀU TỨC THÌ (`< 1 GIÂY` — KHÔNG CẦN F5 Ở CẢ 2 PHÍA!)

Xây dựng hệ thống đồng bộ sự kiện đơn hàng trực tiếp **2 chiều bằng Server-Sent Events (`SSE`)** kết hợp `OrderRealtimeBus` trong tiến trình FastAPI + đối chiếu dấu vân tay DB mỗi `1.2 giây` (để bắt 100% thay đổi kể cả khi chạy đa worker):

1. **Bus Sự Kiện Đơn Hàng Thời Gian Thực (`services/api/app/modules/commerce/order_realtime_bus.py`):**
   - Phát tín hiệu tức thì ngay sau `session.commit()` tại mọi điểm thay đổi trạng thái đơn hàng:
     - Đặt đơn mới (`place_order`);
     - Thanh toán thành công (VNPay / SePay / Khách báo chuyển khoản / Nhân viên duyệt chuyển khoản);
     - Nhân viên bấm **Bước 1 (`Xác nhận đóng gói`)**, **Bước 2 (`Đã đóng gói hàng`)**, **Bước 3 (`Đang giao hàng`)** hoặc hủy/xử lý ngoại lệ;
     - Khách hàng bấm **`Đã nhận được hàng`**;
     - Khách hàng gửi **Phiếu nhận xét & đánh giá chất lượng dịch vụ** (hoặc cửa hàng phản hồi đánh giá).
2. **Luồng Real-Time Chiều 1 — Đẩy Tức Thì Tới Giao Diện Người Mua (`Storefront`):**
   - Backend endpoint: **`GET /api/v1/storefront/orders/stream`** (có hỗ trợ `?order_id=...` tùy chọn, xác thực phiên khách hàng `CustomerPrincipal`, chỉ đẩy sự kiện thuộc đúng `customer.id` của người mua đó!).
   - Next.js Storefront unbuffered SSE proxy: **`apps/storefront/src/app/api/storefront/orders/stream/route.ts`** (`Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`, tiêm cookie phiên khách hàng an toàn như `cskh/stream/route.ts`).
   - Kết nối trực tiếp vào trang **Chi tiết đơn hàng (`/orders/[orderId]`)**, trang **Danh sách đơn hàng (`/orders`)** và mục **Đơn hàng trong Tài khoản (`/account`)**:
     - Khi Admin/Nhân viên bên kia vừa bấm `Xác nhận đóng gói` → `Đã đóng gói hàng` → `Đang giao hàng`, thanh tiến độ trên màn hình khách hàng **tự động trượt sáng sang nốt tiếp theo mượt 60fps ngay trước mắt khách** và nút **`Đã nhận được hàng`** tự động bật hiện ra mà khách không cần tải lại trang!
3. **Luồng Real-Time Chiều 2 — Đẩy Tức Thì Tới Admin Shop & Retail (`apps/web`):**
   - Backend endpoint: **`GET /api/v1/commerce/admin/orders/stream`** (xác thực nhân viên nội bộ, lọc chặt chẽ theo phạm vi chi nhánh `resolve_user_location_scope_from_session` — Quản lý cơ sở nào chỉ nhận sự kiện đơn của cơ sở đó!).
   - Next.js Web unbuffered SSE proxy: **`apps/web/src/app/api/v1/commerce/admin/orders/stream/route.ts`** (theo đúng mẫu `apps/web/src/app/api/v1/messages/stream/route.ts`).
   - Tích hợp vào cả **Màn hình Đơn hàng trực tuyến (`/orders` — `branch-orders-workspace.tsx`)**, **Màn hình Quản trị Website > Đơn hàng & Đánh giá (`orders-panel.tsx`, `cskh-reviews-panel.tsx`)** và huy hiệu số đơn chờ xử lý trên Sidebar:
     - Hễ có đơn mới thanh toán đến, hoặc nhân viên khác chuyển bước đóng gói, hoặc **khách hàng vừa bấm `Đã nhận được hàng` / gửi Đánh giá**, danh sách đơn, bộ đếm các tab (`Chờ đóng gói`, `Đã đóng gói`, `Đang giao`, `Hoàn tất`) và panel chi tiết đơn bên Admin & Retail **tự động cập nhật tức thì kèm hiệu ứng highlight nhẹ dòng đơn vừa biến chuyển**!
   - Cả 2 phía đều có auto-reconnect mượt mà + fallback poll dự phòng nếu kết nối mạng chập chờn để đảm bảo 100% không bao giờ lỡ trạng thái.

---

## 3. NÚT "ĐÃ NHẬN ĐƯỢC HÀNG" & PHIẾU NHẬN XÉT, ĐÁNH GIÁ CHẤT LƯỢNG DỊCH VỤ + SẢN PHẨM

### 3.1. Migration Alembic An Toàn Cho Đánh Giá Chất Lượng Dịch Vụ (`services/api/migrations/versions/`)
Kiểm tra `alembic heads` hiện tại và tạo **1 migration additive & idempotent** bổ sung bảng **`commerce_order_service_reviews`** (lưu phiếu đánh giá chất lượng dịch vụ gắn `1:1` với đơn hàng đã hoàn tất, song hành cùng bảng `commerce_reviews` đánh giá từng món hàng sẵn có):
- `id`: `BigInteger` PK autoincrement.
- `public_id`: `String(36)` unique `NOT NULL` (`osrv_...`).
- `source_namespace`: `String(64)` `NOT NULL`.
- `order_id`: `BigInteger` `ForeignKey("commerce_orders.id", ondelete="CASCADE")`, `NOT NULL`, `UniqueConstraint("order_id", name="uq_com_order_service_review")`.
- `customer_account_id`: `BigInteger` `ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE")`, `NOT NULL`.
- `location_id`: `BigInteger` `ForeignKey("org_locations.id", ondelete="RESTRICT")`, `NOT NULL`.
- `overall_service_rating`: `Integer` `NOT NULL` (`CHECK (1 <= overall_service_rating <= 5)` — Chất lượng dịch vụ chung).
- `packaging_rating`: `Integer` `NOT NULL` (`CHECK (1 <= packaging_rating <= 5)` — Chất lượng đóng gói hàng hóa).
- `delivery_speed_rating`: `Integer` `NOT NULL` (`CHECK (1 <= delivery_speed_rating <= 5)` — Tốc độ & thái độ giao hàng).
- `quick_tags_json`: `Text` `nullable=True` (mảng JSON các nhãn khen/góp ý chọn nhanh như `"Đóng gói cẩn thận"`, `"Giao hàng nhanh đúng hẹn"`, `"Sản phẩm tươi mới"`, `"Shipper lịch sự, nhiệt tình"`).
- `comment_text`: `String(1200)` `nullable=True` (nhận xét chi tiết của khách).
- `store_reply_text`: `String(800)` `nullable=True` (phản hồi cảm ơn của cửa hàng).
- `store_replied_by_user_id`: `BigInteger` `ForeignKey("auth_users.id", ondelete="SET NULL")`, `nullable=True`.
- `store_replied_at`: `DateTime(timezone=True)` `nullable=True`.
- `created_at`, `updated_at`: `DateTime(timezone=True)` `NOT NULL`.
- Index trên `(source_namespace, location_id, created_at)`.

### 3.2. API Xác Nhận Đã Nhận Hàng & Gửi Phiếu Đánh Giá Trọn Gói
1. **`POST /api/v1/storefront/orders/{order_id}/confirm-received`:**
   - Dành cho khách hàng xác nhận đã nhận kiện hàng khi đơn `DELIVERY` đang ở `HANDED_TO_CARRIER`.
   - Trong 1 transaction nguyên tử (`SELECT ... FOR UPDATE`): chuyển `fulfillment_status = "DELIVERED"`, gọi `_complete_order_in_tx`, ghi `CommerceOrderEvent(actor_type="CUSTOMER", event_type="CUSTOMER_CONFIRMED_RECEIVED", summary_vi="Khách hàng xác nhận đã nhận được hàng thành công.")`, phát tín hiệu Real-Time cho cả Storefront, Admin/Retail Orders và Dashboard Doanh thu Hôm nay!
2. **`POST /api/v1/storefront/orders/{order_id}/service-review` (hoặc gửi gộp cả Dịch vụ + Các sản phẩm trong đơn 1 lần bấm!):**
   - Cho phép khách gửi **Phiếu đánh giá chất lượng dịch vụ** (`overall_service_rating`, `packaging_rating`, `delivery_speed_rating`, `quick_tags`, `comment_text`) **kèm đánh giá sao/nhận xét cho các sản phẩm trong đơn (`item_reviews[]`)** chỉ trong **1 lần bấm nút `"Gửi đánh giá"` duy nhất**!
   - Trả thông tin `service_review` và `item_reviews` ngay trong chi tiết đơn hàng (`GET /api/v1/storefront/orders/{order_id}` và `GET /api/v1/commerce/admin/orders/{order_id}`), đồng thời cung cấp API danh sách & phản hồi đánh giá dịch vụ cho Admin Shop / Quản lý cơ sở (`GET /api/v1/commerce/admin/service-reviews`, `POST /api/v1/commerce/admin/service-reviews/{review_id}/reply`).
3. **Cập nhật đầy đủ BFF Route Allowlists:**
   - Mở route mới trong `apps/storefront/src/lib/bff.ts` (và unit test `storefront-bff.test.mjs`) cùng `apps/web/src/lib/auth/bff.ts` để tuyệt đối không xảy ra lỗi `404 ROUTE_NOT_ALLOWED`!

---

## 4. THIẾT KẾ GIAO DIỆN SHOPEE-GRADE MƯỢT MÀ Ở CẢ 2 PHÍA

### 4.1. Phía Người Mua (`apps/storefront/src/app/orders/[orderId]/page.tsx` & `/orders`)
1. **Thanh Tiến Độ Giao Hàng Ngang Chuẩn Shopee (`DeliveryProgressStepper`):**
   - Đặt nổi bật ngay đầu trang Chi tiết đơn hàng đối với đơn `DELIVERY`:
   - Gồm **5 Nốt Biểu Tượng Trực Quan** nối bằng thanh ray tiến độ chạy màu xanh Ngọc Lục Bảo mượt mà (`transition-all duration-500`):
     `1. Đã thanh toán` ───▶ `2. Chờ / Đang đóng gói` ───▶ `3. Đã đóng gói` ───▶ `4. Đang giao hàng` ───▶ `5. Đã nhận & Đánh giá`
   - Nốt hiện tại có vòng hào quang xanh ngọc thở nhẹ sống động; các nốt đã qua hiện dấu tích hoàn thành sắc nét kèm mốc giờ.
2. **Hộp Xác Nhận `"Đã nhận được hàng"` Khi Ở Trạng Thái `Đang giao hàng` (`HANDED_TO_CARRIER`):**
   - Hiển thị một khung nổi bật ấm áp ngay dưới thanh tiến độ:
     - Bên trái: *"Đơn hàng đang được giao đến địa chỉ của bạn. Vui lòng chỉ bấm xác nhận sau khi bạn đã kiểm tra và nhận đủ hàng."*
     - Bên phải: Nút lớn nổi bật **`✓ Đã nhận được hàng`** (`bg-gradient-to-r from-[#15803D] to-[#0F766E] text-white shadow-md hover:scale-[1.02] active:scale-[0.98]`). Khi bấm có hộp xác nhận nhẹ 1 chạm tránh bấm nhầm → xác nhận xong bắn kim tuyến chúc mừng nhẹ, thông báo số điểm thưởng hội viên vừa cộng và **mở mượt ngay Phiếu Nhận Xét & Đánh Giá Chất Lượng Dịch Vụ**!
3. **Phiếu Nhận Xét & Đánh Giá Chất Lượng Dịch Vụ (`OrderServiceReviewModal` + Thẻ Xem Lại Đánh Giá):**
   - Thiết kế đẹp như một tấm phiếu cảm ơn cao cấp:
     - 3 hàng chọn **5 Ngôi Sao Vàng Nảy Đàn Hồi** (kèm chữ cảm xúc tự động bên cạnh: *5 sao = Tuyệt vời*, *4 sao = Hài lòng*, ...):
       1. **Chất lượng dịch vụ chung**
       2. **Quy cách đóng gói hàng hóa**
       3. **Tốc độ & thái độ giao hàng**
     - Dải **Tag nhận xét nhanh 1 chạm**: `Đóng gói cẩn thận, sạch sẽ` · `Giao hàng nhanh đúng hẹn` · `Hàng tươi mới đúng mô tả` · `Nhân viên giao nhiệt tình` · `Giá hợp lý, nhiều ưu đãi`.
     - Ô nhập góp ý chi tiết + Khu vực chấm sao nhanh từng món hàng đã mua trong đơn (mặc định 5 sao, có thể mở rộng viết nhận xét riêng từng món nếu thích) → Nút **`Gửi đánh giá hoàn tất`**.
   - Sau khi gửi xong: hiển thị thẻ **`Đánh giá của bạn cho đơn hàng này`** ngay trên trang đơn hàng (và hiện cả phản hồi cảm ơn từ cửa hàng nếu cửa hàng trả lời!).

### 4.2. Phía Admin Shop & Retail (`order-fulfillment-panel.tsx`, `branch-orders-workspace.tsx`, `orders-panel.tsx`, `cskh-reviews-panel.tsx`)
1. **Quy Trình 3 Bước Rõ Ràng 1-2-3 Cho Đơn `DELIVERY` Đã Thanh Toán (`OrderFulfillmentPanel`):**
   - Thiết kế thanh 3 bước trực quan và hiển thị đúng nút hành động theo thứ tự:
     - Khi đơn mới thanh toán đến (`AWAITING_CONFIRMATION`): Nút chính rõ ràng **`1. Xác nhận đóng gói đơn hàng`**.
     - Khi đang đóng gói (`PREPARING`): Nút chính **`2. Đã đóng gói hàng`**.
     - Khi đã đóng gói xong (`PACKED_READY_TO_SHIP`): Khối giao vận gọn gàng với nút chính **`3. Đang giao hàng`** (mặc định điền sẵn `"Giao nhận cửa hàng"` để bấm 1 chạm đi luôn, có ô mở rộng tùy chọn nếu muốn nhập tên Shipper / Mã vận đơn).
     - Khi đang giao (`HANDED_TO_CARRIER`): Hiển thị huy hiệu trực tuyến **`● Đang giao — Chờ khách bấm Đã nhận được hàng`** (kèm nút phụ nhỏ *"Xác nhận thay khách / Báo giao thất bại"* xếp gọn bên dưới để không lấn át luồng chính).
2. **Hiển Thị Đánh Giá Dịch Vụ Của Khách Hàng:**
   - Ngay trong chi tiết đơn đã hoàn tất ở `/orders` và trong tab **Đánh giá & CSKH (`cskh-reviews-panel.tsx`)** của Quản trị Website, hiển thị đẹp mắt **Phiếu đánh giá dịch vụ của khách** (điểm Đóng gói · Giao hàng · Dịch vụ chung, các tag khách chọn, lời nhận xét) và ô cho phép cửa hàng gửi lời cảm ơn/phản hồi trực tiếp!

</architectural_blueprint>

---

<verification_checklist>
Bắt buộc chạy thực tế và quan sát PASS 100% các bước kiểm thử sau trước khi báo cáo:

1. **Kiểm thử Backend (`pytest`):**
   - Viết bộ test kiểm chứng trọn vẹn vòng đời đơn `DELIVERY` đã thanh toán:
     - Bước 1 (`START_PREPARING`) → Bước 2 (`PACK_READY_TO_SHIP`) → Bước 3 (`HAND_TO_CARRIER`) → Khách gọi `POST /api/v1/storefront/orders/{id}/confirm-received` → đơn chuyển sang `DELIVERED` + `COMPLETED`, cộng điểm thưởng, ghi sổ `SalesOrder` doanh thu chuẩn xác!
     - Chặn an toàn: khách khác bấm hộ (`404/403`), bấm `confirm-received` khi đơn chưa thanh toán hoặc chưa sang `HANDED_TO_CARRIER` (`409`), gọi lặp 2 lần an toàn idempotent.
     - Khách gửi `POST /api/v1/storefront/orders/{id}/service-review` (gồm cả điểm dịch vụ, đóng gói, giao hàng, tags và đánh giá sản phẩm) → lưu chuẩn xác, chặn gửi trùng 2 lần, cửa hàng phản hồi thành công.
   - Kiểm tra `storefront-bff.test.mjs` PASS với các route mới.
2. **Kiểm thử Frontend Static Gates (`0 error`):**
   - Chạy `tsc --noEmit`, `eslint` và `next build` sạch `0` lỗi trên **cả `apps/storefront` và `apps/web`**.
3. **Kiểm thử Thực Chiến Real-Time 2 Chiều Trên Trình Duyệt Thật (Playwright 2 Contexts Song Song!):**
   - Mở song song **Cửa sổ 1 (Khách hàng đang mở trang chi tiết đơn `DELIVERY` vừa thanh toán trên Storefront)** và **Cửa sổ 2 (Admin / Quản lý cơ sở đang mở trang `/orders` trên Retail Web)** — **KHÔNG BẤM F5 Ở BẤT KỲ CỬA SỔ NÀO**:
     1. Bên Cửa sổ 2 (Admin) bấm **`1. Xác nhận đóng gói đơn hàng`** → quan sát Cửa sổ 1 (Khách) tự nhảy thanh tiến độ sang *Đang đóng gói* trong `< 2 giây`!
     2. Bên Cửa sổ 2 bấm **`2. Đã đóng gói hàng`** → Cửa sổ 1 tự nhảy thanh tiến độ sang *Đã đóng gói*!
     3. Bên Cửa sổ 2 bấm **`3. Đang giao hàng`** → Cửa sổ 1 tự nhảy sang *Đang giao hàng* và tự hiện nút **`✓ Đã nhận được hàng`**!
     4. Bên Cửa sổ 1 (Khách) bấm **`✓ Đã nhận được hàng`** → quan sát Cửa sổ 2 (Admin/Retail) **tự động nhảy trạng thái đơn sang `Hoàn tất / Đã nhận hàng` ngay lập tức**, đồng thời Cửa sổ 1 tự bung **Phiếu Nhận Xét & Đánh Giá Chất Lượng Dịch Vụ**!
     5. Khách chọn sao, chọn tag nhanh và bấm **`Gửi đánh giá`** → bên Admin nhận được ngay đánh giá dịch vụ của khách (`0` lỗi Console, `0` lỗi HTTP `>= 400`).
4. **Triển Khai Lên Máy Chủ `server-pc` (nếu thực thi bao gồm deploy):**
   - Sao lưu PostgreSQL trước khi migrate, cập nhật đồng bộ cả 3 container `api`, `storefront`, `web` dưới Compose project `infra` trên `server-pc` (giữ nguyên tuyệt đối `tp-9router`, `order_sim_*`, PostgreSQL), xác minh HTTPS thực tế trên **`https://shop.ducnamdev.site`** và **`https://retail.ducnamdev.site`**.
</verification_checklist>

---

<report_format>
Báo cáo kết quả ngắn gọn, trung thực bằng tiếng Việt gồm 6 mục:
1. **Đã làm gì** (quy trình 3 bước đóng gói/giao hàng bên Admin & Retail, thanh tiến độ Shopee + nút `Đã nhận được hàng` bên Shop, luồng SSE Real-Time 2 chiều, và Phiếu đánh giá chất lượng dịch vụ).
2. **Những file đã tạo/sửa** (kèm đường dẫn đầy đủ).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (`pytest`, `tsc/eslint/build` cả 2 app, kết quả mở 2 cửa sổ trình duyệt test nhảy trạng thái Real-Time 2 chiều không cần F5).
5. **Những vấn đề còn tồn tại / Blocker** (nếu có).
6. **Bước tiếp theo được đề xuất**.
</report_format>
