# SIÊU PROMPT CHUYÊN SÂU — KIỂM TOÁN TOÀN HỆ THỐNG & ĐỒNG BỘ REAL-TIME 100% CHỈ SỐ / DỮ LIỆU BIẾN ĐỘNG KHÔNG CẦN TẢI LẠI TRANG (SHOP · ADMIN SHOP · RETAIL)

<context>
Bạn là Principal Distributed Systems & Real-Time Full-Stack Architect (Python FastAPI + Asyncio/SSE + SQLAlchemy 2.0/PostgreSQL + DuckDB/Parquet Live Overlay + Next.js App Router + TypeScript strict) thực hiện **cuộc tổng kiểm toán chuyên sâu và nâng cấp đồng bộ thời gian thực (`Real-Time Live Sync — Zero Page Reload`) trên toàn bộ 100% bề mặt của hệ thống Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`):

1. **Mặt trận 1 — Trang Bán Hàng Trực Tuyến (`Shop` / `apps/storefront` — `https://shop.ducnamdev.site`)**
2. **Mặt trận 2 — Quản Trị Trang Bán Hàng (`Admin Shop` / `apps/web` `/website-admin` — `https://retail.ducnamdev.site/website-admin`)**
3. **Mặt trận 3 — Nền Tảng Điều Hành & Hỗ Trợ Quyết Định Bán Lẻ (`Retail` / `apps/web` `/(protected)/*` — `https://retail.ducnamdev.site`)**

### Mục tiêu tối thượng
**Bất kỳ nơi nào trên toàn hệ thống có hiển thị dữ liệu, con số KPI, tồn kho, giá bán, doanh thu, lãi gộp, dòng tiền thu–chi, số lượng mã voucher, đơn hàng, giỏ hàng, điểm thưởng, cảnh báo quyết định, đánh giá, hỗ trợ khách hàng hay thông báo** — hễ có bất kỳ biến động nào xảy ra từ bất kỳ phía nào (khách mua hàng online, tool giả lập đặt đơn, nhân viên bán tại quầy POS, nhập kho, điều chuyển, đổi giá, phát voucher, khách lưu voucher, duyệt chuyển khoản, giao nhận đơn, trả hàng hoàn tiền, gửi CSKH, ban hành chính sách), **mọi màn hình đang mở có liên quan phải tự động cập nhật ngay lập tức (`< 1–1.5 giây`) mượt mà tại chỗ mà người dùng KHÔNG BAO GIỜ phải bấm F5 / tải lại trang!**
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cũng như toàn bộ container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`.
   - Giao diện 100% tiếng Việt chuẩn xác; không hiển thị bất kỳ nhãn cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
2. **Bảo mật Phân Quyền & Chống Rò Rỉ Dữ Liệu Qua Kênh Real-Time (`Security-First — AGENTS.md Rule 8.6–8.10`):**
   - Tách biệt hoàn toàn luồng SSE của **Khách hàng / Công khai Storefront** (`/api/v1/storefront/realtime/stream` — dùng `storefront_customer_session` tùy chọn, tuyệt đối không lộ giá vốn, doanh thu, số lượng tồn tổng nội bộ hay PII khách khác) với luồng SSE của **Nhân viên nội bộ & Admin** (`/api/v1/realtime/pulse/stream` — bắt buộc xác thực `retail_decision_session`, kiểm tra phiên bị thu hồi `revoked_at` trên mỗi chu kỳ và lọc phạm vi chi nhánh `UserLocationScope` chặt chẽ).
   - Không gửi dữ liệu nhạy cảm thô vượt quyền vào payload SSE chung: dùng mô hình **Domain Watermark + Scoped Delta Hint** để client có quyền hợp lệ gọi lại endpoint REST đã được bảo vệ RBAC nghiêm ngặt (hoặc nhận snapshot đã qua hàm kiểm quyền theo đúng `current_user`!).
3. **Kỷ luật Kết Nối & Hiệu Năng (`Zero Connection-Pool Exhaustion & Zero DB Session Leak`):**
   - **CẤM TUYỆT ĐỐI** việc mỗi component trên màn hình tự mở một `new EventSource(...)` riêng lẻ (trình duyệt giới hạn 6 kết nối HTTP/1.1 mỗi domain; mở tràn lan sẽ làm treo tab và nghẽn kết nối!). Bắt buộc dùng **kiến trúc Multiplexed Singleton `EventSource` theo từng ứng dụng** (`1` kết nối dùng chung cho toàn tab `apps/web`, `1` kết nối dùng chung cho toàn tab `apps/storefront`, kết hợp `BroadcastChannel` đồng bộ giữa nhiều tab trên cùng trình duyệt).
   - **CẤM TUYỆT ĐỐI** giữ `Session` SQLAlchemy mở treo trong suốt vòng đời kết nối `StreamingResponse` SSE! Trong khi chờ `asyncio.wait_for(event.wait(), timeout=...)`, kết nối SSE phải giữ **0 kết nối PostgreSQL**, chỉ mở `session_scope` ngắn (`< 5ms`) khi thức dậy kiểm tra dấu vân tay hoặc xác thực phiên.
4. **Kỷ luật Trải Nghiệm Người Dùng Khi Cập Nhật Sống (`5 Quy Tắc Vàng Silent In-Place Sync`):**
   - **Không chớp trắng / không bung Skeleton toàn trang (`silent = true`):** Chỉ lần tải đầu tiên mới hiện Skeleton. Mọi lần cập nhật Real-Time về sau phải tải ngầm (`background silent fetch`) và cập nhật mượt state tại chỗ.
   - **Không làm mất thao tác dở dang của người dùng:** Tuyệt đối không đóng Modal/Drawer đang mở, không xóa chữ người dùng đang gõ trong ô input/form/tìm kiếm, không reset bộ lọc (Chi nhánh, Kỳ thời gian, Tab đang chọn) và không giật vị trí cuộn trang (`scrollTop`).
   - **Gộp xung biến động thông minh (`Trailing Coalesce 250–400ms` + `AbortController`):** Khi có nhiều đơn hàng/sự kiện dồn dập trong 1 giây, tự động gom lại thành **1 lần cập nhật mượt duy nhất**, hủy request cũ nếu request mới hơn đến.
</strict_rules>

---

<architectural_blueprint>

## BƯỚC 1 — TỔNG KIỂM TOÁN CHUYÊN SÂU TOÀN HỆ THỐNG (BẮT BUỘC KHẢO SÁT CODE THỰC TẾ TRƯỚC KHI SỬA)

Hiện tại trong mã nguồn mới chỉ có 4 luồng SSE cục bộ rời rạc:
- `LiveSalesPulseBus` (`/api/v1/dashboard/live-today/stream`) — mới chỉ phục vụ riêng tab `"Hôm nay"` của `/dashboard`.
- `OrderRealtimeBus` (`/api/v1/commerce/admin/orders/stream` & `/api/v1/storefront/orders/stream`) — mới chỉ phục vụ đơn hàng online & đánh giá dịch vụ trên một vài màn hình.
- `messaging/realtime.py` (`/api/v1/messages/stream`) — chỉ phục vụ chat nội bộ & chính sách.
- `cskh/realtime.py` (`/api/v1/cskh/staff/stream` & `/api/v1/storefront/cskh/stream`) — chỉ phục vụ hội thoại CSKH.

Trong khi đó, hàng loạt màn hình, bảng số liệu, bộ nhớ đệm client (`apps/web/src/lib/api/runtime-cache.ts`, biến `lastFeed` ở `apps/storefront/src/app/page.tsx`) và nhiều điểm ghi dữ liệu (`session.commit()`) ở Backend **vẫn đang đứng yên cho tới khi người dùng bấm F5 hoặc chờ 45 giây poll**!

Hãy tiến hành rà soát toàn bộ mã nguồn theo **Ma Trận 3 Mặt Trận × 12 Miền Biến Động** dưới đây để không bỏ sót bất kỳ chỉ số hay màn hình nào:

### 1.1. Rà soát Mặt trận 1 — STOREFRONT (`apps/storefront` — 13 màn hình & khối toàn cục)
Kiểm tra từng file và đảm bảo mọi dữ liệu biến động đều tự cập nhật không cần F5:
1. **Toàn cục (`StorefrontProvider` & `SiteShell`):** Danh sách chi nhánh & trạng thái nhận đơn/giờ mở cửa (`stores`), danh mục & số lượng sản phẩm theo danh mục (`categories`), số lượng giỏ hàng (`cartCount`, `cartView`), số tin CSKH chưa đọc (`cskhUnreadCount`), số đơn hàng cần thao tác (`ordersAwaitingActionCount`), dải thông báo khuyến mãi chạy sống (`LivePromoTicker`, `SmartPromoNudge`).
2. **Trang chủ (`src/app/page.tsx`):** Lưu ý biến cache module `lastFeed`! Khi có biến động sản phẩm, tồn kho chi nhánh, giá bán, khuyến mãi, lô cận hạn (`ExpiryDealsShelf`), kệ `VoucherWallet`, banner CMS — trang chủ phải tự làm mới ngầm `homepage-feed` và cập nhật `lastFeed` mà không giật trang!
3. **Danh sách sản phẩm (`src/app/products/page.tsx`) & Chi tiết sản phẩm (`src/app/products/[slug]/page.tsx`):** Tồn kho khả dụng theo cơ sở đang chọn, trạng thái *Còn hàng / Sắp hết / Tạm hết*, giá bán / giá khuyến mãi, điểm sao & danh sách đánh giá sản phẩm mới vừa được duyệt/gửi, sản phẩm gợi ý mua kèm.
4. **Kho Voucher (`src/app/vouchers/page.tsx`) & Kệ `VoucherWallet`:** Khi Admin vừa phát hành voucher mới, tắt voucher, hoặc **khách khác vừa lưu mã cuối cùng làm hết lượt phát hành** → nút `Lưu` trên màn hình mọi người mua đang mở phải **tự nhảy ngay sang `Mã đã hết`** (và khi mã hết giờ hiệu lực thì tự biến mất mượt mà) không cần F5!
5. **Trang Combo (`src/app/combos/page.tsx`) & Trang Khuyến mãi / Xả cận hạn (`src/app/sale/page.tsx`):** Tự cập nhật giá giảm, phần trăm ưu đãi và tồn kho từng món trong bộ combo / kệ xả cận hạn.
6. **Giỏ hàng (`src/app/cart/page.tsx`), `MiniCartDrawer` & Thanh toán (`src/app/checkout/page.tsx`):** Khi tồn kho hoặc giá/khuyến mãi/voucher của món trong giỏ vừa thay đổi ở máy chủ (hoặc chính khách hàng thao tác giỏ hàng ở một tab khác), tự đồng bộ lại `cart` và báo giá `checkout/preview` ngay lập tức để không bao giờ đặt đơn với số tồn/giá cũ!
7. **Chi nhánh (`src/app/stores/page.tsx`), Tài khoản (`src/app/account/page.tsx` — điểm thưởng hội viên, hạng thành viên, ví voucher đã lưu, món hay mua), Yêu thích (`src/app/wishlist/page.tsx`), Đơn hàng (`src/app/orders/page.tsx`, `src/app/orders/[orderId]/page.tsx`) & Hỗ trợ (`src/app/support/page.tsx`).**

### 1.2. Rà soát Mặt trận 2 — ADMIN SHOP (`apps/web` `/website-admin` — Toàn bộ 15 phân hệ)
Kiểm tra `website-admin-workspace.tsx` và tất cả **15 panel** trong `apps/web/src/components/website-admin/`:
1. `overview` (KPI doanh thu kênh online, đơn chờ xử lý, chuyển khoản chờ duyệt, cảnh báo thiếu ảnh, CSKH chưa đọc).
2. `products-panel.tsx` (Tồn kho cơ sở/tổng, giá bán, trạng thái hiển thị online, lịch sử chỉnh sửa).
3. `promotions-panel.tsx` (Trạng thái chiến dịch, lượt áp dụng).
4. `vouchers-panel.tsx` (**Số lượng mã đã lưu / đã sử dụng / còn lại** nhảy sống từng đơn vị ngay khi khách bấm Lưu hoặc Đặt đơn ngoài Shop!).
5. `recommendations-panel.tsx` (Quy tắc gợi ý mua kèm & xem trước).
6. `closed-loop-panel.tsx` (Tín hiệu khách đăng ký báo khi có hàng `back-in-stock` & đề xuất xả lô cận hạn).
7. `orders-panel.tsx` & `order-fulfillment-panel.tsx` (Đơn mới, thanh toán, đóng gói, giao hàng, khách xác nhận đã nhận, đánh giá dịch vụ).
8. `customers-panel.tsx` & `customer-analytics-panel.tsx` (Khách hàng mới đăng ký, tổng chi tiêu, điểm thưởng, **số liệu phễu `PRODUCT_VIEW` / `ADD_TO_CART` / `Đơn hoàn tất` / `Tỷ lệ đúng hẹn`**).
9. `stores-panel.tsx` (Cấu hình nhận đơn chi nhánh, phí giao hàng).
10. `payments-returns-panel.tsx`, `refunds-section.tsx`, `money-decisions-section.tsx` (Giao dịch VNPay/SePay, **yêu cầu xác nhận chuyển khoản QR khách vừa bấm báo**, phiếu yêu cầu đổi trả, hoàn tiền, ngoại lệ đối soát!).
11. `cms-panel.tsx`, `cskh-reviews-panel.tsx` (cả 2 tab `CSKH` và `Đánh giá & Phễu`), `media-audit-panel.tsx`.

### 1.3. Rà soát Mặt trận 3 — RETAIL PLATFORM (`apps/web` `/(protected)/*` — Toàn bộ các màn hình điều hành & AppShell)
Kiểm tra `runtime-cache.ts` (đặc biệt `rememberAnswer` cache 10 phút và `shellCache` cache 30 giây!) cùng toàn bộ các trang:
1. **AppShell, Sidebar Badges & Chuông Thông Báo (`app-shell.tsx`, `notification-center-provider.tsx`, `notification-bell-menu.tsx`):** Mọi con số badge trên thanh menu trái (`Hỗ trợ quyết định`, `Trao đổi nội bộ`, `Đơn hàng trực tuyến`, `Quản lý trang bán hàng`, `Vận hành & Đối soát`) và Chuông cảnh báo góc trên phải phải nhảy sống `< 1s` thay vì đợi 45 giây poll!
2. **Tổng quan (`/dashboard`):** Không chỉ riêng tab `"Hôm nay"` mà **TẤT CẢ các tab kỳ thời gian (`Hôm nay`, `7 ngày`, `30 ngày`, `Tháng này`, `Tùy chọn`) và mọi tab Chi nhánh** đều phải tự cập nhật Doanh thu thuần, Lãi gộp, Số đơn hoàn tất, Việc cần quyết định ngay và biểu đồ ngay khi có đơn bán/trả hàng/quyết định mới!
3. **Hỗ trợ quyết định (`/decisions`) & Đề xuất nhập hàng (`/replenishment`) & Cảnh báo (`/alerts`, `/anomalies`):** Khi tồn kho tụt qua ngưỡng cảnh báo sau một đơn mua, hoặc sức mua tăng vọt, hoặc quản lý/admin vừa tạo đề xuất / phê duyệt chính sách / tạo phiếu nhập hàng → danh sách việc cần quyết định, trạng thái phê duyệt và số lượng tồn thực tế cập nhật ngay lập tức!
4. **Sản phẩm & Tồn kho (`/products`) & Sổ kho / Điều chuyển (`/inventory`):** Tồn kho từng cơ sở, tồn Kho tổng, giá nhập WAC, giá bán, biên lãi gộp, lịch sử xuất–nhập–chuyển kho–kiểm kê tự nhảy sống ngay khi có đơn mua online/offline, nhập hàng mới hoặc phiếu chuyển kho!
5. **Nhập hàng & Chi phí (`/purchasing`) & Trả hàng / Lợi nhuận (`/finance`):** Phiếu nhập kho, công nợ nhà cung cấp, **tổng tiền thực chi nhập hàng & dòng tiền thu–chi ròng**, danh sách phiếu khách trả hàng và lợi nhuận gộp tự cập nhật tức thì.
6. **Đơn bán & Nhập liệu (`/sales`) & Đơn hàng trực tuyến (`/orders`):** Đơn bán POS mới tạo/thu tiền, đơn từ Storefront vừa hoàn tất đồng bộ sang `SalesOrder`, tiến trình `SalesImportWorker` nhập CSV xong → bảng danh sách đơn & thống kê tự nhảy ngay không cần bấm làm mới.
7. **Phân tích doanh thu (`/analytics`), Cố vấn kinh doanh (`/advisor` — tất cả 5 tab `Tổng quan`, `Sức bán`, `Tồn kho & hạn dùng`, `Lãi gộp`, `Việc nên làm`), Báo cáo & Xuất tệp (`/reports`), Dự báo nhu cầu (`/forecasting` — khi huấn luyện/cập nhật model hoặc dữ liệu thực tế hôm nay đổi), So sánh phương án (`/scenarios`).**
8. **Trao đổi nội bộ (`/messages`), Chi nhánh & Cửa hàng (`/organization` — doanh thu, tồn kho, nhân sự từng cơ sở), Vận hành & Đối soát (`/ops` — đối soát tồn kho, chốt ca cơ sở, phê duyệt yêu cầu), Tài khoản & Phân quyền (`/settings` — tạo/khóa tài khoản, đổi quyền, thu hồi phiên).**

*(Lưu ý kiểm tra tầng dữ liệu Backend: Rà soát các service đọc dữ liệu của `/analytics`, `/advisor`, `/reports`, `/organization`, `/decisions` để chắc chắn rằng `live_overlay.py` hoặc truy vấn trực tiếp PostgreSQL đã được phủ đầy đủ — đảm bảo khi Frontend gọi refetch sau một đơn bán/nhập kho mới, Backend trả về ngay con số mới nhất chứ không bị kẹt ở snapshot Gold Parquet cũ!).*

---

## BƯỚC 2 — KIẾN TRÚC TRUNG TÂM XUNG REAL-TIME ĐA MIỀN (`UNIFIED REALTIME PULSE ARCHITECTURE`)

Xây dựng một hạ tầng Real-Time thống nhất, gọn sạch, chịu tải cao trong `services/api/app/core/realtime_pulse.py` (hoặc module `app/modules/realtime/`) kết nối hài hòa với các bus hiện có:

### 2.1. Backend Unified Domain Watermark & Pulse Engine (`services/api/app/modules/realtime/`)
1. **12 Miền Dữ Liệu Chuẩn Hóa (`RealtimeDomain`):**
   - `sales` · `commerce_orders` · `inventory` · `products_pricing` · `purchasing_finance` · `promotions_vouchers` · `customers_reviews` · `decisions_alerts` · `cskh` · `messages_directives` · `org_ops` · `cms_storefront`.
2. **Cơ chế Thức Dậy Kép (`In-Process Sub-50ms Asyncio Wakeup` + `1.2s Lightweight PostgreSQL Domain Watermark Check`):**
   - Hàm phát xung trung tâm `emit_realtime_pulse(*domains: RealtimeDomain, source_namespace: str | None = None, location_id: int | None = None, customer_account_id: int | None = None)`:
     - Gọi **SAU `session.commit()`** tại tất cả các điểm mutation trong Backend (và móc nối tự động từ `notify_live_sale_recorded`, `notify_order_realtime`, `notify_cskh_subscribers`, `messaging` notify, `inventory` movement commit, `purchasing` receipt/disbursement commit, `products` & `promotions` & `vouchers` & `returns` & `refunds` & `decisions` & `alerts` & `org` & `branch_ops` & `auth/users` commit!).
   - **Đối chiếu Dấu Vân Tay Miền Siêu Nhẹ (`PostgreSQL Watermark Query < 3ms` mỗi `1.2–1.5s`):**
     - Để đảm bảo **ngay cả khi chạy nhiều tiến trình Uvicorn/Worker trong Docker hoặc khi worker background (`SalesImportWorker`, `OutboxWorker`, webhook thanh toán, tool giả lập mua hàng ngoài hệ thống) ghi vào DB**, mọi kết nối SSE vẫn phát hiện chính xác 100% miền nào vừa thay đổi thông qua 1 câu SQL tổng hợp `COUNT(*) / MAX(id) / MAX(updated_at)` trên các bảng gốc theo `source_namespace`!
     - Khi phát hiện các miền có watermark thay đổi so với `last_watermarks` của kết nối đó, đẩy ngay sự kiện SSE:
       ```json
       event: domain_pulse
       data: {"seq": 42, "changed_domains": ["sales", "inventory", "decisions_alerts"], "watermarks": {...}, "ts": "..."}
       ```
     - Gửi `: keepalive\n\n` mỗi `15 giây` để giữ kết nối mượt xuyên qua Next.js BFF và Cloudflare Named Tunnel (`retail.ducnamdev.site` & `shop.ducnamdev.site`) không bao giờ bị timeout 100s của Cloudflare!

### 2.2. Hai Endpoint SSE Multiplexed Độc Lập & Proxy Next.js Unbuffered
1. **Luồng Điều Hành Nội Bộ (`Retail` + `Admin Shop`):**
   - Backend: **`GET /api/v1/realtime/pulse/stream`** (xác thực phiên nhân viên `AuthUserPublic`, kiểm tra phiên còn hiệu lực mỗi chu kỳ, nếu phiên bị thu hồi thì bắn `event: session_revoked` và đóng ngay).
   - Next.js `apps/web` Unbuffered Streaming Route: **`apps/web/src/app/api/v1/realtime/pulse/stream/route.ts`** (`Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-cache, no-transform`, `Connection: keep-alive`, `X-Accel-Buffering: no`, tiêm `Bearer` từ cookie phiên `retail_decision_session` / `__Host-retail_decision_session`).
2. **Luồng Cửa Hàng Trực Tuyến (`Shop` — Hỗ trợ cả Khách vãng lai lẫn Khách đã đăng nhập):**
   - Backend: **`GET /api/v1/storefront/realtime/stream`**
     - Luôn theo dõi các miền công khai an toàn (không chứa bất kỳ dữ liệu nội bộ hay PII nào): `catalog_stock`, `vouchers_promos`, `stores_cms`, `reviews_public`.
     - Nếu request có kèm token phiên khách hàng hợp lệ (`CustomerPrincipal`): tự động theo dõi thêm các miền cá nhân của riêng khách hàng đó (`customer_cart`, `customer_orders`, `customer_vouchers_loyalty`, `customer_cskh`).
   - Next.js `apps/storefront` Unbuffered Streaming Route: **`apps/storefront/src/app/api/storefront/realtime/stream/route.ts`** (truyền cookie `storefront_customer_session` / `__Host-storefront_customer_session` nếu có, không bắt buộc `401` đối với khách chưa đăng nhập để khách vãng lai xem Shop vẫn thấy tồn kho & voucher nhảy Real-Time!).

---

## BƯỚC 3 — KẾT NỐI ĐỒNG BỘ MƯỢT MÀ TRÊN TOÀN BỘ FRONTEND (`apps/web` & `apps/storefront`)

### 3.1. Singleton Client Engine & Tự Động Xóa Cache Cũ Trên `apps/web` (`Retail` + `Admin Shop`)
1. Tạo **`apps/web/src/lib/realtime/system-pulse-client.ts`** và hook **`useRealtimeDomains(domains, onPulse, options)`**:
   - Toàn bộ tab trình duyệt `apps/web` chỉ mở **DUY NHẤT 1 kết nối `EventSource("/api/v1/realtime/pulse/stream")`** được chia sẻ cho mọi component đang mount.
   - Tích hợp `BroadcastChannel("rda.system.pulse.v1")`: khi người dùng vừa bấm thao tác ghi dữ liệu ở Tab 1 (hoặc ngay trong tab hiện tại), phát tín hiệu tức thì sang Tab 2 cùng user và kích hoạt làm mới miền liên quan.
   - **Xóa triệt để rào cản Cache cũ (`apps/web/src/lib/api/runtime-cache.ts`):**
     - Ngay trước khi phát thông báo `changed_domains` tới các màn hình đang mở, `system-pulse-client` phải **tự động xóa các entry tương ứng trong `answers` (`rememberAnswer`), `shellCache` và `advisorCache`**! Nhờ đó các màn hình `/advisor`, `/analytics`, `/dashboard`, `NotificationBellMenu` khi gọi `silentRefetch` sẽ luôn lấy dữ liệu mới tinh từ Backend thay vì đọc nhầm bản cache 10 phút cũ!
   - Tích hợp sẵn cơ chế **Coalescing Debounce (`300ms`) + Visibility Resume** (khi mở lại tab từ nền hoặc mạng chập chờn tự kết nối lại bằng exponential backoff và đồng bộ bù ngay).
2. **Phủ kín 100% màn hình `Retail` (`apps/web/src/app/(protected)/*`) & `AppShell`:**
   - **`NotificationCenterProvider`:** Lắng nghe `["decisions_alerts", "messages_directives", "cskh", "commerce_orders", "org_ops", "sales", "inventory"]` → gọi `refreshSummary()` tức thì, giúp mọi con số badge trên Sidebar và Chuông thông báo luôn khớp thực tế từng giây!
   - **`/dashboard`:** Khi đang ở tab `"Hôm nay"` tiếp tục chạy luồng số cuộn mượt hiện có + bổ sung lắng nghe `["decisions_alerts", "inventory", "purchasing_finance"]`; khi đang ở các tab `"7 ngày"`, `"30 ngày"`, `"Tháng này"`, `"Tùy chọn"` tự động `silentRefetch` ngay khi có xung `["sales", "purchasing_finance", "decisions_alerts"]`!
   - **`/decisions` & `/replenishment` & `/alerts` & `/anomalies`:** Lắng nghe `["decisions_alerts", "inventory", "sales", "purchasing_finance", "promotions_vouchers"]` → cập nhật ngầm danh sách việc cần quyết định, số tồn và trạng thái đề xuất.
   - **`/products` & `/inventory`:** Lắng nghe `["inventory", "products_pricing", "sales", "commerce_orders", "purchasing_finance"]` → cập nhật ngầm tồn từng cơ sở, Kho tổng, giá nhập, giá bán, lịch sử phiếu kho mà giữ nguyên ô tìm kiếm, bộ lọc cơ sở và modal đang mở!
   - **`/purchasing` & `/finance`:** Lắng nghe `["purchasing_finance", "inventory", "sales", "products_pricing"]` → cập nhật tức thì sổ nhập hàng, công nợ, dòng tiền thu–chi và phiếu trả hàng / lãi gộp.
   - **`/sales` & `/orders`:** Lắng nghe `["sales", "commerce_orders", "inventory"]` → danh sách đơn POS, tiến trình nhập file CSV và đơn trực tuyến nhảy sống 100%.
   - **`/analytics`, `/advisor` (cả 5 tab), `/reports`, `/forecasting`, `/scenarios`:** Lắng nghe `["sales", "inventory", "products_pricing", "purchasing_finance", "decisions_alerts"]` → cập nhật ngầm biểu đồ và bảng phân tích lãi/lỗ ngay khi phát sinh giao dịch mới.
   - **`/organization`, `/ops`, `/settings`:** Lắng nghe `["org_ops", "sales", "inventory", "decisions_alerts"]` → cập nhật chỉ số chi nhánh, chốt ca, đối soát kho và danh sách tài khoản/phiên.
3. **Phủ kín 100% 15 phân hệ `Admin Shop` (`/website-admin` — `apps/web/src/components/website-admin/*.tsx`):**
   - Gắn `useRealtimeDomains` vào `WebsiteAdminWorkspace` và truyền tín hiệu làm mới ngầm theo đúng miền xuống toàn bộ 15 panel (`products`, `promotions`, `vouchers`, `recommendations`, `closed_loop`, `orders`, `customers`, `customer_analytics`, `stores`, `payments`, `cms`, `cskh`, `media`, `config`), đảm bảo khi khách vừa lưu voucher, xem sản phẩm, thêm giỏ, đặt đơn, báo chuyển khoản hay gửi đánh giá/CSKH thì con số trên màn hình Admin Shop nhảy ngay trước mắt!

### 3.2. Singleton Client Engine Trên `apps/storefront` (`Shop` — Kể Cả Khách Chưa Đăng Nhập!)
1. Tạo **`apps/storefront/src/lib/storefront-realtime.ts`** và tích hợp trực tiếp vào **`StorefrontProvider`**:
   - Mở **1 kết nối `EventSource("/api/storefront/realtime/stream")` duy nhất** cho toàn tab Storefront (tự động nối lại khi khách vừa Đăng nhập hoặc Đăng xuất để nâng/hạ phạm vi kênh cá nhân `customer_*`).
   - Khi nhận xung `catalog_stock`: xóa/cập nhật biến đệm `lastFeed` của Trang chủ và phát tick `catalogLiveTick` để Trang chủ (`/`), Danh sách sản phẩm (`/products`), Chi tiết sản phẩm (`/products/[slug]`), Combo (`/combos`), Khuyến mãi & Xả cận hạn (`/sale`), Yêu thích (`/wishlist`) và Giỏ hàng (`/cart`, `MiniCartDrawer`, `/checkout`) tải ngầm tồn kho & giá bán mới nhất mà không làm giật giao diện hay mất món khách đang tích chọn!
   - Khi nhận xung `vouchers_promos`: tăng `voucherRefreshTick` để kệ `VoucherWallet` trên Trang chủ, trang Kho Voucher (`/vouchers`), Giỏ hàng, Thanh toán và `LivePromoTicker` tự động cập nhật ngay (mã mới hiện ra ngay, mã vừa hết lượt chuyển ngay sang **`Mã đã hết`**, mã hết hạn tự ẩn đi!).
   - Khi nhận xung `stores_cms`: tự động `refreshStores()`, `refreshCategories()` và làm mới cấu hình CMS/phí giao hàng.
   - Khi nhận xung `customer_cart` / `customer_orders` / `customer_vouchers_loyalty` / `customer_cskh`: tự động đồng bộ giỏ hàng đa tab, số đơn cần thao tác, điểm thưởng hội viên (`/account`), danh sách đơn hàng (`/orders`, `/orders/[orderId]`) và hộp thư hỗ trợ (`/support`).

---

## BƯỚC 4 — KIỂM THỬ CHÉO ĐA MÀN HÌNH & DEPLOY LÊN PRODUCTION (`server-pc`)

1. **Kiểm thử Backend (`pytest`):**
   - Viết bộ test `services/api/tests/test_realtime_pulse.py` xác minh:
     1. Thực hiện các mutation (tạo đơn bán, cập nhật tồn kho, lưu voucher, tạo phiếu nhập hàng, gửi CSKH, tạo đề xuất quyết định) → watermark các miền tương ứng tăng chính xác và đánh thức subscriber `< 200ms`.
     2. Endpoint `/api/v1/storefront/realtime/stream` hoạt động cho cả khách vãng lai (200 SSE, không lộ bất kỳ dữ liệu nội bộ/PII nào) lẫn khách đã đăng nhập.
     3. Endpoint `/api/v1/realtime/pulse/stream` chặn `401` khi không có phiên nhân viên và bắn `session_revoked` ngay khi phiên bị thu hồi.
     4. Các endpoint phân tích/tổng quan có `live_overlay` trả về ngay doanh thu & lãi gộp mới vừa commit vào PostgreSQL mà không cần chạy lại batch Parquet.
2. **Kiểm thử Frontend & Trình duyệt thực tế:**
   - Chạy pass 100% `lint`, `typecheck`, `build` và BFF route tests cho cả `apps/web` và `apps/storefront`.
   - Kiểm chứng trực tiếp kịch bản **3 Tab Song Song Không F5** (`Shop` · `Admin Shop` · `Retail`):
     - Mở Tab 1 (`Shop` — Kho Voucher & Sản phẩm), Tab 2 (`Admin Shop` — Phát hành Voucher & Đơn hàng), Tab 3 (`Retail` — Tổng quan `7 ngày` / `Sản phẩm & Tồn kho` / `Hỗ trợ quyết định`):
       1. Admin phát hành 1 Voucher số lượng `1` → Tab 1 (`Shop`) tự hiện ngay Voucher đó không cần F5; Khách bấm `Lưu` hết mã cuối → Tab 2 (`Admin Shop`) tự nhảy `Đã lưu: 1/1` và Tab 1 của khách khác tự nhảy `Mã đã hết` ngay lập tức!
       2. Khách hoàn tất mua 1 đơn hàng → Tồn kho trên Tab 1 (`Shop`), số đơn trên Tab 2 (`Admin Shop`) và cả Doanh thu + Tồn kho cơ sở trên Tab 3 (`Retail`) đều tự nhảy số đồng bộ trong `< 1.5 giây` không cần tải lại bất kỳ tab nào!
     - Kiểm tra DevTools Network xác nhận mỗi tab chỉ giữ đúng **1 kết nối `pulse/stream` (hoặc `realtime/stream`) ổn định**, không bị nhân bản kết nối khi chuyển trang qua lại.
3. **Triển khai lên Production (`https://retail.ducnamdev.site` & `https://shop.ducnamdev.site`):**
   - Đồng bộ mã nguồn lên `server-pc`, rebuild các container của dự án (`api`, `web`, `storefront`) trên project `infra`.
   - Kiểm tra thực tế các luồng SSE hoạt động mượt mà không bị buffer qua Cloudflare Tunnel (`https://retail.ducnamdev.site` và `https://shop.ducnamdev.site`), đồng thời xác nhận `9router` (`localhost:20128`) và toàn bộ container `tp-*` trên `server-pc` nguyên vẹn 100%.
</architectural_blueprint>
