# CLAUDE MASTER PROMPT — ĐẠI TU HIỆU ỨNG CHUYỂN ĐỘNG MƯỢT 60/120FPS, BAY VÀO GIỎ HÀNG CHẬM KÈM ÂM THANH ÊM TAI, PHÔNG NỀN ĐỘNG THU HÚT, 2 QUẢ PHÁO HOA KHÔNG LAG, THÔNG BÁO KHUYẾN MÃI CHẠY & CHUYỂN TRANG MƯỢT NHƯ LỤA

<context>
Bạn là Principal Frontend Motion, Web Audio & Creative UI Engineer thực thi nâng cấp trải nghiệm thị giác – thính giác – chuyển động cho hệ thống thương mại điện tử **Cửa Hàng Trực Tuyến (`apps/storefront`)** thuộc dự án **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`).

Mục tiêu tối thượng của nhiệm vụ này là giải quyết triệt để mọi điểm yếu về cảm quan hiện tại trên Storefront để biến cửa hàng thành một sản phẩm thương mại điện tử có **thẩm mỹ cuốn hút, hiệu ứng mượt như nhung ở 60–120fps trên mọi thiết bị (0% giật lag), giàu sức sống và ấn tượng mạnh với người mua ngay từ giây đầu tiên**.
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng đang chạy:**
   - **TUYỆT ĐỐI KHÔNG** tắt, kill, restart hay đụng chạm tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` (`server-pc`).
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`. Kiểm tra `git status` trước khi sửa file; không phá vỡ bất kỳ chức năng nghiệp vụ nào đang hoạt động (Giỏ hàng, Kho Voucher `/vouchers`, Chuyên trang `/combos`, Thanh toán VietQR/VNPay/SePay, Trợ lý Chat AI).
2. **Tuân thủ tuyệt đối Content-Security-Policy (`apps/storefront/next.config.ts`):**
   - `default-src 'self'`, `media-src 'self'`, `img-src 'self' data: blob: https://tiles.openfreemap.org`.
   - **KHÔNG** nhúng file âm thanh `.mp3`/`.wav`, font, video hay script từ CDN bên ngoài. Toàn bộ âm thanh tương tác phải tổng hợp trực tiếp bằng **Web Audio API** chuẩn mực; toàn bộ đồ họa dùng CSS GPU, Vector SVG, Offscreen Sprite Canvas 2D và tài nguyên nội bộ trong `public/`.
3. **Chuẩn mực hiển thị hàng hóa & Trung thực dữ liệu (`AGENTS.md`):**
   - Khung chứa ảnh sản phẩm `.product-media-stage` và mã QR `.qr-media-stage` **bắt buộc giữ nền trắng studio `#FFFFFF !important`** sắc nét để sản phẩm luôn nổi bật, không bị ám màu nền.
   - Giao diện 100% tiếng Việt đúng chính tả; **cấm tuyệt đối** mọi nhãn `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`.
   - **Cấm bịa thông báo đơn hàng ảo** (như *"Nguyễn Văn A vừa mua..."* giả mạo). Mọi thông báo chạy và thẻ nhắc khuyến mãi phải lấy từ **dữ liệu thật của hệ thống** (Voucher đang mở, ngưỡng Freeship chi nhánh, Lô cận hạn, Khuyến mãi `/sale`, bộ `/combos` đang sẵn hàng).
4. **Luật Hiệu Năng Đồ Họa Bất Khả Xâm Phạm (Zero-Jank 60/120fps Law):**
   - **CẤM TUYỆT ĐỐI 100%** việc gọi `ctx.shadowBlur`, `ctx.shadowColor`, `ctx.createRadialGradient` hoặc `ctx.createLinearGradient` bên trong vòng lặp hạt (`for` loop mỗi frame) trên Canvas! Đây chính là thủ phạm gây tụt FPS và giật lag nghiêm trọng hiện nay.
   - Bắt buộc dùng kỹ thuật **Pre-baked Offscreen Glow Sprites** (vẽ sẵn hạt phát sáng / ngôi sao / vầng hào quang vào các `HTMLCanvasElement` nhỏ `48×48px` hoặc `64×64px` **1 lần duy nhất**, sau đó trong vòng lặp `requestAnimationFrame` chỉ dùng `ctx.drawImage()` kết hợp `globalCompositeOperation = "lighter"`), và giới hạn `dpr = Math.min(window.devicePixelRatio || 1, 1.5)` cho các canvas toàn màn hình!
   - Không bao giờ animate `width`, `height`, `top`, `left`, `margin`, `padding`, `filter: blur(...)` trực tiếp mỗi frame (`CLS = 0`); chỉ animate `transform: translate3d(...) scale(...) rotate(...)` và `opacity`. Tôn trọng đầy đủ `prefers-reduced-motion: reduce`.
</strict_rules>

---

<root_cause_diagnosis>
Qua kiểm tra mã nguồn hiện tại trong `apps/storefront/src/`, đây là 5 nguyên nhân kỹ thuật khiến hiệu ứng hiện tại xấu, thiếu ấn tượng và bị giật lag mà bạn phải đại phẫu triệt để:

1. **`apps/storefront/src/components/cart-motion-provider.tsx`:**
   - Thời gian bay quá nhanh (`LIFT_PHASE_MS = 160` + `ARC_PHASE_MS = 400` = chỉ `560ms`!) khiến món hàng vèo qua màn hình như bóng mờ và teo nhỏ xuống `scale = 0.24` quá sớm, khách chưa kịp nhìn đã biến mất.
   - Trong vòng lặp hạt đang gọi `ctx.shadowBlur = 7` cho 130 hạt ở `dpr = 2` gây ngốn CPU.
   - Khi chạm giỏ hàng, hiệu ứng nút Giỏ hàng trên `site-shell.tsx` quá yếu ớt, thiếu cú hứng vật lý đàn hồi rõ rệt và **hoàn toàn chưa có âm thanh phản hồi êm tai**.
2. **`apps/storefront/src/components/celebration-fireworks-provider.tsx`:**
   - Bắn tới 4 quả pháo × hơn 200 hạt = **hơn 800 hạt cùng lúc**, mỗi hạt lại gọi `ctx.shadowBlur = 7..10` và hàng nghìn lệnh `ctx.stroke()` rời rạc trên canvas toàn màn hình `dpr = 2` → gây **tụt xuống ~10 FPS (giật lag nặng)** và nhìn rối mắt, che khuất nội dung biên lai!
3. **`apps/storefront/src/components/site-shell.tsx` & `apps/storefront/src/app/globals.css`:**
   - Phông nền toàn trang hiện chỉ là một màu trắng xám phẳng lì (`bg-[#F7FAF8]`), thiếu chiều sâu không gian, thiếu ánh sáng chuyển động mềm mại làm tôn các khối thẻ sản phẩm lên.
4. **Thiếu nhịp điệu thông báo khuyến mãi sống động & thiếu hiệu ứng chuyển trang (`template.tsx`):**
   - Chưa có dải băng chuyền thông báo ưu đãi trực tuyến chạy mượt hay điểm nhấn nhắc ưu đãi thông minh theo ngữ cảnh khiến trải nghiệm mua sắm tĩnh và dễ gây nhàm chán; khi bấm chuyển giữa các trang (`/`, `/products`, `/vouchers`, `/combos`, `/sale`, `/cart`) chưa có lớp chuyển cảnh mượt mà.
</root_cause_diagnosis>

---

<implementation_plan>

## HẠNG MỤC 1 — THIẾT KẾ LẠI HIỆU ỨNG BAY VÀO GIỎ HÀNG CHẬM RÃI, QUYẾN RŨ + CÚ ĐẬP GIỎ HÀNG VẬT LÝ & ÂM THANH ÊM TAI (`cart-motion-provider.tsx`, `sound-effects.ts`, `site-shell.tsx`, `globals.css`)

### 1.1. Bộ Tổng Hợp Âm Thanh Tương Tác Sang Trọng & Êm Tai (`apps/storefront/src/lib/sound-effects.ts`)
Xây dựng module âm thanh **Web Audio API thuần khiết, ấm áp, dễ chịu** (lấy cảm hứng từ âm thanh tinh tế của Apple Pay / Nintendo Switch UI — tuyệt đối không dùng tiếng bíp điện tử chói gắt):
- Khởi tạo `AudioContext` lười (`lazy singleton`) an toàn ngay trong thao tác click của người dùng; hỗ trợ bật/tắt âm thanh lưu vào `localStorage` (`sf_sound_muted`, mặc định `false` — kèm 1 nút icon Loa nhỏ gọn tinh tế trên Top Strip / Header của `SiteShell` để khách tùy ý bật/tắt bất cứ lúc nào). Tự động không phát âm nếu `prefers-reduced-motion: reduce` hoặc tab đang ẩn.
- Thiết kế **4 âm sắc hòa âm mượt mà** (dùng sóng `sine` + `triangle` đi qua bộ lọc thông thấp `BiquadFilterNode` `type="lowpass"` tần số `2200Hz–2800Hz` và đường bao âm lượng `exponentialRampToValueAtTime` mượt không tiếng "tách" đầu/cuối):
  1. **`playCartLiftSound()` (Khi bắt đầu bấm Thêm vào giỏ):** Âm nâng pha lê nhẹ nhàng hướng lên (`C5 523.25Hz` lướt mượt lên `G5 783.99Hz` trong `110ms`, `gain` đỉnh `0.055`) — cảm giác món hàng vừa được nhấc bổng lên không trung.
  2. **`playCartImpactChime(isCombo?: boolean)` (Đúng khoảnh khắc sản phẩm ĐẬP VÀO GIỎ HÀNG!):**
     - Một tiếng **"Pop-Ding" pha lê & chuông gỗ ấm áp cực kỳ nịnh tai**:
       - Lớp 1 (Cú chạm giỏ mềm `0ms -> 55ms`): Sóng `sine` trầm ấm trượt nhanh `190Hz -> 95Hz` (`gain 0.08`) tạo cảm giác vật lý món hàng rơi gọn vào lòng giỏ.
       - Lớp 2 (Tiếng chuông ngân sang trọng `15ms -> 360ms`): Hợp âm 2 nốt nối tiếp `E5 (659.25Hz)` tại `15ms` và `B5 (987.77Hz)` + bồi âm mỏng `E6 (1318.51Hz)` tại `85ms` ngân vang êm ái rồi tắt dần tự nhiên (`gain 0.085 -> 0.0001`). Nếu là `isCombo` (nhiều món bay liên hoàn), mỗi món chạm giỏ nhích cao độ lên nhẹ theo bậc âm giai ngũ cung (`C5 - D5 - E5 - G5 - A5 - C6`) nghe cực kỳ vui tai và cuốn hút!
  3. **`playVoucherClaimSound()` (Khi bấm Lưu Voucher / Mở khóa mốc ưu đãi):** Rải nhẹ 3 nốt đàn hạc trong trẻo (`E5 -> G#5 -> B5 -> E6`, cách nhau `45ms`, ngân dịu `320ms`).
  4. **`playFireworkCelebrationSound()` (Khi nổ 2 quả pháo hoa thanh toán thành công):** Tiếng pháo vút nhẹ + tiếng bung sao mềm mại + hợp âm chuông vàng ấm áp đồng bộ đúng 2 nhịp nổ tại `420ms` và `700ms`.

### 1.2. Đường Bay Vào Giỏ Hàng Chậm Hơn, Rõ Nét, Sang Trọng (`apps/storefront/src/components/cart-motion-provider.tsx`)
Cấu trúc lại hoàn toàn `CartMotionProvider` với nhịp thời gian **chậm rãi, thưởng lãm trọn vẹn (`1.150ms` tổng hành trình cho đơn lẻ; `140ms` stagger cho chuỗi bay liên hoàn Combo)**:

1. **Giai đoạn 1 — Nhấc Bổng Trình Diện (`LIFT_PHASE_MS = 280ms`, `0ms → 280ms`):**
   - Phát `playCartLiftSound()`.
   - Viên sản phẩm khởi tạo kích thước lớn rõ nét (`68×68px` trên Desktop, `58×58px` trên Mobile), đặt trong **Khung Kính Trắng Sứ Viền Ánh Vàng-Ngọc (`rounded-2xl bg-white ring-2 ring-[#34D399]/80 shadow-[0_14px_32px_rgba(16,185,129,0.35)]`)** để khách nhìn rõ hình ảnh món hàng thật đẹp!
   - Từ vị trí ảnh gốc, viên sản phẩm **từ từ nhấc bổng lên `-48px`**, phóng lớn mượt mà từ `scale(0.92)` lên **`scale(1.22)`**, hơi nghiêng nhẹ `-5deg` đầy sống động như đang lấy đà trên không trung.
2. **Giai đoạn 2 — Đường Bay Vòng Cung Cao Quý & Đuôi Sao Băng Sprite Mượt 120fps (`ARC_PHASE_MS = 870ms`, `280ms → 1.150ms`):**
   - Bay theo đường cong **Cubic Bézier vồng cao rộng mở** (điểm uốn nâng cao hơn đỉnh giỏ hàng `90px–150px` tùy khoảng cách để tạo vòm cung đẹp mắt thay vì bay thẳng tuột).
   - Easing tinh chỉnh: khởi đầu lướt êm để mắt người dễ dàng dõi theo món hàng, tăng tốc mượt ở nửa cuối hút về tâm Giỏ hàng; kích thước giữ lớn lâu hơn (`scale` từ `1.22` giảm từ từ về `0.55` khi chạm miệng giỏ — **không bao giờ thu nhỏ xíu làm mất hình sản phẩm giữa đường!**).
   - **Đuôi Sao Băng Lụa Vàng – Ngọc Bích (100% Pre-baked Sprite Cache, 0 `shadowBlur`!):**
     - Vẽ dải đuôi lụa mềm nối 22 điểm lịch sử đường bay bằng 2 nét mượt (lớp hào quang vàng-ngọc ngoài + lõi sáng kem trắng ở tâm) và thả các hạt sao lấp lánh vẽ bằng `ctx.drawImage(starSprite, ...)` siêu nhẹ, mượt tuyệt đối ở 120fps!
3. **Giai đoạn 3 — Cú Đập Vào Giỏ Hàng Sống Động ("Physical Cart Catch & Elastic Impact" tại `1.120ms`):**
   - Ngay mili-giây viên hàng đập vào nút Giỏ hàng (`data-cart-target="true"` trên `SiteShell` và nút Giỏ hàng Mobile):
     - Phát ngay **`playCartImpactChime()`** đồng bộ tuyệt đối với hình ảnh va chạm!
     - Nút Giỏ hàng trên `SiteShell` thực hiện chuỗi phản ứng vật lý 4 lớp kéo dài `560ms` cực kỳ đã mắt:
       1. **Squash, Stretch & Catch Wiggle:** Nút giỏ hàng lún nhẹ đón lực rồi bung phóng lớn rõ rệt **`scale(1.34)` + lắc nhẹ miệng giỏ (`rotate(-9deg -> 6deg -> -3deg -> 0deg)`)**, đồng thời nền nút giỏ hàng ánh lên sắc vàng-ngọc ấm áp!
       2. **Dual Halo Shockwave & Starburst:** Phóng **2 vòng sóng xung kích ánh vàng champagne & ngọc bích** tỏa tròn ra ngoài viền nút giỏ hàng + **16 hạt sao lấp lánh (offscreen sprite)** bắn tung quanh giỏ!
       3. **3D Slot-Roll Counter Badge:** Huy hiệu số lượng món trên giỏ hàng nảy phồng lò xo và cuộn số 3D mượt mà từ dưới lên!
       4. **Floating `+N` Gain Pill:** Một huy hiệu nhỏ xinh **`+1`** (hoặc **`+5`** khi thêm Combo) màu xanh lục bảo viền vàng bật nhẹ từ nút giỏ hàng bay lên `-26px` rồi mờ dần tinh tế trong `680ms`!

---

## HẠNG MỤC 2 — XÓA BỎ NỀN TRẮNG TINH ĐƠN ĐIỆU: THIẾT KẾ PHÔNG NỀN SỐNG ĐỘNG ĐA LỚP (`apps/storefront/src/components/ambient-page-backdrop.tsx` & `site-shell.tsx`)

Thay thế hoàn toàn màu nền phẳng đơn điệu `bg-[#F7FAF8]` của `SiteShell` bằng một **Không Gian Ánh Sáng Sống Động, Sang Trọng & Có Chiều Sâu (`AmbientPageBackdrop`)** chạy cố định phía sau toàn bộ trang (`fixed inset-0 z-0 pointer-events-none overflow-hidden`, đặt nội dung `SiteShell` ở `relative z-10`):

1. **Tầng 1 — Lụa Sương Ngọc Bích & Ánh Nắng Ngà (`Architectural Silk Base`):**
   - Phối nền đa sắc độ êm dịu: đỉnh trang phảng phất sương bạc hà tươi mát (`#EAF6EF`), vùng thân pha ánh kem ngà ấm áp (`#FBF9F3` ↔ `#F1F8F4`), hai bên sườn có vầng sáng champagne và ngọc bích dịu — nhờ đó mọi khối thẻ sản phẩm màu trắng sứ `#FFFFFF` nổi bật hẳn lên với độ tương phản bề mặt cực kỳ sang trọng, chấm dứt hoàn toàn cảm giác "trắng bệch một mảng"!
2. **Tầng 2 — 3 Dải Cực Quang Mềm Trôi Chậm Thuần GPU (`GPU Floating Aurora Ribbons / Orbs`):**
   - Dựng 3 khối cầu/dải ánh sáng radial-gradient kích thước lớn (`560px–760px`, vẽ sẵn bằng `radial-gradient` mượt từ tâm ra biên `transparent` nên **tốn 0% chi phí `filter: blur`**!):
     - Vầng 1 (Góc trên trái): Ngọc Bích Tươi (`rgba(52, 211, 153, 0.20)`).
     - Vầng 2 (Góc trên phải / giữa): Vàng Nắng Champagne (`rgba(251, 191, 36, 0.17)`).
     - Vầng 3 (Vùng dưới): Lam Ngọc Mát (`rgba(45, 212, 191, 0.15)`).
   - Cho 3 vầng sáng chuyển động lững lờ như mây lụa bằng `@keyframes` thuần `transform: translate3d(...) scale(...)` chu kỳ `24s–36s`!
3. **Tầng 3 — Họa Tiết Lưới Tinh Xảo & Bụi Nắng Lơ Lửng (`Subtle Botanical Dot Matrix & Floating Sun-Motes`):**
   - Lớp lưới chấm kiến trúc siêu mảnh (`radial-gradient` dot pattern `24×24px`, `opacity: 0.28`, mờ dần về hai mép bằng `mask-image`) tạo kết cấu bề mặt cao cấp như giấy mỹ thuật.
   - Kết hợp lớp hạt nắng bokeh siêu nhẹ (~14 hạt sáng vàng & ngọc di chuyển cực êm bằng CSS/sprite nhẹ, tự động dừng khi tab ẩn hoặc `prefers-reduced-motion`).
   - Hỗ trợ hoàn hảo cả Light Mode lẫn Dark Mode (ở Dark Mode chuyển thành nền Nhung Rừng Đêm Sâu `#08120E` với cực quang ngọc lục bảo & bụi sao vàng lấp lánh huyền ảo!).

---

## HẠNG MỤC 3 — THIẾT KẾ LẠI PHÁO HOA KHI THANH TOÁN: TUYỆT ĐỐI KHÔNG GIẬT LAG, CHỈ BẮN ĐÚNG 2 QUẢ ĐỐI XỨNG ĐỈNH CAO (`celebration-fireworks-provider.tsx`)

Viết lại hoàn toàn `apps/storefront/src/components/celebration-fireworks-provider.tsx` theo kiến trúc **Zero-Lag Sprite Renderer**:

1. **Kiến Trúc Đồ Họa 0% Giật Lag (Bắt buộc):**
   - Tạo bộ nhớ đệm `SpriteCache` (các `HTMLCanvasElement` `48×48px` vẽ sẵn hạt sáng tròn có hào quang mềm và ngôi sao 4 cánh phát sáng cho 4 sắc màu: *Champagne Gold `#FDE68A`*, *24K Amber `#F59E0B`*, *Royal Emerald `#34D399`*, *Diamond Pearl `#FFFDF7`*).
   - **XÓA SẠCH 100%** mọi dòng `ctx.shadowBlur`, `ctx.shadowColor`, `ctx.createRadialGradient`, `ctx.createLinearGradient` khỏi hàm `stepRef` mỗi frame!
   - Giới hạn `dpr = Math.min(window.devicePixelRatio || 1, 1.5)`.
   - Gộp các vệt đuôi tia pháo cùng nhóm độ mờ vào chung `ctx.beginPath() ... ctx.stroke()` theo batch và dùng `ctx.drawImage(sprite, ...)` với `ctx.globalCompositeOperation = "lighter"` cho đầu tia sáng. Đảm bảo thời gian render **< 1ms/frame (khóa cứng 60/120fps mượt tuyệt đối trên mọi máy!)**.
2. **Kịch Bản `fireGrandFireworks()` — CHỈ BẮN ĐÚNG 2 QUẢ PHÁO HOA NGHỆ THUẬT ĐẸP XUẤT SẮC:**
   - Phát âm thanh ăn mừng êm tai `playFireworkCelebrationSound()`.
   - **Quả thứ 1 (Khởi bắn tại `t = 0ms` từ cánh trái `x = 24%` chiều ngang, bay vút lên nổ tại `(26% W, 28% H)` lúc `t ≈ 420ms`):**
     - Đuôi pháo bay lên uốn nhẹ thanh thoát, rải hạt tàn lửa vàng ấm.
     - Nổ bung thành **Đóa Cúc Đại Đóa Hoàng Gia Vàng 24K (`Royal Golden Chrysanthemum`)**: `56` tia sáng vàng kim – trắng ngọc tỏa tròn hoàn mỹ theo vật lý lực cản không khí (`drag = 0.968`, trọng lực nhẹ `0.075`), kéo theo đường đuôi cong mềm mại như tơ vàng, cuối hành trình các đầu tia lấp lánh ánh sao kim cương nhẹ rồi tan êm!
   - **Quả thứ 2 (Khởi bắn lệch nhịp duyên dáng tại `t = 260ms` từ cánh phải `x = 76%` chiều ngang, bay vút lên nổ tại `(74% W, 25% H)` lúc `t ≈ 680ms`):**
     - Nổ bung đối xứng bên phải Modal thành **Đóa Pháo Liễu Rủ Ngọc Lục Bảo & Vàng Champagne (`Emerald-Gold Weeping Willow`)**: `56` tia ngọc sáng xen kẽ tơ vàng rủ cong mềm mại xuống dưới (`gravity = 0.11`, `drag = 0.974`), tỏa vầng sáng ấm áp hai bên khung thông báo `Thanh toán thành công` mà không che khuất chữ ở giữa!
   - Toàn bộ màn trình diễn 2 quả pháo gói gọn tinh tế trong `2.6 giây`, sạch gọn, sang trọng và không bao giờ giật dù chỉ 1 khung hình!
   - Đồng thời tối ưu luôn `fireConfettiBurst` (khi bấm `Lưu` Voucher / mở khóa mốc Freeship) bằng `SpriteCache` + `36` dải lụa/sao mượt 120fps kèm âm `playVoucherClaimSound()`.

---

## HẠNG MỤC 4 — HỆ THỐNG THÔNG BÁO CHẠY TRỰC TUYẾN & ĐIỂM NHẤN KHUYẾN MÃI SỐNG ĐỘNG CHỐNG NHÀM CHÁN (100% DỮ LIỆU THẬT!)

Thiết kế hệ thống truyền thông ưu đãi sinh động, cuốn hút mắt nhìn nhưng cực kỳ lịch thiệp, không gây phiền:

1. **Dải Băng Chuyền Ưu Đãi Trực Tuyến Chạy Mượt 60fps (`apps/storefront/src/components/live-promo-ticker.tsx` — tích hợp ngay dưới Header hoặc trên đỉnh Trang chủ / các trang mua sắm):**
   - Thiết kế dải băng chuyền kính sang trọng (`bg-gradient-to-r from-[#092C1B] via-[#0F4A2C] to-[#092C1B] text-[#F8FAFC] border-b border-[#F5D076]/25`), chạy ngang liên tục vô tận mượt tuyệt đối bằng `transform: translate3d(-50%, 0, 0)` (`38s linear infinite`, tự động **tạm dừng mượt mà khi khách rê chuột vào** để đọc và bấm trực tiếp vào từng ưu đãi!).
   - Nội dung băng chuyền được **tổng hợp tự động từ dữ liệu thật của API** (`vouchers`, `selectedStore`, `expiry-deals`, `bundles`):
     - Các mã Voucher đang mở lưu tại chi nhánh (kèm mức giảm thật `discount_badge_vi` → bấm mở `/vouchers`);
     - Chính sách miễn phí giao hàng thật của chi nhánh đang chọn (`selectedStore.free_shipping_threshold_vnd` / bán kính miễn phí → bấm mở `/products`);
     - Lô hàng cận hạn giảm sâu minh bạch hạn dùng (nếu đang có ưu đãi → bấm cuộn/mở kệ ưu đãi);
     - Mời khám phá chuyên trang **Combo Mua Theo Bộ (`/combos`)** và **Chương trình Khuyến mãi (`/sale`)**.
2. **Thẻ Gợi Ý Ưu Đãi Thông Minh Góc Trái Dưới (`apps/storefront/src/components/smart-promo-nudge.tsx`):**
   - Đặt ở góc trái dưới (`left-4 bottom-20 md:bottom-5 z-30`, hoàn toàn tách biệt với Trợ lý AI ở góc phải dưới!).
   - Hoạt động thông minh, duyên dáng, **không bao giờ spam**:
     - Sau khi khách vào trang ~4.5 giây (hoặc khi giỏ hàng của khách chỉ còn thiếu một khoản nhỏ để mở khóa mã giảm giá tiếp theo), thẻ kính mờ viền ánh vàng-ngọc trượt êm ra (`cubic-bezier(0.16, 1, 0.3, 1)`) gợi ý đúng **1 cơ hội tiết kiệm thực tế nhất lúc đó**:
       - *Nếu giỏ hàng sắp chạm mốc Voucher/Freeship:* Hiển thị thanh mini tiến độ + *"Chỉ thêm **XX.000 ₫** để mở khóa ngay ưu đãi **[Tên Voucher]**!"* → nút `Xem gợi ý`.
       - *Nếu khách chưa lưu mã nào trong khi Kho Voucher đang có mã mở:* Hiển thị Icon 3D của voucher tốt nhất đang mở + *"Kho ưu đãi đang mở mã **[Tên Voucher]** — Lưu sẵn vào ví trước khi hết lượt!"* → nút `Lưu / Xem ngay` dẫn tới `/vouchers`.
     - Tự động thu gọn êm ái sau `8 giây` hoặc khi khách bấm nút `×` (ghi nhớ vào `sessionStorage` để không hiện lặp gây phiền trong phiên đó!).
3. **Cặp Thẻ Spotlight Khuyến Mãi Đôi Giữa Trang Chủ (`apps/storefront/src/components/home-promo-spotlight-duo.tsx` tích hợp vào `page.tsx`):**
   - Đặt xen kẽ hợp lý giữa dòng chảy Trang chủ (ví dụ ngay sau Danh mục nổi bật hoặc sau kệ đầu tiên) gồm **2 Thẻ Banner Chuyển Động Tương Phản Sang Trọng**:
     - **Thẻ Trái — Săn Mã Tại Kho Voucher (`/vouchers`):** Nền lục bảo – ánh kim lấp lánh với 3 icon voucher 3D xếp lớp lơ lửng (`floating parallax`), hiển thị số mã đang mở thật và nút `Vào Kho Voucher →`.
     - **Thẻ Phải — Mua Nhanh Theo Bộ Combo (`/combos`):** Nền kem ngà – ngọc bích tươi sáng với hiệu ứng các thẻ món hàng liên quan kết nối nhịp nhàng, mời khách tùy chọn mua trọn bộ 1 chạm → nút `Khám phá Combo →`.

---

## HẠNG MỤC 5 — HIỆU ỨNG CHUYỂN TRANG MƯỢT NHƯ LỤA & HỆ SINH THÁI VI TƯƠNG TÁC TOÀN SHOP (`template.tsx`, `route-progress-bar.tsx`, `product-card.tsx`, `globals.css`)

1. **Chuyển Trang Mượt Mà (`apps/storefront/src/app/template.tsx` + Thanh Tia Sáng Chuyển Trang `RouteTransitionBar`):**
   - Tạo `apps/storefront/src/app/template.tsx` bọc nội dung mỗi route bằng hiệu ứng xuất hiện quang học mượt mà (`opacity: 0 -> 1` kết hợp `translate3d(0, 10px, 0) -> translate3d(0, 0, 0)` trong `300ms cubic-bezier(0.22, 1, 0.36, 1)`).
   - Bổ sung thanh tia sáng mảnh `2.5px` ánh Ngọc Lục Bảo – Vàng Champagne trên mép đỉnh Header lướt nhanh mượt mà mỗi khi `pathname` hoặc `searchParams` chuyển đổi, mang lại cảm giác phản hồi tức thì như ứng dụng native cao cấp.
2. **Hệ Thống Vi Hoạt Ảnh Tinh Tế Ở Mọi Điểm Chạm:**
   - **Thẻ Sản Phẩm (`product-card.tsx`):** Hover nâng thẻ êm `-4px` với bóng đổ sâu tự nhiên, ánh phản quang lướt nhẹ qua huy hiệu giảm giá `-XX%`, ảnh sản phẩm trên nền trắng `#FFFFFF` phóng mượt `1.05x`, bấm nút `+ Thêm` có sóng sáng lan tỏa từ điểm chạm trước khi phóng viên sản phẩm bay chậm vào giỏ!
   - **Cuộn Trang Hiện Dần Theo Nhịp (`Staggered Reveal`):** Các khối kệ hàng trên Trang chủ, `/vouchers`, `/combos`, `/sale` hiện lên êm ái khi lướt tới mà không gây giật hay trễ hiển thị.
   - **Rà Soát Dọn Sạch Mọi Vòng Lặp Canvas Khác:** Kiểm tra luôn `voucher-aurora-stage.tsx` và `flowing-silk-ribbon-canvas.tsx`, xóa mọi `ctx.shadowBlur` nếu còn sót, thay bằng `SpriteCache` để toàn bộ website đạt **60–120fps khóa cứng từ đầu tới cuối trang**!

</implementation_plan>

---

<verification_checklist>
Sau khi hoàn tất mã nguồn, bạn **BẮT BUỘC** thực hiện và kiểm chứng thực tế từng bước sau trước khi báo cáo:

1. **Kiểm tra Hiệu năng Canvas & Không còn `shadowBlur` trong vòng lặp:**
   - Quét grep toàn bộ `apps/storefront/src/` khẳng định **0 lệnh `shadowBlur`** nằm trong các vòng lặp `requestAnimationFrame` của `cart-motion-provider.tsx`, `celebration-fireworks-provider.tsx`, `voucher-aurora-stage.tsx`, `flowing-silk-ribbon-canvas.tsx`.
2. **Static Quality Gates (`0 error`):**
   - Chạy `npm run typecheck` (`tsc --noEmit`), `npm run lint` (`eslint`), và `npm run build` (`next build`) trong `apps/storefront` đạt **`0` lỗi, `0` cảnh báo gãy build**.
3. **Kiểm thử Trực Tiếp Trên Trình Duyệt Thật Bằng Playwright (Desktop `1440×900` & Mobile `390×844`):**
   - Mở trang chủ, `/vouchers`, `/combos`, `/products`, `/checkout`:
     - Kiểm tra **Phông nền động `AmbientPageBackdrop`**: có chiều sâu ánh sáng ngọc-ngà-champagne cuốn hút, thẻ sản phẩm nổi bật rõ, `.product-media-stage` vẫn trắng tinh `#FFFFFF`.
     - Kiểm tra **Dải thông báo chạy `LivePromoTicker`**, **Cặp Banner Spotlight** và **Thẻ nhắc ưu đãi `SmartPromoNudge`**: chạy mượt 60fps, lấy đúng dữ liệu thật, bấm dẫn đúng trang, không che Trợ lý AI.
     - Bấm **`Thêm vào giỏ`**: xác nhận viên sản phẩm nhấc lên và bay vòng cung chậm rãi (~`1.15s`), kéo đuôi sao băng mượt, khi đập vào giỏ hàng nút giỏ phóng lớn đàn hồi + tỏa 2 vòng sóng sáng + nhảy số `+1` + module âm thanh Web Audio kích hoạt không lỗi Console.
     - Kiểm tra **`PaymentSuccessModal` / `fireGrandFireworks()`**: xác nhận bắn **đúng 2 quả pháo hoa đối xứng** cực đẹp, mượt 60fps không giật lag.
     - Kiểm tra chuyển qua lại giữa các trang (`/`, `/vouchers`, `/combos`, `/sale`, `/products`) mượt mà qua `template.tsx`.
     - Xác nhận **`0` Console errors, `0` CSP violations, `0` HTTP `>= 400`**.
4. **Triển khai lên `server-pc` (nếu thực thi bao gồm deploy):**
   - Build và cập nhật container `storefront` dưới đúng Compose project `infra` trên `server-pc` (tuyệt đối giữ nguyên `tp-9router`, PostgreSQL và các dịch vụ khác), kiểm tra HTTPS thực tế tại **`https://shop.ducnamdev.site`**.
</verification_checklist>

---

<report_format>
Báo cáo kết quả ngắn gọn, trung thực bằng tiếng Việt gồm 6 mục:
1. **Đã làm gì** (chi tiết từng hạng mục: Bay giỏ hàng chậm + Cú đập giỏ + Âm thanh Web Audio, Phông nền động đa lớp, 2 Quả pháo hoa Sprite 120fps không lag, Hệ thống thông báo khuyến mãi chạy & Chuyển trang mượt).
2. **Những file đã tạo/sửa** (kèm đường dẫn đầy đủ).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (`typecheck`, `lint`, `build`, kết quả kiểm thử trình duyệt thật & FPS).
5. **Những vấn đề còn tồn tại / Blocker** (nếu có).
6. **Bước tiếp theo được đề xuất**.
</report_format>
