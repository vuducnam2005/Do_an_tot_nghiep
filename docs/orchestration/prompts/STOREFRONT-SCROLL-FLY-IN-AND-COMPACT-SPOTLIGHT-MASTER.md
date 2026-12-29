# SIÊU PROMPT — HIỆU ỨNG CUỘN LƯỚT ĐẾN ĐÂU SẢN PHẨM BAY MƯỢT VỀ ĐÚNG VỊ TRÍ (120FPS SPRING FLY-IN) & THU GỌN TINH TẾ CẶP BANNER SPOTLIGHT

<context>
Bạn là Principal Frontend Motion & Performance UI Engineer thực hiện nâng cấp độ mượt chuyển động cho **Cửa Hàng Trực Tuyến (`apps/storefront`)** trong dự án **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`).

Nhiệm vụ này tập trung giải quyết chính xác **2 mục tiêu thẩm mỹ & cảm giác lướt cốt lõi**:
1. **Hiệu ứng Cuộn Lướt Tới Đâu Sản Phẩm Bay Mượt Về Đúng Vị Trí (`Velocity-Adaptive Spatial Product Fly-In`):** Thay thế hiệu ứng nhích `14px` mờ nhạt hiện tại trong `reveal-grid.tsx` / `scroll-reveal.tsx` bằng hệ thống diễn hoạt không gian mượt như lụa ở 60/120fps — khách kéo/lướt trang đến đâu, từng hàng thẻ sản phẩm (và thẻ ưu đãi/combo/danh mục) bay hội tụ từ quỹ đạo không gian bên ngoài hạ cánh êm ái, chuẩn xác vào đúng ô lưới của nó theo nhịp cuộn!
2. **Thu gọn diện tích Cặp Banner Đôi (`HomePromoSpotlightDuo` — *"Săn mã tại Kho Voucher"* & *"Mua nhanh theo bộ combo"*):** Hiện tại `.duo-stage` đang cao tới `256px+` với chữ `30px` và cụm vé/đĩa quá khổ chiếm quá nhiều diện tích màn hình. Cần thu gọn chiều cao xuống khoảng **`~168px–176px` trên Desktop** (`~33%` gọn hơn!), căn tỷ lệ lại toàn bộ chữ, nút, 3 tấm vé bay và 3 đĩa sản phẩm thật cân đối, tinh xảo và mượt mà hơn nữa.
</context>

<strict_rules>
1. **Bảo toàn hạ tầng & quy tắc hệ thống:**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc đụng tới tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` (`server-pc`).
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` / `git push --force`.
   - Giữ nguyên `.product-media-stage` nền trắng studio `#FFFFFF !important` sắc nét; tuân thủ CSP (`next.config.ts`, không nhúng thư viện/CDN ngoài); 100% tiếng Việt chuẩn; không hiển thị bất kỳ nhãn cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
2. **Kỷ luật Hiệu Năng Mượt Tuyệt Đối (Locked 60/120fps & CLS = 0):**
   - **CHỈ** animate `transform` (`translate3d`, `scale`, `rotate`) và `opacity` trên tầng GPU compositor. **CẤM TUYỆT ĐỐI** animate `top`, `left`, `width`, `height`, `margin`, `padding` hay `filter: blur(...)` gây Layout Shift (`CLS = 0.000` bắt buộc!).
   - **CẤM** gắn listener `scroll` chạy `getBoundingClientRect()` đồng bộ trên hàng trăm thẻ mỗi pixel cuộn gây nghẽn main thread! Phải kết hợp `IntersectionObserver` thông minh với bộ đo vận tốc cuộn nhẹ (`scroll velocity tracker` qua `passive: true` + `requestAnimationFrame`) và Web Animations API (`Element.animate`) / CSS GPU Spring.
   - Không bao giờ để thẻ sản phẩm bị kẹt ở trạng thái `opacity: 0` (vô hình) nếu JS chưa hydrate hoặc khi người dùng bật `prefers-reduced-motion: reduce`.
   - Sau khi thẻ đã hạ cánh xong vào đúng vị trí, phải giải phóng hoàn toàn `transform` (`fill: "none"` hoặc dọn `will-change`) để hiệu ứng `hover` nâng thẻ và `Fly-to-Cart` hoạt động trơn tru 100%, không bị xung đột transform!
</strict_rules>

---

<implementation_plan>

## HẠNG MỤC 1 — ĐỘNG CƠ "KÉO LƯỚT ĐẾN ĐÂU SẢN PHẨM BAY MƯỢT VỀ ĐÚNG VỊ TRÍ" (`apps/storefront/src/components/reveal-grid.tsx`, `scroll-reveal.tsx`, `globals.css` & toàn bộ Lưới Sản Phẩm)

### 1.1. Chẩn đoán điểm yếu của `reveal-grid.tsx` hiện tại
- Trong `apps/storefront/src/components/reveal-grid.tsx` hiện nay, hàm `rise()` chỉ dịch `translate3d(0, 14px, 0)` trong `420ms` — quãng đường `14px` quá ngắn nên mắt thường hầu như không cảm nhận được chuyển động bay, hơn nữa mọi cột đều đi thẳng đứng một kiểu khô khan và khi thẻ mới lọt vào viewport mới bắt đầu gán `fill: "backwards"` dễ gây nháy 1 frame đầu.

### 1.2. Kiến Trúc Quỹ Đạo "Sản Phẩm Bay Từ 2 Bên Trái & Phải Qua" Đáp Về Đúng Vị Trí (`Lateral Two-Sided Wing Fly-In Engine — 120fps`)
Nâng cấp toàn diện `RevealGrid` (và áp dụng cho toàn bộ lưới sản phẩm, thẻ ưu đãi, danh mục trên toàn Shop) theo đúng hiệu ứng **bay mượt từ 2 bên trái – phải hội tụ vào đúng vị trí khi kéo lướt tới**:

1. **Quỹ Đạo Bay Ngang Từ 2 Bên Cánh Vào Tâm Khung Lưới (`Left-Wing & Right-Wing Lateral Glide`):**
   - Bọc vùng chứa lưới với `overflow-x: clip` (hoặc tận dụng `body.overflow-x-clip` sẵn có, tuyệt đối không dùng `overflow: hidden` cắt mất bóng đổ dọc `box-shadow` của thẻ!) để khi sản phẩm bay từ 2 bên mép ngoài vào **không bao giờ sinh thanh cuộn ngang** trên cả Desktop lẫn Mobile!
   - Với mỗi hàng thẻ khi người dùng kéo lướt trang chạm tới, chia tự động các thẻ trong hàng thành **2 cánh Trái & Phải** dựa trên vị trí cột trong hàng (`colIndex` so với tâm hàng `(cols - 1) / 2`):
     - **Nửa Cánh Trái (`colIndex < center`):** Bay lướt mượt mà **từ bên trái sang phải** vào đúng ô của mình:
       - Điểm xuất phát: `translate3d(-88px, 12px, 0) scale(0.93)` (`opacity: 0`) *(trên Mobile 2 cột dùng `-56px` vừa vặn tinh tế; thẻ càng sát mép ngoài cùng bên trái có biên độ bay `-96px`, thẻ sát tâm hơn `-68px` tạo hiệu ứng xếp lớp chiều sâu tuyệt đẹp!)*.
       - Điểm lướt đệm (`76%` thời gian): `translate3d(3px, 0px, 0) scale(1.006)` (`opacity: 1`) — lướt êm qua vị trí một hair-pixel như có quán tính không khí thật rồi khép nhẹ vào tâm.
       - Điểm hạ cánh (`100%`): `translate3d(0, 0, 0) scale(1)` (`transform: none`) — khóa chính xác tuyệt đối vào đúng vị trí ô lưới!
     - **Nửa Cánh Phải (`colIndex > center`):** Bay lướt đối xứng **từ bên phải sang trái** vào đúng ô của mình:
       - Điểm xuất phát: `translate3d(+88px, 12px, 0) scale(0.93)` (`opacity: 0`) *(thẻ mép ngoài cùng bên phải `+96px`, thẻ kế trong `+68px`; Mobile `+56px`)*.
       - Điểm lướt đệm (`76%`): `translate3d(-3px, 0px, 0) scale(1.006)` (`opacity: 1`).
       - Điểm hạ cánh (`100%`): `translate3d(0, 0, 0) scale(1)` (`transform: none`).
     - **Trường hợp lưới có số cột lẻ (ví dụ 5 cột trên `xl` hoặc 3 cột trên `md` — cột chính giữa `colIndex === center`):** Luân phiên theo chỉ số hàng (`rowIndex % 2 === 0` thì lướt nhẹ từ bên trái qua `-54px`, hàng kế tiếp lướt nhẹ từ bên phải qua `+54px`) để **100% mọi sản phẩm đều mang chuyển động bay từ 2 bên qua**, không có thẻ nào đứng đơ hay chỉ nhích dọc!
   - **Thứ tự nhịp sóng 2 cánh (`Symmetric Wing Stagger`):** Trong cùng một hàng, cặp thẻ hai bên bay khép cánh đồng điệu nối tiếp nhau cách nhịp nhẹ (`45ms–55ms` từ trong ra ngoài hoặc từ ngoài khép vào tâm) tạo cảm giác hai dải lụa sản phẩm lướt từ 2 bên màn hình ghép khít vào kệ cực kỳ bắt mắt và sang trọng!
2. **Thích Ứng Thông Minh Theo Tốc Độ Kéo Lướt Của Tay (`Velocity-Adaptive Timing & Stagger`):**
   - Theo dõi nhẹ vận tốc cuộn `scrollSpeedPxPerSec` (chỉ đọc `window.scrollY` trong 1 listener `{ passive: true }` dùng chung toàn trang, tốn `0.01ms`):
     - **Khi khách lướt chậm rãi thưởng thức (`< 700 px/s`):** Thời gian bay thư thái, sang trọng **`720ms`**, độ trễ nối tiếp từng thẻ trong hàng (`stagger`) = **`58ms`**, đường cong giảm tốc siêu mượt **`cubic-bezier(0.16, 1, 0.3, 1)`** (Expo-Out pha đệm lò xo cực êm, không giật nảy thô).
     - **Khi khách vuốt/kéo nhanh (`700 – 2200 px/s`):** Tự động rút gọn mượt thời gian bay về **`520ms`** và `stagger` về **`28ms`** để sản phẩm luôn bay kịp ngay dưới tầm mắt khách, không bao giờ để khách kéo tới nơi mà thấy khoảng trống phải chờ!
     - **Khi khách kéo thanh cuộn cực nhanh (`> 2200 px/s`):** Hạ cánh nhanh gọn trong **`360ms`**, `stagger` `14ms` cực kỳ nhạy bén!
3. **Chống Nháy Frame Đầu Tuyệt Đối (`Zero First-Frame Flash`):**
   - Những thẻ nằm **ngoài màn hình bên dưới** khi vừa mount sẽ được đặt sẵn trạng thái chờ chuẩn bằng inline/data attribute (`data-fly-pending="true"`) trước khi sơn khung hình đầu (`useLayoutEffect`), và ngay khoảnh khắc mép trên của thẻ chạm ngưỡng `rootMargin: "0px 0px -24px 0px"` khi người dùng kéo tới, Web Animations API kích hoạt chuyến bay đồng thời xóa ngay `data-fly-pending` để thẻ hiện hình và bay mượt 100% không bao giờ chớp nháy! (Nếu `IntersectionObserver` không hỗ trợ hoặc `prefers-reduced-motion: reduce`, không bao giờ gắn `data-fly-pending` để trang luôn hiển thị đầy đủ 100%).
4. **Phủ Sóng Đồng Bộ Trên Toàn Bộ Các Kệ & Trang Của Shop:**
   - Kiểm tra và bọc/áp dụng `RevealGrid` nâng cấp cho **100% lưới sản phẩm và thẻ ưu đãi** để kéo đến đâu trên toàn bộ website cũng thấy hiệu ứng bay mượt đồng bộ:
     - **Trang chủ (`apps/storefront/src/app/page.tsx`):** Ô Danh mục nổi bật (10 danh mục bay hội tụ như bàn phím lụa), Kệ Giá tốt lô cận hạn (`expiry-deals-shelf.tsx`), Kệ Sản phẩm nổi bật, Kệ Đã xem gần đây (`recently-viewed-shelf.tsx`), Kệ Đang khuyến mãi, Toàn bộ các kệ Ngành hàng (`category_shelves`), và lưới Khám phá toàn bộ sản phẩm (`home-explore-catalog.tsx` — kể cả mỗi khi bấm *"Xem thêm sản phẩm"* hoặc lọc nhanh!).
     - **Trang Danh sách sản phẩm (`apps/storefront/src/app/products/page.tsx`):** Toàn bộ lưới sản phẩm khi cuộn xuống VÀ mỗi khi khách đổi Danh mục / Sắp xếp / Chuyển trang!
     - **Trang Khuyến mãi (`/sale`), Chuyên trang Combo (`/combos`) và Kho Voucher (`/vouchers`):** Toàn bộ thẻ sản phẩm giảm giá, thẻ bộ Combo và thẻ Voucher đều bay mượt về đúng vị trí khi kéo lướt hoặc chuyển tab lọc!

---

## HẠNG MỤC 2 — THU NHỎ GỌN GÀNG, CÂN ĐỐI & MƯỢT HƠN CẶP BANNER SPOTLIGHT ĐÔI (`apps/storefront/src/components/home-promo-spotlight-duo.tsx` & `apps/storefront/src/app/globals.css`)

Thu gọn diện tích của khối `HomePromoSpotlightDuo` (*"Săn mã tại Kho Voucher"* & *"Mua nhanh theo bộ combo"*) để thanh thoát, sang trọng như 2 dải trang sức ngang, không còn choáng chỗ trên Trang chủ:

1. **Thu Gọn Chiều Cao & Khoảng Đệm ~34% (`Compact Jewel Proportions`):**
   - Trên Desktop / Tablet (`@media (min-width: 640px)` trong `globals.css`):
     - Giảm `.duo-stage` `min-height` từ `256px` xuống **`168px` – `176px`** (Mobile từ cao kềnh càng xuống gọn gàng ~`148px` bố cục ngang thông minh hoặc 2 cột tinh gọn thay vì xếp chồng quá cao!).
     - Thu gọn `padding` từ `28px 24px 28px 30px` xuống **`18px 20px 18px 22px`**, bo góc `rounded-2xl` (`18px`) sắc sảo, tinh tế.
     - Thu gọn chữ tiêu đề `.duo-title` từ `30px` xuống **`20px` (lg: `21.5px`)** để nằm gọn đẹp trên **1–2 dòng thanh thoát**, chữ mô tả `.duo-text` từ `15px` xuống **`13px`** (`leading-relaxed`), nút `.duo-action` gọn sắc nét (`height: 36px`, `padding: 0 16px`, `font-size: 12.5px`).
2. **Tỷ Lệ Hóa Lại Cụm 3 Vé Bay & 3 Đĩa Combo Cho Tinh Xảo, Không Tràn Mé:**
   - **Bên thẻ Kho Voucher (`duo-treasure`):**
     - Thu gọn kích thước mỗi tấm vé `.duo-ticket` từ `176×82px` xuống **`132×58px`** (`margin: -29px 0 0 -66px`), chữ mệnh giá vé (`-15K`, `-10%`, `-35K`) cỡ `19px` sắc nét, tọa độ xòe quạt 3 vé thu gọn vừa vặn trong khung `172px` (`translate: -34px -46px`, `38px -2px`, `-28px 46px`), đồng xu vàng `.duo-coin` thu nhỏ tinh xảo `16px–24px`.
   - **Bên thẻ Combo (`duo-feast`):**
     - Thu gọn đĩa trung tâm `.duo-plate-1` từ `128×128px` xuống **`88×88px`** (`margin: -44px 0 0 -44px`, `translate: 0 -28px`), hai đĩa hai bên `.duo-plate` từ `104×104px` xuống **`70×70px`** (`margin: -35px 0 0 -35px`, `translate: -66px 16px` và `66px 16px`), nút dấu `+` `.duo-link` gọn `22×22px`, vòng sóng `.duo-ring` `106×106px`, nhãn tên bộ combo `.duo-set-name` mảnh gọn (`font-size: 11px`, `padding: 3px 10px`, `max-width: 235px`).
     - Tinh chỉnh lại dải màu nền của thẻ `duo-feast` cho sang và ăn nhập mượt hơn với thẻ lục bảo bên trái (dùng tông Hổ Phách Nâu Đỏ Rượu Vang Hoàng Gia dịu ấm / Terracotta Champagne thanh lịch thay vì đỏ gắt).
3. **Làm Mượt Tuyệt Đối Chuyển Động Nghiêng Theo Chuột (`Damped Spring Parallax`):**
   - Trong `SpotlightCard` (`home-promo-spotlight-duo.tsx`), hiện tại `handleMove` gán thẳng `artRef.current.style.transform` tức thời và `handleLeave` xóa trắng `""` làm cụm vé/đĩa bị giật nhẹ khi chuột ra khỏi mép thẻ!
   - Hãy nâng cấp `.duo-art-lean` có `transition: transform 460ms cubic-bezier(0.16, 1, 0.3, 1)` (cập nhật biến CSS `--lean-x`, `--lean-y` qua `requestAnimationFrame`, biên độ tinh tế `±8px`) để khi rê chuột vào hay rời chuột ra, cả cụm vé vàng và 3 đĩa món ăn **trôi bồng bềnh êm như lơ lửng trong nước**!

---

## HẠNG MỤC 3 — TINH CHỈNH ĐỒNG BỘ ĐỘ MƯỢT VI TƯƠNG TÁC TRÊN THẺ SẢN PHẨM & CUỘN TRANG (`product-card.tsx`, `scroll-reveal.tsx`, `globals.css`)

1. **Làm Mượt Đường Cong Vật Lý Khi Di Chuột Lướt Nhanh Qua Hàng Loạt Thẻ Sản Phẩm (`ProductCard` Hover Physics):**
   - Cập nhật transition nâng thẻ của `ProductCard` và các thẻ danh mục sang đường cong giảm tốc bậc 5 **`420ms cubic-bezier(0.16, 1, 0.3, 1)`** cho `transform` và `box-shadow` (thay cho `duration-200` gắt cũ) — giúp khi người dùng quét chuột ngang qua 5 sản phẩm liên tiếp, các thẻ nâng lên và hạ xuống mềm mại như phím đàn grand piano!
2. **Nâng Cấp `ScrollReveal` (Cho Tiêu Đề Kệ & Khối Lớn):**
   - Đồng bộ đường cong `620ms cubic-bezier(0.16, 1, 0.3, 1)` (`translate3d(0, 26px, 0)` → `translate3d(0, 0, 0)`) để tiêu đề của kệ vừa trượt êm lên là các thẻ sản phẩm bên trong bay hội tụ nối tiếp nhau thành một bản giao hưởng chuyển động liền mạch!

</implementation_plan>

---

<verification_checklist>
Bắt buộc thực hiện đầy đủ và quan sát kết quả thực tế trước khi báo cáo:

1. **Static Build Gates (`0 error`):**
   - Chạy `npm run typecheck` (`tsc --noEmit`), `npm run lint` (`eslint`), và `npm run build` (`next build`) tại `apps/storefront` đạt **`0` lỗi**.
2. **Kiểm Thử Trực Quan & Đo Kích Thước / Độ Mượt Trên Trình Duyệt Thật (Playwright):**
   - Kiểm tra trên **Desktop (`1440×900`)** và **Mobile (`390×844`)**:
     1. **Đo chiều cao thực tế `HomePromoSpotlightDuo`:** Khẳng định chiều cao thẻ trên Desktop đã thu gọn đẹp trong khoảng **`164px – 184px`** (giảm ~32%+ so với `256px+` cũ), chữ, nút, 3 vé bay và 3 đĩa sản phẩm nằm gọn sắc nét trong khung, không tràn, không đè chữ.
     2. **Kiểm chứng hiệu ứng Cuộn Lướt Sản Phẩm Bay Về Đúng Vị Trí:** Cuộn từ đầu xuống cuối Trang chủ (`/`), trang `/products`, `/sale`, `/combos`, `/vouchers` → xác nhận các hàng sản phẩm bay hội tụ mượt mà từ quỹ đạo hai bên/chiều sâu về đúng ô lưới (`transform: none` sau khi đáp xong), bấm thử `Hover` và `Thêm vào giỏ` trên thẻ đã đáp hoạt động chuẩn 100%, `CLS = 0`, `0` thẻ nào bị kẹt mờ/ẩn, `0` lỗi Console, `0` lỗi HTTP `>= 400`.
3. **Triển Khai Lên Máy Chủ `server-pc` (nếu thực thi bao gồm deploy):**
   - Build và cập nhật container `storefront` dưới đúng Compose project `infra` trên `server-pc` (bảo toàn tuyệt đối `tp-9router`, PostgreSQL và các dịch vụ khác), kiểm tra HTTPS thực tế tại **`https://shop.ducnamdev.site`**.
</verification_checklist>

---

<report_format>
Báo cáo ngắn gọn, trung thực bằng tiếng Việt gồm 6 mục:
1. **Đã làm gì** (chi tiết động cơ cuộn bay hội tụ theo cột & vận tốc cuộn + thu gọn tinh xảo cặp Banner Spotlight Đôi + làm mượt hover vật lý toàn trang).
2. **Những file đã sửa** (kèm đường dẫn đầy đủ).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (`typecheck`, `lint`, `build`, kích thước đo thực tế của Banner Spotlight trước/sau và độ mượt cuộn trang trên trình duyệt thật).
5. **Những vấn đề còn tồn tại / Blocker** (nếu có).
6. **Bước tiếp theo được đề xuất**.
</report_format>
