# BÁO CÁO CHẨN ĐOÁN THỊ GIÁC & ĐỀ XUẤT TỐI ƯU GIAO DIỆN MOBILE TOÀN HỆ THỐNG (CHẶNG 1)

- **Ngày thực hiện:** `2026-12-29`
- **Phạm vi kiểm toán:** Toàn bộ 3 phân hệ Web trên khung hình điện thoại thật bằng Playwright (`deviceScaleFactor: 2`, `isMobile: true`, `hasTouch: true`):
  1. **Ưu tiên số 1 — Trang Bán Hàng Trực Tuyến (`Shop` / `apps/storefront` — `http://127.0.0.1:3100`)**
  2. **Ưu tiên số 2 — Quản Trị Trang Bán Hàng (`Admin Shop` / `/website-admin` — `http://127.0.0.1:3000/website-admin`)**
  3. **Ưu tiên số 3 — Hệ Thống Điều Hành Bán Lẻ (`Retail` / `apps/web` — `http://127.0.0.1:3000`)**
- **Khung hình đối chứng:**
  - `375 × 812 px` (chuẩn iPhone phổ thông — `DPR 2`)
  - `360 × 800 px` (ngưỡng hẹp Android phổ thông — `DPR 2`)
- **Phương pháp kiểm chứng:** Kết hợp **đo đạc DOM khách quan** (`horizontalOverflowPx`, `stickyHeaderHeightPx`, tỷ lệ chiếm dụng `%` viewport, phần tử tràn biên phải `overflowCulprits`, diện tích vùng chạm `< 36px` / `< 44px`, va chạm phần tử `position: fixed`) và **quan sát thị giác trực tiếp trên более 120 ảnh chụp thực tế** (cả `above-the-fold`, `scrolled`, `fullPage`, `drawer`, `bottom-sheet`, `modal`) với dữ liệu vận hành đã nạp đầy đủ (khách vãng lai, hội viên có giỏ hàng 4 món / đơn chờ chuyển khoản VietQR / đơn đang giao 5 chặng / đơn hoàn tất mở đánh giá / phiếu CSKH, tài khoản `admin` toàn chuỗi và quản lý cơ sở `ql_phoxom`).
- **Cam kết kỷ luật Chặng 1 & Bảo toàn giao diện Máy tính (PC):**
  - Chặng 1 **chưa chỉnh sửa bất kỳ dòng code sản phẩm nào** trong `apps/storefront`, `apps/web`, `services/api`.
  - Mọi giải pháp thiết kế đề xuất cho Chặng 2 đều tuân thủ nguyên tắc **Cô lập tuyệt đối dưới ngưỡng Mobile (`< 768px` — base Tailwind + `md:hidden` hoặc `@media (max-width: 767.98px)`)**, giữ nguyên **100% bố cục, lưới cột, bảng dữ liệu và trải nghiệm hiện có trên Desktop (`md:`, `lg:`, `xl:`)**.

---

## TÓM TẮT CHỈ SỐ ĐO ĐẠC TỔNG QUAN TRÊN KHUNG HÌNH ĐIỆN THOẠI

| Phân hệ | Khung hình đo | Chiều cao Chrome cố định đầu trang | Chiều cao Chrome cố định cuối trang | Diện tích nội dung thực còn lại ở màn đầu (`Above-the-fold`) | Điểm nghẽn thị giác nghiêm trọng nhất |
|---|---|---|---|---|---|
| **Shop (`apps/storefront`)** | `375×812` & `360×800` | `<header>` `160px` (`19.7%`–`20.0%`) + `LivePromoTicker` `36px` = **`196px` (`24.1%`–`24.5%`)** | `BottomNav` `55px` + nút nổi `ConciergeWidget` `56px` (`top: 684..740px`) | Chỉ còn **`561px` (`69%`)**, bị Banner Tết cao `550px` chiếm trọn **`100%`** (lộ `0px` sản phẩm!) | Header không thu gọn khi cuộn; thiếu lối tắt `Voucher/Combo/Sale`; thẻ sản phẩm cao `~346px` do 2 nút mua xếp chồng; nút `Trợ lý AI` đè lên giá, nút mua và cả mã `VietQR`; thiếu `Sticky CTA Bar` thật ở PDP, Giỏ hàng, Thanh toán; lỗi vỡ font UTF-8 tên ngân hàng MB. |
| **Admin Shop (`/website-admin`)** | `375×812` & `360×800` | Khối tiêu đề quản trị `141px` (`17.4%`) + hộp `<select>` chuyển phân hệ `~72px` = **`~213px` (`26.2%`)** | Không có thanh tác vụ đóng gói cố định đáy | `~599px` | Danh sách 50 đơn hàng dài `5.207px` đẩy khung đóng gói 3 bước xuống tận đáy `y = 5.100px`; bảng Sản phẩm (`1.141px`) và Khách hàng (`1.123px`) tràn trong khung `341px`; CSKH xếp chồng 3 khối dài `1.473px`, chôn thẻ gọi điện SĐT khách ở tận khối cuối. |
| **Retail (`apps/web`)** | `375×812` & `360×800` | `AppShell` `<header>` gọn **`56px` (`6.9%`)** nhưng tiêu đề `h1` bị cắt cụt chữ | Khung nhập nổi ở `/assistant` đè thẻ gợi ý số 4 | `~756px` | Thanh chọn kỳ `PeriodPicker` tràn biên phải `388px > 375px` (`+13px`) ở 6 trang; `<select>` lọc kho ở `/purchasing` tràn `471px > 375px` (`+96px`); chữ trục X biểu đồ Recharts đè dính nhau ở `/dashboard`, `/analytics`, `/reports`, `/forecasting`; số tiền 10 chữ số ở `/orders` tràn khỏi thẻ KPI. |

---

## PHẦN 1 — TỔNG HỢP CÁC "CĂN BỆNH HỆ THỐNG" TRÊN MOBILE & TRIẾT LÝ THIẾT KẾ MOBILE-FIRST (BẢO TOÀN 100% GIAO DIỆN DESKTOP `md:`/`lg:`)

### Nguyên tắc Kiến trúc Bảo toàn Giao diện Máy tính (`Zero Desktop Impact Guarantee`)
Toàn bộ các thay đổi ở Chặng 2 phải tuân thủ 4 ranh giới kỹ thuật bất biến:
1. **Không sửa đổi các lớp `md:*`, `lg:*`, `xl:*`, `2xl:*` hiện hành:** Mọi tinh chỉnh thu gọn chiều cao, gom hàng nút bấm, ẩn bớt thông tin phụ hoặc đổi sang thẻ tóm tắt đều phải đặt ở lớp mặc định (`< 768px`) và khôi phục nguyên trạng bằng `md:...` (hoặc tách nhánh hiển thị `block md:hidden` song song với `hidden md:table` / `hidden md:grid`).
2. **Container Query an toàn trên `ProductCard`:** Chỉ thay đổi bố cục cụm nút hành động khi bề rộng thẻ `< 210px` (tức lưới 2 cột trên điện thoại `158px–180px`), giữ nguyên bố cục 2 nút đầy đủ khi bề rộng thẻ `>= 232px` trên Tablet/Desktop.
3. **Chuyển cảnh `Master → Detail` chỉ kích hoạt dưới `768px`:** Trên Desktop (`md:`/`lg:`), các màn hình 2–3 cột (`/support`, `CSKH Admin`, `Orders Admin`, `/orders`, `/messages`) giữ nguyên bố cục chia cột song song (`Split-Pane Workspace`). Chỉ khi `viewport < 768px`, giao diện mới chuyển sang mô hình ngăn xếp 1 màn hình với nút `← Quay lại danh sách`.
4. **Kiểm chứng hồi quy kép ở Chặng 2:** Mọi trang sửa Mobile đều phải chụp đối chứng lại ở cả `375×812` / `360×800` **và** `1440×900` để chứng minh giao diện PC không xê dịch dù chỉ 1 pixel ngoài ý muốn.

---

### Trụ cột 1 — Thiết kế lại Header Mobile Thông Minh Tự Thu Gọn Khi Cuộn (`Smart Collapsible Mobile Header`) & Thanh Lối Tắt Nhanh (`Quick-Action Pill Rail`)

#### Chẩn đoán căn bệnh gốc rễ trên `Shop` (`apps/storefront/src/components/site-shell.tsx`)
1. **Chiếm dụng gần 1/4 màn hình cố định mọi lúc:** `<header>` hiện cao cứng **`160px`** (`19.7%` của `812px`, `20.0%` của `800px`), cộng thêm `LivePromoTicker` `36px` thành **`196px`** (`24.5%` trên màn `360×800`). Khi cuộn xuống đọc sản phẩm, toàn bộ khối `160px` gồm 3 tầng (Tầng Thương hiệu + Tầng Tìm kiếm + Tầng Cơ sở & Nút hiệu ứng Tuyết/Âm thanh) vẫn bám cứng trên đỉnh màn hình, làm vùng xem sản phẩm thực tế chỉ còn hơn nửa màn hình.
2. **Cắt cụt tên thương hiệu, tên cơ sở và chữ gợi ý tìm kiếm:**
   - Ở các trang ẩn `BottomNav` (`/products/[slug]`, `/cart`, `/checkout`), việc nhét thêm nút tròn `Trang chủ` (`40×40px`) cạnh nút `Giỏ hàng [4]` và `Menu [1]` ép tên thương hiệu bị cắt thành **`"Cửa Hàng Trực T..."`** (`375px`) và **`"Cửa Hàng Trực..."`** (`360px`).
   - Dòng chọn cơ sở ở tầng 3 chia sẻ chiều ngang với huy hiệu tĩnh `"● Đang nhận đơn"` + nút Tuyết (`32×32px`) + nút Âm thanh (`32×32px`), khiến tên cơ sở bị cắt mất chữ nhận diện quan trọng nhất: **`"Cơ sở Phố Xố..."`** (`375px`) và **`"Cơ sở Phố ..."`** (`360px` — mất hoàn toàn chữ `"Xốm"`!).
   - Ô tìm kiếm nhét nút xanh `"Tìm"` (`50×28px`, vùng chạm `< 36px`) bên trong làm chữ placeholder bị chém ngang giữa từ không có dấu `…`: **`"Tìm gạo thơm, sữa tươi, nướ"`** (`375px`) và **`"Tìm gạo thơm, sữa tươi, n"`** (`360px`).
3. **Mất toàn bộ lối tắt chiến lược trên Mobile:** Dải Tier C (`Khuyến mãi`, `Kho Voucher`, `Combo`, `Đơn hàng`, `Hỗ trợ`) đang đặt `hidden md:block`, khiến khách vào bằng điện thoại **không thấy bất kỳ lối tắt 1 chạm nào** để vào `Kho Voucher` hay `Combo tiết kiệm` ở màn hình đầu tiên.
4. **Lỗi 2 nút đóng `×` song song khi mở `Mobile Menu Drawer`:** Drawer rộng `86vw` có nút `×` riêng ở góc phải, nhưng phần `14vw` của Header lộ ra phía sau lớp nền mờ cũng tự biến nút `Menu` thành một nút `×` thứ hai ngay sát bên cạnh (không khóa `inert` nền sau).

#### Triết lý & Giải pháp thiết kế chuẩn Shopee / GrabMart (chỉ dưới `< 768px`)
- **Trạng thái ở đỉnh trang (`scrollY <= 64px`) — Gọn từ `196px` xuống `~108px` + Thanh lối tắt cuộn ngang:**
  - **Hàng 1 (`44px`):** `[Logo + Tên thương hiệu gọn / Pill Cơ sở: "📍 Phố Xốm ▾"]` bên trái — cụm `[🛒 Giỏ hàng]` + `[☰ Menu]` (`44×44px` chuẩn Apple HIG) bên phải. Chuyển 2 nút trang trí `Hiệu ứng tuyết` & `Âm thanh` vào bên trong `Mobile Menu Drawer` để trả lại `76px` chiều ngang cho tên cơ sở hiển thị trọn vẹn `"📍 Cơ sở Phố Xốm ▾"`. Ở các trang con (`/products/[slug]`, `/cart`, `/checkout`), dùng nút `←` gọn (`36×40px`) thay vì cộng dồn cả Logo + chữ dài + 3 nút hộp.
  - **Hàng 2 (`44px`):** Thanh tìm kiếm kính lúp toàn chiều ngang (`icon 🔍` bên trái, bỏ nút chữ `"Tìm"` chiếm chỗ vì bàn phím điện thoại đã có phím `Tìm/Search` gốc, hoặc dùng nút icon kính lúp tròn gọn `36×36px`), placeholder ngắn gọn không bao giờ đứt chữ: `"Tìm gạo thơm, sữa tươi, đồ gia dụng…"`.
  - **Hàng 3 — `Mobile Quick-Action Pill Rail` (`38px`, đặt trong luồng trang ngay dưới Header, tự trôi đi khi cuộn):** Dải chip cuộn ngang mượt (`overflow-x-auto scrollbar-none`) gồm: `🎟️ Kho Voucher` · `🔥 Khuyến mãi` · `🧺 Bộ Combo` · `⏳ Xả cận hạn` · `📦 Đơn hàng`.
- **Trạng thái khi cuộn xuống (`scrollY > 80px`) — Thu gọn thông minh chỉ còn `52px` (`6.4%` màn hình!):**
  - Header tự động trượt thu gọn mượt bằng `transform` / `height` chỉ giữ lại **1 hàng duy nhất cao `52px`**: `[← hoặc Logo mini 28px] + [🔍 Ô tìm kiếm nhanh co giãn] + [🛒 Badge] + [☰]`. Khi người dùng vuốt nhẹ ngược lên (`scrollDelta < -18px`), dòng chọn Cơ sở mới trượt hiện lại. Giải phóng thêm **`144px` chiều cao đọc sản phẩm**!

---

### Trụ cột 2 — Chuẩn Hóa Thẻ Sản Phẩm 2 Cột Kiểu Native App (`Compact 2-Column ProductCard`) & Thu Gọn Hero Banner Mobile

#### Chẩn đoán căn bệnh gốc rễ (`product-card.tsx`, `tet-2027-season-banner.tsx`, `reveal-grid.tsx`)
1. **Thẻ sản phẩm cao thô `~346px` do xếp chồng 2 nút lớn:** Trong `apps/storefront/src/components/product-card.tsx`, cụm CTA dùng container query `@[232px]:grid-cols-2`. Trên điện thoại `360px–375px`, mỗi cột sản phẩm rộng `158px–166px` (`< 232px`), nên nút **`⚡ Mua ngay` (`h-9 = 36px`)** và nút **`🛒 Thêm vào giỏ` (`h-9 = 36px`)** bị xếp chồng thành **2 tầng dọc chiếm `78px`** ở đáy mỗi thẻ! Cộng với ảnh, nhãn danh mục, tên, quy cách, giá và dòng tồn kho, mỗi thẻ kéo dài tới `~346px`, khiến 1 màn hình điện thoại không nhìn trọn nổi 2 hàng sản phẩm. Nút Yêu thích `♡` trên ảnh chỉ đạt `32×32px` (`< 44px`).
2. **Hero Banner trang chủ & 4 trang chiến dịch nuốt trọn 100% màn hình đầu tiên:**
   - Trên `/`, `Tet2027SeasonBanner` cao **`550px`** (`top: 212px → bottom: 762px`), đẩy toàn bộ danh mục và sản phẩm xuống dưới đáy màn hình; trên màn `360×800`, huy hiệu `"XUÂN ĐINH MÙI · TẾT 2027"` rớt chữ `"2027"` lẻ loi sang dòng 2, tiêu đề lớn rớt chữ `"Vầy"` đứng một mình một dòng.
   - Trên `/vouchers`, `/combos`, `/sale`, `/support`, khối Hero màu xanh đậm đầu trang đều cao **`500px–560px`** với 3–4 thẻ thống kê xếp dọc, bắt khách phải cuộn hết trang đầu tiên mới thấy chiếc vé Voucher hay bộ Combo đầu tiên!
3. **Hiệu ứng bay nghiêng 3D `RevealGrid` (`1.2s–1.4s`) gây trễ đọc khi vuốt ngón cái:** `apps/storefront/src/components/reveal-grid.tsx` xoay nghiêng thẻ `LEAN_DEG = 12°`, `TURN_DEG = 38°` từ kích thước tem thư nhỏ xíu trong hơn 1 giây mỗi lần cuộn xuống và phát lại cả khi cuộn lên, làm khách vuốt nhanh trên điện thoại thấy các thẻ sản phẩm méo nghiêng chưa đọc được giá ngay.

#### Triết lý & Giải pháp thiết kế chuẩn Shopee / GrabMart (chỉ dưới `< 768px`)
1. **Thẻ sản phẩm 2 cột gọn sắc nét (`~346px → ~252px`, tiết kiệm `~94px`/thẻ):**
   - Khung ảnh tỷ lệ `1:1` (hoặc `5:4` gọn), tăng vùng chạm nút `♡` lên `40×40px` (hit-area `44×44px`), gộp huy hiệu giảm giá `-%` gọn góc trái trên.
   - Tên sản phẩm `line-clamp-2` (`text-[13.5px] leading-[1.35] font-semibold`), ẩn dòng chữ danh mục lặp lại trên mobile để ưu tiên quy cách ngắn + **Giá bán nổi bật** + chấm tồn kho gọn (`Còn 128`).
   - **Cụm nút hành động 1 hàng duy nhất (`height: 38px`) khi thẻ `< 232px`:** Bên trái là nút chính **`Mua ngay`** (`flex-1 h-[38px] rounded-xl text-[12.5px] font-semibold`), bên phải là nút vuông bo tròn **`[🛒+]`** (`w-[38px] h-[38px]`, vùng chạm mở rộng `44×44px`, có hiệu ứng nảy số lượng khi đã có trong giỏ). Vừa bấm 1 chạm cực nhanh bằng ngón cái, vừa giữ nguyên 2 nút đầy đủ chữ trên PC (`@[232px]:grid-cols-2`)!
2. **Compact Mobile Campaign Hero (`550px → 188px–228px` ở `/`, và `520px → 132px–156px` ở `/vouchers`, `/combos`, `/sale`, `/support`):**
   - Trên `/`: Giữ trọn thần thái Tết Đinh Mùi 2027 với khung video Rồng Phượng `16:9` / card gọn `~210px`, tiêu đề `clamp(1.25rem, 5.2vw, 1.5rem)` cân dòng (`text-wrap: balance`, không bao giờ rớt 1 chữ lẻ `"2027"` hay `"Vầy"`), 2 CTA nằm ngang trên 1 hàng (`Săn ưu đãi Tết` + `Bộ quà Tết`), nhờ đó **ngay màn hình đầu tiên trên điện thoại đã lộ rõ Thanh lối tắt + Kệ Danh mục / Voucher ngay bên dưới!**
   - Trên `/vouchers`, `/combos`, `/sale`, `/support`: Thu gọn Hero trên `< 768px` thành **Compact Header Banner `~140px`** với dải số liệu dạng chip ngang (`3 chip trên 1 hàng`) để **ít nhất 1.5–2 thẻ Voucher / Combo / Sản phẩm giảm giá hiển thị ngay lập tức không cần cuộn**.
3. **Tắt bay nghiêng 3D nặng trên Mobile cho `RevealGrid` / `ScrollReveal`:** Dưới `768px` (hoặc `pointer: coarse`), chuyển sang hiệu ứng `opacity + translateY(10px)` nhanh `160ms`, chỉ chạy 1 lần (`once: true`), không thu nhỏ/xoay 3D thẻ khi người dùng vuốt nhanh.

---

### Trụ cột 3 — Giải Phóng Hoàn Toàn Vùng Đáy Màn Hình & Bổ Sung `Sticky Conversion Bar` Thật Sự (`Bottom Viewport Harmony`)

#### Chẩn đoán căn bệnh gốc rễ
1. **Nút nổi `Trợ lý AI` (`ConciergeWidget` — `concierge-widget.tsx`) đè trực tiếp lên nội dung mua hàng và mã thanh toán:**
   - Ở trạng thái mặc định khi mở trang (`scrollY < 240px`), nút nổi mở rộng thành viên thuốc lớn **`215 × 56 px`** (`left: 148..363px, top: 684..740px`, `z-40`), và ngay cả khi cuộn xuống thành quả cầu `54 × 54 px`, nó vẫn **án ngữ cố định ở góc dưới bên phải**, đè trực tiếp lên:
     - Giá tiền, tồn kho và nút `Thêm vào giỏ` của sản phẩm cột bên phải trên `/` và `/products`.
     - **Chính giữa góc dưới mã QR chuyển khoản `VietQR`** trên trang `/orders/[orderId]` (cản trở khách chụp màn hình quét QR ngân hàng!).
     - Nút `"Lưu mã"` trên `/vouchers`, ô tìm kiếm trên `/combos`, bộ tăng giảm `- 1 +` trên `/cart`, nút chọn phương thức trên `/checkout`, thẻ thống kê trên `/account`, và thậm chí xuất hiện thừa thãi ngay trên trang `/login` & `/register`!
   - Khi bấm mở khung chat `Trợ lý AI` trên điện thoại, panel chỉ cao `calc(100vh - 170px)` chừa lại `160px` Header sáng mờ phía trên; khi bàn phím ảo điện thoại (`~300px`) bật lên, vùng đọc tin nhắn bị ép còn khe rất hẹp.
2. **Thiếu hoàn toàn `Sticky Conversion Bar` cố định ở đáy 3 trang chốt đơn quan trọng nhất:**
   - Trong `site-shell.tsx`, hệ thống đã chủ động đặt `hideBottomNav` cho `/products/[slug]`, `/cart` và `/checkout` (với ý đồ nhường đáy màn hình cho thanh chốt đơn). **Thế nhưng cả 3 trang này hiện đều KHÔNG có thanh CTA cố định ở đáy màn hình (`position: fixed; bottom: 0`)!**
   - Hệ quả thực tế từ ảnh chụp:
     - Ở `/products/[slug]`: Vuốt xuống xem tồn kho chi nhánh hoặc đánh giá là mất hút nút `Thêm vào giỏ / Mua ngay`.
     - Ở `/cart` (4 món): Mỗi món hàng bung sẵn bảng 4 dòng `"📋 Thông số sản phẩm"` làm danh sách dài `~1.470px`; khách mở Giỏ hàng **không hề thấy Tổng tiền hay nút `"Tiến hành đặt hàng"`** nếu không cuộn xuống tận `y ~ 1.250px`!
     - Ở `/checkout` (Giao tận nơi): 7 thẻ khung giờ giao xếp dọc chiếm `520px`, đẩy tổng tiền và nút `"Đặt hàng"` xuống tận `y ~ 2.150px`!

#### Triết lý & Giải pháp thiết kế điều phối vùng đáy chuẩn Apple HIG / Shopee (chỉ dưới `< 768px`)
1. **Quy hoạch Ma trận Đáy Màn Hình (`Bottom Chrome Matrix`) không bao giờ chồng lấn:**
   - **Nhóm trang Duyệt (`/` · `/products` · `/vouchers` · `/combos` · `/sale` · `/stores` · `/orders` · `/account` · `/wishlist`):** Đáy màn hình chỉ có `BottomNav` (`56px + env(safe-area-inset-bottom)`).
   - **Trang Chi tiết sản phẩm (`/products/[slug]`):** Bổ sung **`Mobile Sticky PDP Action Bar`** cố định sát đáy (`64px + safe-area`): `[💬 Hỗ trợ / 🛒 Giỏ (badge)]` + `[Thêm vào giỏ (viền xanh)]` + `[Mua ngay (nền xanh đậm)]`.
   - **Trang Giỏ hàng (`/cart`):** Bổ sung **`Mobile Sticky Cart Checkout Bar`** cố định sát đáy (`68px + safe-area`, có dòng chọn nhanh Voucher ngay tầng trên của thanh đáy): `[☑️ Tất cả] + [Tổng cộng: 124.000 ₫ (Tiết kiệm 15k)] + [Mua hàng (4)]`. Đồng thời thu gọn `"Thông số sản phẩm"` của từng món trong giỏ thành dòng 1 chạm đóng/mở mặc định đóng!
   - **Trang Thanh toán (`/checkout`):** Bổ sung **`Mobile Sticky Place Order Bar`** cố định sát đáy (`68px + safe-area`): `[Tổng thanh toán: 154.000 ₫ · VietQR/VNPay] + [Đặt hàng ngay]`.
2. **Tái định vị thông minh `ConciergeWidget` & `SmartPromoNudge` trên Mobile:**
   - **Ẩn hoàn toàn nút nổi `ConciergeWidget`** trên các trang tác vụ tập trung: `/login`, `/register`, `/cart`, `/checkout`, `/orders/[orderId]` (đặc biệt khi có VietQR / Modal đánh giá), `/support`.
   - Trên các trang duyệt hàng (`/`, `/products`, `/vouchers`, `/combos`, `/sale`): Không để viên thuốc `215×56px` che sản phẩm! Thu gọn thành **Nút Tab Nép Mép Phải (`38×44px` bán nguyệt sát lề phải `right: 0`, tự mờ `opacity-65` hoặc trượt nép một nửa khi đang vuốt cuộn `isScrolling`, chỉ hiện rõ khi dừng cuộn)** — hoặc đặt biểu tượng `✨ Trợ lý AI` ngay trên thanh Header/Quick-Action.
   - Khi mở khung chat `ConciergeWidget` trên `< 768px`: Hiển thị dạng **Full-Screen Mobile Sheet (`fixed inset-0 z-50 h-[100dvh] flex flex-col`)** phủ kín cả Header, có thanh tiêu đề `← Trợ lý Mua Sắm AI · Đóng ×` chuẩn `44px`, khung nhập bám theo `visualViewport` để không bị bàn phím ảo che khuất.
   - `SmartPromoNudge`: Chuyển thành dải toast mỏng `44px` nằm gọn ngay sát trên `BottomNav` (`bottom: calc(60px + env(safe-area-inset-bottom))`), tự ẩn sau `6s` hoặc vuốt ngang để đóng, tuyệt đối không xuất hiện cùng lúc với Drawer/Modal.

---

### Trụ cột 4 — Chuyển Các Màn Hình 2–3 Cột Sang Mô Hình `Master → Full-Screen Detail` Có Nút `← Quay Lại` Giống Zalo / Shopee

#### Chẩn đoán căn bệnh gốc rễ
Trên Desktop `1440px`, bố cục chia 2–3 cột song song (`Danh sách bên trái` | `Chi tiết / Khung chat ở giữa` | `Hồ sơ phụ bên phải`) hoạt động rất hiệu quả. Nhưng trên màn điện thoại `360px–375px`, các cột này hiện bị rơi xuống thành **3 khối xếp chồng dọc nối đuôi nhau dài từ `1.500px` đến `5.207px`**:
1. **Storefront `/support` (`1.530px–2.100px`):** `[Hero 520px]` → `[Danh sách phiếu hỗ trợ]` → `[Form tạo phiếu / Khung chat chi tiết]` xếp nối đuôi nhau. Khách bấm chọn 1 phiếu ở trên tưởng không có chuyện gì xảy ra vì khung chat nằm tuốt dưới đáy trang!
2. **Admin Shop `Đánh giá & CSKH` (`cskh-reviews-panel.tsx` — `1.473px+`):** `[Khối 1: Danh sách hộp thư]` → `[Khối 2: Khung chat trả lời khách]` → `[Khối 3: Hồ sơ liên hệ & Số điện thoại khách hàng]`. Admin cầm điện thoại muốn bấm gọi điện cho khách phải cuộn qua toàn bộ hộp thư và toàn bộ lịch sử tin nhắn mới thấy số điện thoại ở khối cuối cùng!
3. **Admin Shop `Đơn hàng & Giao nhận` (`orders-panel.tsx` — `5.207px`!) & Retail `Đơn hàng trực tuyến` (`/orders` `branch-orders-workspace.tsx` — `4.174px–4.996px`!):** Toàn bộ 17–50 thẻ đơn hàng xếp dọc thành bức tường dài hơn 4.000px, đẩy khung chi tiết đơn và **Ma trận Đóng gói 3 bước (`1. Xác nhận đóng gói` → `2. Đã đóng gói` → `3. Đang giao hàng`)** xuống tận đáy trang (`y = 3.950px–5.100px`). Nhân viên kho cầm điện thoại bấm vào đơn số 1 ở đầu trang không hề thấy khung bấm đóng gói đâu!
4. **Retail `/messages` (`messages-view.tsx` + `chat-room.tsx`):** Đã có bước chuyển `Danh sách → Hội thoại có nút ←`, nhưng khi đã vào bên trong hội thoại vẫn giữ nguyên thanh chuyển tab khổng lồ `[💬 Nhắn tin | 📢 Chính sách]` cao `76px` ở phía trên, chiếm mất không gian hiển thị tin nhắn khi mở bàn phím ảo.

#### Triết lý & Giải pháp thiết kế `Master → Detail` dưới `< 768px` (Desktop giữ nguyên Split-Pane 100%)
- **Trạng thái 1 (`Master List View`):** Chỉ hiển thị bộ lọc gọn + danh sách phiếu / đơn hàng / cuộc trò chuyện.
- **Trạng thái 2 (`Full-Screen Detail / Action Sheet` khi chạm chọn 1 mục trên `< 768px`):**
  - Chuyển sang khung chi tiết chiếm trọn vùng nội dung (hoặc full-screen slide-over sheet `fixed inset-0 z-40 bg-background flex flex-col md:static md:inset-auto`), đỉnh có thanh điều hướng cố định **`[← Danh sách (số lượng)]` + `[Mã đơn / Tên khách]`**.
  - **Đặc biệt cho `CSKH Admin`:** Ghim **Dải Hồ Sơ Gọi Nhanh 1 Chạm (`Customer Quick-Call Strip`)** ngay dưới thanh tiêu đề khung chat mobile: `[👤 Nguyễn Minh Thư · 09xx.xxx.xxx]` + nút xanh lá **`[📞 Gọi ngay]` (`href="tel:..."`, cao `38px`, vùng chạm `44px`)** + nút `[📋 Chi tiết đơn]` mở bottom-sheet xem hồ sơ đầy đủ khi cần.
  - **Đặc biệt cho Nhân viên kho tại `Admin Shop Orders` & `Retail /orders`:** Đưa **Thanh Tiến Độ & Nút Bấm Đóng Gói 3 Bước** lên ngay đầu màn hình Chi tiết đơn mobile và ghim nút hành động bước kế tiếp (`"Xác nhận bắt đầu đóng gói"` / `"Hoàn tất đóng gói"` / `"Bàn giao vận chuyển"`) cố định ở đáy màn hình điện thoại (`Sticky Warehouse Action Footer`, cao `52px`, chữ to rõ cho thao tác 1 tay trong kho!).

---

### Trụ cột 5 — Chuyển Bảng Nhiều Cột Sang `Mobile Executive Cards` (`md:hidden`), Chuẩn Hóa Thanh Lọc Cuộn Ngang & Biểu Đồ Recharts Thích Ứng Màn Hẹp

#### Chẩn đoán căn bệnh gốc rễ
1. **Bảng dữ liệu rộng hơn `1.100px` bị nhốt trong khung `341px` trên Admin Shop:**
   - `products-panel.tsx` (7 cột, `tableScrollWidth = 1.141px` trong khung `341px`) và `customers-panel.tsx` (8 cột, `tableScrollWidth = 1.123px` trong khung `341px`) buộc người dùng phải vuốt ngang-dọc 2 chiều rất mỏi tay; cột tên khách hàng tiếng Việt (`Đặng Mai Quỳnh`) bị ép còn `~48px` gãy làm 3 dòng dọc mỗi dòng 1 chữ. (Trong khi đó, bên Retail `/products`, `/purchasing`, `/sales`, `/settings` đã có tiền lệ tách thẻ mobile rất tốt cần được đồng bộ sang Admin Shop và tinh chỉnh độ gọn!).
2. **Lỗi tràn ngang thật sự (`overflowCulprits`) ở các thanh chọn kỳ và bộ lọc:**
   - `PeriodPicker` (`apps/web/src/components/ui/segmented.tsx` + `shared/period.tsx`): Cụm 5 nút `inline-flex` (`Hôm nay | 7 ngày | 30 ngày | Tháng này | Tùy chọn`) rộng **`374px` đặt tại `left: 14px` → vươn tới `right: 388px` (tràn quá mép màn hình `375px` tới `+13px`, và tràn `+28px` trên màn `360px`!)** trên hàng loạt trang: `/dashboard`, `/analytics`, `/advisor`, `/reports`, `/organization`.
   - Bộ lọc kho `<select data-testid="pur-location-filter">` trên `/purchasing` vươn tới **`right: 471px` (tràn `+96px` khỏi màn `375px`)** do chuỗi `<option>` dài không khóa `max-w-full min-w-0 w-full`.
   - Các dải `StorePills` và `PillTabs` (`/analytics`, `/advisor`, `/reports`, `/messages?tab=policies`) cắt ngang nửa chữ ở mép phải (`"Huỳn"`, `"Chính sách"`) mà không có hiệu ứng mờ dần (`scroll-fade mask`) báo hiệu còn vuốt ngang được.
3. **Biểu đồ cột dọc Recharts đè dính chữ trục X trên màn `< 430px`:**
   - `/dashboard` (`"Doanh thu & Lãi gộp theo chi nhánh"`): Nhãn trục X dính liền `0px`: **`"Phố XốmTrần Duy Hưng"`** và **`"Cầu GiấyMinh Khai"`**.
   - `/analytics` (`profit-bridge-chart.tsx` `"Lãi gộp kinh doanh hàng hóa"`): Nhãn trục X đè chồng chữ lên nhau: **`"Doanh thu thuầnGiá vốn hàng bán"`**.
   - `/reports` (`branch-comparison-chart.tsx` `"Doanh thu & Lãi gộp 5 cơ sở"`): Nhãn trục X đè dính **`"Trần Duy HưngCầu Giấy"`**, **`"Minh KhaiPhố Xốm"`**, đồng thời số `%` biên lãi đè lên cột doanh thu xanh.
   - `/forecasting` (`"Dự báo giữa 6 cơ sở"`): Lưới 5 cột ép cột thứ 6 (`"Kênh Trực tuyến & Giao hàng"`) rớt lẻ loi xuống hàng 2 với bề ngang `48px` gãy làm 5 dòng chữ nhỏ xíu.

#### Triết lý & Giải pháp thiết kế dưới `< 768px`
1. **Áp dụng `Mobile Executive Cards` (`block md:hidden`) cho toàn bộ bảng rộng của Admin Shop (`products`, `customers`, `vouchers`, `stores`):** Giữ nguyên `<table className="hidden md:table">` trên PC. Trên điện thoại, mỗi sản phẩm/khách hàng hiển thị thành thẻ 3 dòng rõ ràng:
   - Dòng 1: Ảnh/Avatar + Tên đầy đủ (không bao giờ gãy dọc từng chữ) + Badge trạng thái.
   - Dòng 2: 3 chỉ số cốt lõi chia 3 ô (`Giá bán | Tồn kho | Đang bán` hoặc `Số đơn | Tổng chi tiêu | Hạng hội viên`) dùng `tabular-nums`.
   - Dòng 3: Các nút thao tác nhanh cao chuẩn `38px–40px`.
2. **Sửa dứt điểm tràn ngang `Segmented` / `PeriodPicker` & `<select>`:**
   - Bọc `Segmented` trên mobile bằng `max-w-full overflow-x-auto scrollbar-none` kèm `shrink-0` trên từng nút và lớp gradient mờ `16px` ở mép phải khi còn nội dung cuộn; khóa `w-full max-w-full min-w-0 truncate` cho mọi thẻ `<select>` lọc kho/cơ sở.
3. **Biểu đồ Thích Ứng Màn Điện Thoại (`Mobile-Adaptive Charts` dưới `< 640px`):**
   - Với các biểu đồ so sánh 5–6 cơ sở hoặc cầu lợi nhuận 5 bước (`/dashboard`, `/analytics`, `/reports`, `/forecasting`): Dưới `< 640px`, chuyển sang **Biểu đồ Thanh Ngang Xếp Hạng (`Horizontal Paired/Bridge Bars`, giống cách `/advisor` đang làm rất đẹp và sạch!)** hoặc dùng lưới `grid-cols-2 / grid-cols-3` có khoảng thở chuẩn cho 6 cơ sở trên `/forecasting`. Không bao giờ để chữ tiếng Việt có dấu bị ép dưới cột dọc `50px`!

---

### Trụ cột 6 — Tối Ưu Thác Tải Mạng Mobile (`Cold-Load Waterfall`) & Vệ Sinh Dữ Liệu Tiếng Việt / UTF-8

1. **Khắc phục thác tải chậm màn đầu Trang chủ (`tet-dragon-phoenix-stage.tsx` & `page.tsx`):**
   - Hiện tại ngay giây `t = 0` khi mở `/` trên điện thoại, trình duyệt tải toàn bộ file video `tet-2027-dragon-phoenix-loop.mp4` qua `fetch()` về Blob RAM tranh chấp băng thông với `/api/storefront/stores` và 5 request `_rsc`, sau đó khi `locationReady` bật lên lại bắn trùng lặp `vouchers` (×3), `expiry-deals` (×2), `catalog` (×2) cùng `homepage-feed`, giữ skeleton nhấp nháy hơn 4 giây.
   - **Giải pháp Chặng 2:** Hiển thị ảnh poster tĩnh sắc nét ngay lập tức trên mobile, trì hoãn tải video `.mp4` cho tới sau sự kiện `requestIdleCallback` / sau khi `homepage-feed` đã hiển thị xong (và tôn trọng `prefers-reduced-motion` / `Save-Data`), đồng thời dùng chung dữ liệu từ `homepage-feed` thay vì gọi lặp lại các API con trùng nhau.
2. **Sửa triệt để lỗi vỡ bảng mã UTF-8 (`Mojibake`) và thông báo lỗi tiếng Anh thô:**
   - Sửa chuỗi tên ngân hàng bị lỗi mã hóa kép **`"NgĂ¢n hĂ ng TMCP QuĂ¢n Ä á»™i (MB)"`** (xuất hiện trên cả khung VietQR của khách hàng ở `/orders/[orderId]` lẫn thẻ Trạng thái thanh toán ở `/website-admin` Overview) về đúng tiếng Việt chuẩn **`"Ngân hàng TMCP Quân Đội (MB)"`**.
   - Bọc bộ ánh xạ lỗi tiếng Việt thân thiện cho mọi `fetch` trên Storefront (ví dụ trong `OrderServiceReviewModal`: thay thông báo lỗi thô `"Failed to fetch"` bằng `"Không thể kết nối máy chủ. Vui lòng kiểm tra mạng và thử lại."`).
   - Chặn `PaymentSuccessModal` tự bật đè toàn màn hình khi khách mở lại đơn hàng đã chuyển sang chặng `Đang giao hàng` (`HANDED_TO_CARRIER`) hoặc `Hoàn tất`, đồng thời thu gọn khối mã QR chuyển khoản (`850px`) thành thẻ trạng thái gọn `"✓ Đã xác nhận thanh toán chuyển khoản"` (có nút mở xem lại chi tiết nếu cần).
---

## PHẦN 2 — BẢNG CHẨN ĐOÁN & HƯỚNG GIẢI QUYẾT CHI TIẾT TỪNG MÀN HÌNH 1 (`SHOP` → `ADMIN SHOP` → `RETAIL`)

---

### NHÓM A — TRANG BÁN HÀNG TRỰC TUYẾN (`SHOP` / `apps/storefront` — TRỌNG TÂM ƯU TIÊN SỐ 1)

#### A01. Trang chủ (`/`) — Màn hình đầu tiên (`Above-the-fold`) trên `375×812` & `360×800` (Khách vãng lai & Khách đã đăng nhập)
- **Hiện trạng trên điện thoại (quan sát từ ảnh chụp thực tế & đo DOM):**
  - **Đo đạc Chrome đầu trang:** Khối `<header>` sticky cao **`160px`** (`19.7%` của `812px`; `20.0%` của `800px`) + thanh `LivePromoTicker` ngay dưới cao **`36px`** = **`196px` (`24.1%`–`24.5%` chiều cao màn hình)**. Cộng với `BottomNav` cố định đáy **`55px`** (`6.8%`), tổng cộng **`31%` diện tích màn hình điện thoại bị khóa cứng bởi các thanh điều hướng** trước khi hiển thị bất kỳ nội dung nào.
  - **Banner Video Tết Đinh Mùi 2027 chiếm trọn `100%` phần còn lại của màn hình đầu tiên:** Khối `Tet2027SeasonBanner` bắt đầu tại `y = 212px` và kéo dài tới `y = 762px` (cao **`550px`**), sát ngay mép `BottomNav` (`y = 757px`). Người dùng vừa mở web trên điện thoại **không nhìn thấy bất kỳ danh mục mặt hàng, mã giảm giá hay sản phẩm nào (`0px` sản phẩm lộ diện)**.
  - **Lỗi rớt chữ lẻ (Orphan Words) trên ngưỡng hẹp `360×800`:** Huy hiệu vàng `"XUÂN ĐINH MÙI · TẾT 2027"` bị gãy chữ `"2027"` rớt lẻ loi xuống dòng 2; tiêu đề lớn `"Tết Đủ Đầy Trọn Vị Sum Vầy"` bị gãy chữ `"Vầy"` đứng một mình ở dòng thứ 3.
  - **Cắt cụt chữ trên Header ở cả 2 khung hình:**
    - Ô tìm kiếm bị nút xanh `"Tìm"` (`50×28px` — thấp hơn ngưỡng chạm `36px`) chiếm chiều ngang làm cụt chữ gợi ý giữa từ: `"Tìm gạo thơm, sữa tươi, nướ"` (`375px`) và `"Tìm gạo thơm, sữa tươi, n"` (`360px`).
    - Nút chọn chi nhánh bị ép bởi huy hiệu tĩnh `"● Đang nhận đơn"` và 2 nút tròn Tuyết/Âm thanh (`32×32px`), làm cụt tên cơ sở thành `"Cơ sở Phố Xố..."` (`375px`) và **`"Cơ sở Phố ..."`** (`360px` — mất hẳn chữ `"Xốm"`!).
  - **Mất toàn bộ lối tắt mua sắm:** Thanh lối tắt `Khuyến mãi · Kho Voucher · Combo · Đơn hàng` bị ẩn hoàn toàn (`hidden md:block`).
  - **Va chạm góc dưới phải ngay khi mở trang:** Viên thuốc nổi `"Trợ lý AI · Gợi ý món & đơn"` (`215×56px`, `top: 684..740px`) đè trực tiếp lên góc phải dưới của Banner Tết và che khuất nội dung ngay trên `BottomNav`. Khi `SmartPromoNudge` bật lên sau vài giây, đáy màn hình xếp chồng tới 3 lớp thông tin nổi gây ngộp thị giác.
- **Giải pháp thiết kế tối ưu đề xuất (bảo toàn 100% Desktop `md:`/`lg:`):**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/components/site-shell.tsx`, `apps/storefront/src/components/instant-search-bar.tsx`, `apps/storefront/src/components/branch-selector.tsx`, `apps/storefront/src/components/live-promo-ticker.tsx`, `apps/storefront/src/components/tet-2027-season-banner.tsx`, `apps/storefront/src/components/tet-dragon-phoenix-stage.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Tái cấu trúc Header Mobile ở đỉnh trang từ `160px` xuống **`96px–104px`** gồm 2 hàng thoáng: Hàng 1 (`44px`) gồm `[Logo 28px + Pill "📍 Cơ sở Phố Xốm ▾"]` bên trái và `[🛒 Giỏ hàng] + [☰ Menu]` (`44×44px`) bên phải (đưa 2 nút trang trí Tuyết & Âm thanh vào trong `Mobile Menu Drawer`); Hàng 2 (`44px`) là ô tìm kiếm tràn ngang không bị nút chữ `"Tìm"` chèn ép, hiển thị trọn vẹn `"Tìm gạo thơm, sữa tươi, đồ dùng…"`.
    2. Bổ sung **`Mobile Quick-Action Pill Rail`** (`38px`, cuộn ngang `overflow-x-auto scrollbar-none` ngay dưới Header) với 5 chip giàu biểu tượng: `🎟️ Kho Voucher` · `🔥 Khuyến mãi` · `🧺 Bộ Combo` · `⏳ Xả cận hạn` · `📦 Đơn hàng`.
    3. Thu gọn `Tet2027SeasonBanner` dưới `< 768px` từ `550px` xuống **`~210px–228px`**: khung video Rồng Phượng `16:9` sắc nét (dùng poster tức thì, trì hoãn tải Blob `.mp4` sau khi feed dữ liệu chính hoàn tất), huy hiệu 1 dòng không gãy `"2027"`, tiêu đề `text-[20px] leading-snug text-balance` không rớt chữ `"Vầy"`, 2 nút CTA xếp ngang 1 hàng (`grid-cols-2 gap-2`). Nhờ đó **ngay ở màn hình đầu tiên (`812px`), khách nhìn thấy trọn vẹn Header + Thanh lối tắt + Banner Tết + Hàng đầu tiên của Danh mục / Kệ ưu đãi!**

---

#### A02. Trang chủ (`/`) — Toàn trang khi cuộn (`fullPage` cao `8.165px`) & Trạng thái đã cuộn `> 300px`
- **Hiện trạng trên điện thoại (quan sát từ ảnh chụp `A02a..A02f` & đo DOM):**
  - **Header không thu gọn khi cuộn:** Suốt hành trình cuộn hơn `8.165px`, khối `<header>` cao `160px` vẫn chiếm gần `20%` màn hình trên cùng.
  - **Dải cam kết dịch vụ (`service_strip` 4 ô chia `grid-cols-2`):** Bị cắt chữ mất hết ý nghĩa quan trọng nhất: `"Mở cửa 07:30..."` (mất giờ đóng cửa!) và `"Chuyển khoản..."` (mất chữ VietQR / VNPay!).
  - **Cặp thẻ quảng bá `HomePromoSpotlightDuo` & Kệ `Xả lô cận hạn`:** Xếp chồng dọc từng khối cao `380px–440px`, khoảng đệm dọc dày làm hành trình cuộn tới lưới sản phẩm chính quá xa.
  - **Lưới sản phẩm 2 cột (`ProductCard` rộng `~166px` trên `375px`, `~158px` trên `360px`):**
    - Mỗi thẻ cao tới **`~346px`** vì 2 nút `⚡ Mua ngay` (`36px`) và `🛒 Thêm vào giỏ` (`36px`) xếp chồng thành 2 tầng dọc (`78px`) ở đáy thẻ.
    - Nút Yêu thích `♡` góc phải ảnh chỉ rộng `32×32px` (`< 44px`). Toàn trang chủ có `138` điểm chạm `< 36px` và `457` điểm chạm `< 44px`.
    - Khi vuốt cuộn nhanh, `RevealGrid` xoay nghiêng thẻ 3D (`38°`) từ kích thước tem thư nhỏ trong `1.2s–1.4s`, gây cảm giác giật trễ trước khi chữ và giá kịp đứng thẳng để đọc.
  - **Va chạm cố định ở góc dưới phải (`ConciergeWidget` + `BottomNav` + `SmartPromoNudge`):** Khi cuộn qua `240px`, nút `Trợ lý AI` thu thành hình tròn `54×54px` nhưng vẫn **đè thẳng lên nút `Thêm vào giỏ` hoặc giá bán của thẻ sản phẩm cột bên phải** ở mọi vị trí dừng cuộn!
- **Giải pháp thiết kế tối ưu đề xuất (bảo toàn 100% Desktop `md:`/`lg:`):**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/components/site-shell.tsx`, `apps/storefront/src/app/page.tsx`, `apps/storefront/src/components/product-card.tsx`, `apps/storefront/src/components/reveal-grid.tsx`, `apps/storefront/src/components/scroll-reveal.tsx`, `apps/storefront/src/components/home-promo-spotlight-duo.tsx`, `apps/storefront/src/components/concierge-widget.tsx`, `apps/storefront/src/components/smart-promo-nudge.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. **Auto-Collapse Header khi `scrollY > 80px`:** Trượt ẩn tầng Cơ sở, chỉ giữ 1 thanh gọn **`52px`** (`[Logo mini] + [🔍 Tìm nhanh] + [🛒] + [☰]`), hiện lại tầng Cơ sở khi vuốt ngược lên.
    2. **Dải cam kết dịch vụ:** Chuyển sang dải chip cuộn ngang hoặc lưới `2×2` chữ `12px leading-tight` không `truncate` để hiển thị đủ `"Mở cửa 07:30 – 22:00"` và `"VietQR & VNPay tức thì"`.
    3. **Chuẩn hóa `ProductCard` 2 cột (`~346px → ~252px`):** Khi bề rộng thẻ `< 232px`, gộp cụm CTA thành **1 hàng ngang cao `38px`**: `[Mua ngay (flex-1)]` + `[🛒+ (38×38px, hit-area 44×44px)]`; mở rộng vùng chạm nút `♡` lên `44×44px`; ẩn nhãn phụ trùng lặp.
    4. **Mượt hóa `RevealGrid` trên thiết bị cảm ứng:** Dưới `768px`, thay hiệu ứng xoay 3D `1.4s` bằng `fade + translateY(8px)` trong `160ms` (`once: true`).
    5. **Giải phóng góc dưới phải:** Chuyển nút nổi `ConciergeWidget` trên mobile sang **Tab Bán Nguyệt Nép Sát Lề Phải (`36×44px`)** tự mờ/thu gọn khi đang vuốt cuộn (`isScrolling`), không bao giờ che nút `[🛒+]` của cột sản phẩm bên phải.

---

#### A03. Menu Danh mục Trượt Ngang (`Mobile Menu Drawer`) & Modal Chọn Cơ Sở (`BranchLocationModal`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A03_mobile_menu_drawer_375.png`):**
  - **Lỗi thị giác & tương tác nghiêm trọng — Xuất hiện 2 nút đóng `×` nằm cạnh nhau:** Drawer mở từ trái sang với bề rộng `86vw` (`322px`), có nút `×` đóng ở góc phải trên của Drawer. Tuy nhiên phần `14vw` (`53px`) bên phải của `<header>` phía sau lớp phủ mờ vẫn lộ nút `Menu` đã tự đổi icon thành một dấu `×` thứ hai! Không những gây rối mắt mà lớp Header phía sau chưa khóa `inert`, khiến chạm nhầm bên ngoài hoặc điều hướng bàn phím dễ bị kẹt.
  - Nội dung Drawer thoáng, có phân nhóm danh mục rõ, nhưng thiếu 2 công tắc tiện ích (`Hiệu ứng tuyết`, `Âm thanh`) nếu ta rút chúng khỏi Header để làm gọn đỉnh trang.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/components/site-shell.tsx`, `apps/storefront/src/components/branch-location-modal.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Đặt `z-50` cho lớp backdrop + Drawer phủ trọn trên `<header>` (`z-40`), giữ nút Menu trên `<header>` ở icon `☰` (không biến thành dấu `×` thứ hai lấp ló phía sau) và gắn thuộc tính `inert` + khóa cuộn `body` khi Drawer đang mở.
    2. Bổ sung khu vực **"Tùy chỉnh trải nghiệm"** gọn ở cuối Drawer chứa công tắc `❄️ Hiệu ứng mùa lễ hội` và `🔊 Âm thanh tương tác` (cao chuẩn `44px`/dòng), kèm lối tắt nhanh vào `Kho Voucher`, `Khuyến mãi`, `Hỗ trợ CSKH`.

---

#### A04. Khung Chat `Trợ lý AI` (`ConciergeWidget` khi bấm mở trên điện thoại)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A04_concierge_open_375.png`):**
  - Khung chat mở ra chỉ chiếm khoảng `78%` chiều cao bên dưới (`top ~ 164px` xuống đáy), để lộ nguyên khối `<header>` `160px` sáng lờ mờ phía trên.
  - Bên trong vùng tin nhắn, thẻ chào mừng + các chip câu hỏi gợi ý đã chiếm gần hết khung; khi khách chạm vào ô `"Nhập câu hỏi..."` trên điện thoại thật, bàn phím ảo (`~290px–320px`) đẩy lên sẽ ép vùng đọc câu trả lời của AI chỉ còn khoảng `120px` (2–3 dòng chữ)!
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/components/concierge-widget.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Mở khung chat ở chế độ **Full-Screen Mobile Sheet (`fixed inset-0 z-50 h-[100dvh] max-h-[100dvh] rounded-none flex flex-col`)**, che kín Header phía sau để thu hồi toàn bộ `160px` chiều cao cho hội thoại.
    2. Thanh tiêu đề khung chat gọn `52px` (`pt-[env(safe-area-inset-top)]`) với nút `← Thu gọn` và `Làm mới` vùng chạm `44×44px`.
    3. Thu gọn khối gợi ý câu hỏi thành dải chip cuộn ngang 1 hàng ngay trên ô nhập (`pb-[env(safe-area-inset-bottom)]`) khi đã có tin nhắn đầu tiên.

---

#### A05. Ngăn Giỏ Hàng Nhanh (`MiniCartDrawer` với 4 món hàng)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A05_minicart_drawer_375.png`):**
  - Bố cục tổng thể của `MiniCartDrawer` sáng sủa, có thanh tiến độ freeship và đáy cố định chứa Tổng tạm tính + 2 nút `Xem giỏ hàng` / `Thanh toán ngay`.
  - Tuy nhiên các nút tăng/giảm số lượng `-` / `+` và nút `Xóa` của từng dòng sản phẩm chỉ cao **`26px–28px`** (nhỏ hơn nhiều so với chuẩn ngón cái `40px–44px`), dễ bấm nhầm vào nút `Xóa` ngay sát bên.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/components/mini-cart-drawer.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Nâng kích thước cụm stepper `- [SL] +` lên cao `36px` (vùng chạm tối thiểu `40×40px` cho từng nút `-` và `+`), tách nút thùng rác `🗑️` ra góc phải trên của dòng món hàng để tránh bấm nhầm khi tăng số lượng, bổ sung `pb-[calc(12px+env(safe-area-inset-bottom))]` cho thanh chốt đơn dưới đáy.

---

#### A06. Danh sách Sản phẩm (`/products`, `/products?category=...`) & Bottom Sheet Bộ Lọc
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A06a..A06d`):**
  - Phần đầu trang `/products` xếp chồng: Header (`160px`) + Breadcrumb + Tiêu đề danh mục + Thanh công cụ (`Bộ lọc` + `<select> Sắp xếp` + đếm số sản phẩm), chiếm gần **`390px`** trước khi thấy hàng sản phẩm đầu tiên.
  - Lưới sản phẩm 2 cột gặp cùng vấn đề với Trang chủ: thẻ cao `~346px` do 2 nút `Mua ngay` + `Thêm vào giỏ` xếp chồng 2 tầng, và góc phải dưới luôn bị nút nổi `Trợ lý AI` che khuất.
  - Bottom Sheet Bộ lọc (`A06c`) đã tách ra khỏi màn hình chính đúng hướng (không làm tràn bộ lọc trên trang), nhưng khoảng cách các chip khoảng giá / thương hiệu và thanh nút `Đặt lại` / `Áp dụng` ở đáy cần ghim sticky chuẩn `safe-area`.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/products/page.tsx`, `apps/storefront/src/components/product-card.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Gộp Breadcrumb + Tiêu đề danh mục thành 1 dòng gọn; ghim thanh **`Sticky Filter & Sort Sub-bar` (`44px`)** ngay dưới Header thu gọn `52px` gồm: `[Dải chip Danh mục con cuộn ngang]` + nút `[⚙️ Lọc & Sắp xếp]`.
    2. Thừa hưởng `ProductCard` 2 cột gọn `~252px` (1 hàng CTA), giúp màn hình điện thoại hiển thị trọn vẹn 2 hàng (4 sản phẩm) cùng lúc.
    3. Trong Bottom Sheet Bộ lọc: Đảm bảo mọi chip lọc cao tối thiểu `40px` và thanh đáy `[Đặt lại] + [Xem K kết quả]` ghim `sticky bottom-0` có `safe-area-inset-bottom`.

---

#### A07. Chi tiết Sản phẩm (`/products/[slug]`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A07a..A07d`, chiều cao trang `4.542px`):**
  - **Lỗi cụt tên thương hiệu trên Header:** Vì trang PDP đặt `hideBottomNav = true`, `SiteShell` chèn thêm nút tròn `🏠 Trang chủ` (`40×40px`) vào hàng trên của Header, ép tên thương hiệu bị cắt cụt thành **`"Cửa Hàng Trực T..."`** (`375px`) và **`"Cửa Hàng Trực..."`** (`360px`)!
  - **Thiếu hoàn toàn `Mobile Sticky CTA Bar` ở đáy màn hình:** Dù đã ẩn `BottomNav`, trang PDP **không hề có thanh `Thêm vào giỏ / Mua ngay` cố định dưới đáy**! Khi khách cuộn qua `y = 680px` để xem *Tồn kho từng cơ sở*, *Bảng thông số sản phẩm*, kệ *Thường mua cùng* hay *Đánh giá khách hàng*, nút mua biến mất hoàn toàn — khách muốn mua phải cuộn ngược lên hơn `3.000px`.
  - Trong khi đó, đáy phải màn hình lại bị viên thuốc `"Trợ lý AI"` chiếm chỗ đè lên danh sách tồn kho chi nhánh và các thẻ sản phẩm gợi ý mua kèm.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/products/[slug]/page.tsx`, `apps/storefront/src/components/site-shell.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Bổ sung **`Mobile Sticky PDP Bottom Bar`** (`fixed inset-x-0 bottom-0 z-40 md:hidden`, cao `64px + env(safe-area-inset-bottom)`, nền trắng mờ `backdrop-blur-md border-t`): Bên trái là nút `[🛒 Giỏ (badge)]` (`44×44px`) + bộ chọn nhanh số lượng hoặc nút `[♡]`, bên phải là cặp nút **`[Thêm vào giỏ]`** + **`[Mua ngay]`** cao `44px` nổi bật. Thêm `pb-24 md:pb-0` cho container trang để không che nội dung cuối Footer.
    2. Ẩn viên thuốc nổi `ConciergeWidget` ở đáy trang PDP (hoặc đưa thành nút nhỏ `"✨ Hỏi AI về sản phẩm này"` nằm gọn ngay dưới khối mô tả sản phẩm — vừa đúng ngữ cảnh vừa không che thanh mua hàng!).
    3. Kệ *"Thường mua cùng"* chuyển sang dải cuộn ngang `snap-x` gọn (`card width 152px`) thay vì xếp lưới dọc kéo dài trang tới `4.542px`.

---

#### A08. Kho Voucher (`/vouchers`) — Cả trạng thái Vé 3D Đang Mở Săn & Trạng Thái Hết Mã (`375×812` & `360×800`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A08a..A08e`):**
  - **Hero xanh đậm chiếm sạch màn hình đầu tiên:** Khối Hero `"Kho Voucher & Mã Giảm Giá"` + 3 thẻ thống kê xếp dọc chiếm **`~540px`** dưới Header `196px` (`212px → 752px`), khiến khách mở trang `/vouchers` **không thấy nổi một chiếc vé giảm giá nào ở màn hình đầu tiên** (chỉ thấy chữ `"Đang mở săn ngay"` lấp ló ở sát mép `BottomNav`!). Trên màn `360px`, tiêu đề Hero rớt chữ lẻ.
  - **Lỗi chèn ép cuống vé 3D `HolographicVoucherTicket` trên màn hẹp `360×800` (`A08e`):**
    - Trên `375px` (`A08d`), cuống vé 3D hiển thị đẹp nhưng nút nổi `Trợ lý AI` đè ngay lên góc dưới phải của vé.
    - Trên `360px` (`A08e`) — và đặc biệt khi nhúng trong khung chọn Voucher của `/checkout` (`A13d`, bề rộng lòng thẻ bị bóp xuống `< 310px`): Hàng đáy của phần thân phải vé (`"Thêm 120.000 ₫"` + `"Chi tiết >"` + nút `"Lưu"`) **bị gãy vỡ thành nhiều dòng lệch nhau**, đồng hồ đếm ngược `04 : 24 : 15` bị rớt xuống hàng riêng làm chiều cao vé phình to mất cân đối với cuống vé trái.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/vouchers/page.tsx`, `apps/storefront/src/components/voucher-wallet.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Thu gọn Hero `/vouchers` trên mobile từ `540px` xuống **`~136px`** (tiêu đề gọn + 3 chỉ số nằm chung 1 hàng ngang `grid-cols-3 gap-2`), giúp **ngay khi mở `/vouchers`, khách thấy liền 2 vé giảm giá thật để bấm `"Lưu"` ngay lập tức!**
    2. Tinh chỉnh `HolographicVoucherTicket` cho bề rộng hẹp `290px–340px`: thu nhẹ bề rộng cuống vé trái từ `108px` xuống `88px` trên màn `< 390px`, đặt đồng hồ đếm ngược dạng pill 1 dòng компакт `tabular-nums text-[11px]`, và tách hàng hành động đáy thành `flex items-center justify-between gap-2` với nút **`Lưu` / `Dùng ngay`** cao chuẩn `36px–40px` (`shrink-0 min-w-[68px]`) không bao giờ gãy dòng trên `360px`.

---

#### A09. Bộ Combo Tiết Kiệm (`/combos` trên `375×812` & `360×800`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A09a..A09c`):**
  - Khối Hero xanh đậm đầu trang cao **`~535px`** (cùng 3 hộp thông tin xếp dọc), đẩy toàn bộ ô tìm kiếm combo và danh sách thẻ Combo xuống dưới màn hình đầu tiên (`y > 750px`). Trên `360px`, tiêu đề Hero bị rớt chữ lẻ `"Chạm"`.
  - Nút nổi `Trợ lý AI` đè thẳng lên góc phải ô tìm kiếm Combo khi bắt đầu cuộn.
  - Trên từng thẻ Combo (`A09b`), danh sách các món tích chọn + nhãn tiết kiệm `%` rõ ràng, nhưng vùng chạm của checkbox từng món còn nhỏ (`18×18px`) và khoảng đệm dọc thẻ khá dài.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/combos/page.tsx`, `apps/storefront/src/components/shoppable-bundles-shelf.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Thu gọn Hero `/combos` xuống `~140px` (3 chỉ số nằm trên 1 thanh ngang) để **thẻ Combo đầu tiên lộ diện ngay ở màn hình đầu**; bọc toàn bộ dòng món hàng trong thẻ Combo bằng `<label>` cao tối thiểu `44px` để chạm tích chọn dễ dàng; nút **`Thêm trọn bộ (N món)`** cao chuẩn `44px` toàn chiều ngang đáy thẻ.

---

#### A10. Khuyến Mãi & Xả Cận Hạn (`/sale`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A10a`, `A10b`):**
  - Giống `/vouchers` và `/combos`, khối Hero đầu trang cao hơn **`520px`** nuốt trọn màn hình đầu tiên; khách mở trang Khuyến mãi chưa thấy mặt hàng giảm giá nào nếu chưa cuộn.
  - Bên dưới, kệ Xả lô cận hạn (`ExpiryDealsShelf`) và lưới sản phẩm khuyến mãi 2 cột bị kéo dài bởi cụm 2 nút xếp chồng của `ProductCard` và bị nút nổi `Trợ lý AI` đè góc phải dưới.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/sale/page.tsx`, `apps/storefront/src/components/expiry-deals-shelf.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Thu gọn Hero `/sale` xuống `~136px` kèm thanh chuyển nhanh neo mục (`⚡ Đang giảm sâu` · `⏳ Xả lô cận hạn` · `🎟️ Mã giảm thêm`) ghim ngay dưới Header, kết hợp `ProductCard` gọn 1 hàng nút mua để lộ ngay hàng sản phẩm khuyến mãi đầu tiên trên màn hình mở đầu.

---

#### A11. Hệ thống Chi nhánh & Bản đồ (`/stores`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A11_stores_375_full.png`):**
  - Khối bản đồ `StoreMapCanvas` và danh sách 5 cơ sở xếp chồng dọc dài `~2.400px`. Khi người dùng vuốt dọc trang để đọc địa chỉ cơ sở bên dưới, ngón tay rất dễ chạm trúng vùng bản đồ tương tác gây kẹt cuộn trang (`scroll-hijack`).
  - Các nút `"Chọn mua tại cơ sở này"` và `"Chỉ đường"` cần đồng bộ chiều cao `42px–44px` và bố trí 2 cột ngang gọn thay vì kéo dài từng thẻ cơ sở.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/stores/page.tsx`, `apps/storefront/src/components/store-map-canvas.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Giới hạn chiều cao khung bản đồ trên mobile ở **`220px`** (có nút `"⤢ Mở rộng bản đồ"` khi khách thực sự muốn thao tác pan/zoom 1 ngón, mặc định ưu tiên `touch-action: pan-y` để không kẹt cuộn trang); rút gọn mỗi thẻ chi nhánh với hàng nút đôi `[📍 Chọn cơ sở này] + [🗺️ Chỉ đường / 📞 Gọi]` cao `42px`.

---

#### A12. Giỏ Hàng (`/cart` trên `375×812` & `360×800` với 4 món hàng thật)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A12a..A12c`, chiều cao trang `2.456px`):**
  - **Lỗi cụt tên thương hiệu trên Header:** Giống PDP, tên thương hiệu bị cắt thành `"Cửa Hàng Trực T..."` (`375px`) và `"Cửa Hàng Trực..."` (`360px`).
  - **Mỗi món trong giỏ bung sẵn bảng 4 dòng `"📋 Thông số sản phẩm"`:** Làm mỗi dòng sản phẩm trong giỏ cao tới **`~310px`** (4 món chiếm hơn `1.300px`!). Khách mở Giỏ hàng chỉ thấy đúng 1,5 món hàng đầu tiên.
  - **Thiếu hoàn toàn `Sticky Checkout Bar` cố định đáy màn hình:** Dù `BottomNav` đã ẩn trên `/cart`, khối `"Tóm tắt thanh toán"`, mục chọn mã Voucher và nút **`"Tiến hành đặt hàng"`** lại nằm tĩnh ở tận cuối trang (`y ~ 1.650px`)! Khách mở Giỏ hàng trên điện thoại không nhìn thấy Tổng tiền cũng không thấy nút Đặt hàng đâu, trong khi góc dưới phải lại bị viên thuốc `"Trợ lý AI"` đè lên bộ tăng giảm `- 1 +`!
  - Ô tích chọn từng món (`checkbox`) và nút `-` / `+` nhỏ (`< 32px`).
- **Giải pháp thiết kế tối ưu đề xuất (chuẩn Shopee Cart Mobile, giữ nguyên 2 cột Desktop `lg:grid-cols-12`):**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/cart/page.tsx`, `apps/storefront/src/components/site-shell.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. **Thu gọn từng thẻ món hàng trong giỏ từ `~310px` xuống `~116px`:** Ẩn bảng `"Thông số sản phẩm"` dài dòng khỏi mặc định (chỉ hiển thị 1 dòng quy cách ngắn như `Chai 500ml · Còn hàng`, ai cần mới bấm mở chi tiết); nâng kích thước ô checkbox vùng chạm `44×44px` và bộ stepper `- 1 +` cao `36px`. Nhờ đó **4 món hàng trong giỏ nằm gọn trọn trong 1 màn hình điện thoại!**
    2. **Ghim `Mobile Sticky Cart Checkout Bar` cố định sát đáy (`fixed inset-x-0 bottom-0 z-40 md:hidden`):**
       - Tầng mỏng trên (`36px`): `[🎟️ Mã giảm giá / Freeship]` → bấm mở nhanh ngăn chọn Voucher (`Đã giảm -15.000 ₫ ▸`).
       - Tầng chính dưới (`58px + env(safe-area-inset-bottom)`): `[☑️ Tất cả (4)]` + `[Tổng cộng: 124.000 ₫]` + nút lớn **`[Mua hàng (4)]`** cao `44px`.
    3. Ẩn hoàn toàn nút nổi `ConciergeWidget` trên `/cart`.

---

#### A13. Thanh Toán (`/checkout` — Cả 2 chế độ `Nhận tại quầy` & `Giao tận nơi` trên `375×812` & `360×800`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A13a..A13e`, chiều cao trang `2.480px–2.760px`):**
  - Header tiếp tục bị cụt chữ `"Cửa Hàng Trực T..."` / `"Cửa Hàng Trực..."`.
  - **Khung chọn giờ nhận hàng / giao hàng chiếm tới `520px` chiều dọc:** 7 khung giờ trong ngày được vẽ thành **7 thẻ lớn xếp dọc 1 cột**, bắt người dùng cuộn rất mỏi tay mới tới phần Phương thức thanh toán (`VietQR` / `VNPay`).
  - **Thẻ Voucher nhúng trong `/checkout` bị bóp nghẹt bề ngang (`< 310px`):** Vì nằm lồng trong card có `p-4` hai lớp, chiếc vé `HolographicVoucherTicket` bên trong `/checkout` (`A13d`) bị vỡ dòng đồng hồ đếm ngược `04 : 24 : 15` và gãy hàng nút `"Lưu / Áp dụng"`.
  - **Thiếu hoàn toàn `Sticky Place Order Bar` ở đáy màn hình:** Nút chốt đơn **`"Đặt hàng"`** và Tổng thanh toán nằm tít ở `y ~ 2.200px`; khách đổi từ `Nhận tại quầy` sang `Giao tận nơi` (cộng thêm phí ship) không thấy ngay tổng tiền mới nếu không cuộn xuống đáy trang. Viên thuốc `Trợ lý AI` vẫn nổi đè lên góc phải dưới.
- **Giải pháp thiết kế tối ưu đề xuất (bảo toàn 2 cột Desktop):**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/checkout/page.tsx`, `apps/storefront/src/components/address-picker.tsx`, `apps/storefront/src/components/voucher-wallet.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. **Khung giờ nhận/giao hàng:** Chuyển từ 7 thẻ dọc `520px` sang **Lưới 2 cột gọn (`grid-cols-2 gap-2`, cao tổng cộng chỉ `~180px`)** hoặc dải chọn Ngày (Hôm nay / Ngày mai) + Lưới chip khung giờ 2 cột rõ trạng thái còn chỗ.
    2. **Khối chọn Voucher trên `/checkout`:** Thay việc bung nguyên danh sách vé 3D lớn giữa form bằng **1 dòng tóm tắt chuẩn Shopee** (`[🎟️ Voucher của Shop]` — `[Đã chọn -20.000 ₫ / Chọn hoặc nhập mã ▸]`), khi bấm mới mở **Bottom Sheet Chọn Voucher** thoáng rộng toàn chiều ngang màn hình.
    3. **Ghim `Mobile Sticky Place Order Bar` cố định đáy (`fixed inset-x-0 bottom-0 z-40 md:hidden`, cao `66px + safe-area`):** Bên trái hiển thị `Tổng thanh toán` chữ đậm lớn (`tabular-nums`) + phương thức đang chọn (`VietQR` / `VNPay`), bên phải là nút lớn **`[Đặt hàng]`** cao `46px`. Ẩn hoàn toàn `ConciergeWidget` trên `/checkout`.

---

#### A14. Danh sách Đơn Hàng Của Tôi (`/orders`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A14_orders_list_375_full.png`):**
  - Bộ tab lọc trạng thái đơn hàng (`Tất cả`, `Chờ thanh toán`, `Đang chuẩn bị`, `Đang giao`, `Hoàn tất`, `Đã hủy`) gãy thành nhiều hàng chip thay vì 1 thanh tab trượt ngang mượt như Shopee.
  - Trên mỗi thẻ đơn hàng, cụm mã đơn + ngày giờ + cơ sở + 2 badge trạng thái (trạng thái thanh toán + trạng thái giao nhận) hơi chật ở màn `360px`; góc dưới phải bị nút nổi `Trợ lý AI` che nút `"Xem chi tiết"` của đơn đang nằm ở cuối khung nhìn.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/orders/page.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Chuyển bộ lọc trạng thái đơn sang **Thanh Tab Trượt Ngang 1 Hàng (`sticky top-[52px] z-20 overflow-x-auto scrollbar-none`)** có gạch chân chỉ báo và số đếm gọn; chuẩn hóa mỗi thẻ đơn hàng với Header `[Mã đơn #ONL-... | Badge trạng thái chính]`, thân hiển thị món đầu tiên + `"+N sản phẩm khác"`, chân thẻ `[Thành tiền: 124.000 ₫]` + nút hành động chính cao `38px` (`Thanh toán QR` / `Theo dõi đơn` / `Đánh giá` / `Mua lại`).

---

#### A15. Chi tiết Đơn Hàng — Trạng thái Chờ Thanh Toán & Khung `VietQR` (`/orders/[orderId]` trên `375×812` & `360×800`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A15a..A15c` — CỰC KỲ QUAN TRỌNG):**
  - **LỖI P0 #1 — Nút nổi `Trợ lý AI` đè thẳng lên góc dưới của Mã QR chuyển khoản `VietQR` (`A15a`):** Khi khách cuộn tới khung quét mã QR trên điện thoại (để chụp màn hình lưu ảnh nhập vào App Ngân hàng!), viên thuốc nổi `"Trợ lý AI"` đè trực tiếp lên góc phải dưới của vùng mã VietQR! Đây là lỗi cản trở thanh toán trực tiếp.
  - **LỖI P0 #2 — Vỡ bảng mã UTF-8 (`Mojibake`) ở Tên Ngân Hàng (`A15b`):** Ngay bên dưới mã QR, dòng Ngân hàng thụ hưởng hiển thị chuỗi lỗi mã hóa **`"NgĂ¢n hĂ ng TMCP QuĂ¢n Ä á»™i (MB)"`** thay vì `"Ngân hàng TMCP Quân Đội (MB)"`, làm giảm nghiêm trọng độ tin cậy khi khách chuyển tiền thật!
  - Các dòng thông tin chuyển khoản (`Số tài khoản`, `Số tiền`, `Nội dung chuyển khoản`) và nút `"Sao chép"` hơi nhỏ (`height ~28px`), trên màn `360px` (`A15c`) nội dung chuyển khoản dài dễ bị ép sát nút sao chép.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/orders/[orderId]/page.tsx`, `apps/storefront/src/components/concierge-widget.tsx` (và nguồn cấu hình/mapping tên ngân hàng VietQR liên quan nếu chuỗi nằm ở dữ liệu cấu hình).
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. **Ẩn tuyệt đối `ConciergeWidget`** trên toàn bộ route `/orders/[orderId]`, đảm bảo vùng mã `VietQR` sạch sẽ 100% để khách chụp màn hình quét ngân hàng.
    2. **Chuẩn hóa chuỗi UTF-8** hiển thị đúng `"Ngân hàng TMCP Quân Đội (MB)"`.
    3. Thiết kế lại khung thông tin chuyển khoản bên dưới QR thành các hàng rõ ràng có nút **`[📋 Sao chép]`** cao `36px` (hit-area `44px`) và nút **`[⬇️ Tải ảnh mã QR]`** toàn chiều ngang cao `44px` tiện lợi cho người mua trên điện thoại.

---

#### A16. Chi tiết Đơn Hàng — Thanh Tiến Độ 5 Chặng (`DeliveryProgressStepper`), Nút `✓ Đã nhận được hàng`, `PaymentSuccessModal` & Phiếu Đánh Giá (`OrderServiceReviewModal`) (`375×812` & `360×800`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A16a..A16e`, chiều cao trang `4.434px`–`4.490px`):**
  1. **Lỗi `PaymentSuccessModal` tự bật lại sai thời điểm (`A16a`, `A16c`):** Khi khách mở xem lại đơn hàng đã ở chặng **`Đang giao hàng` (`HANDED_TO_CARRIER`)**, popup toàn màn hình *"Thanh toán thành công!"* vẫn tự động bung đè lên màn hình bắt khách phải bấm đóng mới xem được tiến độ giao hàng!
  2. **Thanh tiến độ vận chuyển 5 chặng (`DeliveryProgressStepper`) bị biến thành danh sách dọc cao tới `~560px` (`A16b`):** Trên Desktop là thanh ngang 5 chặng đẹp mắt, nhưng dưới mobile component rơi hoàn toàn về dạng **5 thẻ dọc xếp chồng kéo dài hơn nửa màn hình** (`1. Đã đặt đơn` → `2. Đã xác nhận thanh toán` → `3. Cơ sở đang đóng gói` → `4. Đang giao hàng` → `5. Giao thành công`), mất hẳn cái nhìn tổng quan 5 bước nằm ngang chuẩn Shopee!
  3. **Khối mã `VietQR` khổng lồ (`~850px`) vẫn bung nguyên vẹn dù đơn ĐÃ thanh toán xong và đang giao (`A16b`):** Dù đã có nhãn xanh `"✓ Đã xác nhận nhận tiền"`, toàn bộ ảnh mã QR lớn + bảng số tài khoản + hướng dẫn chuyển khoản vẫn mở toang giữa trang, kéo tổng chiều cao trang chi tiết đơn lên tới **`4.434px`** và đẩy nút xác nhận **`✓ Đã nhận được hàng`** trôi xa khỏi tầm mắt!
  4. **Phiếu nhận xét & đánh giá chất lượng dịch vụ (`OrderServiceReviewModal` — `A16d` trên `375px`, `A16e` trên `360px`):**
     - Các dòng chấm sao (`Chất lượng sản phẩm`, `Đóng gói & Bảo quản`, `Tốc độ giao / Phục vụ`) bị gãy làm **2 tầng mỗi tiêu chí** (nhãn ở trên, 5 ngôi sao rớt xuống dưới chiếm rất nhiều chiều dọc).
     - Các chip gợi ý nhận xét nhanh (`Đóng gói cẩn thận`, `Hàng tươi mới`, `Giao đúng hẹn`...) bị xếp **mỗi chip 1 dòng dọc (5 dòng)** thay vì `flex-wrap` gọn nhiều chip trên 1 hàng!
     - Ô nhập nhận xét `<textarea>` bị cắt cụt ở mép dưới modal, **không có thanh footer cố định chứa nút `"Gửi đánh giá"`**, trong khi thanh `BottomNav` của trang dưới vẫn lấp ló bên dưới lớp modal!
     - Khi mất kết nối tạm thời (`A16e`), modal hiển thị nguyên câu lỗi tiếng Anh thô **`"Failed to fetch"`** màu đỏ cho khách hàng Việt Nam.
- **Giải pháp thiết kế tối ưu đề xuất (chuẩn Shopee Order Tracking Mobile):**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/components/delivery-progress-stepper.tsx`, `apps/storefront/src/app/orders/[orderId]/page.tsx`, `apps/storefront/src/components/payment-success-modal.tsx`, `apps/storefront/src/components/order-service-review-modal.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. **Thanh Tiến Độ Vận Chuyển Ngang 5 Chặng Chuẩn Shopee (`Compact Horizontal 5-Node Stepper` cao chỉ `~128px` thay vì `560px`):** Hiển thị **5 vòng tròn biểu tượng nối bằng đường tiến độ ngang** ngay trên màn `360px–375px` (`📝 Đặt đơn` → `💳 Đã thu` → `📦 Đóng gói` → `🚚 Đang giao` → `✅ Nhận hàng`), nhãn ngắn 2 chữ dưới mỗi nút (`10.5px–11px leading-tight text-center`), kèm 1 hộp tóm tắt nổi bật bên dưới cho chặng hiện tại (ví dụ: *"Đơn hàng đang trên đường giao đến bạn · Cập nhật 14:20"*) và nút mở rộng `"Xem lịch sử chi tiết 5 mốc ▾"` dạng accordion!
    2. **Ghim nổi bật hoặc đưa nút lớn `✓ Đã nhận được hàng` (cao `48px`, màu xanh thương hiệu rõ nét)** lên ngay dưới khung Tiến độ 5 chặng (và thanh đáy cố định khi đơn ở trạng thái `HANDED_TO_CARRIER` / `READY_FOR_PICKUP`).
    3. **Thu gọn khối VietQR sau khi đã thanh toán:** Khi `payment_status === "PAID"` / đã xác nhận tiền, thay khối QR `850px` bằng **1 thẻ gọn `56px`**: `"✅ Đã thanh toán qua Chuyển khoản VietQR · 24.000 ₫"` (có nút `"Chi tiết ▾"` nếu khách muốn mở xem lại), giảm ngay gần `800px` chiều dài trang!
    4. **Chỉ mở `PaymentSuccessModal` đúng 1 lần ngay khoảnh khắc vừa chuyển trạng thái từ chưa thanh toán sang đã thanh toán** (lưu cờ `sessionStorage`/`localStorage` theo `orderId` và không tự bật khi đơn đã sang `PACKING` / `HANDED_TO_CARRIER` / `COMPLETED`).
    5. **Thiết kế lại `OrderServiceReviewModal` dạng Bottom Sheet chuẩn Mobile (`z-50` che kín `BottomNav`, `max-h-[92dvh] flex flex-col`):**
       - Mỗi tiêu chí chấm sao nằm gọn trên **1 hàng ngang** (`Nhãn bên trái` — `5 ngôi sao 32px bên phải`).
       - Các chip nhận xét nhanh dùng `flex flex-wrap gap-2` (2–3 chip/hàng, cao `36px`).
       - Thân giữa `overflow-y-auto`, đáy ghim **`sticky bottom-0`** chứa nút **`[Gửi đánh giá]`** cao `46px` + `safe-area-inset-bottom`. Chuẩn hóa mọi lỗi mạng sang tiếng Việt rõ ràng.

---

#### A17. Hỗ trợ Khách hàng (`/support` trên `375×812` & `360×800`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A17a..A17d`, chiều cao `1.530px–2.120px`):**
  - Hero xanh đậm đầu trang chiếm `~510px` (rớt chữ lẻ trên `360px`), khiến khách mở trang Hỗ trợ chưa thấy danh sách phiếu hỗ trợ hay nút gửi yêu cầu đâu.
  - Toàn bộ `[Danh sách yêu cầu hỗ trợ]` và `[Form tạo yêu cầu mới đính kèm ảnh / Khung chat với CSKH]` bị **xếp chồng dọc nối đuôi nhau**. Khi khách chạm chọn một phiếu hỗ trợ hoặc bấm tạo phiếu mới, nội dung mở ra ở mãi `y > 1.100px` bên dưới, bắt cuộn lên cuộn xuống liên tục; viên thuốc `Trợ lý AI` còn đè lên góc phải dưới khung nhập/nút gửi!
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/support/page.tsx`.
  - **Thiết kế lại cụ thể (`< 768px` — Desktop giữ nguyên 2 cột):**
    1. Thu gọn Hero `/support` xuống `~116px` kèm nút nổi bật **`[+ Gửi yêu cầu hỗ trợ mới]`** ngay đầu trang.
    2. Áp dụng mô hình **`Master → Full-Screen Detail` giống Zalo/Shopee**:
       - Mặc định hiển thị danh sách các phiếu hỗ trợ của khách.
       - Khi chạm vào 1 phiếu: Mở **Khung Chat Hỗ Trợ Toàn Màn Hình (`100dvh`)** có thanh đỉnh `[← Danh sách hỗ trợ | Mã phiếu & Trạng thái]`, lịch sử tin nhắn + ảnh Lightbox ở giữa, và thanh nhập tin nhắn + đính kèm ảnh ghim sát đáy theo `visualViewport`.
       - Khi bấm `[+ Gửi yêu cầu mới]`: Mở Sheet/Màn riêng có nút `← Hủy` và nút `[Gửi yêu cầu]` ghim đáy. Ẩn `ConciergeWidget` trên `/support`.

---

#### A18. Tài khoản Hội viên (`/account`), A19. Yêu thích (`/wishlist`), A20. Đăng nhập (`/login`) & Đăng ký (`/register`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `A18..A21`):**
  - **Tài khoản Hội viên (`/account` — `A18`):** Thẻ hạng hội viên màu xanh lá (`LoyaltyTierCard`) bị **tràn/cắt chữ ở mép phải**: huy hiệu góc trên phải bị cắt thành **`"1 đơn chờ thanh..."`** và dòng công thức tích điểm bị cắt thành **`"Tích 1 điểm / 1.000 ₫..."`**. Nút nổi `Trợ lý AI` đè lên thẻ thống kê chi tiêu bên dưới.
  - **Yêu thích (`/wishlist` — `A19`):** Thừa hưởng thẻ `ProductCard` cao `~346px` (2 nút xếp chồng) và bị nút `Trợ lý AI` đè cột phải.
  - **Đăng nhập (`/login` — `A20`) & Đăng ký (`/register` — `A21`):**
    - Form sáng rõ nhưng bên dưới tiêu đề đăng nhập lại hiển thị câu giải thích kiến trúc kỹ thuật nội bộ không thân thiện với người mua lẻ: *"Tài khoản khách hàng tách biệt hoàn toàn với tài khoản vận hành nội bộ."*
    - Viên thuốc nổi `"Trợ lý AI · Gợi ý món & đơn"` vẫn nổi đè góc dưới phải ngay trên màn hình Đăng nhập và Đăng ký, che nút chuyển đổi `"Đăng ký ngay"` / `"Đăng nhập"`.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/storefront/src/app/account/page.tsx`, `apps/storefront/src/components/loyalty-tier-card.tsx`, `apps/storefront/src/app/wishlist/page.tsx`, `apps/storefront/src/app/login/page.tsx`, `apps/storefront/src/app/register/page.tsx`, `apps/storefront/src/components/concierge-widget.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Trong `LoyaltyTierCard`: Cho phép huy hiệu đơn chờ thanh toán và dòng quy đổi điểm tự xuống dòng gọn (`whitespace-normal text-xs`) hoặc bố trí thành 2 hàng cân đối, tuyệt đối không bị cắt chữ ở mép thẻ.
    2. Trên `/login` và `/register`: Thay câu kỹ thuật nội bộ bằng lời chào mua sắm tự nhiên (*"Đăng nhập để tích điểm hội viên, lưu mã giảm giá và theo dõi đơn hàng theo thời gian thực."*), đảm bảo các ô input dùng `text-base` (`16px` để iOS Safari không tự phóng to khung hình khi gõ) và ẩn hoàn toàn `ConciergeWidget`.


---

### NHÓM B — QUẢN TRỊ TRANG BÁN HÀNG (`ADMIN SHOP` / `/website-admin` — ƯU TIÊN SỐ 2)

#### B00. Khung Vỏ Quản Trị & Bộ Chọn Phân Hệ Mobile (`/website-admin`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `B01..B09` & đo DOM):**
  - Khối đầu trang cố định cao **`141px`** (`17.4%` màn `812px`, `17.6%` màn `800px`), cộng thêm hộp `<select id="wa-section-select">` chuyển phân hệ ngay bên dưới cao `~72px` = **`~213px` (`26.2%` màn hình)** trước khi vào nội dung phân hệ.
  - Việc dùng thẻ `<select>` gốc duy nhất để giấu cả 15 phân hệ khiến Admin cầm điện thoại **không nhìn thấy huy hiệu cảnh báo số lượng đỏ (`CountBadge`)** của các mục nóng (ví dụ: *Đơn chờ đóng gói*, *Chuyển khoản chờ đối soát*, *Phiếu CSKH mới*) nếu không bấm mở dropdown!
- **Giải pháp thiết kế tối ưu đề xuất (giữ nguyên Sidebar trái trên Desktop `lg:`):**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/website-admin/website-admin-shell.tsx`, `apps/web/src/components/website-admin/website-admin-workspace.tsx`.
  - **Thiết kế lại cụ thể (`< 1024px` / `< 768px`):**
    1. Thu gọn khối tiêu đề đầu trang mobile từ `141px` xuống **`60px`** (gộp Icon + `"Quản trị trang bán hàng · Toàn chuỗi"` bên trái và nút gọn `"← Bán lẻ"` bên phải trên 1 hàng).
    2. Bổ sung **Dải Chip Tác Vụ Nóng 1 Chạm (`Quick Ops Bar` cuộn ngang `40px`)** ngay trên/thay cho `<select>` với 5 phân hệ hay thao tác trên điện thoại nhất kèm `CountBadge` trực quan: `📦 Đơn hàng (18)` · `💳 Đối soát (1)` · `💬 CSKH` · `🎟️ Voucher` · `☰ Tất cả phân hệ ▾` (mở Bottom Sheet 15 phân hệ có đầy đủ số đếm!).

---

#### B01. Tổng Quan Trang Bán Hàng (`overview`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `B01_wa_overview_375_full.png`, chiều cao `1.138px`):**
  - **LỖI P0 — Vỡ bảng mã UTF-8 (`Mojibake`) ở thẻ `"Trạng thái thanh toán & đồng bộ"`:** Dưới dòng `Chuyển khoản ngân hàng (VietQR) (Đang bật)`, tên ngân hàng hiển thị chuỗi lỗi **`"NgĂ¢n hĂ ng TMCP QuĂ¢n Ä á»™i (MB) · STK 0236****9999 · VU DUC NAM"`**!
  - 4 thẻ KPI đầu trang (`Sản phẩm đang mở bán: 679/4911`, `Cảnh báo thiếu ảnh: 0`, `Chuyển khoản chờ đối soát: 1`, `Tiền đã xác nhận thu: 2.759.991.750 ₫`) xếp dọc mỗi thẻ 1 dòng toàn chiều ngang chiếm hơn `560px`, khiến Admin mở trang chỉ thấy 3 con số đầu tiên mà chưa thấy bảng *Chỉ số đơn & nghĩa vụ hàng*.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/website-admin/website-admin-workspace.tsx` (và nguồn dữ liệu/hằng số tên ngân hàng VietQR).
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Sửa dứt điểm chuỗi UTF-8 thành `"Ngân hàng TMCP Quân Đội (MB)"`.
    2. Chuyển 3 thẻ KPI ngắn đầu tiên sang lưới **`grid-cols-2`** (thẻ `Tiền đã xác nhận thu` 10 chữ số chiếm `col-span-2` toàn chiều ngang để số tiền VND lớn không bao giờ bị ép tràn), rút ngắn `~220px` chiều dọc để toàn bộ bức tranh vận hành nằm gọn trong hơn 1 khung nhìn.

---

#### B02. Đơn Hàng & Giao Nhận (`orders` — Thanh Đóng Gói 3 Bước Cho Nhân Viên Kho Cầm Điện Thoại)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `B02a_wa_orders_settled_375_full.png`, chiều cao trang **`5.207px`**!):**
  - **Điểm nghẽn vận hành nghiêm trọng nhất của Admin Shop trên Mobile:** Toàn bộ 50 thẻ đơn hàng trong danh sách xếp nối đuôi nhau thành một cột dài gần **`4.900px`**, còn khung **Chi tiết đơn & Thanh thao tác đóng gói 3 bước (`1. Xác nhận đóng gói` → `2. Đã đóng gói` → `3. Đang giao hàng`)** bị đẩy tuốt xuống đáy trang tại **`y = 5.100px`**!
  - Khi nhân viên kho cầm điện thoại chạm vào đơn hàng cần soạn ở đầu danh sách (`y = 350px`), màn hình không chuyển cảnh — khu vực bấm nút đóng gói nằm cách ngón tay hơn **6 lần chiều cao màn hình điện thoại** bên dưới!
- **Giải pháp thiết kế tối ưu đề xuất (giữ nguyên Split-Pane 2 cột trên Desktop `lg:`):**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/website-admin/orders-panel.tsx`, `apps/web/src/components/website-admin/order-fulfillment-panel.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. **Chuyển sang mô hình `Master List → Full-Screen Warehouse Packing Sheet`:**
       - Màn danh sách: Thêm thanh chip lọc nhanh trạng thái cần xử lý ngay (`Cần đóng gói`, `Đang giao`, `Chờ đối soát`, `Tất cả`) + ô tìm nhanh mã đơn `ONL-...`.
       - Khi nhân viên kho chạm vào 1 đơn hàng: Mở ngay **Màn Hình Đóng Gói Toàn Màn Hình (`fixed inset-0 z-50 bg-background flex flex-col md:static`)** có thanh đỉnh `[← Danh sách đơn | #ONL-261229-A87731]`.
    2. **Thiết kế `Mobile 3-Step Packing Stepper` & `Sticky Warehouse CTA`:**
       - Ngay đầu màn chi tiết là **Thanh 3 bước ngang rõ nét** (`1. Xác nhận đóng gói` → `2. Đã đóng gói` → `3. Đang giao hàng`), bên dưới là danh sách món cần nhặt trên kệ (ảnh + tên + số lượng chữ to `16px font-bold`) và nút gọi nhanh khách hàng `📞 Gọi khách`.
       - Đáy màn hình ghim **`Sticky Primary Step Button` cao `52px`** (ví dụ: **`[📦 Bấm xác nhận: Đã đóng gói xong →]`**), giúp nhân viên kho một tay cầm hàng, một ngón cái bấm chuyển bước tức thì không cần cuộn!

---

#### B03. Phát Hành Voucher (`vouchers` + Modal Tạo Voucher Mới)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `B03a..B03c`):**
  - Màn danh sách Voucher hiển thị được các thẻ chương trình nhưng các nút thao tác (`Tạm dừng`, `Sửa`, `Chi tiết`) có chiều cao hơi thấp (`~30px`).
  - **Modal Tạo Voucher Mới trên điện thoại (`B03b`, `B03c`):** Form có rất nhiều trường cấu hình (Mã voucher, Tên, Loại giảm `%`/VND, Giá trị giảm, Đơn tối thiểu, Giảm tối đa, Tổng lượt phát hành, Giới hạn mỗi khách, Thời gian bắt đầu/kết thúc, Phạm vi cơ sở) xếp 1 cột dài; **thanh nút `Hủy / Phát hành Voucher` nằm trôi ở cuối nội dung cuộn thay vì ghim cố định ở đáy Modal**, và các ô ngày giờ dễ bị chật trên màn `360px`.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/website-admin/vouchers-panel.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Mở Modal Tạo/Sửa Voucher dạng **Full-Height Mobile Sheet (`max-h-[94dvh] flex flex-col`)** với Header cố định `[Tạo mã Voucher mới · Đóng ×]`, thân form chia 3 nhóm gọn (`Thông tin mã`, `Mức giảm & Điều kiện`, `Thời hạn & Số lượng` dùng `grid-cols-2` cho các cặp ô số ngắn như *Mức giảm / Đơn tối thiểu*), và Footer ghim **`sticky bottom-0`** chứa cặp nút `[Hủy]` + `[Phát hành ngay]` cao `44px`.

---

#### B04. Sản Phẩm & Danh Mục (`products` — `4.911` sản phẩm)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `B04_wa_products_375_full.png` & đo DOM):**
  - **Bảng dữ liệu 7 cột rộng `1.141px` bị nhốt trong container rộng chỉ `341px` (`tableScrollWidth / containerClientWidth = 3.35×`!):** Trên màn hình điện thoại chỉ nhìn thấy cột Ảnh + một phần Tên sản phẩm/SKU; toàn bộ các cột quan trọng gồm **Danh mục, Giá bán, Tồn kho, Trạng thái mở bán trên Web và Nút thao tác** bị cắt khuất hoàn toàn ngoài mép phải, bắt buộc kéo ngang từng dòng rất bất tiện.
- **Giải pháp thiết kế tối ưu đề xuất (giữ nguyên `<table className="hidden md:table">` trên PC):**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/website-admin/products-panel.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Bổ sung danh sách **`Mobile Product Admin Cards` (`md:hidden`)**: Mỗi thẻ cao gọn `~128px` gồm `[Ảnh 48×48 + Tên sản phẩm 2 dòng + SKU & Danh mục]`, hàng giữa chia 3 cột rõ ràng `[Giá bán Web | Tồn khả dụng | Badge Đang bán/Ẩn]`, hàng đáy gồm công tắc bật/tắt hiển thị Web và nút `[Chỉnh sửa]` cao `38px`.

---

#### B05. Khuyến Mãi (`promotions`) & B06. Thanh Toán & Đối Soát (`payments`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `B05_wa_promotions_settled_375_full.png` & `B06_wa_payments_settled_375_full.png`):**
  - **Phân hệ `Khuyến mãi` (`B05`):** 5 thẻ KPI đầu trang (`Tổng chương trình: 3`, `Đang giảm giá: 1`, `Chờ đến ngày: 0`, `Tạm dừng: 0`, `Bản nháp: 0`) xếp dọc mỗi thẻ 1 hàng lớn chiếm **`~520px`** chiều cao (trong đó 3 thẻ mang giá trị `0`), đẩy danh sách chương trình giảm giá xuống dưới màn hình đầu. Trên từng thẻ chương trình, nút `Sửa` và `Dừng` nhỏ (`height ~28px`), đồng thời chương trình đã ở trạng thái `Đã hết hạn` vẫn hiện nút vàng `Dừng`.
  - **Phân hệ `Thanh toán & Đối soát` (`B06`):** 4 nút lọc trạng thái trong khối *"Xác nhận chuyển khoản ngân hàng"* (`Đơn chờ chuyển khoản 0`, `Khách đã báo chuyển 0`, `Đã xác nhận nhận tiền 25`, `Giao dịch cần đối soát 0`) xếp dọc 4 dòng rời rạc thay vì lưới `2×2` hoặc dải pill ngang; khi có danh sách giao dịch chuyển khoản chờ xác minh hoặc lệnh hoàn tiền, bảng nhiều cột trên mobile dễ bị hẹp ngang.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/website-admin/promotions-panel.tsx`, `apps/web/src/components/website-admin/payments-returns-panel.tsx`, `apps/web/src/components/website-admin/money-decisions-section.tsx`, `apps/web/src/components/website-admin/refunds-section.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Trên `promotions`: Gom 5 chỉ số KPI thành lưới gọn `grid-cols-3` / dải tóm tắt ngang cao chỉ `~88px` (tiết kiệm hơn `420px` chiều dọc!); nâng chiều cao nút `Sửa` / `Tạm dừng` lên `38px` và ẩn nút `Dừng` đối với chương trình `Đã hết hạn`.
    2. Trên `payments`: Xếp 4 bộ lọc đối soát thành lưới `grid-cols-2 gap-2` gọn gàng; đảm bảo mỗi giao dịch chuyển khoản chờ xác nhận hiển thị dạng **Thẻ Đối Soát Mobile** rõ `Mã đơn · Số tiền khách báo · Nội dung CK · Thời gian` kèm cặp nút `[✓ Xác nhận đã nhận tiền]` / `[Cần kiểm tra]` cao `42px`.

---

#### B07. Đánh Giá & CSKH (`cskh` — Hộp Thư, Lightbox Xem Ảnh & Thẻ Hồ Sơ SĐT Gọi 1 Chạm)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `B07_wa_cskh_375_full.png`, chiều cao `1.473px+`):**
  - Ba cột của giao diện Desktop bị đổ xuống thành **3 khối dọc nối đuôi nhau**:
    1. Khối 1: Bộ lọc & Danh sách hộp thư phiếu CSKH.
    2. Khối 2: Khung chat trao đổi và ảnh đính kèm.
    3. Khối 3 (ở tận dưới đáy trang!): **Thẻ Hồ sơ Khách hàng & Số điện thoại gọi trực tiếp**.
  - Hệ quả: Khi Admin đang đọc tin nhắn khiếu nại của khách trên điện thoại và muốn bấm **gọi điện xử lý ngay**, thẻ Số điện thoại lại bị chôn dưới tận đáy trang sau cả hộp thư lẫn khung chat! Ngược lại, khi đang ở hộp thư chọn phiếu khác, phải cuộn xuống giữa trang mới thấy khung trả lời.
- **Giải pháp thiết kế tối ưu đề xuất (giữ nguyên 3 cột Desktop `xl:`):**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/website-admin/cskh-reviews-panel.tsx`, `apps/web/src/components/website-admin/cskh-admin-lightbox.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Chuyển sang mô hình **`Master Inbox → Full-Screen CSKH Thread` có nút `← Hộp thư`**.
    2. **Đưa Thẻ Hồ Sơ Số Điện Thoại Khách Hàng Lên Ngay Đỉnh Khung Chat Mobile (`Pinned Customer Call Bar`):** Ngay dưới tiêu đề mã phiếu là dải thông tin khách `[👤 Tên khách · 📱 09xx.xxx.xxx · Đơn #ONL-...]` cùng nút xanh lá nổi bật **`[📞 Gọi ngay]` (`<a href="tel:...">`, cao `40px`, vùng chạm `44×44px`)** để Admin cầm điện thoại bấm 1 chạm mở ngay cuộc gọi di động! Nút `[Hồ sơ & Đơn hàng ▾]` mở ngăn tóm tắt lịch sử mua hàng khi cần tra cứu sâu.
    3. Trong `CskhAdminLightbox`: Đảm bảo nút đóng `×` và nút chuyển ảnh trái/phải rộng tối thiểu `44×44px`, nằm trong `safe-area-inset-top` trên màn điện thoại.

---

#### B08. Nội Dung & Banner (`cms`) & B09. Khách Hàng & Hội Viên (`customers` — `218` khách hàng)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `B08_wa_cms_375_full.png` cao `3.064px` & `B09_wa_customers_375_full.png` cao `2.170px`):**
  - **Phân hệ `CMS` (`B08`):** Toàn bộ các form cấu hình chữ/ảnh Banner và khung Xem trước (`Live Preview`) xếp chồng dọc dài `3.064px`; mỗi lần sửa tiêu đề Banner phải cuộn xuống rất xa mới thấy khung xem trước.
  - **Phân hệ `Khách hàng` (`B09`):** Bảng 8 cột rộng **`1.123px`** bị nhốt trong khung **`341px`**! Cột *Khách hàng* đầu tiên bị ép bề ngang chỉ còn `~48px`, khiến họ tên tiếng Việt như **`"Đặng / Mai / Quỳnh"`** bị bẻ gãy thành **3 dòng dọc mỗi dòng 1 chữ**, trong khi các cột Số điện thoại, Hạng hội viên, Số đơn, Tổng chi tiêu bị trôi khuất hẳn sang bên phải.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/website-admin/cms-panel.tsx`, `apps/web/src/components/website-admin/customers-panel.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Trên `cms-panel.tsx`: Thêm thanh chuyển chế độ **`[✏️ Soạn nội dung] | [👁️ Xem trước Banner]`** trên mobile để chuyển nhanh tức thì không phải cuộn `3.000px`.
    2. Trên `customers-panel.tsx` (giữ nguyên `<table className="hidden md:table">` trên PC): Chuyển sang **`Mobile Customer Executive Cards` (`md:hidden`)** hiển thị trọn vẹn Họ tên 1 dòng + Badge hạng hội viên + nút **`[📞 SĐT gọi nhanh]`** + hàng 3 chỉ số `[Số đơn | Tổng chi tiêu | Điểm tích lũy]`.

---

### NHÓM C — HỆ THỐNG ĐIỀU HÀNH BÁN LẺ (`RETAIL` / `apps/web` — ƯU TIÊN SỐ 3)

#### C01. Đăng Nhập Nội Bộ (`/login`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C01a_retail_login_375.png` & `C01b_retail_login_360.png`):**
  - Giao diện sáng, gọn, căn giữa cân đối (`horizontalOverflowPx = 0`), minh họa Desktop tự ẩn đúng trên mobile, nút `"Đăng nhập"` cao chuẩn và dễ bấm.
  - Điểm tinh chỉnh nhỏ: Đảm bảo cỡ chữ `<input>` đạt đúng `16px` (`text-base`) trên `< 768px` để iOS Safari không tự động zoom khung nhìn khi nhân viên chạm gõ tài khoản, và thêm `min-h-[100dvh]` để căn đối xứng đẹp khi thanh địa chỉ trình duyệt di động thu/mở.
- **File cần sửa ở Chặng 2:** `apps/web/src/components/auth/login-view.tsx`.

---

#### C02. Header Mobile (`56px`) + Drawer Menu Trái + Popover Chuông Thông Báo (`AppShell` & `NotificationBellMenu`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C02a`, `C02b`, `C05`, `C16`, `C18a`, `C03c`):**
  1. **Vi phạm quy tắc `DESIGN_SYSTEM.md` ("Tiêu đề `h1` không bao giờ bị cắt cụt"):** Thanh `<header>` mobile cao `56px` (`6.9%` — tỷ lệ chiều cao rất tốt), nhưng vì bên phải có 3 nút tròn cố định (`[💬 Tin nhắn]`, `[🔔 Chuông + Badge đỏ]`, `[Avatar QT/QX]`) chiếm mất `~144px`–`162px` (đặc biệt khi quản lý cơ sở có tin nhắn chưa đọc `[💬 2]` làm nút tin nhắn phình rộng hơn!), phần tiêu đề trang `h1` ở giữa chỉ còn `~140px` và **bị cắt cụt bằng dấu `...` trên hàng loạt màn hình**:
     - Trên `375×812`: `"Quản lý đơn hàng trực..."` (`admin`), **`"Quản lý đơn hàng t..."`** (`manager` có badge chat), `"Tài khoản & Phân quy..."`, và ngay cả **`"Tổng quan kinh do..."`** (`manager` `C18a`)!
     - Trên `360×800`: **`"Tổng quan kinh doa..."`** bị cắt cụt ngay cả với `admin`!
  2. **Drawer Menu Trái (`C02a`):** Thanh tài khoản dưới đáy Drawer che cắt ngang nửa dòng mục `"Trợ lý AI"` và **che khuất hoàn toàn nhóm `"Quản trị"` (`Chi nhánh & Cửa hàng`, `Tài khoản & Phân quyền`, `Quản trị trang bán hàng`)** bên dưới mà không có hiệu ứng bóng mờ báo hiệu danh sách menu còn cuộn xuống được.
  3. **Popover Chuông Thông Báo (`NotificationBellMenu` — `C02b`):** Mở rõ ràng nhưng trên màn `360px` cần khóa sát `inset-x-3 max-w-[calc(100vw-24px)]` và tăng chiều cao nút lọc nhóm thông báo lên `36px–40px`.
- **Giải pháp thiết kế tối ưu đề xuất (bảo toàn 100% Sidebar & Topbar Desktop `lg:`):**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/layout/app-shell.tsx`, `apps/web/src/components/layout/notification-bell-menu.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Giảm nhẹ gap giữa 3 nút tiện ích phải trên mobile (`gap-1.5`), dùng badge số đếm chồng góc trên phải (`absolute -top-1 -right-1`) cho cả nút `[💬]` giống hệt nút `[🔔]` (thay vì làm nút `[💬 2]` giãn ngang thêm `22px`!), đồng thời cho phép `h1` trên mobile dùng `text-[15px] leading-[1.2] line-clamp-2` (hoặc nhãn tiêu đề gọn chuẩn cho màn `< 400px`) để **100% tiêu đề trang đọc trọn vẹn không bao giờ có dấu `...`**.
    2. Trong Drawer Menu Trái: Bổ sung `overflow-y-auto overscroll-contain pb-4` rõ ràng cùng lớp `scroll-shadow` ở mép trên thanh tài khoản đáy để người dùng thấy ngay nhóm *Quản trị* phía dưới.

---

#### C03. Tổng Quan Kinh Doanh (`/dashboard` — Cả Góc Nhìn `admin` Toàn Chuỗi & `manager` `ql_phoxom`, trên `375×812` & `360×800`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C03_dashboard_375_full.png`, `C03c_dashboard_360_atf.png`, `C18a_manager_dashboard_settled_375_full.png` & đo DOM):**
  1. **LỖI TRÀN NGANG (`overflowCulprits` đo thực tế):** Thanh chọn kỳ `PeriodPicker` (`Hôm nay | 7 ngày | 30 ngày | Tháng này | Tùy chọn` trong `components/ui/segmented.tsx`) có `width = 374px` đặt tại `left = 14px` → vươn tới **`right = 388px` (tràn quá mép phải màn `375px` tới `+13px`, và trên màn `360px` tràn tới `+28px` làm chữ `"Tùy chọn"` bị chém đứt đôi ở rìa màn hình!)**.
  2. **LỖI ĐÈ CHỮ TRỤC X BIỂU ĐỒ RECHARTS (`C03_dashboard_375_full`):** Trong biểu đồ cột *"Doanh thu & Lãi gộp theo chi nhánh"*, 5 nhãn tên cơ sở nằm ngang dưới trục X không đủ chỗ trên bề rộng `315px` nên **dính liền sát rạt không còn khoảng cách**: **`"Phố XốmTrần Duy Hưng"`** và **`"Cầu GiấyMinh Khai"`** chạm sát chữ vào nhau!
  3. **Nút hành động kép trùng lặp ở góc nhìn Quản lý cơ sở (`C18a` — khối *"Vấn đề cần giải quyết ngay"*):** Mỗi mặt hàng sắp đứt hàng hiển thị **2 nút CTA xếp chồng 2 dòng ngay dưới nhau** (`[Nhập / Điều chuyển ngay →]` viền đỏ ở trên + `[📦 Nhập hàng ngay →]` nền xanh nhạt ở dưới), làm mỗi dòng cảnh báo cao gấp đôi cần thiết.
  4. Điểm tốt cần giữ phát huy: Lưới 4 thẻ KPI `2×2` sáng sủa, khối *Dòng tiền vận hành thực tế* và các thẻ *Hiệu suất từng cơ sở* (`BranchCards`) xếp dọc rất rõ ràng.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/ui/segmented.tsx`, `apps/web/src/components/shared/period.tsx`, `apps/web/src/components/shared/store-pills.tsx`, `apps/web/src/components/charts/branch-comparison-chart.tsx` (hoặc `paired-bars.tsx`), `apps/web/src/components/dashboard/issue-columns.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Sửa `Segmented` (`PeriodPicker`) thành thanh cuộn ngang mượt trong khung `max-w-full overflow-x-auto scrollbar-none` với `whitespace-nowrap shrink-0` và lớp mờ `fade-right` tinh tế — chấm dứt hoàn toàn lỗi tràn `+13px` / `+28px` trên toàn bộ 6 trang dùng `PeriodPicker`!
    2. Dưới `< 640px`, chuyển biểu đồ *"Doanh thu & Lãi gộp theo chi nhánh"* sang **Biểu đồ Thanh Ngang Cặp (`Horizontal Paired Bars`)** để tên đầy đủ của cả 5 cơ sở (`Cơ sở Phố Xốm`, `Cơ sở Trần Duy Hưng`, `Cơ sở Huỳnh Thúc Kháng`...) và con số doanh thu / lãi gộp hiển thị thoáng, sang, không bao giờ đè chữ!
    3. Gộp hoặc xếp ngang gọn 2 nút hành động trong `issue-columns.tsx` (`[Nhập hàng →]` chính + link phụ `[Điều chuyển]`) trên 1 hàng cao `38px`.

---

#### C04. Hỗ Trợ Quyết Định (`/decisions`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C04_decisions_375_full.png`, chiều cao `2.116px`):**
  - Bố cục các thẻ đề xuất quyết định cho chủ doanh nghiệp khá mạch lạc, không tràn ngang (`horizontalOverflowPx = 0`).
  - Tuy nhiên phần đầu trang có nhiều lớp tab/bộ lọc (`Đề xuất cần duyệt | Chính sách đã ban hành | Kết quả thực thi` + bộ lọc loại đề xuất + cơ sở) xếp nhiều tầng chiếm hơn `260px`, và trên từng thẻ đề xuất các nút `Duyệt & Ban hành` / `Xem dẫn chứng` / `Bỏ qua` cần đảm bảo chiều cao chạm chuẩn `40px–44px` và nhóm thành 1 hàng nút chính-phụ rõ ràng cho thao tác 1 ngón cái.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/decisions/decisions-view.tsx`, `apps/web/src/components/decisions/decision-list.tsx`, `apps/web/src/components/decisions/policy-card.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Chuyển các chip lọc loại quyết định & cơ sở sang dải cuộn ngang 1 dòng gọn; chuẩn hóa chân mỗi thẻ quyết định với nút chính `[✓ Duyệt đề xuất]` (`flex-1 h-10`) + nút `[📊 Dẫn chứng]` (`h-10`) dễ bấm nhanh trên điện thoại.

---

#### C05. Quản Lý Đơn Hàng Trực Tuyến Tại Chi Nhánh (`/orders` — Cả `admin` `4.996px` & `manager` `ql_phoxom` `4.174px`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C05_orders_375_full.png` & `C18b_manager_orders_settled_375_full.png`):**
  1. **LỖI P0 — Tràn số tiền VND ra ngoài khung thẻ KPI (`C05` & `C18b`):**
     - Với tài khoản `admin` (`C05`), trong lưới KPI `2×2`, con số 10 chữ số **`"2.759.559.750 ₫"`** (`text-2xl`) ở thẻ trái dưới **tràn thẳng qua vách ngăn thẻ sang đè sát chữ `"25 trừ kho · 0"`** của thẻ phải dưới!
     - Với tài khoản `manager` (`C18b`), con số 9 chữ số **`"313.599.820"`** làm ký hiệu **`"₫"` bị rớt lẻ loi xuống một dòng riêng bên dưới**!
  2. **7 nút lọc trạng thái vỡ thành 5 hàng lởm chởm (`cao ~230px`)** và ô tìm kiếm bị cắt chữ placeholder giữa từ (`"...tên khách hoặc số đi"`).
  3. **Bức tường 17 thẻ đơn hàng dài hơn `2.600px` chôn vùi khu vực đóng gói:** Giống Admin Shop `B02`, khung *"Chọn một đơn hàng để xem chi tiết & đóng gói"* nằm ở tận **`y = 3.950px–4.800px`** dưới đáy trang! Nhân viên chi nhánh cầm điện thoại chạm chọn đơn đầu tiên không thấy khung kiểm món và bấm xác nhận đóng gói đâu.
- **Giải pháp thiết kế tối ưu đề xuất (bảo toàn Split-Pane Desktop `lg:`):**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/orders/branch-orders-workspace.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. **KPI tiền tệ không bao giờ tràn hoặc rớt chữ `₫`:** Dùng cỡ chữ thích ứng `text-[clamp(1.05rem,4.4vw,1.35rem)] tabular-nums whitespace-nowrap` (hoặc cho thẻ Doanh thu rộng `col-span-2` trên màn `< 390px`) kèm `nbsp` (`313.599.820\u00A0₫`).
    2. **Gom 7 bộ lọc trạng thái** thành **1 thanh Pill cuộn ngang (`overflow-x-auto scrollbar-none py-1`)**, giảm chiều cao vùng lọc từ `230px` xuống còn **`42px`**! Rút gọn placeholder tìm kiếm thành `"Tìm mã đơn (ONL-...), tên hoặc SĐT…"`.
    3. **Chuyển cảnh `Master → Full-Screen Branch Packing Sheet` trên `< 768px`:** Chạm vào đơn hàng mở ngay màn hình chi tiết đóng gói toàn màn hình có nút `← Danh sách đơn (17)`, nút gọi khách `📞`, danh sách món soạn kho và **thanh nút đóng gói cố định dưới đáy màn hình (`Sticky Packing CTA`)**.

---

#### C06. Sản Phẩm & Tồn Kho (`/products`, chiều cao `7.289px`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C06_products_settled_375_full.png`):**
  - Điểm rất tốt: `products-table.tsx` đã có chế độ thẻ Mobile (`md:hidden`) hiển thị đầy đủ Giá nhập, Giá bán, Biên lãi, tồn kho từng cơ sở (`PX`, `TDH`, `HTK`, `CG`, `MK`) và tồn Kho tổng mà không bị tràn bảng ngang!
  - **3 lỗi bố cục Mobile cần xử lý:**
    1. Thanh tìm kiếm đầu trang bị nút `[⋯]` và nút `[+ Thêm]` chèn ép chỉ còn rộng `~185px`, cắt cụt placeholder thành **`"Tìm tên hoặc mã h"`**!
    2. Ô tích chọn hàng loạt (`checkbox` `16×16px`) nằm sát mép trái ảnh thu nhỏ có diện tích chạm quá bé, rất khó bấm chính xác bằng ngón cái.
    3. Mỗi thẻ sản phẩm cao `~320px` (20 sản phẩm kéo dài `7.289px`), nút `[+ Nhập hàng]` ở góc dưới thẻ chỉ cao `~28px` (`< 44px`).
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/products/products-view.tsx`, `apps/web/src/components/products/products-table.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Tách ô tìm kiếm ra **1 hàng riêng toàn chiều ngang (`w-full`)** để hiển thị trọn vẹn `"Tìm tên sản phẩm hoặc mã SKU…"`, đưa `[Bộ lọc cơ sở / Nhóm hàng]` + `[⋯]` + `[+ Thêm]` xuống hàng công cụ gọn bên dưới; nâng chiều cao nút `[+ Nhập hàng]` và vùng chạm checkbox lên tối thiểu `38px–40px` (hit-area `44px`), thu gọn khoảng đệm trong thẻ để giảm ~20% chiều dài cuộn.

---

#### C07. Nhập Hàng & Chi Phí (`/purchasing`, chiều cao `2.724px`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C07_purchasing_375_full.png` & đo DOM `settled-metrics.json`):**
  1. **LỖI TRÀN NGANG NGHIÊM TRỌNG (`excessPx: +96px`):** Thẻ `<select data-testid="pur-location-filter">` (`"Toàn hệ thống (7 kho & cơ sở)..."`) không khóa `max-w-full min-w-0` nên phình rộng **`444px` (`right = 471px` trên màn `375px`)**!
  2. Khối `PeriodPicker` trên `/purchasing` bị gãy chữ `"Tùy chọn"` rớt lẻ loi xuống dòng thứ 2 trong hộp xám lớn.
  3. Thanh chuyển tab chính `[Phiếu nhập kho & Thanh toán | Số phiếu chi tiền]` bị **cắt cụt chữ ở mép phải thành `"Số phiếu chi tiề"`**!
  4. Phần danh sách phiếu nhập `PNM-...` bên dưới đã được thiết kế dạng thẻ Mobile sạch sẽ, dễ đọc.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/purchasing/purchasing-view.tsx`, `apps/web/src/components/purchasing/purchasing-orders-tab.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Khóa `w-full max-w-full min-w-0 truncate` cho `#pur-location-filter`; dùng chung `PeriodPicker` cuộn ngang 1 dòng mượt; chuyển cặp tab `[Phiếu nhập & Thanh toán] | [Sổ phiếu chi]` sang `grid-cols-2` cân đối hoặc `overflow-x-auto` có đệm phải để không bao giờ mất chữ `"n"` cuối!

---

#### C08. Đơn Bán & Nhập Liệu (`/sales`, chiều cao `4.946px`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C08_sales_375_full.png`):**
  1. **LỖI NHẬN DIỆN NGHIỆP VỤ TRÊN THẺ ĐƠN MOBILE — Cắt cụt mất phần đuôi định danh của Mã Đơn Hàng:** Trên mỗi thẻ đơn hàng, mã đơn nằm chung hàng hẹp với huy hiệu `"Cửa hàng trực tuyến"` / `"Đơn bán mới tại quầy"`, khiến mã đơn bị `truncate` ở phần đuôi thành **`"ONL-261229-85..."`**, **`"ONL-261229-73..."`**, **`"HDB-20261226-..."`**! Vì mọi đơn trong cùng ngày đều có chung tiền tố `ONL-261229-` hoặc `HDB-20261226-`, việc cắt mất 4–6 ký tự cuối làm nhân viên nhìn danh sách thấy các mã đơn gần như giống hệt nhau!
  2. **Phải cuộn qua `~1.650px` đầu trang mới thấy đơn hàng đầu tiên:** Khối giới thiệu + 4 thẻ KPI xếp dọc 1 cột + **khung bộ lọc 7 trường mở sẵn hoàn toàn** (`Tìm mã đơn`, `Nguồn đơn`, `Chi nhánh`, `Từ ngày`, `Đến ngày`, `Sắp xếp`, `Kênh bán`, `Áp dụng`) chiếm hơn 2 màn hình điện thoại liên tiếp!
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/sales/sales-view.tsx`, `apps/web/src/components/sales/sales-orders-panel.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):**
    1. Chuyển 4 thẻ KPI đầu trang sang lưới **`grid-cols-2`** gọn (thẻ *Doanh thu ghi nhận* 10 chữ số `2.811.089.590 ₫` đặt `col-span-2` hoặc cỡ chữ thích ứng).
    2. **Thu gọn 7 trường lọc nâng cao vào ngăn đóng/mở `[⚙️ Bộ lọc nâng cao (đang bật N)]`** dưới `< 768px`, mặc định chỉ hiện `[🔍 Ô tìm nhanh mã đơn / tên SP]` + `[⚙️ Lọc]`, giúp **danh sách đơn bán xuất hiện ngay ở màn hình đầu tiên!**
    3. Trên thẻ đơn hàng mobile: Hiển thị **trọn vẹn 100% mã đơn hàng (`font-mono text-[13px] break-all` không `truncate`)** trên dòng đầu, đưa badge nguồn đơn xuống dòng phụ gọn bên dưới.

---

#### C09. Phân Tích Doanh Thu (`/analytics`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C09_analytics_settled_375_full.png`, chiều cao `1.944px`):**
  1. `PeriodPicker` tràn biên phải `+13px` (`388px > 375px`); dải `StorePills` cắt ngang chữ `"Huỳn"` ở rìa phải.
  2. **LỖI ĐÈ CHỮ BIỂU ĐỒ CẦU LỢI NHUẬN (`profit-bridge-chart.tsx` — *"Lãi gộp kinh doanh hàng hóa"*):**
     - Trên đỉnh cột, hai con số `"422,6 tr"` và `"333,6 tr"` dính sát nhau chỉ cách ~1px.
     - Dưới trục X, 5 nhãn cột dọc đè chồng chữ lên nhau không thể đọc được: **`"Doanh thu bán hàng"` | `"Hàng trả & giảm trừ"` | `"Doanh thu thuầnGiá vốn hàng bán"` (chữ `"n"` và `"G"` đè chồng lên nhau!) | `"Lãi gộp"`**.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/analytics/analytics-view.tsx`, `apps/web/src/components/charts/profit-bridge-chart.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Dưới `< 640px`, chuyển biểu đồ *"Lãi gộp kinh doanh hàng hóa"* sang dạng **Thanh Cầu Lợi Nhuận Ngang 5 Dòng (`Horizontal Waterfall / Bridge Rows`)** hiển thị rõ từng dòng `Tên chỉ tiêu bên trái — Thanh tỷ lệ ở giữa — Giá trị VND/tr bên phải`, tuyệt đối không còn hiện tượng chồng chữ trục X!

---

#### C10. Dự Báo Nhu Cầu (`/forecasting`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C10_forecasting_settled_375_full.png`, chiều cao `2.612px`):**
  - Bộ chọn phạm vi 3 tầng đầu trang, 4 thẻ KPI dự báo `2×2` và biểu đồ đường *"Doanh thu · Toàn hệ thống"* hiển thị rõ ràng, dễ hiểu.
  - **LỖI VỠ BỐ CỤC Ở KHỐI *"Dự báo giữa 6 cơ sở"* (`branch-forecast-chart.tsx` / `level-columns.tsx`):**
    - Component chia cứng 5 cột dọc trên bề ngang `~315px` (mỗi cột chỉ rộng `~56px`), khiến nhãn số tiền (`28,3 tr`, `20,3 tr`, `18,2 tr`, `17,5 tr`) thò ra ngoài thân cột chèn sát nhau và tên `"Huỳnh / Thúc / Kháng"` gãy làm 3 dòng hẹp.
    - Tệ hơn, mục thứ 6 (**`"Kênh Trực tuyến & Giao hàng"`**) bị **rớt lẻ loi xuống hàng thứ 2 ở góc trái với bề ngang chỉ `48px`**, bẻ chữ thành **5 dòng dọc nhỏ xíu (`Kênh / Trực / tuyến & / Giao / hàng`)** bên cạnh khoảng trắng trống trải chiếm 80% chiều ngang!
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/forecasting/branch-forecast-chart.tsx`, `apps/web/src/components/charts/level-columns.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Dưới `< 640px`, hiển thị *"Dự báo giữa 6 cơ sở"* theo **Lưới `grid-cols-2` hoặc Danh sách Thanh So Sánh Ngang 6 Cơ Sở** (mỗi cơ sở có đủ không gian cho Tên cơ sở 1 dòng + Cặp thanh `7 ngày qua` vs `Dự báo 7 ngày tới` + `% tăng/giảm` + nút `→`), cân đối hoàn hảo cho cả 6 điểm bán!

---

#### C11. Cố Vấn Kinh Doanh (`/advisor`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C11_advisor_settled_375_full.png`, chiều cao `2.247px`):**
  - Đây là một trong những màn hình có bố cục biểu đồ Mobile tốt nhất hiện tại của Retail: Đồng hồ điểm sức khỏe `75 Ổn định`, biểu đồ Donut `653 mặt hàng` và biểu đồ thanh ngang *"Doanh thu & Lãi gộp theo nhóm hàng chủ lực"* đều hiển thị cực kỳ thoáng, rõ chữ, không đè nhau!
  - Chỉ còn **2 lỗi nhỏ ở thanh lọc đầu trang**: `PeriodPicker` (`Hôm nay | 7 ngày | 30 ngày | 90 ngày | Tùy chọn`) tràn biên phải `+13px`, và dải `StorePills` cắt chữ `"Huỳn"` ở rìa phải chưa có hiệu ứng mờ báo cuộn.
- **File cần sửa ở Chặng 2:** Tự động được khắc phục đồng bộ khi nâng cấp `apps/web/src/components/ui/segmented.tsx` và `apps/web/src/components/shared/store-pills.tsx`.

---

#### C12. Báo Cáo & Xuất Tệp (`/reports`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C12_reports_settled_375_full.png`, chiều cao `1.628px`):**
  1. `PeriodPicker` tràn biên phải `+13px`.
  2. Dải `PillTabs` (`Tổng hợp điều hành | So sánh chi nhánh | [tab thứ 3 bị chém cụt sát mép phải]`) chỉ lộ một mẩu xám nhỏ của tab thứ 3, người dùng khó nhận ra còn tab phía sau để vuốt.
  3. **LỖI ĐÈ CHỮ BIỂU ĐỒ RECHARTS (`branch-comparison-chart.tsx` — *"Doanh thu & Lãi gộp 5 cơ sở"*):**
     - Dưới trục X, tên các cơ sở đè dính liền vào nhau: **`"Trần Duy HưngCầu Giấy"`** và **`"Minh KhaiPhố Xốm"`** (chữ `"i"` và `"P"` chồng lên nhau!).
     - Trong lòng biểu đồ, các nhãn đậm phần trăm biên lãi (`21,2%`, `20,2%`, `21,2%`, `21,6%`, `21,4%`) bị tràn sang đè thẳng lên thân cột doanh thu màu xanh dương bên trái!
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/reports/reports-view.tsx`, `apps/web/src/components/charts/branch-comparison-chart.tsx`, `apps/web/src/components/ui/pill-tabs.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Thêm `overflow-x-auto scrollbar-none` kèm scroll-fade mask cho `PillTabs`; chuyển `branch-comparison-chart.tsx` dưới `< 640px` sang bố cục **Thanh Ngang Cặp Theo Cơ Sở** hiển thị tách bạch Doanh thu thuần, Lãi gộp và `% biên lãi` sắc nét như bản in báo cáo quản trị.

---

#### C13. Trao Đổi Nội Bộ & Chính Sách (`/messages` — Danh Sách Chat, Luồng Hội Thoại & Tab Chính Sách)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C13a..C13c`):**
  - Điểm tốt: Danh sách phòng chat (`C13a`) đã chuyển sang màn hình hội thoại riêng có nút `← Cơ sở Minh Khai` (`C13b`) rất chuẩn hướng Mobile.
  - **Điểm nghẽn không gian khi mở bàn phím ảo (`C13b`):** Ngay cả khi người dùng đã bấm đi sâu vào bên trong một luồng chat cụ thể, khối chuyển tab lớn **`[💬 Nhắn tin] [📢 Chính sách]`** cao tới **`76px`** vẫn án ngữ phía trên khung chat! Cộng với `AppShell` header (`56px`) + Header phòng chat (`64px`) + Thanh soạn tin nhắn (`68px`) = **`264px` chrome tĩnh**; khi bàn phím điện thoại (`~300px`) bật lên, vùng đọc tin nhắn thực tế chỉ còn hơn `200px`.
  - Ở tab **Chính sách** (`C13c`, cao `4.192px`): Dải chip lọc (`Tất cả 6 | Chưa xác nhận 6 | Chính sách...`) bị cắt ngang ở mép phải không có gợi ý cuộn; các thẻ chỉ thị chính sách (`DirectiveCard`) hiển thị nội dung tốt và rõ ràng.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/messaging/messages-view.tsx`, `apps/web/src/components/messaging/chat/chat-room.tsx`, `apps/web/src/components/messaging/policies/policy-feed.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Khi đang mở một luồng hội thoại chi tiết trên mobile (`activeConversationId` khác rỗng ở tab `chat`), **tự động ẩn khối chuyển tab `[Nhắn tin | Chính sách]` (`hidden md:grid`)** để trả lại ngay `76px` chiều cao cho khung tin nhắn (chỉ khi bấm nút `←` quay về danh sách phòng chat mới hiện lại thanh chuyển tab!).

---

#### C14. Trợ Lý Phân Tích AI (`/assistant`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C14a_assistant_375_atf.png` & `C14b_assistant_375_full.png`):**
  - **Lỗi đè nội dung ở đáy màn hình:** Khung nhập câu hỏi nổi cố định ở đáy (`"Nhập câu hỏi của bạn"`) **đè chồng lên phần dưới của thẻ câu hỏi gợi ý thứ 4 (*"Dự báo nhu cầu"*)** trên màn hình chào mừng vì vùng cuộn `welcome.tsx` / `chat-area.tsx` chưa chừa đủ `padding-bottom` tương ứng chiều cao khung nhập + `safe-area-inset-bottom`.
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/assistant/assistant-view.tsx`, `apps/web/src/components/assistant/chat-area.tsx`, `apps/web/src/components/assistant/question-box.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Chuyển bố cục khung ngoài sang `flex flex-col h-[calc(100dvh-56px)]` (khung tin nhắn `flex-1 overflow-y-auto pb-6`, thanh `QuestionBox` nằm gọn ở đáy luồng flex có `pb-[calc(12px+env(safe-area-inset-bottom))]`) — đảm bảo không bao giờ đè lên thẻ gợi ý hay dòng trả lời cuối cùng của AI và tương thích mượt khi bật bàn phím ảo.

---

#### C15. Chi Nhánh & Cửa Hàng (`/organization`, chiều cao `3.596px`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C15_organization_settled_375_full.png`):**
  - `PeriodPicker` đầu trang tràn biên phải `+13px`.
  - Các thẻ cơ sở (`PlaceCard`) trình bày thông tin Quản lý, Doanh thu, Tồn kho, Việc cần quyết định và 3 nút hành động (`Xem quyết định cơ sở →`, `Gửi chính sách`, `Nhắn tin`) gọn đẹp trên mobile.
  - Tuy nhiên thẻ *"Kênh Trực tuyến & Giao hàng"* hiển thị dòng mã định danh thô không dấu **`KENH TRUC TUYEN GIAO HANG`** kém tinh tế so với mã chuẩn `HN01..HN05`, và nút icon cây bút chì `✏️` sửa cơ sở ở góc phải trên mỗi thẻ chỉ rộng **`28×28px`** (`< 44px`).
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/organization/network-view.tsx`, `apps/web/src/components/organization/place-card.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Mở rộng vùng chạm nút sửa `✏️` lên `40×40px` (hit-area `44×44px`); hiển thị nhãn mã điểm bán thân thiện cho kênh trực tuyến (ví dụ `ONLINE` / `Kênh Trực Tuyến`) trên UI mà không đổi mã kỹ thuật ở payload API.

---

#### C16. Tài Khoản & Phân Quyền (`/settings`, chiều cao `2.508px`) & C17. Hồ Sơ Cá Nhân (`/account`)
- **Hiện trạng trên điện thoại (quan sát từ ảnh `C16_settings_settled_375_full.png` & `C17`):**
  - Tiêu đề Header `AppShell` bị cắt cụt thành **`"Tài khoản & Phân quy..."`**.
  - Điểm tốt: `accounts-panel.tsx` đã có giao diện danh sách thẻ tài khoản Mobile (`md:hidden`) không bị tràn bảng ngang.
  - Tuy nhiên trên từng dòng tài khoản mobile, tên hiển thị dài bị cắt cụt (`"Kiểm thử viên Xem báo cá..."`) dù bên dưới còn khoảng trống, và nút **`[Sửa]`** ở góc phải chỉ cao `32px` (`< 44px`).
- **Giải pháp thiết kế tối ưu đề xuất:**
  - **File cần sửa ở Chặng 2:** `apps/web/src/components/settings/settings-view.tsx`, `apps/web/src/components/settings/accounts-panel.tsx`.
  - **Thiết kế lại cụ thể (`< 768px`):** Cho phép tên hiển thị tài khoản xuống tối đa 2 dòng (`line-clamp-2`) trước khi cắt, nâng chiều cao nút `[Sửa]` lên `38px` (`min-w-[56px]`, hit-area `44px`), và đồng bộ tiêu đề Header đầy đủ từ mục `C02`.

---

## PHẦN 3 — DANH SÁCH CHECKLIST PHÊ DUYỆT CHO CHẶNG 2 (CHỜ NGƯỜI DÙNG DUYỆT TRƯỚC KHI SỬA CODE)

> **Cam kết triển khai Chặng 2:** Toàn bộ các hạng mục dưới đây sẽ được thi công cô lập nghiêm ngặt cho khung hình Mobile (`< 768px`), **giữ nguyên 100% giao diện Máy tính (`md:` / `lg:` / `xl:`)**, đi kèm kiểm thử `lint`, `typecheck`, `build` và chụp Playwright đối chứng trước/sau trên cả Mobile (`375×812`, `360×800`) lẫn Desktop (`1440×900`).

### Hạng mục Ưu tiên P0 — Sửa Ngay Các Điểm Nghẽn Chuyển Đổi, Thanh Toán & Thao Tác Kho Trên Điện Thoại
- [x] **P0.1 (`Shop` — Header Thông Minh & Lối Tắt Nhanh):** Thu gọn Header Mobile từ `196px` xuống `~104px` ở đầu trang và **tự động thu gọn còn `52px`** khi cuộn xuống (`scrollY > 120px`); sửa dứt điểm lỗi cụt tên thương hiệu `"Cửa Hàng Trực T..."`, cụt tên `"Cơ sở Phố ..."` trên màn `360px` và cụt chữ ô tìm kiếm; sửa lỗi 2 nút đóng `×` của `Mobile Menu Drawer`; bổ sung thanh lối tắt cuộn ngang **`Khuyến mãi · Kho Voucher · Bộ Combo · Đơn hàng · Hỗ trợ`** và chống chồng lấn thanh danh mục trên iPad (`768×1024`, `820×1180`).
- [x] **P0.2 (`Shop` — Thẻ Sản Phẩm 2 Cột Native App & Hero Gọn Lộ Hàng Ngay Màn Đầu):** Thu gọn `ProductCard` trên mobile từ `~346px` xuống `~252px` với **1 hàng nút hành động tinh tế** (`[⚡ Mua ngay]` + `[🛒+]`); thu gọn Hero Banner Tết trên `/` (`550px → ~215px`, không rớt chữ lẻ `"2027"` / `"Vầy"`) và Hero trên `/vouchers`, `/combos`, `/sale`, `/support` để lộ ngay sản phẩm/voucher ngay khi mở trang; tắt hiệu ứng bay nghiêng 3D `1.4s` của `RevealGrid` trên mobile thành chuyển động dọc mượt `<= 210ms`.
- [x] **P0.3 (`Shop` — Điều Phối Đáy Màn Hình & 3 Thanh `Sticky Conversion Bar` Thật Sự):** Bổ sung thanh chốt đơn cố định đáy (`fixed bottom-0` + `safe-area`) cho **`/products/[slug]`** (`pdp-mobile-sticky-bar`: Giỏ hàng + Yêu thích + `Thêm vào giỏ` + `Mua ngay`), **`/cart`** (`cart-mobile-sticky-bar`: Chọn Voucher + Chọn tất cả + Tổng tiền + `Mua hàng`, mặc định thu gọn thông số món hàng) và **`/checkout`** (`checkout-mobile-sticky-bar`: Tổng thanh toán + `Đặt hàng`, chuyển 7 khung giờ dọc thành lưới 2 cột gọn & khử khối khung giờ trùng lặp); ẩn hoàn toàn nút nổi `Trợ lý AI` trên `/login`, `/register`, `/cart`, `/checkout`, `/orders/[orderId]` và `/support`; thu gọn `Trợ lý AI` trên trang duyệt hàng thành huy hiệu ngọc lục bảo `46×46px` & mở khung chat `85dvh` Bottom-Sheet.
- [x] **P0.4 (`Shop` — Chi Tiết Đơn Hàng, Tiến Độ Ngang 5 Chặng Chuẩn Shopee, Phiếu Đánh Giá & Sửa Lỗi UTF-8 MB Bank):** Sửa triệt để lỗi vỡ chữ **`"NgĂ¢n hĂ ng TMCP QuĂ¢n Ä á»™i (MB)"`** → **`"Ngân hàng TMCP Quân Đội (MB)"`** ở cả Backend (`_normalize_bank_name_vi` kèm `pytest` đối chứng `CP1258`/`CP1252`/`Latin-1`), `scripts/run-with-env.py` (`encoding="utf-8"`), `Shop` và `Admin Shop`; thiết kế **Thanh tiến độ vận chuyển ngang 5 chặng chuẩn Shopee** (`grid-cols-5`) kèm nút lớn `✓ Đã nhận được hàng`; thu gọn khối `VietQR` sau khi đơn đã thanh toán; chặn `PaymentSuccessModal` tự bật lại ở đơn đang giao; làm lại `OrderServiceReviewModal` dạng Bottom-Sheet có nút `Gửi đánh giá` ghim đáy; chống gãy dòng vé 3D `HolographicVoucherTicket` trên màn `360px`.
- [x] **P0.5 (`Admin Shop` & `Retail` — Chuyển Cảnh `Master → Full-Screen Detail` Cho Kho Đóng Gói & CSKH Gọi 1 Chạm):** Trên Mobile & iPad (`< 1024px` / `< 1280px`), chuyển `Admin Shop Orders`, `Retail /orders`, `Admin Shop CSKH` và `Shop /support` sang mô hình chạm mở **Màn Chi Tiết Toàn Chiều Ngang có nút `← Quay lại`**; tối ưu Ma trận Đóng Gói 3 Bước không cắt chữ trên màn `360px` và ghim **Dải Gọi Nhanh 1 Chạm `📞 Gọi ngay` (`tel:`) + `💬 Zalo` + `Chép SĐT`** ngay đỉnh khung chat CSKH của Admin!

### Hạng mục Ưu tiên P1 — Chuẩn Hóa Bảng Dữ Liệu Rộng, Thanh Lọc Tràn Ngang & Biểu Đồ Recharts Trên Mobile
- [x] **P1.1 (`Admin Shop` — `Mobile Executive Cards` Cho Bảng Rộng `> 1.100px`):** Bổ sung chế độ thẻ tóm tắt Mobile (`md:hidden`, giữ nguyên `hidden md:block` trên Tablet/PC) cho phân hệ `Sản phẩm & Danh mục` và `Khách hàng & Lịch sử đơn` (chấm dứt lỗi ép tên khách dọc từng chữ), bổ sung thanh chuyển `[Soạn thảo nội dung | Xem trước giao diện]` cho `CMS` dưới `1280px`, tối ưu Modal Tạo Voucher dạng Bottom-Sheet ghim đáy và bổ sung Thanh Chip Tác Vụ Nóng có `CountBadge` đỏ trực tiếp.
- [x] **P1.2 (`Retail` — Sửa Dứt Điểm Tràn Ngang `PeriodPicker`, Bộ Lọc & Số Tiền KPI):** Sửa dứt điểm lỗi tràn biên phải của `Segmented` / `PeriodPicker` trên toàn bộ các trang Retail (`horizontalOverflowPx = 0`); khóa `max-w-full` cho `<select>` lọc kho trên `/purchasing`; hiển thị trọn vẹn 10 chữ số số tiền `"2.759.559.750 ₫"` không cắt dấu `...` và không tràn khung trên thẻ KPI `/orders`; sửa lỗi cụt tiêu đề `h1` trên Header `AppShell` cho cả Mobile (`360px`) lẫn iPad (`768px`).
- [x] **P1.3 (`Retail` — Biểu Đồ Recharts Thích Ứng Màn Điện Thoại Không Đè Chữ Trục X):** Bổ sung chế độ **Thanh Tiến Độ Cặp Ngang (`sm:hidden`, giữ nguyên `hidden sm:block` Recharts trên Tablet/Desktop)** không đè chữ trục X dưới `< 640px` cho `BranchComparisonChart` (`/dashboard`, `/analytics`, `/reports`), `ProfitBridgeChart` (`/analytics`) và `BranchForecastChart` (`/forecasting`, đồng thời cân đối lưới 6 điểm bán `sm:grid-cols-3 xl:grid-cols-6` trên iPad).

### Hạng mục Ưu tiên P2 — Tinh Chỉnh Thao Tác Ngón Cái, Mật Độ Cuộn & Tốc Độ Tải Mạng Mobile
- [x] **P2.1 (`Retail` & Toàn Hệ Thống — Tối Ưu Danh Sách Dài, Chống Tự Phóng To `16px` iOS & Không Gian Bàn Phím Ảo):** Hiển thị trọn vẹn 100% mã đơn hàng `ONL-...` và thu gọn bộ lọc vào ngăn đóng/mở trên `/sales`; tách riêng hàng ô tìm kiếm full-width trên `/products` và `/orders`; ẩn khối chuyển tab `[Nhắn tin | Chính sách]` khi đang ở trong luồng chat `/messages` trên mobile; nâng cấp **100% các ô `<input>`, `<select>`, `<textarea>` hiển thị trên điện thoại đạt `font-size >= 16px` (`text-base sm:text-sm` / `sm:text-xs`, `sub16 = 0`)** để chống Safari iPhone tự phóng to giật khung hình; mở rộng vùng chạm nút sửa `✏️` trên `/organization` lên `40×40px` và chuẩn hóa nhãn `"Kênh bán trực tuyến"`.
- [x] **P2.2 (`Shop` — Tối Ưu Thác Tải Mạng Mobile Trang Chủ):** Hiển thị tức thì ảnh poster Banner Tết trên mobile và trì hoãn tải luồng video `.mp4` `850ms` sau khi khung giao diện chính và danh sách sản phẩm đầu trang đã sẵn sàng.

---

## PHẦN 4 — KẾT QUẢ NGHIỆM THU TRIỂN KHAI CHẶNG 2 (`2026-12-29`)

### 1. Ma trận Kiểm chứng Tự động & Thị giác Trực tiếp qua Playwright (`169` ảnh đối chứng)

| Khung hình kiểm chứng | Bề rộng × Chiều cao | Thiết bị đại diện | Số trạng thái chụp & đo DOM | `horizontalOverflowPx > 0` | Ô nhập `< 16px` (`sub16Inputs`) | Va chạm phần tử `fixed` đáy | Lỗi vỡ dấu UTF-8 (`mojibake`) | Lỗi `pageerror` Runtime |
|---|---|---|---|---|---|---|---|---|
| **Mobile Narrow** | `360 × 800 px` (`DPR 2`) | Android phổ thông / khung hẹp nhất | `60` màn hình + drawer/modal | **`0`** | **`0`** | **`0`** | **`0`** | **`0`** |
| **Mobile Standard** | `390 × 844 px` (`DPR 2`) | iPhone 15 / 16 Pro | `26` màn hình | **`0`** | **`0`** | **`0`** | **`0`** | **`0`** |
| **iPad Portrait** | `768 × 1024 px` (`DPR 2`) | iPad Mini / iPad Gen 9–10 | `37` màn hình | **`0`** | Không áp dụng (`>= 640px`) | **`0`** | **`0`** | **`0`** |
| **iPad Air Portrait** | `820 × 1180 px` (`DPR 2`) | iPad Air / iPad Pro 11" | `14` màn hình | **`0`** | Không áp dụng (`>= 640px`) | **`0`** | **`0`** | **`0`** |
| **Desktop Chuẩn** | `1440 × 900 px` (`DPR 1`) | Máy tính / Laptop (`Zero Regression`) | `32` màn hình | **`0`** | Không áp dụng (`Desktop`) | **`0`** | **`0`** | **`0`** |
| **TỔNG CỘNG** | **5 chuẩn khung hình** | **Mobile · iPad · Desktop** | **`169` ảnh nghiệm thu** | **`0 / 169`** | **`0`** | **`0`** | **`0`** | **`0`** |

### 2. Kết quả Kiểm thử Kỹ thuật (Chạy sau lần sửa code cuối cùng)
- **`apps/storefront`**:
  - `npm.cmd run lint`: **PASS** (`0 errors`)
  - `npx.cmd tsc --noEmit`: **PASS** (`0 errors`)
  - `npm.cmd run test:unit`: **PASS** (`74 / 74` tests pass, `0` fail)
  - `npm.cmd run build`: **PASS** (`exit code 0`, toàn bộ `26` static/dynamic routes)
- **`apps/web` (Admin Shop & Retail)**:
  - `npm.cmd run lint`: **PASS** (`0 errors`)
  - `npx.cmd tsc --noEmit`: **PASS** (`0 errors`)
  - `npm.cmd run test:unit`: **PASS** (`152 / 152` tests pass, `0` fail)
  - `npm.cmd run build`: **PASS** (`exit code 0`, toàn bộ `48` static/PPR/dynamic routes)
- **`services/api` (Backend Python/FastAPI)**:
  - `pytest tests/commerce/test_vietqr_emvco_and_sepay_webhook.py -q`: **PASS** (`4 / 4` tests pass, bao gồm unit test chống lỗi vỡ bảng mã `CP1258`/`CP1252`/`Latin-1` cho `_normalize_bank_name_vi`).

### 3. Xác nhận Dọn sạch 100% Ảnh Chụp Tạm
- Đã xóa triệt để toàn bộ thư mục tạm `tmp/mobile-viewport-verify/`, `tmp/mobile-viewport-audit/` và `.playwright-cli/`.
- Kiểm chứng trực tiếp bằng PowerShell & `git status`:
  - `Test-Path tmp/mobile-viewport-verify` = **`False`**
  - `Test-Path tmp/mobile-viewport-audit` = **`False`**
  - Số lượng file ảnh chụp tạm còn sót lại trong `tmp/` = **`0` file**.
