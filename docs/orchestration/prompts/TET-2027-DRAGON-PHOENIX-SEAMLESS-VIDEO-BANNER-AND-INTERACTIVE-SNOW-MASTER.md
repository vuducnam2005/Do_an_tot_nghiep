# SIÊU PROMPT — THAY THẾ HERO VIDEO BANNER TẾT 2027 "RỒNG BAY PHƯỢNG MÚA" LẶP VÔ TẬN MƯỢT MÀ (TẠO QUA GOOGLE FLOW) & HIỆU ỨNG TUYẾT RƠI CHILL TƯƠNG TÁC KHI LƯỚT / VUỐT TOÀN TRANG WEB

<context>
Bạn là Principal Creative Technologist, Motion Graphics Architect & Next.js Performance Engineer thực hiện nâng cấp thị giác lễ hội đỉnh cao cho trang bán hàng trực tuyến **Storefront (`apps/storefront` — `https://shop.ducnamdev.site`)** thuộc dự án **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`).

Nhiệm vụ gồm **2 trụ cột nghệ thuật & kỹ thuật trọng tâm**:
1. **Thay thế hoàn toàn Banner Video Giáng sinh 2026 hiện tại** (`apps/storefront/src/components/christmas-season-banner.tsx`, `noel-animated-tree-stage.tsx`, và slide Giáng sinh đầu tiên trong `home-hero-carousel.tsx`) bằng **Đại Cảnh Video Banner Tết 2027 — Chủ Đề "Rồng Bay Phượng Múa" Rực Rỡ, Hoàng Gia, Chạy & Lặp Liên Tục Vô Tận Mượt Tuyệt Đối (Zero-Jump-Cut Seamless Loop)** — ưu tiên mở trình duyệt vào **Google Flow (`https://labs.google/fx/tools/flow`)** để người dùng đăng nhập và tạo video Veo chất lượng điện ảnh.
2. **Trang bị cho toàn bộ trang web Storefront (`SiteShell`) hiệu ứng Tuyết Rơi Đẹp Chill & Tương Tác Vật Lý Mượt Mà (`InteractiveChillSnowfall`)**: tuyết rơi bồng bềnh đa tầng chiều sâu, phản hồi tự nhiên khi người dùng **lướt cuộn trang (`scroll`)** cũng như **di chuột / vuốt ngón tay (`swipe / pointer`)** kèm hiệu ứng hạt sương tuyết bay theo đường lướt tinh tế, sang trọng, không màu mè rối mắt, đạt chuẩn `60–120fps` không giật lag.
</context>

<strict_rules>
1. **Kỷ luật hạ tầng & an toàn hệ thống (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cùng các container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`.
   - **KHÔNG** vượt CAPTCHA hoặc tự ý thao tác qua màn hình đăng nhập tài khoản Google của người dùng: khi mở trình duyệt tới Google Flow mà gặp màn hình yêu cầu đăng nhập Google, **dừng lại ở trạng thái `PENDING_USER_ACTION`**, mời người dùng đăng nhập trực tiếp trên cửa sổ trình duyệt đang mở, sau đó tiếp tục ngay trên đúng phiên trình duyệt đó khi người dùng xác nhận xong!
   - Toàn bộ câu chữ hiển thị trên giao diện người mua 100% tiếng Việt sang trọng, chuẩn chính tả, không dùng bất kỳ nhãn cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
2. **Kỷ luật Hiệu năng Đồ họa 120fps & Tương tác Không Cản Trở (`Zero-Jank & Non-Blocking UX`):**
   - Mọi lớp Canvas tuyết rơi và hạt tương tác bắt buộc đặt `pointer-events: none` tuyệt đối — không bao giờ chặn hoặc làm trễ bất kỳ cú click nút, mở menu, gõ tìm kiếm hay vuốt cuộn trang nào.
   - **CẤM TUYỆT ĐỐI** gọi `ctx.shadowBlur` hoặc `createRadialGradient` bên trong vòng lặp `requestAnimationFrame` mỗi khung hình! Toàn bộ bông tuyết, bokeh sương lạnh và tinh thể lấp lánh phải được **nướng sẵn 1 lần (`pre-baked offscreen canvas sprites`)** theo đúng triết lý của `apps/storefront/src/lib/glow-sprites.ts`, mỗi frame chỉ gọi `ctx.drawImage(...)` (< `0.7ms/frame`).
   - Tự động tạm dừng vòng lặp Canvas & Video khi tab trình duyệt bị ẩn (`document.visibilityState !== "visible"`), tôn trọng `prefers-reduced-motion: reduce`, và có nút bật/tắt tuyết rơi tinh tế trên thanh công cụ đầu trang.
</strict_rules>

---

<architectural_blueprint>

## 1. QUY TRÌNH MỞ TRÌNH DUYỆT GOOGLE FLOW (`https://labs.google/fx/tools/flow`) TẠO VIDEO TẾT 2027 "RỒNG BAY PHƯỢNG MÚA" & HẬU KỲ VÒNG LẶP VÔ TẬN

### 1.1. Mở Trình Duyệt & Phối Hợp Đăng Nhập Với Người Dùng
1. Khởi chạy `browser` subagent (hoặc trình duyệt hiển thị trực tiếp) điều hướng tới **`https://labs.google/fx/tools/flow`**.
2. Kiểm tra trạng thái trang:
   - Nếu chưa đăng nhập tài khoản Google (hiện nút *Sign in* / trang `accounts.google.com`), **tạm dừng và thông báo ngắn gọn cho người dùng**: *"Tôi đã mở sẵn trang Google Flow trên trình duyệt. Bạn hãy đăng nhập tài khoản Google giúp tôi, đăng nhập xong nhắn tôi một câu để tôi bấm tạo video Tết 2027 Rồng Bay Phượng Múa ngay nhé!"*
   - Khi người dùng báo đã đăng nhập xong, dùng `send_message` nối tiếp đúng `conversationId` của `browser` subagent đó (không mở lại phiên trắng mới) để vào dự án mới (`New Project`) trên Google Flow, chọn tỷ lệ khung hình **Landscape `16:9`** và chất lượng cao nhất hiện có.

### 1.2. Chiến Lược Tạo Video Điện Ảnh Tết 2027 Rực Rỡ & Dễ Lặp Liên Tục Trên Google Flow
1. **Bố cục chuẩn E-Commerce Hero Banner:**
   - **1/3 khung bên trái:** Nền nhung sơn mài đỏ thẫm hoàng gia pha đêm tối ấm (`deep imperial crimson-obsidian velvet #1A0507`) thoáng đãng, có sương bụi vàng nhẹ để đặt tiêu đề chữ trắng & vàng kim cực kỳ dễ đọc, sắc nét.
   - **2/3 khung bên phải:** Đại cảnh **Rồng Vàng Hoàng Kim uy nghi (`luminous golden imperial dragon`)** và **Phượng Hoàng Lửa Ánh Kim – Ngọc Bích kiêu sa (`radiant golden-crimson & jade phoenix`)** uốn lượn bay vòng cung mềm mại hòa quyện vào nhau (**Rồng Bay Phượng Múa**) quanh bầu trời lễ hội Tết Việt Nam 2027 rực rỡ đèn lồng lụa đỏ phát sáng, cành hoa đào hồng thắm & mai vàng nở rộ, mây lành ánh kim trôi bồng bềnh và bàn gỗ sơn mài bày hộp quà Tết cao cấp ở tiền cảnh góc dưới phải.
2. **Mẹo tạo chuyển động lặp mượt ngay từ Google Flow:**
   - Nếu Google Flow trong tài khoản hỗ trợ chế độ **Frames to Video** (chọn Start Frame & End Frame): tạo/chọn 1 ảnh khung đầu 16:9 tuyệt đẹp và đặt **cùng bức ảnh đó làm cả Start Frame lẫn End Frame** để AI tự sinh chuyển động khép vòng tròn hoàn hảo!
   - Sử dụng Prompt tiếng Anh chuẩn điện ảnh sau cho Google Flow (Veo):
     ```text
     Cinematic 16:9 luxury Vietnamese Lunar New Year Tet 2027 hero banner video, seamless continuous looping motion. On the right two-thirds of the frame, a majestic luminous golden imperial dragon and a radiant fiery gold-and-crimson phoenix soar gracefully in a slow, continuous circular ribbon dance through warm glowing clouds ("Rong Bay Phuong Mua"), surrounded by floating glowing red silk lanterns, blooming golden apricot and pink peach blossoms, and shimmering golden auspicious light particles. Foreground lower-right features an elegant lacquered wooden table with luxury red-and-gold Tet gift hampers and warm tea light. The left one-third of the frame transitions smoothly into a deep dark imperial crimson-burgundy velvet backdrop (#1A0507) with subtle drifting golden bokeh dust, clean negative space for typography. Ultra-vivid festive colors, rich gold, ruby red, warm amber lighting, smooth slow-motion camera lock, photorealistic 4K commercial quality, no text, no watermark.
     ```
   - Tạo 1–2 biến thể, chọn bản có chuyển động mượt, rực rỡ, sang trọng nhất và tải file `.mp4` gốc độ phân giải cao về máy.

### 1.3. Hậu Kỳ Khép Vòng Lặp Vô Tận Bằng FFmpeg + Trình Phát Kép Crossfade (`Zero-Seam Dual-Buffer Loop`)
Để **tuyệt đối không bao giờ có hiện tượng giật khung hình hay cắt cảnh đột ngột** khi video chạy lặp đi lặp lại trên trang chủ, kết hợp đồng thời **2 lớp kỹ thuật**:

1. **Lớp 1 — Xử lý Seamless Self-Crossfade Loop bằng FFmpeg (hoặc Python PyAV/MoviePy nếu máy chưa có CLI `ffmpeg`):**
   - Dùng `ffmpeg` cắt `1.25 giây` đầu của video gốc hòa trộn mượt (`xfade=transition=fade:duration=1.25:offset=<T-1.25>`) đè lên `1.25 giây` cuối của phần thân video:
     - Nhờ vậy, **khung hình cuối cùng của file `.mp4` xuất ra khớp chính xác 100% về vị trí Rồng – Phượng – Đèn lồng – Hạt sáng với khung hình `0.00s` đầu tiên!**
   - Xuất file tối ưu chuẩn Web Streaming:
     - Video chính: **`apps/storefront/public/videos/tet-2027-dragon-phoenix-loop.mp4`** (`1280×720` hoặc `1920×1080`, `H.264 High`, `-crf 20`, `-pix_fmt yuv420p`, `-movflags +faststart`, `-an` bỏ track âm thanh để trình duyệt cho phép autoplay 100%, dung lượng gọn `2 MB – 4.8 MB`).
     - Ảnh Poster sắc nét trích từ frame đẹp nhất: **`apps/storefront/public/images/banners/tet-2027-hero-poster.webp`** (chất lượng WebP `88`, hiển thị tức thì `0ms` trong lúc video nạp nền).
     - Xuất thêm ảnh tĩnh đồng bộ cho slide/mobile fallback: **`apps/storefront/public/images/banners/hero-tet-2027-desktop.webp`** và **`hero-tet-2027-mobile.webp`**.
2. **Lớp 2 — Component Trình Phát Kép Không Độ Trễ (`apps/storefront/src/components/tet-dragon-phoenix-stage.tsx`):**
   - Ngay cả khi file `.mp4` đã nối vòng hoàn hảo, thẻ `<video loop>` mặc định của trình duyệt đôi khi khựng `50–100ms` lúc seek về `0`. Hãy giải quyết triệt để bằng **Dual-Buffer Seamless Loop**:
     - Sử dụng 2 phần tử `<video muted playsInline preload="auto">` xếp chồng khít nhau (`videoA` và `videoB`) cùng trỏ tới `/videos/tet-2027-dragon-phoenix-loop.mp4`.
     - Khi video đang phát (`active`) đi tới mốc `duration - 0.9s`, kích hoạt video dự phòng (`standby`) chạy từ `currentTime = 0` và chuyển mượt `opacity` trong `850ms` (`transition-opacity duration-700 ease-in-out`), sau đó đưa video cũ về chờ cho chu kỳ kế tiếp!
     - Tự động `pause()` cả hai khi banner cuộn ra ngoài khung nhìn (`IntersectionObserver`) hoặc khi tab ẩn (`visibilitychange`), và fallback êm sang Poster tĩnh nếu `prefers-reduced-motion: reduce` hoặc `navigator.connection?.saveData`.

---

## 2. THIẾT KẾ HERO BANNER TẾT 2027 "RỒNG BAY PHƯỢNG MÚA" RỰC RỠ TRÊN TRANG CHỦ (`apps/storefront`)

1. **Thay thế `ChristmasSeasonBanner` bằng `Tet2027SeasonBanner` (`apps/storefront/src/components/tet-2027-season-banner.tsx` & cập nhật `apps/storefront/src/app/page.tsx`):**
   - Xóa bỏ hoàn toàn nội dung *"Mùa Giáng sinh 2026 — Giáng sinh ấm áp Đủ đầy từng bữa tiệc"* cũ.
   - **Thiết kế thẩm mỹ Hoàng Gia Xuân Đinh Mùi 2027:**
     - Khung bo góc `rounded-2xl md:rounded-3xl`, nền sơn mài đỏ ruby thẫm (`#190507`) có viền ánh vàng kim tinh tế (`border border-[#F5D07A]/35 shadow-[0_16px_42px_rgba(45,6,12,0.32)]`).
     - Lớp màng chuyển sắc bên trái (`left readability veil`) hòa màu chuẩn xác từ `#190507` (0% → 32%) tan dần sang trong suốt ở `64%` để toàn bộ cảnh **Rồng Bay Phượng Múa** bên phải hiển thị rực rỡ, nguyên vẹn 100% không bị chữ đè hay cắt mất đầu Rồng / cánh Phượng!
     - **Huy hiệu mở đầu (Eyebrow Pill):** Viền ánh kim lấp lánh nhẹ `border-[#F7D788]/60 bg-[#2A080D]/75 text-[#FDE68A]` với biểu tượng hoa xuân / ánh sao vàng:
       **`Chào Xuân Đinh Mùi · Tết Đoàn Viên 2027`**
     - **Tiêu đề chính giàu khí thế & sang trọng:**
       - Dòng 1 (Trắng ngọc trai sắc nét): **`Khai Xuân Rực Rỡ`**
       - Dòng 2 (Chuyển sắc Vàng Hoàng Kim `bg-gradient-to-r from-[#FFF3C4] via-[#FCD34D] to-[#F59E0B] bg-clip-text text-transparent`): **`Đủ Đầy Lộc Tết Sum Vầy`**
     - **Đoạn dẫn ấm áp, gắn với chi nhánh đang chọn:**
       *"Sắm trọn bánh kẹo, giỏ quà biếu, đồ uống tiệc và nguyên liệu mâm cỗ đầu năm. Đặt trực tuyến nhanh chóng, nhận tại [Cơ sở đang chọn] hoặc giao tận nơi."*
     - **Cặp nút hành động (CTA) nổi bật:**
       - Nút chính (Đỏ son ánh kim sang trọng `bg-gradient-to-r from-[#C8102E] via-[#DC2626] to-[#B91C1C]` viền sáng vàng mảnh `ring-1 ring-[#FDE68A]/45`, có hiệu ứng lướt sáng `sf-btn-sheen`): **`Sắm bánh kẹo & Quà Tết`** → dẫn tới danh mục `Bánh kẹo`.
       - Nút phụ (Kính mờ viền ánh vàng `border-[#FDE68A]/45 bg-black/25 text-[#FFFBEB] hover:bg-[#FDE68A]/15`): **`Xem bộ Combo & Đồ uống →`** → dẫn tới `/combos` (hoặc danh mục `Bia & đồ uống tiệc`).
   - **Bố cục Mobile (`< 768px`):** Thiết kế gọn đẹp, phần chữ Tết đỏ son ánh vàng ở trên cân đối và khung Video Rồng Bay Phượng Múa `aspect-[16/10]` tràn viền sắc nét ngay bên dưới, không bị cắt khuất chủ thể chính.
2. **Đồng bộ `HomeHeroCarousel` (`apps/storefront/src/components/home-hero-carousel.tsx`):**
   - Cập nhật slide mặc định đầu tiên (`slide-noel-2026` → `slide-tet-2027`) từ chủ đề Giáng sinh sang chủ đề Tết 2027 đồng bộ `TetDragonPhoenixStage` và ảnh `hero-tet-2027-desktop.webp` / `hero-tet-2027-mobile.webp` để dù CMS bật section `seasonal` hay `hero_carousel` thì toàn bộ cửa hàng đều nhất quán chủ đề Tết 2027, không còn sót bất kỳ banner Giáng sinh cũ nào!

---

## 3. HIỆU ỨNG TUYẾT RƠI ĐẸP CHILL & TƯƠNG TÁC MƯỢT KHI LƯỚT / VUỐT TOÀN TRANG WEB (`InteractiveChillSnowfall`)

Xây dựng hệ thống **`InteractiveChillSnowfall`** (`apps/storefront/src/components/interactive-chill-snowfall.tsx`) gắn trực tiếp vào **`SiteShell`** (`apps/storefront/src/components/site-shell.tsx`) phủ nhẹ toàn bộ trang web với chất lượng thẩm mỹ tinh tế, nhẹ nhàng, cực chill và tương tác vật lý chân thực:

### 3.1. Bí Quyết Hiển Thị Đẹp Trên Cả Nền Sáng Của Web Lẫn Nền Tối Của Video Banner (Zero-Blur Pre-Baked Sprites)
1. Mở rộng `apps/storefront/src/lib/glow-sprites.ts` (hoặc tạo `apps/storefront/src/lib/snow-sprites.ts`) nướng sẵn **3 mẫu Sprite Tuyết Pha Lê Đa Lớp** vào Offscreen Canvas một lần duy nhất:
   - **Vì sao tuyết thông thường bị chìm trên web nền sáng?** Nếu chỉ vẽ chấm trắng `#FFFFFF`, bông tuyết sẽ biến mất trên nền giấy sáng `#F9FBF9`.
   - **Giải pháp thẩm mỹ cao cấp:** Mỗi sprite bông tuyết có **tâm trắng ngọc trai tinh khiết (`rgba(255, 255, 255, 0.96)`)** bao quanh bởi **vầng sương băng lam – ngọc dịu nhẹ (`rgba(148, 197, 226, 0.30)` → `rgba(186, 224, 242, 0)`)**:
     - `snowMistSprite` (`24×24px`): Hạt tuyết sương mờ ở xa tạo chiều sâu mờ ảo.
     - `snowCrystalSprite` (`40×40px`): Bông tuyết tinh thể 6 nhánh thanh mảnh đối xứng mềm mại ở tầng trung (xoay góc nhẹ khi rơi).
     - `snowBokehSprite` (`56×56px`): Hạt bokeh tuyết cận cảnh mờ dịu như ống kính điện ảnh.
     - `frostSparkSprite` (`28×28px`): Tinh thể sao băng nhỏ xíu thanh thoát chỉ xuất hiện dọc theo tương tác vuốt / lướt.
   - Nhờ cấu trúc vầng sương băng dịu này, hạt tuyết **nổi bật thanh thoát như pha lê mờ trên nền trắng/kem của trang sản phẩm**, đồng thời **phát sáng lung linh khi bay ngang qua nền đỏ thẫm rực rỡ của Video Banner Tết 2027**!

### 3.2. Chuyển Động Rơi Tự Nhiên Đa Tầng ("Chill & Serene")
- Duy trì số lượng hạt vừa vặn, thông thoáng, không bao giờ làm rối chữ hay che khuất sản phẩm:
  - Desktop (`>= 1024px`): khoảng **`58–68` bông tuyết** chia 3 lớp chiều sâu (`z = 0.35..1.0`).
  - Tablet / Mobile (`< 1024px`): khoảng **`28–36` bông tuyết** nhẹ nhàng.
- Mỗi bông tuyết có vận tốc rơi êm (`18–52 px/giây` tùy lớp xa gần), nhịp đung đưa ngang hình sin lệch pha tự nhiên (`swayPhase`, `swayAmp`) và góc xoay chậm rãi đối với bông tuyết 6 cánh.
- Đặt Canvas ở `fixed inset-0 z-30 pointer-events-none` (DPR giới hạn tối đa `1.5` để siêu nhẹ GPU trên cả màn hình Retina 4K).

### 3.3. Tương Tác Vật Lý Mượt Mà Khi Lướt Trang (`Scroll`) & Khi Di Chuột / Vuốt (`Swipe / Pointer`)
Không làm hiệu ứng pháo nổ lòe loẹt hay màu mè quá đà — tập trung vào **cảm giác gió và tinh thể tuyết phản hồi mượt như lụa theo từng cử chỉ của người dùng**:

1. **Khi Người Dùng Lướt / Cuộn Trang (`Scroll Breeze & Parallax Drift`):**
   - Lắng nghe sự kiện `scroll` (`{ passive: true }`), tính vận tốc cuộn mượt qua bộ lọc quán tính lò xo (`scrollVel += deltaY * 0.14`, giảm chấn êm `scrollVel *= 0.91` mỗi frame).
   - Khi cuộn xuống hoặc cuộn lên:
     - Các bông tuyết nhận **độ trôi thị sai 3D (`parallax offset` nhân theo chiều sâu `z`)** tạo cảm giác người xem đang thực sự lướt xuyên qua màn tuyết rơi có chiều sâu không gian!
     - Đồng thời vận tốc cuộn tạo ra một **luồng gió xoáy ngang nhẹ (`gentle breeze curl`)** làm các bông tuyết nghiêng mình lượn mềm theo nhịp lướt rồi từ từ thả rơi êm trở lại khi dừng cuộn.
2. **Khi Người Dùng Di Chuột Hoặc Chạm Vuốt Màn Hình (`Pointer / Touch Wind Gust & Crystalline Wake`):**
   - Lắng nghe `pointermove` và `touchmove` trên `window` (`{ passive: true }`), tính vector vận tốc di chuyển `(pvx, pvy)` tại tọa độ `(px, py)`:
     - **Hiệu ứng 1 — Gió Rẽ Tuyết Mềm Mại (`Soft Aerodynamic Parting`):** Mọi bông tuyết nằm trong bán kính `115px` quanh con trỏ / ngón tay vuốt sẽ nhận một xung lực khí động học mềm (`smooth falloff (1 - dist / R)^2`): vừa tản nhẹ sang hai bên vừa cuốn theo hướng tay vuốt `(pvx * 0.18, pvy * 0.18)`, sau đó ma sát không khí (`vx *= 0.94`, `vy *= 0.94`) đưa bông tuyết trở về nhịp rơi bồng bềnh tự nhiên — cảm giác chạm vào màn tuyết cực kỳ chân thực!
     - **Hiệu ứng 2 — Dải Tinh Thể Bụi Tuyết Đính Kèm Theo Đường Lướt / Vuốt (`Delicate Frost Shimmer Wake`):** Khi tốc độ di chuột hoặc vuốt tay vượt ngưỡng nhẹ (`speed > 6 px/event`, có throttle mỗi `26ms` và giới hạn trần `<= 36` hạt wake trên màn hình), sinh ra `1–2` tinh thể `frostSparkSprite` / bông tuyết mini (`3.5px – 8px`) ngay tại vệt vuốt, thừa hưởng `35%` quán tính hướng vuốt cộng chuyển động xoay nhẹ và tan dần êm ái (`ease-out alpha`) trong `520–720ms`. Nhìn thanh lịch, tinh khôi, rất cuốn hút mà hoàn toàn không rối mắt!

### 3.4. Nút Bật / Tắt Tuyết Rơi Tinh Tế Trên Header (`SnowfallToggle`)
- Tạo component nhỏ gọn `SnowfallToggle` (`apps/storefront/src/components/snowfall-toggle.tsx`) dùng icon `Snowflake` (`14px`), đặt ngay cạnh `SoundToggle` trên thanh thông tin đầu trang (`SiteShell` cả Desktop & menu Mobile):
  - Mặc định **BẬT (`true`)** cho mọi khách ghé thăm, lưu trạng thái vào `localStorage` (`"sf.chill_snow_enabled"`).
  - Có `aria-label` và `title` tiếng Việt rõ ràng (*"Tắt hiệu ứng tuyết rơi"* / *"Bật hiệu ứng tuyết rơi"*); khi tắt sẽ ngắt hoàn toàn vòng lặp `requestAnimationFrame` (`0% CPU/GPU`).

---

## 4. KIỂM THỬ CHẤT LƯỢNG & DEPLOY LÊN PRODUCTION (`https://shop.ducnamdev.site`)

1. **Kiểm tra kỹ thuật cục bộ:**
   - Chạy `npm run lint`, `npx tsc --noEmit` và `npm run build` trong `apps/storefront` đạt **PASS 100%** không một cảnh báo lỗi.
   - Mở trình duyệt kiểm tra thực tế:
     1. **Video Banner Tết 2027 "Rồng Bay Phượng Múa"**: màu sắc rực rỡ, chữ Tiếng Việt bên trái sắc nét dễ đọc, quan sát ít nhất **3–4 chu kỳ lặp liên tiếp** để xác nhận **vòng lặp mượt tuyệt đối 100% không có vết cắt hay nhịp khựng** trên cả Desktop lẫn Mobile (`375px`).
     2. **Hiệu ứng Tuyết rơi & Tương tác**: bông tuyết nhìn rõ thanh thoát trên nền sáng của trang web và lung linh trên nền banner; thử cuộn trang nhanh/chậm và di chuột / vuốt cảm ứng để xác nhận tuyết dạt theo gió và nhả vệt bụi tuyết mảnh mượt mà ở `60fps+`, mọi nút bấm `Thêm vào giỏ`, `Kho Voucher`, `Combo`, `Tìm kiếm` đều nhạy 100%.
2. **Deploy lên `server-pc` (`https://shop.ducnamdev.site`):**
   - Đồng bộ toàn bộ mã nguồn mới và file video `/videos/tet-2027-dragon-phoenix-loop.mp4` + bộ ảnh poster `/images/banners/tet-2027-*.webp` lên `server-pc`, rebuild container `storefront` trong project `infra`.
   - Kiểm tra trực tiếp `https://shop.ducnamdev.site` trả HTTP 200, video Tết 2027 tự động chạy mượt mà, tuyết rơi tương tác hoạt động trơn tru, đồng thời xác nhận `9router` (`localhost:20128`) và các container `tp-*` trên `server-pc` nguyên vẹn 100%.
</architectural_blueprint>
