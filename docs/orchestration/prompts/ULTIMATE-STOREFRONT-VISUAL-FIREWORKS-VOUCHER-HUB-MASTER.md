# SIÊU PROMPT ĐẠI CẢI TỔ THẨM MỸ, HÀI HÒA MÀU SẮC, ICON CHAT TRỢ LÝ AI, TRANG KHO VOUCHER CHI TIẾT & ĐỘNG CƠ PHÁO HOA / DẢI LỤA ÁNH SÁNG VẬT LÝ CHÂN THỰC

> **Mã gói duy nhất:** `ULTIMATE-STOREFRONT-VISUAL-FIREWORKS-VOUCHER-HUB-MASTER`
> **Đích bàn giao:** Cục bộ (`http://127.0.0.1:3000`, `http://127.0.0.1:8000`) & Máy chủ chạy thật **`https://shop.ducnamdev.site`** + **`https://retail.ducnamdev.site`** (`server-pc`).
> **Quy tắc vận hành bất khả xâm phạm:**
> - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` (`server-pc`).
> - **TUYỆT ĐỐI KHÔNG** `git push` / `git push --force`. Giữ nguyên toàn bộ dữ liệu PostgreSQL, phân quyền, thanh toán và bảo mật.
> - **Tuân thủ CSP (`apps/storefront/next.config.ts`):** `media-src 'self'`, `img-src 'self' data: blob: https://tiles.openfreemap.org` — mọi hoạt ảnh dùng Vector SVG, HTML5 `<canvas>` 2D vật lý 60fps, CSS GPU và tài nguyên nội bộ, **0 link ngoài**.
> - **Khung ảnh sản phẩm `.product-media-stage` và QR `.qr-media-stage`** giữ nền trắng studio `#FFFFFF !important` trong trẻo tuyệt đối ở cả chế độ Sáng và Tối. Không hiển thị bất kỳ nhãn cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).

---

## 1. CHẨN ĐOÁN THẲNG THẮN 4 VẤN ĐỀ THẨM MỸ HIỆN TẠI CẦN XÓA BỎ & THAY THẾ TRIỆT ĐỂ

1. **Xóa bỏ hoàn toàn các mảng màu chói, lệch tông & xung đột thị giác (`Color Clash`):**
   - Trong `apps/storefront/src/components/shoppable-bundles-shelf.tsx`, bảng `TONE_HEADER` hiện đang dùng các khối màu đặc cực gắt như **Đỏ hồng cánh sen (`#881337 -> #E11D48` trên thẻ "Nồi Lẩu Thái Gia Đình")**, nâu cháy (`#78350F`), xanh cổ vịt tối đặt cạnh các ô checkbox xanh lá `#15803D` — gây xung đột màu sắc gay gắt, rời rạc và kém sang!
   - *(Sửa luôn lỗi dữ liệu thực tế trên thẻ "Nồi Lẩu Thái Gia Đình" trong `services/api/app/modules/commerce/bundle_service.py`: slot `Bún / Mì ăn lẩu` hiện bị khớp nhầm từ khóa `"mì"` sang **"Bột Mì Đa Dụng Meizan"**! Phải loại trừ ngay các mặt hàng `bột mì / bột năng / bột chiên / bột làm bánh` khỏi slot bún/mì ăn lẩu để chỉ chọn đúng `mì ăn liền / mì gói / bún / miến / phở` chân thực 100%).*
2. **Xóa bỏ hoàn toàn quả cầu nguyên tử mờ `AiLuminaOrb` hiện tại (`apps/storefront/src/components/ai-lumina-orb.tsx`):**
   - Việc thu nhỏ ảnh bitmap tối màu xuống `34px` rồi vẽ 2 vòng elip nguyên tử đè lên bên trong nút tròn xanh lục khiến nút AI nhìn nhòe, giống biểu tượng hạt nhân/hóa học, **hoàn toàn không ăn nhập với vai trò Trợ lý Chat Tư vấn Mua sắm**!
3. **Bổ sung Trang Chuyên Biệt "Kho Voucher Của Shop" (`/vouchers`) & Drawer Xem Chi Tiết Voucher:**
   - Hiện mục Voucher ở Trang chủ chưa có nút dẫn vào **Kho Voucher đầy đủ của Shop** và từng thẻ voucher chưa có phần bấm xem **Chi tiết điều kiện**. Khách cần bấm vào là mở ra **Kho Voucher hoành tráng của Shop** hiển thị rõ **cả các mã Đang còn lượt lẫn các mã Đã hết lượt** (trong thời gian hiệu lực) để thấy trọn vẹn bức tranh ưu đãi sôi động của cửa hàng!
4. **Nâng tầm toàn bộ hệ thống hiệu ứng lên đẳng cấp Vật Lý Chân Thực & Sống Động Ngập Tràn ("Rồng Bay Phượng Múa" Sang Trọng):**
   - Thay thế các chấm hạt 6px nhỏ li ti khó thấy trong `sparkle-burst.tsx` bằng **Động cơ Pháo hoa & Kim tuyến Vật lý Chân thực 60fps (`CelebrationFireworksCanvas`)**, **Dải lụa ánh sáng vàng kim – ngọc bích uốn lượn mềm mại (`FlowingSilkRibbonCanvas`)**, **Đuôi sao băng vàng khi sản phẩm bay vào giỏ (`Comet-Trail Fly-to-Cart`)**, và hệ thống diễn hoạt cuộn trang / phản quang kính trên toàn bộ Shop!

---

## 2. HỆ MẬT MÃ MÀU SẮC HÀI HÒA MỚI ("BOTANICAL EMERALD, WARM IVORY & 24K CHAMPAGNE GOLD")

Toàn bộ giao diện Storefront phải quy về **1 ngôn ngữ màu sắc thống nhất, sang trọng, dịu mắt mà rực rỡ như một Flagship Boutique**:

- **Nền tảng Sáng (Light Mode):**
  - Canvas tổng thể: Trắng Sương Ngọc Bích `#F6FAF7`.
  - Bề mặt thẻ (Card Surface): Trắng Sứ Tinh Khiết `#FFFFFF` với viền mảnh `#DFECE4` và đổ bóng có chiều sâu tự nhiên `0 10px 30px -14px rgba(14, 36, 25, 0.09)`.
  - Bề mặt nhấn ấm (Editorial Warm Headers cho thẻ Bữa ăn / Lô cận hạn / Voucher phụ): **Kem Ngà Ánh Vàng Nhạt & Lụa Bạc Hà (`#FCF9F2`, `#F3FAF5`, `#FFFDF7`)** kết hợp chữ chính Xanh Rừng Sâu `#0E2419` và điểm nhấn Vàng Champagne `#C88A1E` / `#F5D076` — **TUYỆT ĐỐI CẤM** các mảng nền đặc màu đỏ hồng `#E11D48`, tím, cam cháy hay xanh neon lòe loẹt phá vỡ tổng thể xanh ngọc lục bảo của Shop!
- **Điểm nhấn Thương hiệu & Hoàng gia (Hero / Sân khấu Voucher / Pháo hoa):**
  - Ngọc Lục Bảo Hoàng Gia: `#0A2E1C` → `#115E34` → `#15803D` (sâu, trầm ấm như nhung và ngọc bích thật, không bao giờ dùng xanh neon chói).
  - Vàng Kim 24K & Ánh Sao Champagne: `#FDE68A`, `#F5C451`, `#D97706`, `#FFFBEB` (dùng cho dải lụa ánh sáng, viền vé VIP/Flash, pháo hoa ăn mừng và huy hiệu ngôi sao).
- **Nền tảng Tối (Dark Mode):**
  - Canvas `#0A110E`, Bề mặt thẻ `#111B16`, Viền `#21352B`, Chữ `#F1F7F4`, Điểm nhấn Ngọc Sáng `#34D399` & Vàng Champagne `#FBBF24`.

---

## 3. THIẾT KẾ LẠI 100% BIỂU TƯỢNG CHAT TRỢ LÝ AI (`AiConciergeAvatar` — SẮC NÉT, THÂN THIỆN, ĐÚNG BẢN CHẤT TRỢ LÝ TƯ VẤN)

Xóa bỏ hoàn toàn tạo hình quả cầu nguyên tử cũ trong `ai-lumina-orb.tsx` (và bản tương ứng bên `apps/web`). Thiết kế lại thành **Biểu tượng Trợ lý Hội thoại Thông minh 100% Vector Kính 3D (`3D Pearl-Glass Smart Chat Concierge`)** — nhìn trong `0.1 giây` nhận ra ngay là **Trợ lý AI Tư vấn & Trò chuyện**, sắc nét tuyệt đối ở mọi kích thước (`28px`, `38px`, `52px`, `88px`, không dùng bất kỳ ảnh bitmap thu nhỏ nào!):

1. **Tạo hình Đồ họa Vector Đa Lớp Chân Thực & Tinh Tế:**
   - **Khung nền (Container):** Hình tròn / squircle sang trọng màu **Ngọc Lục Bảo Rừng Sâu chuyển sắc ấm (`#0B3B22` → `#15803D`)** (ở `apps/web` dùng Xanh Navy–Sapphire `#102A43` → `#1D4ED8`), viền mảnh ánh vàng kim tinh tế `ring-1 ring-[#F5D076]/45`, hoàn toàn **không có quầng xanh neon lòe loẹt** bên ngoài!
   - **Thân chính (3D Sculpted Pearl Speech-Bubble):** Một **Bong bóng Chat Kính Ngọc Trai Trắng Sáng (`#FFFFFF` → `#ECFDF5`)** có khối đổ bóng nội (inner highlight & soft bottom bevel) và chiếc đuôi bong bóng thoại mềm mại ở góc trái dưới — độ tương phản trắng ngọc trai trên nền lục bảo đạt tỷ lệ chuẩn AAA cực kỳ trong trẻo, nổi khối 3D như icon gốc của Apple iOS / macOS!
   - **Gương mặt Ánh Sáng Thông Minh & Ngôi Sao AI Vàng 24K:**
     - Bên trong lòng bong bóng thoại là **khung màn hình nhỏ bo tròn dịu** hoặc trực tiếp **đôi mắt ánh sáng biểu cảm (`Expressive Friendly Eyes`)** màu xanh lục bảo đậm `#0B3B22` có chấm phản quang trắng nhỏ sinh động + **Huy hiệu Ngôi sao AI 4 cánh Vàng Champagne (`#F59E0B` → `#FDE68A`)** đính sắc nét ở góc trên bên phải bong bóng thoại!
2. **4 Chuyển Động Biểu Cảm Chân Thực Như Có Linh Hồn (`idle` | `hover` | `thinking` | `streaming`):**
   - `idle`: Bong bóng thoại nhấp nhô thở nhẹ (`±1.5px`), **đôi mắt chớp tự nhiên mỗi `4.5 giây`** (`scaleY(1 -> 0.12 -> 1)` trong `160ms`), ngôi sao vàng góc trên lấp lánh nhẹ.
   - `hover`: Đôi mắt cong nhẹ thành **nụ cười thân thiện `^ ^`**, bong bóng chat nghiêng chào nhẹ `-4deg` kèm ánh sáng trắng lướt qua mặt kính.
   - `thinking` (khi đang tìm tồn kho / phân tích): Hiển thị **3 chấm hội thoại nảy sóng mượt mà** bên trong bong bóng chat kèm ngôi sao vàng xoay lấp lánh.
   - `streaming` (khi AI đang trả lời từng chữ): Hiển thị **dải sóng âm thanh 4 cột nhấp nhô mềm mại (Voice Equalizer Bars)** khẳng định Trợ lý đang trò chuyện trực tiếp!
3. **Nút Nổi Góc Dưới Phải (`sf-concierge-fab` trong `concierge-widget.tsx`):**
   - Khi mở rộng: Viên nang trắng sứ hoặc lục bảo trầm sang trọng (`bg-white text-[#0E2419] border border-[#CBEAD6] shadow-[0_14px_34px_-8px_rgba(11,59,34,0.28)]` ở Light Mode; `#13221B` ở Dark Mode) đặt icon `AiConciergeAvatar` (`40×40px`) nổi bật bên trái + cụm chữ gọn đẹp: dòng nhỏ `Trợ lý AI trực tuyến` (kèm chấm xanh lá đang hoạt động) và dòng chính **`Hỏi món & Tư vấn ngay`**.
   - Khi cuộn xuống (`compactFab`): Thu mượt về nút tròn `54×54px` sắc nét, sạch sẽ, không nhòe, không chói!

---

## 4. TRANG CHUYÊN BIỆT "KHO VOUCHER CỦA SHOP" (`/vouchers`), DRAWER CHI TIẾT & NÂNG CẤP KỆ VOUCHER TRANG CHỦ

### 4.1. Cải tiến Khối Voucher Trên Trang Chủ (`apps/storefront/src/components/voucher-wallet.tsx` & `voucher-aurora-stage.tsx`)
- **Tinh chỉnh Sân Khấu Voucher Trang Chủ cho Sang & Hài Hòa Tuyệt Đối:**
  - Nền sân khấu dùng nhung lục bảo trầm hoàng gia (`#072316` → `#0D3D25`) kết hợp **Dải Lụa Ánh Sáng Vàng Kim Uốn Lượn (`FlowingSilkRibbonCanvas` — xem Mục 5.2)** mượt như dải lụa rồng phượng lướt êm phía sau, tuyệt đối không làm rối chữ.
  - Trên Header của khối Voucher Trang chủ, bổ sung nút CTA sang trọng nổi bật góc phải: **`Xem chi tiết Kho Voucher →`** (dẫn tới `/vouchers`), đồng thời hiển thị số lượng mã đang có trong Kho của Shop.
  - Trên **từng thẻ Voucher** (ở mọi nơi):
    - Bổ sung nút/liên kết mảnh tinh tế **`Chi tiết ▸`** ngay dưới dòng điều kiện. Khi bấm vào **`Chi tiết ▸`**, mở ra **Drawer / Modal Chi Tiết Mã Ưu Đãi (`VoucherDetailModal`)** thiết kế như một tấm thiệp mời VIP:
      - Hiển thị lớn Icon 3D của voucher + Mức giảm + Mã code (có nút `Sao chép mã` kèm hiệu ứng nảy dấu tích).
      - Bảng thông tin rõ ràng: *Giá trị giảm*, *Đơn hàng tối thiểu*, *Mức giảm tối đa*, *Thời gian hiệu lực chính xác (Từ ngày giờ → Đến ngày giờ)*, *Phạm vi chi nhánh áp dụng*, *Chính sách áp dụng*.
      - Trạng thái hiện tại (**Đang mở lưu** / **Đã lưu trong ví của bạn** / **Đã hết lượt phát hành**) — tuyệt đối **vẫn ẩn con số cụ thể còn bao nhiêu lượt**!
      - Cụm nút hành động dưới đáy: **`Lưu Voucher ngay`** (hoặc **`Dùng mua sắm ngay`**) + nút phụ **`Xem toàn bộ Kho Voucher của Shop →`** chuyển sang `/vouchers`.

### 4.2. Xây dựng Trang Mới `/vouchers` — "Trung Tâm Săn Voucher & Kho Ưu Đãi Của Shop" (`apps/storefront/src/app/vouchers/page.tsx`)
Thiết kế trang `/vouchers` thật hoành tráng, đẹp mắt và chân thực để khách hàng bấm vào từ Trang chủ hoặc từ thanh Menu Header (`SiteShell`) là choáng ngợp:

1. **Sân Khấu Hero Kho Voucher (`Voucher Vault Festival Hero`):**
   - Khung Hero bo góc lớn với hiệu ứng **Dải lụa vàng kim – ngọc bích uốn lượn 60fps (`FlowingSilkRibbonCanvas`)** và hạt tinh tú bay lơ lửng.
   - Tiêu đề lớn sang trọng: **`Kho Voucher Ưu Đãi Của Shop`** + mô tả *"Lưu mã miễn phí vào ví — tự động gợi ý mức giảm tốt nhất khi thanh toán tại chi nhánh"*.
   - **3 Thẻ Chỉ Số Trong Kính Mờ (`Glass Stat Pills`):**
     - `Đang mở lưu`: Số mã khách có thể bấm `Lưu` ngay.
     - `Trong ví của bạn`: Số mã khách đã lưu sẵn sàng dùng.
     - `Tổng chương trình đang diễn ra`: Tổng số mã trong đợt (bao gồm cả mã còn lượt & đã hết lượt).
   - **Thanh Nhập Mã Nhanh (`Quick Code Claim Bar`):** Ô nhập *"Nhập mã ưu đãi bạn có (VD: GIAM15K)..."* + nút **`Lưu vào ví`** (gọi trực tiếp API claim và bắn pháo hoa kim tuyến ngay khi lưu thành công!).
2. **Thanh Bộ Lọc Trượt Vật Lý (`Sliding Glass Filter Tabs`):**
   - Viên thuốc nền (`active pill`) trượt mượt mà giữa 5 tab lọc kèm số đếm:
     1. **`Tất cả mã của Shop`** *(Mặc định: Hiển thị ĐẦY ĐỦ cả các voucher **Đang còn lượt** xếp trên và các voucher **Đã hết lượt phát hành** trong khung giờ hiệu lực xếp ngay bên dưới — đáp ứng đúng 100% yêu cầu nhìn thấy toàn bộ kho voucher của shop cả còn lượt lẫn hết lượt!)*
     2. **`Đang còn lượt`** *(Chỉ các mã còn lưu được hoặc đã lưu)*
     3. **`Khung giờ vàng`** *(Các mã Flash đếm ngược từng giây)*
     4. **`Ví đã lưu của tôi`** *(Các mã khách đã lưu — nút bấm chuyển thành **`Dùng mua hàng ngay`** dẫn sang `/cart` hoặc `/products`)*
     5. **`Đã hết lượt`** *(Các mã hot chưa hết thời gian nhưng đã hết suất phát hành — đóng con dấu sáp/mực chéo chân thực **`ĐÃ HẾT LƯỢT`**, nút khóa `Mã đã hết`, giữ nguyên vẻ đẹp chân thực của tấm vé đã phát hết suất!)*
3. **Thiết Kế Vé Voucher Thế Hệ Mới (`Guilloché Embossed Luxury Ticket`):**
   - Đường viền vé cắt khuyết bán nguyệt thật (`CSS mask-image` hoặc rãnh cắt đồng bộ màu nền hoàn hảo không bao giờ lộ viền lệch màu!), họa tiết vân sóng bảo an siêu mảnh chìm (`Guilloché pattern` opacity `0.035`) giống tờ voucher/thẻ quà tặng cao cấp ngoài đời thực.
   - Bổ sung liên kết **`Kho Voucher`** kèm icon vé tinh tế lên thanh điều hướng của `apps/storefront/src/components/site-shell.tsx` để khách mở nhanh từ mọi trang!

---

## 5. ĐỘNG CƠ HIỆU ỨNG VẬT LÝ CHÂN THỰC & ĐẠI TIỆC HOẠT ẢNH TOÀN SHOP ("RỒNG BAY PHƯỢNG MÚA" ĐẲNG CẤP 60FPS)

Xây dựng bộ hiệu ứng chuyển động giàu cảm xúc, mượt mà và **chân thực về mặt vật lý** (tất cả chạy bằng GPU / Canvas `requestAnimationFrame` nhẹ, `pointer-events: none`, tự giải phóng bộ nhớ sau khi chạy xong, `CLS = 0`):

### 5.1. Động Cơ Pháo Hoa & Kim Tuyến Vật Lý Chân Thực Toàn Màn Hình (`apps/storefront/src/components/celebration-fireworks-provider.tsx`)
Tạo một `CelebrationFireworksProvider` bọc ở `layout.tsx` / `StorefrontProvider`, cung cấp hook `useCelebration()` với 1 thẻ `<canvas className="pointer-events-none fixed inset-0 z-[95]" />` mô phỏng vật lý thực (trọng lực `gravity = 0.22`, lực cản không khí `airDrag = 0.982`, góc quay 3D `tiltAngle` & `spinSpeed` làm lá kim tuyến vàng lấp lánh sáng-tối theo góc nghiêng như lá vàng thật ngoài đời!):

1. **Chế độ 1 — `fireConfettiBurst(originElement)` (Khi bấm `"Lưu"` Voucher thành công hoặc khi Giỏ hàng vừa chạm mốc Mở khóa Voucher / Freeship):**
   - Ngay từ tọa độ thực trên màn hình của nút **`Lưu`** (hoặc thanh tiến độ đạt 100%), bắn tung một vòm **55–70 hạt vật lý chân thực** gồm:
     - Lá kim tuyến vàng 24K hình chữ nhật uốn lượn & xoay 3D (`#F5C451`, `#FDE68A`);
     - Lá ngọc lục bảo ánh kim (`#10B981`, `#34D399`);
     - Các tia sao 4 cánh trắng ngọc trai kéo vệt sáng mảnh (`motion trail`);
     - Một vòng sóng ánh sáng (`golden shockwave ring`) nở nhẹ từ tâm nút bấm!
   - Hạt vọt lên nhanh rồi chậm lại do cản gió, rơi lả tả tự nhiên theo trọng lực và mờ dần trong `1.45 giây`.
2. **Chế độ 2 — `fireGrandFireworks()` (Khi Đặt Hàng / Thanh Toán Thành Công mở `PaymentSuccessModal`):**
   - Trình diễn **Đại Tiệc Pháo Hoa Ăn Mừng 4 Đợt Chân Thực** kéo dài `3.2 giây` trên màn hình:
     - Từng quả pháo sáng vàng ấm bay vút từ phía dưới lên có **vệt đuôi lửa hạt nhỏ (`ascending rocket trail`)** → khi đạt đỉnh thì nổ bung thành **chùm pháo hoa Hoa Cúc / Liễu Rủ Vàng Kim, Ngọc Bích & Trắng Kim Cương** (`80–110` tia sáng mỗi quả, có vệt lưu ảnh `afterglow trail` mượt mà và các điểm sao nhấp nháy lấp lánh ở cuối tia giống hệt pháo hoa thật trên bầu trời đêm!), kết thúc êm ái không cản trở người dùng đọc mã đơn hàng!

### 5.2. Hiệu Ứng "Dải Lụa Ánh Sáng Rồng Phượng" (`FlowingSilkRibbonCanvas` — `apps/storefront/src/components/flowing-silk-ribbon-canvas.tsx`)
- Thay vì chỉ đặt ảnh tĩnh phía sau sân khấu Kho Voucher (`/vouchers` & khối Voucher Trang chủ), dựng lớp Canvas vẽ **3–4 Dải Lụa Ánh Sáng Vàng Champagne & Ngọc Bích Uốn Lượn Mềm Mại** bằng sóng hài đa tần (`multi-harmonic sine/Bézier ribbons` với độ dày biến thiên đầu-thân-đuôi và độ trong suốt chuyển sắc như lụa tơ tằm phát sáng bay trong gió), điểm xuyết các **hạt tinh tú kéo đuôi sao băng nhẹ** bay dọc theo dải lụa!
- Tự động tạm dừng `requestAnimationFrame` khi cuộn khuất khỏi màn hình (`IntersectionObserver`).

### 5.3. Nâng Cấp Chuyến Bay Vào Giỏ Hàng Kèm Đuôi Sao Băng Vàng (`Comet-Trail Parabolic Fly-to-Cart` trong `cart-motion-provider.tsx`)
- Khi khách bấm **Thêm vào giỏ** trên bất kỳ sản phẩm nào (hoặc **Thêm trọn bộ** bay liên hoàn nhiều món trên kệ Bữa ăn):
  - Viên ảnh sản phẩm bay theo đường cong Parabol mượt mà đồng thời **tỏa ra vệt đuôi 10–14 hạt bụi sao vàng & ngọc lục bảo (`Comet Stardust Trail`)** nhỏ dần dọc theo đường bay!
  - Ngay khoảnh khắc chạm vào biểu tượng Giỏ hàng trên Header: kích hoạt **vòng sóng ánh kim kép + giỏ hàng nảy lò xo đàn hồi + số lượng trên badge nhảy lật 3D sống động**!

### 5.4. Diễn Hoạt Cuộn Trang Điện Ảnh, Ánh Phản Quang Kính & Thẻ Hài Hòa Toàn Shop
1. **Kệ "Đi Chợ Theo Bữa Ăn & Chu Trình" (`shoppable-bundles-shelf.tsx`):**
   - Đổi hoàn toàn các mảng màu chói cũ sang **Header Kem Ngà – Lụa Ngọc Bích Sang Trọng (`#F8FBF9` → `#F3F8F5` kèm viền đỉnh ánh vàng/ngọc tinh tế và họa tiết đường vân ẩm thực chìm nhẹ)** — hòa quyện 100% với tổng thể Shop!
   - Khi tích/bỏ tích món: ô tích nảy đàn hồi, giá tổng lăn số mượt, bấm **`Thêm trọn bộ`** bắn toàn bộ các món bay nối đuôi nhau kéo vệt sao băng vàng vào giỏ hàng!
2. **Kệ "Giá Tốt Lô Cận Hạn" (`expiry-deals-shelf.tsx`):**
   - Bề mặt Kem Ngà – Vàng Champagne dịu sang (`#FFFDF8` → `#FEF9EC`, viền `#F3E3B8`), huy hiệu kiểm định phát sóng radar đôi thanh lịch, tem giảm giá `-XX%` có ánh kim lướt nhẹ.
3. **Diễn Hoạt Cuộn Trang Theo Nhịp (`ScrollReveal` nhẹ bằng CSS/IntersectionObserver trên `page.tsx`):**
   - Khi cuộn trang chủ xuống, các kệ hàng lướt hiện lên mềm mại (`translateY(16px -> 0)` + `opacity`, `420ms cubic-bezier(0.16, 1, 0.3, 1)`, chỉ kích hoạt 1 lần không gây giật khi cuộn ngược lên).
4. **Thanh Chuyển Tab Trượt Vật Lý & Hạt Tim Pha Lê Khi Yêu Thích (`ProductCard`):**
   - Khi bấm thả tim yêu thích sản phẩm: tim đỏ hồng phồng lò xo kèm **8 hạt tim & sao nhỏ bay tỏa nhẹ** cực kỳ đáng yêu và chân thực.
   - Các nút CTA chính có lớp **ánh lụa phản quang (`glass specular sheen`)** lướt nhẹ khi di chuột qua.

---

## 6. KIỂM THỬ NGHIỆM THU TRỰC QUAN & TRIỂN KHAI BẮT BUỘC

1. **Kiểm tra Mã Nguồn & Build (`0 error`):**
   - Chạy `pytest` cho `bundle_service` / `voucher_service` (đảm bảo "Nồi Lẩu Thái Gia Đình" không còn ghép nhầm bột mì và API kho voucher trả đủ cả mã còn lượt & hết lượt trong hạn mà vẫn **ẩn tuyệt đối 100% con số số lượng mã còn lại**!).
   - Chạy `tsc --noEmit`, `eslint` và `next build` sạch `0` lỗi trên `apps/storefront` (và `apps/web` nếu có cập nhật `AiConciergeAvatar` đồng bộ).
2. **Kiểm thử Thực Tế Trên Trình Duyệt Bằng Playwright (Chụp Ảnh Xác Minh Mắt Thường!):**
   - Kiểm tra cả **Light Mode & Dark Mode**, **Desktop (`1440×900`) & Mobile (`390×844`)**:
     1. **Kiểm tra Màu sắc tổng thể & kệ Bữa ăn:** Xác nhận thẻ *"Nồi Lẩu Thái Gia Đình"* không còn mảng đỏ hồng chói mắt và không còn *"Bột Mì Đa Dụng"* trong nồi lẩu; toàn bộ màu sắc từ đầu đến cuối trang chủ hài hòa, sang trọng tuyệt đối.
     2. **Kiểm tra Icon Chat Trợ lý AI mới:** Xác nhận nút nổi góc phải dưới sắc nét 100% Vector (bong bóng chat kính ngọc trai + đôi mắt biểu cảm chớp mắt/mỉm cười + ngôi sao AI vàng kim), không còn quả cầu nguyên tử mờ nhòe cũ.
     3. **Kiểm tra Kho Voucher (`/vouchers`) & Drawer Chi tiết:** Từ khối Voucher Trang chủ bấm **`Chi tiết ▸`** mở đúng Modal chi tiết mã; bấm **`Xem chi tiết Kho Voucher →`** mở đúng trang **`/vouchers`** hiển thị đẹp mắt cả mã **Đang còn lượt** và mã **Đã hết lượt**, chuyển đổi mượt giữa cả 5 tab lọc, hoàn toàn không lộ số lượng còn lại.
     4. **Kiểm tra Hiệu ứng Pháo Hoa, Dải Lụa & Sao Băng Giỏ Hàng:** Bấm **`Lưu`** voucher bắn pháo kim tuyến 3D vật lý rực rỡ; bấm **`Thêm vào giỏ`** bay parabol kéo đuôi sao băng vàng; kiểm tra `PaymentSuccessModal` bắn pháo hoa ăn mừng mượt 60fps; `0` lỗi Console, `0` lỗi CSP, `0` HTTP `>= 400`.
3. **Triển khai Lên Máy Chủ `server-pc` (nếu yêu cầu có deploy):**
   - Cập nhật an toàn các service liên quan dưới đúng Compose project `infra` trên `server-pc`, bảo toàn `tp-9router` và PostgreSQL, xác minh HTTPS thực tế trên **`https://shop.ducnamdev.site`** (kể cả đường dẫn mới `https://shop.ducnamdev.site/vouchers`) và **`https://retail.ducnamdev.site`**.

---

## 7. ĐỊNH DẠNG BÁO CÁO BÀN GIAO
Báo cáo rõ ràng, trung thực theo 6 mục:
1. **Đã làm gì** (tóm tắt chi tiết: bảng màu mới, Icon Chat AI mới, trang `/vouchers` & Drawer chi tiết, Động cơ Pháo hoa vật lý + Dải lụa ánh sáng + Sao băng bay vào giỏ).
2. **Những file đã tạo/sửa** (kèm đường dẫn cụ thể).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (`pytest`, `tsc/eslint/build`, kiểm thử trình duyệt thật kèm ảnh chụp xác minh).
5. **Những vấn đề còn tồn tại / Blocker** (nếu có).
6. **Bước tiếp theo được đề xuất**.
