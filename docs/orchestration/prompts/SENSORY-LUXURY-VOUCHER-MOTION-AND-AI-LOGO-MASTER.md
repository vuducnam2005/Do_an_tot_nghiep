# SIÊU PROMPT TỔNG LỰC ĐẠI TIỆC THỊ GIÁC & CHUYỂN ĐỘNG ĐA GIÁC QUAN
## SÂN KHẤU VOUCHER HOLOGRAPHIC LẤP LÁNH · LOGO NGỌC AI ĐA CHIỀU SỐNG ĐỘNG · VIDEO/CANVAS ÁNH SÁNG ĐỘNG & 8 KHU VỰC VI TƯƠNG TÁC ĐẲNG CẤP FLAGSHIP

> **Mã gói duy nhất:** `SENSORY-LUXURY-VOUCHER-MOTION-AND-AI-LOGO-MASTER`
> **Đích bàn giao:** Cục bộ (`http://127.0.0.1:3000`, `http://127.0.0.1:8000`) & Máy chủ chạy thật **`https://shop.ducnamdev.site`** + **`https://retail.ducnamdev.site`** (`server-pc`).
> **Kỷ luật hạ tầng & vận hành bắt buộc:**
> - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc đụng chạm tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` (`server-pc`).
> - **TUYỆT ĐỐI KHÔNG** `git push` / `git push --force`; kiểm tra `git status` trước khi sửa file; giữ nguyên 100% logic nghiệp vụ, bảo mật RBAC, luồng Lưu/Ẩn số lượng/Thanh toán Voucher, Giỏ hàng, VietQR/VNPay/SePay và dữ liệu PostgreSQL hiện có (**0 migration DB** cần thêm trong gói nâng cấp thị giác này).
> - **Tuân thủ tuyệt đối Content-Security-Policy (`apps/storefront/next.config.ts`):** `media-src 'self'` và `img-src 'self' data: blob: https://tiles.openfreemap.org`. Mọi video, ảnh động WebP, Canvas và SVG **bắt buộc** phục vụ nội bộ từ `/images/...`, `/videos/...`, `/brand/...` — **tuyệt đối không** nhúng link CDN ngoài gây lỗi chặn CSP.
> - **Giữ chuẩn mực hiển thị hàng hóa:** Khung ảnh sản phẩm `.product-media-stage` và mã QR `.qr-media-stage` **bắt buộc giữ nền trắng studio `#FFFFFF !important`** sắc nét ở cả chế độ Sáng và Tối để ảnh sản phẩm luôn trong trẻo, nổi bật, không bị ám màu nền. Không hiển thị bất kỳ từ khóa cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).

---

## 1. KHO TÀI NGUYÊN ĐỒ HỌA 3D & CHUYỂN ĐỘNG ĐÃ ĐƯỢC CHUẨN BỊ SẴN TRÊN Ổ ĐĨA (DÙNG NGAY!)

Trước khi code, hãy xác nhận và khai thác tối đa các tài nguyên đồ họa chất lượng cao đã được đặt sẵn đồng bộ trong cả `apps/storefront/public/` và `apps/web/public/`:

1. **Ngọc Trí Tuệ Nhân Tạo Đa Diện (`AI Lumina Crystal Core`):**
   - Storefront: `/images/brand/ai-lumina-orb.webp` (`512×512`) và `/images/brand/ai-lumina-orb-sm.webp` (`160×160`).
   - Web Admin / Retail AI: `/brand/ai-lumina-orb.webp` (`512×512`) và `/brand/ai-lumina-orb-sm.webp` (`160×160`).
2. **Sân Khấu Lụa Ngọc Lục Bảo & Vàng Kim Cho Khu Vực Voucher (`Aurora Silk & Golden Bokeh Stage`):**
   - Ảnh nền sân khấu độ phân giải cao (`1280×720`): `/images/banners/voucher-aurora-backdrop.webp` (có ở cả Storefront & Web).
   - Ảnh động đa khung hình lặp vô tận (`36-frame` seamless animated WebP loop): `/images/banners/voucher-aurora-motion.webp` (có ở cả Storefront & Web).
   - Video Hero có sẵn trên Storefront: `/videos/noel-hero-loop.mp4` (`apps/storefront/public/videos/noel-hero-loop.mp4`).
3. **Bộ 6 Icon Voucher 3D Studio (`320×320` WebP):**
   - `/images/voucher-icons/emerald-percent.webp`
   - `/images/voucher-icons/gold-cash.webp`
   - `/images/voucher-icons/flash-lightning.webp`
   - `/images/voucher-icons/fresh-basket.webp`
   - `/images/voucher-icons/vip-crown.webp`
   - `/images/voucher-icons/freeship-truck.webp`

---

## 2. TRIẾT LÝ THIẾT KẾ GIÁC QUAN ("SENSORY EMERALD & CHAMPAGNE LUXURY" — 60FPS GPU)

Mục tiêu của đợt nâng cấp này là biến giao diện từ mức "đúng chức năng" lên tầm **đại tiệc thị giác đẳng cấp Flagship E-Commerce & Enterprise AI**: nhìn vào thấy ngay chiều sâu ánh sáng, chuyển động mượt như lụa, lấp lánh tinh tế mà vẫn sang trọng, dễ đọc, thông thoáng, không rối mắt:
- **Mọi hoạt ảnh chạy ở 60fps trên GPU:** Chỉ biến thiên `transform` (`translate3d`, `scale`, `rotate`), `opacity`, CSS `@property` angle cho viền ánh sáng xoay, và HTML5 `<canvas>` 2D `requestAnimationFrame` nhẹ có tự động tạm dừng (`IntersectionObserver` + `document.visibilityState`) khi khuất tầm nhìn.
- **Zero Layout Shift (`CLS = 0`):** Không bao giờ animate `width`, `height`, `padding`, `margin`, `top`, `left` gây giật bố cục.
- **Tôn trọng `prefers-reduced-motion: reduce`:** Khi người dùng bật giảm chuyển động ở hệ điều hành, tự động dừng các vòng lặp hạt/video và giữ lại vẻ đẹp tĩnh sang trọng (ánh viền kim loại, độ sâu đổ bóng, màu sắc chuẩn).

---

## 3. ĐẶC TẢ CHI TIẾT 8 KHU VỰC NÂNG CẤP ĐẠI TIỆC THỊ GIÁC & HOẠT ẢNH

### KHU VỰC 1 — ĐẠI SÂN KHẤU KHO VOUCHER HOLOGRAPHIC, VIDEO/CANVAS ÁNH SÁNG ĐỘNG & PHÁO HOA KIM TUYẾN (`apps/storefront/src/components/voucher-wallet.tsx` + component sân khấu mới `voucher-aurora-stage.tsx`)

Hiện tại khối Voucher trên Trang chủ chỉ là vài thẻ trắng nhỏ nằm trơ trên nền xám nhạt, thiếu sức hút. Hãy lột xác hoàn toàn thành **Tâm Điểm Săn Ưu Đãi Lung Linh Nhất Trang Chủ**:

1. **Sân Khấu Ánh Sáng Động Đa Lớp (`VoucherAuroraStage` — chỉ bật ở chế độ Showcase `layout="grid"`, còn chế độ `compact`/`stack` trong Mini-Cart & Checkout giữ gọn tinh tế kèm hiệu ứng thẻ Holographic):**
   - Bọc toàn bộ khu vực Voucher Trang chủ trong một khung sân khấu bo góc lớn (`rounded-3xl p-4 sm:p-6 overflow-hidden relative border border-[#22643E]/40 shadow-[0_20px_50px_-15px_rgba(8,38,24,0.45)]`):
     - **Lớp 1 (Nền lụa cao cấp):** Hiển thị `/images/banners/voucher-aurora-backdrop.webp` kết hợp lớp chuyển động mượt `/images/banners/voucher-aurora-motion.webp` hòa trộn tinh tế (`opacity-45 mix-blend-screen`) và lớp phủ gradient nhung sâu giúp chữ & thẻ voucher nổi bật rực rỡ.
     - **Lớp 2 (Canvas Bụi Sao Vàng & Đom Đóm Ngọc Lục Bảo 60fps — `VoucherSparkleCanvas`):** Dựng 1 thẻ `<canvas aria-hidden="true">` phủ nền sân khấu vẽ ~26 hạt ánh sáng bokeh vàng kim (`#FDE68A`, `#F59E0B`) & ngọc sáng (`#86EFAC`) trôi lơ lửng chậm rãi theo quỹ đạo hình sin kèm hiệu ứng sao 4 cánh lấp lánh (`twinkle alpha`). Bắt buộc tự `cancelAnimationFrame` ngay khi cuộn khuất khỏi viewport bằng `IntersectionObserver` để tốn `0%` CPU khi khách đang xem bên dưới!
   - **Header Sân Khấu Đẳng Cấp:**
     - Bên trái: Huy hiệu vé vàng 3D phát sáng nằm trong khung kính mờ (`backdrop-blur-md bg-white/12 ring-1 ring-[#FDE68A]/45`), dòng nhãn phụ ánh vàng kim `✨ ĐẶC QUYỀN ƯU ĐÃI CHI NHÁNH`, tiêu đề lớn `20px–24px font-extrabold text-white tracking-tight` (ví dụ: **`Kho Voucher Đặc Quyền — Lưu 1 Chạm, Giảm Tức Thì`**), kèm pill số mã đang mở.
     - Bên phải: Khi khách đã lưu mã (`savedCount > 0`), hiển thị pill kính phát sáng vàng-ngọc (`Ví của bạn: Đã lưu X mã` với chấm sáng nhấp nháy nhẹ); khi đang áp dụng mã ở Giỏ hàng/Thanh toán thì pill `Bạn tiết kiệm thêm ... ₫` ánh kim lấp lánh.

2. **Thẻ Vé Voucher Holographic Đa Giác Quan (Áp dụng cho MỌI thẻ voucher ở Trang chủ, Giỏ hàng, Mini-Cart, Thanh toán & Khung Xem Trước trong Admin Shop):**
   - **A. Viền Ánh Sáng Xoay 360° (`Spinning Conic Border Beam` bằng CSS `@property --sf-angle`):**
     - Khai báo `@property --sf-angle { syntax: "<angle>"; initial-value: 0deg; inherits: false; }` trong `globals.css`.
     - Với thẻ **`Tiết kiệm tốt nhất` (`is_best_choice && !isExhausted`)**: Viền hào quang xoay mượt mà 360° chuyển sắc **Ngọc Lục Bảo → Bạc Hà → Vàng Champagne → Ngọc Lục Bảo** (`4.5s linear infinite`).
     - Với thẻ **`Khung giờ vàng` (`is_flash && !isExhausted`)**: Viền hào quang xoay rực rỡ **Vàng Kim → Hổ Phách → Cam San Hô → Vàng Kim** (`3.4s linear infinite`) kèm huy hiệu tia sét phát xung năng lượng.
   - **B. Ánh Kim Quét Chéo Holographic (`Holographic Foil Sweep`) & Nghiêng 3D Nhẹ Theo Chuột (`Micro 3D Tilt`):**
     - Mỗi thẻ voucher còn hiệu lực có một lớp phản quang lụa chéo `115deg` (`linear-gradient(115deg, transparent 28%, rgba(255,255,255,0.62) 47%, rgba(253,224,71,0.26) 51%, transparent 72%)`) lướt nhẹ định kỳ mỗi `5.5s` và bừng sáng theo tọa độ con trỏ chuột khi di chuột vào thẻ (`hover:-translate-y-1 hover:shadow-[0_16px_34px_-12px_rgba(16,185,129,0.38)]`).
   - **C. Đài Đỡ Icon 3D Lơ Lửng & Sao Kim Cương 4 Cánh Lấp Lánh (`Floating 3D Icon & Twinkle Stars`):**
     - Cuống trái rộng thoáng (`96px–104px`), có rãnh răng cưa bán nguyệt đục lỗ chuẩn xác trên/dưới và đường chỉ kim tuyến đứt nét.
     - Khung chứa ảnh icon 3D (`/images/voucher-icons/*.webp`) nâng lên `56×56px` đặt trên `.product-media-stage` bo tròn `rounded-2xl`, có chuyển động **lơ lửng nhẹ nhàng (`sf-float-gentle`: nhấp nhô `±2.5px` trong `3.6s`)** và **3 ngôi sao 4 cánh SVG màu vàng kim/ngọc** nhỏ xinh đính quanh góc khung icon nhấp nháy lệch pha nhau (`sf-star-twinkle`)!
   - **D. Đồng Hồ Đếm Ngược Ô Số Điện Tử Sang Trọng (`Segmented Countdown Tiles`):**
     - Với Flash Voucher hoặc mã còn dưới 6 giờ hiệu lực: thay dòng chữ cam đơn điệu bằng cụm ô số kỹ thuật số cao cấp `[01] : [42] : [18]` (`bg-[#FFF7ED] border border-[#FDBA74] text-[#9A3412] rounded-md px-1.5 py-0.5 font-mono text-[10.5px] font-black tabular-nums` ở nền sáng; tương phản rõ ở nền tối), có hiệu ứng nháy nhịp dấu `:` mỗi giây. *(Giữ nghiêm ngặt quy tắc: chỉ đếm ngược thời gian, **ẩn tuyệt đối 100% số lượng mã còn lại**!)*
   - **E. Pháo Hoa Kim Tuyến 14 Tia Khi Bấm Nút `"Lưu"` / `"Lưu & Dùng"` (`Claim Celebration Sparkle Burst`):**
     - Nút **`Lưu`** được thiết kế dạng viên nang ngọc lục bảo chuyển sắc sang trọng (`bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#0F766E]`) có lớp ánh sáng trắng mảnh lướt qua (`button-sheen`) và bóng đổ ngọc sâu.
     - Ngay khoảnh khắc khách bấm **`Lưu`** thành công: kích hoạt component nhẹ **`SparkleBurst`** phóng 14 hạt sao vàng kim & lục bảo tỏa tròn 360° trong `580ms` ngay tại vị trí nút bấm + hiệu ứng đóng dấu đàn hồi sang trạng thái **`✓ Đã lưu`**!
   - **F. Trạng thái `"Mã đã hết"` Tinh Tế (Chưa hết giờ nhưng hết suất):**
     - Hiển thị con dấu chéo mờ sang trọng (`HẾT LƯỢT PHÁT HÀNH` / nút khóa `Mã đã hết`), tắt mọi ánh kim/hạt lấp lánh trên thẻ đó để tạo sự đối lập thị giác rõ rệt với các mã đang mở!

---

### KHU VỰC 2 — THIẾT KẾ LẠI HOÀN TOÀN LOGO & THỰC THỂ AI ĐA CHIỀU SỐNG ĐỘNG (`AiLuminaOrb` — XÓA BỎ HOÀN TOÀN ICON ĐƠN ĐIỆU CŨ!)

Hiện tại nút Trợ lý AI ở `apps/storefront/src/components/concierge-widget.tsx` chỉ dùng icon `<Sparkles />` phẳng mặc định rất đơn sơ, và trang `/assistant` bên `apps/web/src/components/assistant/` chưa có biểu tượng nhận diện AI xứng tầm. Hãy chế tác **Biểu Tượng Ngọc Trí Tuệ Nhân Tạo Sống Động (`AiLuminaOrb`)** đẹp đẳng cấp quốc tế:

1. **Xây dựng Component `AiLuminaOrb` Dùng Chung Ở Cả 2 Ứng Dụng:**
   - Tạo tại `apps/storefront/src/components/ai-lumina-orb.tsx` và `apps/web/src/components/assistant/ai-lumina-orb.tsx` (hoặc `apps/web/src/components/brand/ai-lumina-orb.tsx`).
   - Hỗ trợ các kích thước `xs` (`28px` — avatar cạnh tin nhắn AI), `sm` (`36px` — header hộp chat), `md` (`46px` — nút nổi FAB), `lg` (`64px`), `hero` (`88px` — tâm điểm màn hình chào `/assistant`) và 4 trạng thái sống `state: "idle" | "hover" | "thinking" | "streaming"`:
   - **Cấu trúc đồ họa đa lớp tinh xảo của `AiLuminaOrb`:**
     - **Lớp 1 — Hào quang nền thở (`Ambient Aura Halo`):** Vầng sáng mềm tỏa nhẹ phía sau (`radial-gradient` Ngọc Lục Bảo – Lam Ngọc – Vàng Kim trên Storefront; Lam Sapphire – Ngọc Lam – Vàng Hổ Phách trên Retail Web Admin).
     - **Lớp 2 — Lõi Pha Lê Đa Diện Khúc Xạ (`Crystal Prism Core`):** Kết hợp ảnh ngọc khúc xạ độ nét cao (`/images/brand/ai-lumina-orb-sm.webp` / `/brand/ai-lumina-orb.webp`) lồng khít trong mặt cầu kính bo tròn tuyệt đối (`rounded-full overflow-hidden ring-1 ring-white/30`) **CÙNG VỚI** lớp đồ họa Vector SVG sắc nét phủ bên trên gồm mặt cắt lăng kính trong suốt và điểm sáng sao 8 cánh ở tâm ngọc!
     - **Lớp 3 — Hai Vòng Quỹ Đạo Ánh Kim & Vệ Tinh Sao Xoay Ngược Chiều (`Dual Counter-Rotating SVG Orbital Rings`):**
       - Vòng elip nghiêng `+28deg` và vòng elip nghiêng `-32deg` vẽ bằng SVG gradient vàng champagne – ngọc sáng (`stroke-dasharray` tinh tế) gắn các hạt kim cương 4 cánh nhỏ xoay quanh viên ngọc ở 60fps:
         - Ở `idle`: Xoay êm ái thanh lịch (`12s` và `18s`), tâm ngọc thở sáng nhịp `4s`.
         - Ở `hover`: Tăng tốc mượt mà, lóe tia phản quang qua mặt cầu kính, phóng nhẹ `scale(1.08)`.
         - Ở `thinking` (khi đang kiểm tra tồn kho hoặc đang suy nghĩ): 2 vòng quỹ đạo xoay hội tụ nhanh (`1.8s`), phát sóng xung quang học — **thay thế hoàn toàn vòng xoay `Loader2` đơn điệu** khi chờ AI!
         - Ở `streaming` (khi AI đang trả lời từng chữ): Tỏa vòng sóng âm ánh sáng mềm mại đồng điệu với nhịp chữ chảy ra.

2. **Tích hợp `AiLuminaOrb` Đồng Bộ Khắp Mọi Điểm Chạm AI:**
   - **Nút nổi AI góc dưới bên phải trên Storefront (`sf-concierge-fab` trong `concierge-widget.tsx`):**
     - Thiết kế lại nút nổi cực sang: nền vỏ kính sâu (`bg-gradient-to-br from-[#071D13] via-[#0D3B23] to-[#15803D]`) bọc viền ánh sáng xoay mảnh (`Spinning Conic Rim`), bên trái là viên ngọc **`AiLuminaOrb` (`size="md"`)** lung linh sống động, bên phải (khi chưa cuộn thu gọn) là cụm chữ 2 tầng tinh tế: dòng trên nhỏ ánh vàng `TRỢ LÝ AI`, dòng dưới đậm trắng sắc nét `Tư vấn đi chợ` kèm chấm trạng thái xanh ngọc phát sáng! Khi cuộn sâu (`compactFab === true`), thu mượt về khối cầu ngọc tròn `54×54px` đẹp như một món trang sức công nghệ nổi góc màn hình.
   - **Cửa sổ Chat Trợ Lý AI Đi Chợ (`sf-concierge-dialog` trong `concierge-widget.tsx`):**
     - Header kính mờ sâu sang trọng đặt `AiLuminaOrb` (`size="sm"`, tự chuyển sang `state="thinking"` / `"streaming"` theo trạng thái thực của luồng SSE!).
     - Mỗi bong bóng tin nhắn trả lời của AI có avatar `AiLuminaOrb` (`size="xs"`) bên cạnh; các gợi ý nhanh (`QUICK_CHIPS`) có ánh viền mượt khi hover.
   - **Trang Trợ Lý AI Phân Tích Kinh Doanh & Sidebar trên `apps/web` (`welcome.tsx`, `chat-area.tsx`, thanh điều hướng):**
     - Đặt **`AiLuminaOrb` (`size="hero"`)** làm tâm điểm rực rỡ ngay phía trên lời chào *"Xin chào..."* ở màn hình `Welcome` của `/assistant`, đặt avatar `AiLuminaOrb` (`size="xs"`, tự chuyển `thinking`/`streaming` thực tế) cạnh câu trả lời của AI trong `chat-area.tsx`, và nâng cấp biểu tượng mục **Trợ lý AI** trên thanh điều hướng!

---

### KHU VỰC 3 — KỆ "GIÁ TỐT LÔ CẬN HẠN" SÂN KHẤU ÁNH HỔ PHÁCH & HUY HIỆU KIỂM ĐỊNH SỐNG (`apps/storefront/src/components/expiry-deals-shelf.tsx`)

- Nâng cấp khung `#FFFBEB` phẳng hiện tại thành **Sân Khấu Ưu Đãi Hổ Phách Ánh Nắng Ấm (`Sunlit Amber Market Stage`)**:
  - Nền chuyển sắc tinh tế (`linear-gradient(135deg, #FFFDF5 0%, #FEF3C7 52%, #FFF7ED 100%)`) có lớp lưới chấm sáng nhẹ ở góc và viền hổ phách ánh kim (`border-[#FCD34D]`).
  - Huy hiệu kiểm định trên đỉnh có vòng radar đôi tỏa sóng mềm (`double-ring radar pulse`) khẳng định độ tin cậy của hàng nguyên niêm phong.
  - Huy hiệu `Tiết kiệm -XX%` trên mỗi thẻ sản phẩm có lớp ánh sáng lướt nhẹ (`badge-sheen`), thẻ sản phẩm nâng mượt khi hover kèm viền sáng vàng ấm, trong khi khung ảnh `.product-media-stage` vẫn giữ trắng tinh `#FFFFFF` 100%!

---

### KHU VỰC 4 — KỆ "ĐI CHỢ THEO BỮA ĂN & CHU TRÌNH" ĐA GIÁC QUAN (`apps/storefront/src/components/shoppable-bundles-shelf.tsx`)

- Trang bị cho mỗi thẻ Combo / Bữa ăn một **Dải Header Mesh Gradient Nghệ Thuật** theo đúng `accent_tone` (`emerald`, `amber`, `teal`, `rose`) với hạt sáng trang trí tinh tế và huy hiệu tổng mức tiết kiệm nổi bật.
- Các ô nguyên liệu thành phần khi người mua tích / bỏ tích có phản hồi lò xo (`spring check bounce`), tổng tiền cập nhật bằng `AnimatedVndCounter` mượt mà.
- Nút chính **`Thêm trọn bộ vào giỏ`** có hiệu ứng tia sáng ánh kim chạy dọc nút (`cta-shimmer-sweep`) mời gọi thao tác, khi bấm kích hoạt trọn vẹn chuỗi bay liên hoàn (`Cascade Fly-to-Cart`) vào giỏ hàng!

---

### KHU VỰC 5 — DANH MỤC NỔI BẬT & THẺ SẢN PHẨM CẢM BIẾN ÁNH SÁNG THEO CHUỘT (`apps/storefront/src/app/page.tsx`, `category-illustrations.tsx`, `product-card.tsx`)

- **Ô Danh mục nổi bật (`10 danh mục` trên Trang chủ):**
  - Nâng cấp khung icon danh mục thành **Huy Chương Kính Đa Lớp (`Layered Category Medallion`)**: có vầng sáng màu đặc trưng theo từng nhóm ngành hàng phía sau icon minh họa, khi di chuột vào icon nghiêng nổi 3D nhẹ (`scale(1.1) rotate(-3deg)`), xuất hiện ngôi sao nhỏ góc trên và viền thẻ phát sáng mềm.
- **Thẻ Sản Phẩm (`ProductCard`):**
  - Bổ sung hiệu ứng **Viền Cảm Biến Ánh Sáng (`Spotlight Hover Glow`)** tinh tế khi lướt chuột trên Desktop (cập nhật biến CSS `--spot-x`, `--spot-y` bằng `requestAnimationFrame` siêu nhẹ không gây re-render React!), huy hiệu giảm giá đỏ/cam có tia sáng quét nhẹ, nút thêm giỏ hàng & tim yêu thích nảy đàn hồi giàu xúc giác. Tuyệt đối giữ `.product-media-stage` nền trắng `#FFFFFF` chuẩn studio.

---

### KHU VỰC 6 — SÂN KHẤU HERO ĐIỆN ẢNH & DẢI CAM KẾT DỊCH VỤ SỐNG ĐỘNG (`apps/storefront/src/components/home-hero-carousel.tsx`, `christmas-season-banner.tsx`, `page.tsx`)

- **Hero Carousel:** Bổ sung thanh tiến trình ánh sáng mảnh chạy mượt theo thời gian tự chuyển slide (`7s`), chuyển cảnh êm ái giữa các slide và các chấm ánh sáng tinh tế.
- **Dải 4 Cam Kết Dịch Vụ (`service_strip` trên Trang chủ):** Nâng cấp từ 4 ô chữ tĩnh thành 4 thẻ pill sang trọng có viền kính nhẹ và **vi hoạt ảnh icon khi hover**:
  - Icon Xe giao hàng (`Truck`) nhích lăn nhẹ về phía trước;
  - Icon Khiên tồn kho (`ShieldCheck`) lóe ánh sáng bảo chứng;
  - Icon Đồng hồ (`Clock`) xoay nhẹ nhịp kim;
  - Icon Thanh toán (`VietQR` / `Headphones`) phát xung năng lượng xanh ngọc.

---

### KHU VỰC 7 — THANH TIẾN ĐỘ MỞ KHÓA ƯU ĐÃI CHẤT LỎNG & PHÁO HOA ĐẠT MỐC (`apps/storefront/src/components/threshold-progress-bar.tsx`)

- Nâng cấp thanh tiến độ bù đơn trong Mini-Cart, `/cart` và `/checkout` thành **Dòng Chảy Ngọc Lục Bảo – Vàng Ánh Kim (`Liquid Gold-Emerald Stream`)** có hiệu ứng sóng sáng và hạt bọt ánh sáng trôi mềm bên trong.
- Ngay thời điểm tổng tiền giỏ hàng chuyển từ chưa đủ sang **Đạt mốc mở khóa ưu đãi (`unlocked === true`)**: tự động kích hoạt chùm hạt sao chúc mừng (`SparkleBurst`) và làm nổi bật huy hiệu đạt mốc với ánh viền vàng-ngọc!

---

### KHU VỰC 8 — THẺ HẠNG HỘI VIÊN KIM LOẠI QUÝ, ĐẶT HÀNG THÀNH CÔNG RỰC RỠ & KHUNG XEM TRƯỚC VOUCHER TRONG ADMIN SHOP (`loyalty-tier-card.tsx`, `payment-success-modal.tsx`, `vouchers-panel.tsx` / `promotions-panel.tsx`)

1. **Thẻ Hạng Hội Viên (`LoyaltyTierCard` tại `/account`):**
   - Chế tác bề mặt thẻ hội viên mang chất liệu vật lý cao cấp theo đúng hạng thực của khách:
     - `MEMBER`: Lụa Ngọc Lục Bảo sâu thanh lịch.
     - `SILVER`: Bạch Kim Phay Xước Ánh Bạc (`Brushed Platinum Shimmer`).
     - `GOLD`: Vàng Hoàng Gia 24K Ánh Kim (`24K Gold Foil Sweep`).
     - `DIAMOND`: Pha Lê Đa Sắc Lăng Kính (`Prismatic Diamond Hologram`).
2. **Modal Thanh Toán / Đặt Hàng Thành Công (`PaymentSuccessModal`):**
   - Bổ sung hiệu ứng vẽ nét dấu tích hoàn thành mượt mà + màn mưa hạt kim tuyến vàng & ngọc lục bảo sang trọng rơi nhẹ trong `1.8 giây` đầu khi mở modal (tự kết thúc gọn gàng, không lặp gây rối mắt).
3. **Khung Xem Trước Thẻ Voucher Sống Động Trong Admin Shop (`apps/web/src/components/website-admin/`):**
   - Trong màn hình **Quản trị Website → Phát hành Voucher**, cập nhật khung **Xem trước thẻ Voucher thực tế** để hiển thị luôn hiệu ứng ánh kim Holographic, bộ 6 Icon 3D lơ lửng + sao lấp lánh giúp Admin Shop thấy ngay vẻ đẹp lung linh của voucher trước khi bấm phát hành!

---

## 4. QUY TRÌNH KIỂM THỬ NGHIỆM THU BẮT BUỘC (KHÔNG BỎ BƯỚC)

1. **Kiểm tra Tĩnh & Build Sạch Tuyệt Đối (`0 error`):**
   - Chạy `tsc --noEmit`, `eslint` và `next build` trên cả `apps/storefront` và `apps/web`.
   - Nếu có bất kỳ chỉnh sửa nào chạm tới Backend, chạy `pytest` liên quan đảm bảo `100% PASS`.
2. **Kiểm thử Trực Quan & Hiệu Năng Trên Trình Duyệt Thật Bằng Playwright:**
   - Mở trình duyệt thật kiểm tra ở cả **Chế độ Sáng (Light Mode)** và **Chế độ Tối (Dark Mode)**, trên cả **Desktop (`1440×900`)** và **Mobile (`390×844`)**:
     - Xác nhận **Sân khấu Kho Voucher** trên Trang chủ hiển thị nền lụa ngọc-vàng động + hạt sao bokeh mượt 60fps, thẻ voucher có viền ánh sáng xoay 360°, ánh kim Holographic, icon 3D lơ lửng kèm sao 4 cánh lấp lánh, bấm **`Lưu`** bung pháo hoa kim tuyến 14 tia & chuyển sang **`Đã lưu`**, hoàn toàn **không lộ số lượng mã còn lại**.
     - Xác nhận **Logo Ngọc AI mới (`AiLuminaOrb`)** hiển thị sắc nét, sang trọng ở nút nổi góc phải dưới Storefront, hộp thoại Chat AI Đi chợ, và màn hình `/assistant` trên Web Admin (kiểm tra đủ trạng thái chờ, hover và khi gửi câu hỏi cho AI suy nghĩ/trả lời).
     - Xác nhận **0 lỗi Console**, **0 request lỗi HTTP `>= 400`**, **0 vi phạm Content-Security-Policy (CSP)**, **0 ảnh/video bị vỡ (`naturalWidth > 0`)**, và `.product-media-stage` giữ nền trắng `#FFFFFF` sắc nét ở cả Light & Dark mode.
     - Kiểm tra `prefers-reduced-motion: reduce` hoạt động chuẩn xác và không có tràn ngang (`document.documentElement.scrollWidth <= window.innerWidth`).
3. **Triển khai Lên Máy Chủ (nếu thực thi bao gồm deploy):**
   - Triển khai an toàn các container giao diện (`storefront`, `web`) lên `server-pc` dưới đúng Compose project hiện hữu (`infra`), giữ nguyên dữ liệu PostgreSQL, `tp-9router` và Cloudflare Tunnels, sau đó xác minh trực tiếp qua HTTPS tại `https://shop.ducnamdev.site` và `https://retail.ducnamdev.site`.

---

## 5. ĐỊNH DẠNG BÁO CÁO BÀN GIAO
Báo cáo rõ ràng, ngắn gọn theo 6 mục chuẩn:
1. **Đã làm gì** (tóm tắt chi tiết 8 khu vực thị giác & Logo Ngọc AI đã nâng cấp).
2. **Những file đã tạo/sửa** (kèm đường dẫn đầy đủ).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (`typecheck`, `lint`, `build`, kết quả kiểm thử trình duyệt thật Light/Dark & Desktop/Mobile).
5. **Những vấn đề còn tồn tại / Blocker** (nếu có).
6. **Bước tiếp theo được đề xuất**.
