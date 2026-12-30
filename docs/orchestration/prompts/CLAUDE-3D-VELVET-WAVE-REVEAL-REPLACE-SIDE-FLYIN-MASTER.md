# SIÊU PROMPT CHO CLAUDE — THAY THẾ HIỆU ỨNG SẢN PHẨM BAY NGANG TỪ 2 BÊN BẰNG "LÀN SÓNG NÂNG MỞ 3D NHƯ NHUNG + VỆT ÁNH LỤA LƯỚT NHẸ" (`3D VELVET WAVE RISE & SILK SHEEN`)

<context>
Bạn là **Claude — Principal Motion System Architect & High-Frame-Rate UI Engineer** thực hiện tinh chỉnh thẩm mỹ chuyển động cuộn trang trên **Storefront (`apps/storefront` — `https://shop.ducnamdev.site`)** của hệ thống **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`).

### Vấn đề hiện tại cần thay thế triệt để
Trong `apps/storefront/src/components/reveal-grid.tsx`, `apps/storefront/src/lib/card-flight.ts` và `apps/storefront/src/lib/liquid-splash.ts`:
- Hiện các thẻ sản phẩm đang bay **ngang từ tận 2 mép trái/phải màn hình (`600–800px`)** với tỉ lệ thu nhỏ `0.17`, xoay nghiêng `38°`, kèm hiệu ứng bắn giọt nước (`splashRow`), lại còn **tự ẩn đi mỗi khi cuộn khuất để bay ngang lại lần nữa khi cuộn ngược lên**.
- Chuyển động ngang ngược chiều mắt cuộn dọc này gây **rối mắt, chóng mặt và mất đi vẻ sang trọng** khi lướt xem nhiều hàng hóa.

### Giải pháp thay thế đã chốt (Phương Án 1 — Chuẩn Apple Store / Luxury Showcase)
Thay thế hoàn toàn kiểu bay ngang từ 2 bên bằng hiệu ứng **`3D Velvet Wave Rise + Silk Specular Sheen` ("Làn Sóng Nâng Mở 3D Như Nhung + Vệt Ánh Sáng Lụa Lướt Nhẹ")**:
1. **Cùng phương cuộn dọc thuận mắt 100%:** Thẻ sản phẩm đứng đúng tại cột của mình (`translateX = 0px`), chỉ nâng êm từ dưới lên `24px` (`16px` trên Mobile), kết hợp **ngẩng mở phối cảnh 3D tinh tế (`perspective(1050px) rotateX(7.5deg) scale3d(0.962, 0.962, 1)` → `rotateX(0deg) scale3d(1, 1, 1)`)** như đặt hộp quà cao cấp êm ái lên kệ kính.
2. **Nhịp làn sóng chéo mềm mại (`Diagonal Velvet Wave Stagger`):** Các thẻ trong tầm nhìn nổi lên nối tiếp nhau theo làn sóng chéo mượt từ trái sang phải (`col * 36ms + rowInBatch * 54ms`), tự động rút ngắn thời gian tinh tế khi người dùng cuộn nhanh để không bao giờ phải chờ hàng trống!
3. **Vệt Ánh Lụa Lướt Nhẹ Khi Đặt Xuống Kệ (`Landing Silk Sheen`):** Bỏ hoàn toàn hiệu ứng bắn giọt nước (`liquid-splash.ts`), thay bằng một dải ánh sáng lụa ngọc trai – vàng champagne cực mảnh trượt chéo nhẹ qua bề mặt thẻ đúng khoảnh khắc thẻ vừa đáp êm xuống kệ rồi tắt hẳn.
4. **Quy tắc Vàng Chống Mỏi Mắt (`One-Shot Calm Memory`):** Thẻ nào đã hiện lên kệ rồi sẽ **giữ nguyên vững vàng 100%**, khách cuộn lên – cuộn xuống bao nhiêu lần để so sánh giá cũng không bị ẩn đi diễn lại! Chỉ khi khách đổi Danh mục / Bộ lọc / Sắp xếp (`revealKey` thay đổi) thì làn sóng mới diễn lại tươi mới.
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cùng các container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`.
2. **Kỷ luật Độ Mượt 120fps, Tương Thích Hover/Fly-to-Cart & An Toàn SSR:**
   - **Không bao giờ ẩn thẻ trong SSR HTML** hoặc khi người dùng bật `prefers-reduced-motion: reduce`; các thẻ đã nằm sẵn trong màn hình đầu tiên (`above-the-fold`) lúc vừa mở trang phải hiển thị sắc nét ngay lập tức (`0ms` chờ) để điểm `LCP` nhanh tuyệt đối!
   - Sử dụng **Web Animations API (`Element.animate` chạy trên GPU Compositor với `fill: "backwards"`)**: ngay khi animation `540ms` kết thúc, thuộc tính `transform` và `will-change` trên thẻ phải hoàn toàn sạch trắng (`none`) để hiệu ứng nghiêng 3D khi hover thẻ, hiệu ứng sản phẩm bay vào giỏ (`cart-motion-provider.tsx`) và các modal/button bên trong hoạt động nguyên vẹn 100%!
   - Không còn dịch chuyển ngang (`dx = 0`), nên **an toàn tuyệt đối `0px` tràn ngang** trên mọi trang (`/`, `/products`, `/sale`, `/combos`, `/vouchers`, `/wishlist`) và trên mọi khung hình điện thoại `360px–430px`.
</strict_rules>

---

<implementation_blueprint>

## 1. TÁI THIẾT KẾ TOÁN HỌC ĐƯỜNG CONG NHUNG 3D (`apps/storefront/src/lib/card-flight.ts`)

Viết lại `apps/storefront/src/lib/card-flight.ts` sạch gọn, thuần toán học (không phụ thuộc DOM) để điều khiển đường cong **`3D Velvet Wave`**:

1. **Thông số vật lý tinh tuyển (Sang, Êm, Không Nẩy Giật):**
   - **Khoảng nâng dọc (`liftPx`):** Desktop `26px`, Mobile `16px`, trong Panel cuộn hẹp (`MiniCartDrawer`) `12px`. (Nếu người dùng đang cuộn từ dưới ngược lên vào vùng chưa từng mở thì `liftPx` mang dấu âm nhẹ `-16px` để luôn thuận chiều mắt nhìn!).
   - **Góc ngẩng mở 3D (`tiltXDeg`):** Bắt đầu nghiêng nhẹ về sau `7.5deg` dưới `perspective(1050px)` (`4.5deg` trên Mobile), mở phẳng mượt mà về đúng `0deg` mà **không vượt quá `1.0` ở `scale3d`** (bắt đầu từ `scale = 0.962` → tiến êm tới đúng `1.000` để chữ và giá tiền trên thẻ không bao giờ bị nhòe do upscale > 1!).
   - **Đường cong giảm chấn nhung (`Velvet Quintic Out`):**
     - Độ trong suốt `opacity` mở nhanh và mượt từ `0.01` lên `1.0` trong `38%` thời gian đầu (không có cảm giác mờ đục kéo dài).
     - Chuyển vị dọc `y`, góc `rotateX` và `scale` trượt theo đường cong giảm tốc bậc 5 êm như nhung (`1 - (1 - t)^4.2`), dừng lại nhẹ tựa lông hồng tại đích `(0px, 0deg, scale 1)`.
2. **Nhịp Độ Thích Ứng Tốc Độ Cuộn (`velvetTempo(scrollPxPerSec, isMobile)`):**
   - Khi cuộn thong thả (`0 px/s`): `duration = 560ms` (Mobile `420ms`), độ trễ giữa hai cột kề nhau `colGap = 38ms` (Mobile `28ms`), giữa hai hàng `rowGap = 56ms`.
   - Khi cuộn nhanh (`>= 2200 px/s`): tự động rút gọn mượt mà về `duration = 320ms`, `colGap = 16ms`, `rowGap = 24ms` (tổng độ trễ cả đợt `maxSpread <= 240ms`) để người mua cuộn nhanh tới đâu kệ hàng hiện ra gọn gàng kịp mắt tới đó!
3. **Hàm Tính Độ Trễ Làn Sóng Chéo (`waveStaggerDelays(slots, cols, colGap, rowGap, maxSpread)`):**
   - Trong một đợt thẻ vừa chạm ngưỡng khung nhìn, sắp xếp thứ tự từ hàng trên xuống hàng dưới và từ cột trái sang cột phải (`col = 0 .. cols - 1`):
     `rawDelay = localRow * rowGap + slot.col * colGap`
   - Nếu đợt có nhiều thẻ cùng xuất hiện làm `max(rawDelay) > maxSpread`, tự nén tuyến tính tất cả delay vừa khít trong `maxSpread` để cả kệ hàng lên hình nhịp nhàng như một dải lụa!

---

## 2. NÂNG CẤP `RevealGrid` & HIỆU ỨNG VỆT ÁNH LỤA LƯỚT NHẸ (`apps/storefront/src/components/reveal-grid.tsx` & `globals.css`)

1. **Mở rộng phạm vi mượt mà cho toàn bộ các kệ sản phẩm trên Storefront:**
   - Bỏ giới hạn cũ `const flyEnabled = pathname === "/";`! Cho phép `RevealGrid` hoạt động đồng nhất trên tất cả các trang kệ hàng (`/`, `/products`, `/sale`, `/combos`, `/vouchers`, `/wishlist`), vì hiệu ứng mới đứng đúng tại ô (`0px` tràn ngang) và chỉ chạy **1 lần duy nhất (`One-Shot`)** cho mỗi thẻ!
2. **Cơ chế `One-Shot Calm Memory` (Tuyệt đối không ẩn lại khi cuộn lên xuống):**
   - Các thẻ đã nằm trong khung nhìn đầu tiên lúc vừa tải trang (`rect.top < window.innerHeight - 16 && rect.bottom > viewTop`) được đánh dấu đã hiện ngay lập tức (`seenRef`), **không chạy animation lúc mới mở trang** để trang chủ hiện tức thì không chớp!
   - Chỉ những thẻ nằm bên dưới màn hình (`offScreen`) mới đặt `data-fly-pending="true"`.
   - Khi thẻ đi vào khung nhìn (`intersectionRatio >= 0.08` hoặc dừng cuộn lấp ló), kích hoạt `card.animate(keyframes, { duration, delay, fill: "backwards" })`, gỡ `data-fly-pending`, và **`observerRef.current?.unobserve(card)` vĩnh viễn cho tới khi `revealKey` thay đổi**! Tuyệt đối xóa bỏ đoạn logic cũ gọi `wait(target)` khi `!isIntersecting`!
3. **Vệt Ánh Lụa Lướt Nhẹ Khi Đặt Xuống Kệ (`Silk Specular Sweep` — Thay Cho Giọt Nước Bắn Cũ):**
   - Khi thẻ bắt đầu đáp xuống kệ (khoảng `55%` thời gian animation, chỉ kích hoạt khi tốc độ cuộn vừa phải `< 1800 px/s` để thật tinh tế), gắn thuộc tính ngắn hạn `data-velvet-sheen="true"` lên thẻ (tự gỡ sạch cùng lúc `anim.finished`):
     - Trong `apps/storefront/src/app/globals.css`, định nghĩa `sf-reveal-grid > [data-velvet-sheen="true"]::after` (pointer-events: none, bo theo `border-radius: inherit`): một dải ánh sáng chéo mảnh như tơ lụa (`linear-gradient(112deg, transparent 28%, rgba(255, 251, 235, 0.52) 48%, rgba(167, 243, 208, 0.24) 54%, transparent 72%)`) lướt êm từ góc trái trên sang phải dưới bằng `transform: translate3d(-120%, 0, 0) -> translate3d(120%, 0, 0)` trong `480ms` rồi biến mất hoàn toàn!
4. **Dọn Sạch Hoàn Toàn Lớp Bắn Giọt Nước Rối Mắt (`liquid-splash`):**
   - Gỡ bỏ lời gọi `splashRow` khỏi `reveal-grid.tsx`, gỡ `<div id={SPLASH_LAYER_ID} ... />` khỏi `apps/storefront/src/components/site-shell.tsx`, xóa file `apps/storefront/src/lib/liquid-splash.ts` (sau khi kiểm tra không còn file nào import) và dọn các class `.sf-splash`, `.sf-droplet-ripple`, `.sf-droplets` dư thừa trong `apps/storefront/src/app/globals.css` để mã nguồn sạch tinh tươm theo đúng quy tắc không giữ code chết của `AGENTS.md`!

---

## 3. CẬP NHẬT UNIT TEST & DEPLOY LÊN PRODUCTION (`https://shop.ducnamdev.site`)

1. **Cập nhật bộ Unit Test (`apps/storefront/tests/unit/card-flight.test.mjs`):**
   - Cập nhật đầy đủ các bài test trong `tests/unit/card-flight.test.mjs` để kiểm định chặt chẽ toán học của `3D Velvet Wave Rise`:
     - Frame đầu tiên có `x === 0`, `y === liftPx`, `scale === 0.962`, `rotateX === tiltXDeg`, `opacity <= 0.02`; frame cuối cùng đạt chính xác `opacity === 1`, `x === 0`, `y === 0`, `scale === 1`, `rotateX === 0`.
     - Trong suốt hành trình `x` luôn bằng `0` (không bao giờ bay ngang) và `scale` tăng đơn điệu không bao giờ vượt quá `1.0` (giữ chữ sắc nét tuyệt đối).
     - `waveStaggerDelays` tạo đúng thứ tự làn sóng chéo trái → phải, trên → dưới và luôn nằm gọn trong `maxSpread`.
     - `velvetTempo` giảm mượt khi tốc độ cuộn tăng mà không có bậc nhảy gãy khúc.
2. **Chạy trọn bộ kiểm thử kỹ thuật:**
   - Chạy `npm run test:unit`, `npm run lint`, `npx tsc --noEmit` và `npm run build` trong `apps/storefront` đạt **PASS 100%**.
   - Mở trình duyệt kiểm tra thực tế trên cả Desktop (`1440×900`) và Mobile (`375×812`) tại Trang chủ (`/`), Danh sách sản phẩm (`/products`), Bộ Combo (`/combos`) và Khuyến mãi (`/sale`): xác nhận kệ hàng nổi lên êm như nhung theo làn sóng 3D kèm ánh lụa lướt nhẹ, cuộn lên – xuống mượt mà không bao giờ ẩn đi bay lại, và bấm `Thêm vào giỏ` vẫn bay vào giỏ hàng hoàn hảo.
3. **Deploy lên `server-pc` (`https://shop.ducnamdev.site`):**
   - Đồng bộ mã nguồn `apps/storefront` lên `server-pc`, rebuild container `storefront` thuộc project `infra`.
   - Kiểm tra trực tiếp `https://shop.ducnamdev.site` trả HTTP 200 và vận hành mượt mà; xác nhận `9router` (`localhost:20128`) và các container `tp-*` trên `server-pc` nguyên vẹn 100%.
</implementation_blueprint>
