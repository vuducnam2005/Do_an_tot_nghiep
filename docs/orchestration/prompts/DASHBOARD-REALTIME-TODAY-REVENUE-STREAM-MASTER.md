# SIÊU PROMPT — BỔ SUNG MỤC "HÔM NAY" (MẶC ĐỊNH) & CẬP NHẬT DOANH THU REAL-TIME TỨC THÌ TRÊN TRANG TỔNG QUAN KINH DOANH (`/dashboard`)

<context>
Bạn là Principal Full-Stack Real-Time Analytics Engineer (Python FastAPI + PostgreSQL + Next.js App Router + TypeScript strict) thực hiện nâng cấp màn hình cốt lõi số 1 của chủ doanh nghiệp: **Tổng quan kinh doanh (`/dashboard`)** trên ứng dụng quản trị **Bán Lẻ Thông Minh (`apps/web` + `services/api`)** tại `D:\luufilecode\DoAnTotNghiep`.

Yêu cầu cốt lõi của người dùng:
1. Ở thanh chọn kỳ thời gian trên trang **Tổng quan kinh doanh (`/dashboard`)**, bổ sung thêm mục **`Hôm nay`** xem doanh thu của ngày hôm nay (theo múi giờ Việt Nam `Asia/Ho_Chi_Minh`, `UTC+7`).
2. **Mặc định luôn là `Hôm nay`** mỗi khi mở vào trang **Tổng quan kinh doanh** (người dùng vẫn có thể bấm chuyển sang `7 ngày`, `30 ngày`, `Tháng này`, `Tùy chọn` bình thường).
3. **Cập nhật số tiền Real-Time tức thì không cần tải lại trang:** Hễ có bất kỳ người mua nào vừa hoàn tất đơn hàng (dù là mua Online trên `shop.ducnamdev.site`, bán Offline tại quầy ở bất kỳ cơ sở nào, hay đơn từ công cụ chạy tự động), **số tiền Doanh thu thuần, Lãi gộp, Số đơn hoàn tất, Biểu đồ theo khung giờ và Thẻ từng chi nhánh trên màn hình Tổng quan phải tự động nhảy cộng thêm tiền ngay lập tức (~0.3–1.5 giây) với hiệu ứng lăn số mượt mà (`+XX.000 ₫`) mà tuyệt đối không cần F5 tải lại trang và không bị trễ chờ tiến trình build file Parquet!**
</context>

<strict_rules>
1. **Bảo toàn hạ tầng & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc đụng vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` (`server-pc`).
   - **TUYỆT ĐỐI KHÔNG** `git push` / `git push --force`.
   - Giao diện 100% tiếng Việt chuẩn xác, đạt thẩm mỹ **Enterprise SaaS Dashboard** (`DESIGN.md`); **cấm tuyệt đối** mọi nhãn `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock` trên UI.
2. **Bảo mật & Phân quyền RBAC Tuyệt đối trên Luồng Real-Time:**
   - Luồng dữ liệu Real-Time (`REST` + `SSE`) **bắt buộc** xác thực phiên đăng nhập qua HttpOnly cookie của BFF (`apps/web/src/app/api/v1/...`), kiểm tra quyền `dashboard:view`, khóa chặt phạm vi chi nhánh (`resolve_user_location_scope_from_session` — Quản lý chi nhánh nào chỉ nhận được sự kiện và doanh thu của đúng chi nhánh đó, tuyệt đối không rò rỉ doanh thu chi nhánh khác qua SSE!), và kiểm tra quyền `finance:view_cost` (`user_can_view_cost` — tài khoản không có quyền xem giá vốn thì `cogs`, `gross_profit`, `gross_margin_pct` phải là `null`).
3. **Toán Học Kế Toán Nhất Quán 100%:**
   - Định nghĩa `Doanh thu thuần` (`net_revenue`), `Lãi gộp` (`gross_profit`), `Biên lãi` (`gross_margin_pct`), `Đơn hàng hoàn tất` (`orders_count`), `Trung bình đơn` (`aov`) ở chế độ **`Hôm nay`** phải khớp cùng công thức chuẩn với `profit_overview.py` (tổng doanh thu dòng bán trừ doanh thu hàng khách trả lại trong ngày `SalesCustomerReturn`, loại trừ kênh `ONLINE_SANDBOX_TEST` khi chạy dữ liệu chính thức, tính đúng `line_cogs` đã xác thực).
   - Không làm gãy các màn hình khác dùng chung `PeriodPicker` / `readPeriod` như `/analytics` hay `/reports` (kiểm tra mọi nơi gọi `readPeriod` & các unit/integration tests hiện có!).
</strict_rules>

---

<architectural_blueprint>

## 1. TẠI SAO KHÔNG ĐƯỢC CHỈ ĐỌC GOLD PARQUET CHO MỤC "HÔM NAY" & GIẢI PHÁP KIẾN TRÚC TỨC THÌ

Hiện tại trong `services/api/app/modules/analytics/profit_overview.py` và `apps/web/src/components/shared/data-status-bar.tsx`:
- `profit_overview.py` đọc từ **Gold Parquet Lakehouse** (`daily_revenue.parquet` / `sales_order_items.parquet`), vốn chỉ được `SalesImportWorker` build lại theo batch nền sau nhiều giây, còn `DataStatusBar` phía Frontend đang poll `POLL_IDLE_MS = 60_000` (60 giây/lần!).
- Ngoài ra, vào đầu ngày mới khi hôm nay chưa có đơn hàng nào, `available_date_range` của Gold kết thúc ở ngày hôm qua — nếu không xử lý riêng cho `Hôm nay`, màn hình sẽ báo trống hoặc lùi về ngày cũ!

### Giải pháp Kiến trúc Chuẩn Enterprise ("Direct Live Ledger + Sub-Second SSE Push"):
1. **Truy vấn Trực tiếp Sổ Cái Giao Dịch PostgreSQL Cho Ngày `Hôm nay` (`< 5ms`):**
   - Xây dựng hàm tính toán chuyên biệt, siêu nhẹ trên PostgreSQL (index sẵn trên `sales_orders(source_namespace, order_date, location_id)` và `sales_customer_returns`) cho ngày `today_vn = vietnam_date(now)` và ngày so sánh `yesterday_vn = today_vn - timedelta(days=1)`:
     - Trả về đúng cấu trúc chuẩn `ProfitOverviewResponse` (mở rộng thêm các trường tùy chọn tương thích ngược cho chế độ Live Hôm nay: `is_live_today: bool = True`, `intraday_hourly_points: list[IntradayHourPoint]`, `latest_sale_event: LatestSalePulse | None`, `live_cursor: str`).
     - Ngay cả khi `today_vn` hiện có **`0` đơn bán (`0 ₫`)**, vẫn trả về đầy đủ `totals` (`net_revenue = 0`, `orders_count = 0`), danh sách toàn bộ `branches` của chuỗi với `0 ₫`, số so sánh `previous` của **Hôm qua**, và mảng `intraday_hourly_points` từ `00:00` đến khung giờ hiện tại — **không bao giờ** rơi vào màn hình trống `"Chưa có đơn bán nào"`!
2. **Đẩy Sự Kiện Real-Time Tức Thì Qua Server-Sent Events (`SSE`) + In-Process Event Bus:**
   - Tạo `LiveSalesPulseBus` nhẹ, an toàn luồng (`threading.Lock` + `asyncio` wakeup / sequence counter + kiểm tra chữ ký DB cực nhẹ):
     - Gọi `notify_live_sale_recorded(source_namespace)` ngay sau khi `session.commit()` thành công tại 3 điểm phát sinh doanh thu/hoàn trả thật:
       1. **Bán hàng tại quầy (Offline POS):** `confirm_operational_sale` (và khi hủy/đảo nếu có) trong `services/api/app/modules/sales/operational_service.py`.
       2. **Đơn mua Online hoàn tất ghi sổ (`ONLINE_STOREFRONT`):** Khi đơn chuyển sang `COMPLETED` + `PAID` đồng bộ vào `SalesOrder` trong `services/api/app/modules/commerce/fulfillment_service.py` / `bank_transfer_service.py` / `payment_service.py`.
       3. **Khách trả hàng:** `create_customer_return` trong `services/api/app/modules/finance/service.py`.
     - Tạo endpoint SSE tại FastAPI: **`GET /api/v1/dashboard/live-today/stream?location_id=...`**:
       - Ngay khi mở kết nối: gửi ngay gói `event: snapshot` đầu tiên chứa toàn bộ số liệu `Hôm nay` hiện tại.
       - Trong vòng lặp giữ kết nối: vừa lắng nghe tín hiệu `LiveSalesPulseBus` thức dậy tức thì (`< 100ms`), vừa đối chiếu nhanh dấu vân tay DB `(COUNT(id), COALESCE(MAX(id), 0), COALESCE(SUM(total_revenue), 0))` trên `sales_orders` và `sales_customer_returns` của `today_vn` mỗi `1.2 giây` (truy vấn chỉ tốn `< 1.5ms`, đảm bảo bắt được 100% đơn mới kể cả khi chạy đa worker hoặc script ngoài!).
       - Hễ dấu vân tay thay đổi → tính lại ngay snapshot `Hôm nay` theo đúng quyền RBAC của `current_user` và bắn gói `event: snapshot` (kèm thông tin `latest_sale`: số tiền đơn vừa cộng `+XX.000 ₫`, tên cơ sở, kênh `Mua trực tuyến` hay `Bán tại quầy`, thời điểm `HH:MM:SS`) xuống trình duyệt! Gửi `: keepalive` mỗi `15 giây` để giữ kết nối mượt qua Cloudflare Tunnel.
   - Tạo Route Handler SSE không đệm (unbuffered streaming proxy) trên Next.js BFF tại **`apps/web/src/app/api/v1/dashboard/live-today/stream/route.ts`** (theo đúng mẫu chuẩn đã kiểm chứng của `apps/web/src/app/api/v1/messages/stream/route.ts` với `Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`, đọc HttpOnly cookie tiêm `Bearer` token an toàn), và mở route tương ứng nếu cần trong `apps/web/src/lib/auth/bff.ts` cho endpoint REST `dashboard/live-today`!

---

## 2. THIẾT KẾ GIAO DIỆN & HIỆU ỨNG CỘNG TIỀN REAL-TIME TRÊN TRANG TỔNG QUAN (`apps/web`)

### 2.1. Thanh Chọn Kỳ Xem (`apps/web/src/components/shared/period.tsx` & `dashboard-view.tsx`)
1. Bổ sung preset **`"today"` (`Hôm nay`)** vào `PeriodPreset`:
   - Trên trang **Tổng quan kinh doanh (`/dashboard`)**:
     - Danh sách nút chọn kỳ hiển thị theo thứ tự: **`Hôm nay` · `7 ngày` · `30 ngày` · `Tháng này` · `Tùy chọn`**.
     - **MẶC ĐỊNH LUÔN LÀ `Hôm nay`:** Khi URL của `/dashboard` không có tham số `period` (ví dụ vừa đăng nhập xong hoặc bấm vào mục `Tổng quan` trên thanh menu trái), `readPeriod(params, { defaultPreset: "today" })` luôn trả về `{ preset: "today", from: null, to: null }`!
     - Khi người dùng bấm sang `7 ngày`, `30 ngày`, `Tháng này` hoặc `Tùy chọn`, ghi rõ `?period=7`, `?period=30`, `?period=month`, `?period=custom` lên URL để chọn kỳ đó bình thường; bấm lại `Hôm nay` đưa về mặc định `Hôm nay`.
     - *(Lưu ý an toàn: Các màn hình phân tích lịch sử khác như `/analytics` vẫn có thể giữ `defaultPreset = "30"` nếu hợp lý với biểu đồ chuỗi dài và các test cũ, đồng thời hỗ trợ luôn nút `Hôm nay` khi người dùng bấm chọn!).*
   - Trên nút **`Hôm nay`** khi đang được chọn: hiển thị thêm **chấm đèn xanh lá phát sáng nhịp thở nhẹ (`● Hôm nay`)** thể hiện chế độ theo dõi doanh thu trực tiếp theo thời gian thực.

### 2.2. Hiệu Ứng Cộng Tiền Mượt Mà Ngay Khi Có Đơn Mới (Không Giật, Không Nháy Skeleton!)
1. **Tuyệt đối không làm mờ trang (`opacity-60`) hay nháy khung xám `Skeleton`** mỗi khi có gói dữ liệu real-time mới đẩy về!
2. **Component Lăn Số Tiền Mượt 60fps (`AnimatedVndFigure` / `RollingNumber` dùng `tabular-nums`):**
   - Trên cả 3 thẻ KPI đầu trang (**`Doanh thu thuần`**, **`Lãi gộp`**, **`Đơn hàng hoàn tất`**) và trên các **Thẻ Chi Nhánh (`BranchCards`)**:
     - Mỗi khi giá trị tăng lên do vừa có khách mua hàng, con số **lăn tăng mượt mà từ số cũ lên số mới** trong `620ms` (`cubic-bezier(0.16, 1, 0.3, 1)`).
   - **Huy Hiệu Cộng Tiền Tức Thì (`+325.000 ₫` Live Gain Badge):**
     - Ngay khoảnh khắc nhận đơn mới (`deltaRevenue > 0`), bên cạnh con số `Doanh thu thuần` trên thẻ Hero xanh Navy (và ngay trên thẻ Chi nhánh vừa phát sinh đơn đó!) xuất hiện một huy hiệu nổi sắc nét **`+325.000 ₫`** (màu xanh ngọc sáng `#10B981` / nền kính sáng rõ trên thẻ Hero) trượt nhẹ lên rồi tan êm sau `2.8 giây`, đồng thời viền thẻ ánh lên một xung sáng tinh tế!
   - **Nhãn So Kỳ Chuẩn Nghiệp Vụ Cho `Hôm nay`:**
     - Dòng chú thích dưới thẻ `Doanh thu thuần` hiển thị rõ: **`Hôm qua 18,4 tr`** (hoặc đối chiếu cùng kỳ hôm qua rõ nghĩa thay vì ghi chung chung *"Kỳ trước"*).
3. **Thanh Trạng Thái Giao Dịch Trực Tiếp Gọn Tinh Tế (`Live Pulse Strip`):**
   - Khi đang ở tab **`Hôm nay`**, hiển thị một pill trạng thái trực tiếp cực gọn và sang ở góc phải thanh bộ lọc (cạnh nút Làm mới):
     - Khi kết nối SSE thông suốt: `[ ● Trực tiếp ]` (xanh lá) — và mỗi khi vừa có đơn mới nổ trong ngày, hiển thị ngắn gọn trong vài giây hoặc dòng phụ tinh tế: *`Vừa cộng +325.000 ₫ · Cầu Giấy (Trực tuyến · 16:52:14)`*!
     - Nếu mạng tạm đứt đang tự nối lại: tự động chuyển sang chế độ poll dự phòng `3 giây/lần` và tự nối lại SSE ngầm để số tiền **vẫn luôn tự cộng không bao giờ bị đứng**!

### 2.3. Biểu Đồ Xu Hướng Theo Từng Khung Giờ Trong Ngày Khi Xem `"Hôm nay"` (`Intraday Hourly Chart`)
- Khi đang xem **`Hôm nay`**, khung biểu đồ bên phải đổi tiêu đề thành **`Diễn biến Doanh thu & Lãi gộp hôm nay (theo giờ)`** (`Toàn chuỗi · Hôm nay DD/MM/YYYY`):
  - Trục hoành hiển thị các mốc giờ trong ngày (`00:00`, `02:00`, ..., hoặc từ khung giờ bắt đầu có giao dịch / `06:00` đến khung giờ hiện tại của ngày hôm nay theo giờ VN).
  - Vẽ đường/vùng `Doanh thu thuần` và `Lãi gộp` theo từng giờ (`07:00`, `08:00`, ..., `16:00`...). Ngay khi có người mua hàng mới ở giờ hiện tại, điểm cuối của biểu đồ và cột của cơ sở tương ứng trên biểu đồ **`Doanh thu & Lãi gộp theo chi nhánh`** bên trái **tự động dâng cao lên mượt mà ngay trước mắt người xem**!
- Khi người dùng chuyển sang `7 ngày` / `30 ngày` / `Tháng này` / `Tùy chọn`: biểu đồ tự động quay về chế độ theo ngày + nối đường dự báo nhu cầu AI 7 ngày tới như hiện hành.

</architectural_blueprint>

---

<verification_checklist>
Bắt buộc chạy thực tế và quan sát PASS toàn bộ các bước kiểm thử sau trước khi báo cáo:

1. **Kiểm thử Backend (`pytest`):**
   - Viết bộ test mới kiểm chứng trọn vẹn:
     - Truy vấn dữ liệu `Hôm nay` khi đầu ngày chưa có đơn (`0 ₫`, không lỗi, vẫn trả đủ danh sách chi nhánh và số liệu `Hôm qua` để so sánh).
     - Khi chốt 1 đơn bán tại quầy (`confirm_operational_sale`) và 1 đơn mua Online hoàn tất (`ONLINE_STOREFRONT` `COMPLETED` + `PAID`): API/luồng `live-today` phản ánh **ngay lập tức** đúng tổng tiền mới, đúng chi nhánh, đúng số đơn và đúng khung giờ trong ngày mà **không cần chờ Gold Parquet worker chạy xong**!
     - Kiểm chứng RBAC chặt chẽ: Tài khoản quản lý chi nhánh *Cầu Giấy* không bao giờ thấy hay nhận được sự kiện đơn mới của *Phố Xốm*; tài khoản không có quyền `finance:view_cost` nhận `gross_profit = null`, `cogs = null`.
   - Chạy lại các test hiện có của `analytics` / `profit_period` để đảm bảo `100% PASS`, không phá vỡ báo cáo kỳ lịch sử.
2. **Kiểm thử Frontend Static Gates (`0 error`):**
   - Chạy `tsc --noEmit`, `eslint` và `next build` tại `apps/web` đạt **`0` lỗi**.
3. **Kiểm thử Thực Chiến Real-Time Trên Trình Duyệt Thật Bằng Playwright:**
   - Mở trình duyệt vào `/dashboard`:
     1. Xác nhận ngay khi vào `/dashboard`, mục **`Hôm nay`** đứng đầu tiên và **được chọn mặc định**!
     2. Để nguyên tab trình duyệt `/dashboard` đang mở (không bấm F5, không bấm nút Làm mới!), từ một phiên API/cửa sổ khác tạo & chốt thật **1 đơn mua hàng mới** → quan sát trực tiếp trên DOM của tab `/dashboard`:
        - Trong vòng **`<= 2 giây`**, con số trên thẻ **`Doanh thu thuần`** và **`Đơn hàng hoàn tất`** tự động cộng thêm đúng số tiền của đơn vừa mua, hiện huy hiệu `+[Số tiền] ₫`, biểu đồ chi nhánh & biểu đồ theo giờ hôm nay cập nhật tức thì (`0` lỗi Console, `0` lỗi HTTP `>= 400`).
     3. Bấm chuyển thử qua `7 ngày`, `30 ngày`, `Tháng này` và quay lại `Hôm nay` mượt mà 100%.
4. **Triển Khai Lên Máy Chủ `server-pc` (nếu thực thi bao gồm deploy):**
   - Cập nhật an toàn container `api` và `web` dưới đúng Compose project `infra` trên `server-pc` (giữ nguyên tuyệt đối `tp-9router`, `order_sim_*`, `retail_ai_storefront`, PostgreSQL), sau đó xác minh HTTPS thực tế trên **`https://retail.ducnamdev.site/dashboard`**.
</verification_checklist>

---

<report_format>
Báo cáo kết quả ngắn gọn, trung thực bằng tiếng Việt gồm 6 mục:
1. **Đã làm gì** (mục `Hôm nay` mặc định, sổ cái trực tiếp PostgreSQL + luồng SSE đẩy tức thì, hiệu ứng lăn số cộng tiền `+XX ₫` & biểu đồ theo khung giờ hôm nay).
2. **Những file đã tạo/sửa** (kèm đường dẫn đầy đủ).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (`pytest`, `tsc/eslint/build`, kết quả test bắn đơn thật nhảy tiền trực tiếp không cần F5 trên trình duyệt).
5. **Những vấn đề còn tồn tại / Blocker** (nếu có).
6. **Bước tiếp theo được đề xuất**.
</report_format>
