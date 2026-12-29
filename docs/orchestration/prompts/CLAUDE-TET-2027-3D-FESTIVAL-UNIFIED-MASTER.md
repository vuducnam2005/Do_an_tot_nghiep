# SIÊU PROMPT TỔNG THỂ CHO CLAUDE — ĐẠI LỄ HỘI CHỢ TẾT ĐINH MÙI 2027 ĐỒ HỌA 3D SỐNG ĐỘNG TRÊN STOREFRONT (MƯA HOA MAI ĐÀO 3D · PHÁO HOA HÌNH CẦU 3D · VÒNG XOAY LÌ XÌ 3D MỞ NẮP · ĐÈN LỒNG 3D · LẬT SỐ GIAO THỪA 3D · ĐỒNG XU VÀNG 3D & ÂM THANH NGŨ CUNG ĐỊNH VỊ KHÔNG GIAN 3D)

<context>
Bạn là **Claude — Principal 3D Creative Technologist, Mathematical Graphics Architect & Web Audio Spatial Synthesizer**. Nhiệm vụ của bạn là thực hiện một cuộc lột xác nghệ thuật đỉnh cao trong **1 lần triển khai tổng thể duy nhất**, biến trang bán hàng trực tuyến **Storefront (`apps/storefront` — `https://shop.ducnamdev.site`)** của hệ thống **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`) thành một **Đại Lễ Hội Chợ Tết Nguyên Đán Đinh Mùi 2027 Nhộn Nhịp, Rực Rỡ, Có Chiều Sâu Không Gian 3D Chân Thực Ở Mọi Điểm Chạm** mà vẫn mượt tuyệt đối `60–120fps` trên cả Máy tính lẫn Điện thoại.

### Mã nguồn nền tảng hiện có trong `apps/storefront` cần đọc hiểu trước khi nâng cấp
Hãy đọc kỹ các file đang có sẵn để kế thừa, nâng cấp liền mạch mà không làm vỡ bất kỳ luồng mua hàng hay test hiện hành nào:
- `apps/storefront/src/lib/glow-sprites.ts` & `apps/storefront/src/lib/snow-sprites.ts` (hệ thống nướng Offscreen Canvas Sprites 1 lần — `0` `shadowBlur` mỗi frame).
- `apps/storefront/src/lib/sound-effects.ts` (bộ tổng hợp âm thanh Web Audio API không dùng file `.mp3`).
- `apps/storefront/src/lib/tap-ripple.ts` (hiệu ứng gợn sóng khi chạm nút).
- `apps/storefront/src/components/celebration-fireworks-provider.tsx` (hệ thống pháo hoa & confetti).
- `apps/storefront/src/components/interactive-chill-snowfall.tsx` & `snowfall-toggle.tsx`.
- `apps/storefront/src/components/cart-motion-provider.tsx` (hiệu ứng sản phẩm bay vào giỏ hàng).
- `apps/storefront/src/components/tet-2027-season-banner.tsx`, `tet-festive-showcase-banner.tsx`, `tet-festive-charms.tsx`.
- `apps/storefront/src/components/live-promo-ticker.tsx`, `ambient-page-backdrop.tsx`, `product-card.tsx`, `site-shell.tsx`.
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng, bảo mật & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cùng toàn bộ container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`.
   - **KHÔNG cài thêm thư viện 3D nặng gây xung đột React 19.3 (`three`, `@react-three/fiber`...)** — hãy xây dựng **Động Cơ Phối Cảnh 3D Toán Học Thuần Khiết (`True 3D Perspective Projection Matrix + Euler Pitch/Yaw/Roll + Offscreen Sprite Atlas + CSS 3D preserve-3d & Specular PBR Lighting`)** ngay trên React 19 + TypeScript strict: `0 KB` rác bundle, không lỗi SSR Hydration, tốc độ `120fps` khóa cứng!
   - Toàn bộ câu chữ hiển thị 100% tiếng Việt sang trọng, chuẩn chính tả; tuyệt đối không có nhãn cấm (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
   - Mọi mã giảm giá xuất hiện trong sân khấu Hái Lộc Lì Xì 3D **BẮT BUỘC kết nối API Voucher thật (`/api/v1/storefront/vouchers`) và lưu thật vào ví (`/api/v1/storefront/vouchers/{code}/claim`)**, tuyệt đối không sinh mã giả!
2. **Kỷ luật Hiệu Năng 3D 120fps & An Toàn Trên Điện Thoại (`Zero-Jank & Non-Blocking`):**
   - **CẤM TUYỆT ĐỐI** gọi `ctx.shadowBlur` hoặc tạo `createRadialGradient` mới trong mỗi frame `requestAnimationFrame`! Toàn bộ vật thể 3D trên Canvas phải dùng ma trận biến đổi 2.5D/3D chiếu từ Sprite đã nướng sẵn (`Offscreen Canvas Atlas`) kết hợp ánh sáng phản xạ `globalAlpha`.
   - Mọi lớp phủ không gian 3D toàn màn hình phải giữ `pointer-events: none` tuyệt đối; trên khung hình điện thoại (`< 768px`), tự động giảm 50% mật độ hạt và thu gọn vật trang trí góc để không bao giờ che khuất ô Tìm kiếm, nút Giỏ hàng, nút `Mua ngay` hay `Bottom Navigation`.
   - Tự động `pause` toàn bộ vòng lặp 3D & `AudioContext` khi ẩn tab (`visibilitychange`), tôn trọng `prefers-reduced-motion: reduce`.
</strict_rules>

---

<unified_3d_festival_architecture>

## 1. ĐỘNG CƠ MƯA HOA MAI VÀNG · HOA ĐÀO PHAI & LÁ VÀNG LỘC XUÂN KHÔNG GIAN 3D (`Tet3DBlossomStage`)

Xây dựng `apps/storefront/src/lib/tet-3d-blossom-sprites.ts` và `apps/storefront/src/components/tet-3d-blossom-fall.tsx` đặt làm **chế độ không khí mặc định (`"tet_3d"`)** trên toàn bộ Storefront:

1. **Bộ Sprite Hoa Xuân Độ Phân Giải Cao Nướng Sẵn Offscreen (Nổi Bật Trên Cả Nền Sáng Lẫn Nền Tối):**
   - **Cánh Mai Vàng Hoàng Kim đơn (`maiPetal`) & Bông Mai 5 Cánh (`maiBlossom`):** Cánh cong Bézier khía mềm, chuyển sắc từ vàng tơ `#FEF9C3` → vàng hoàng kim `#FACC15` → chân cánh cam hổ phách `#D97706`, có gân cánh mảnh và viền bóng ấm nhẹ để nổi rõ sắc nét trên nền trắng kem của trang web.
   - **Cánh Đào Phai Nhật Tân đơn (`daoPetal`) & Bông Đào Xuân 5 Cánh (`daoBlossom`):** Sắc hồng phấn `#FFF1F2` → hồng đào tươi `#FB7185` → tâm đỏ thắm `#E11D48` điểm nhụy vàng.
   - **Vảy Vàng Lá Lộc Xuân (`goldFoilFlake`):** Mảnh lá vàng kim 24K sáng lấp lánh.
2. **Toán Học Phối Cảnh 3D Thật & Lật Cánh Phản Chiếu Ánh Nắng Xuân (`True 3D Camera Projection + Specular Glint`):**
   - Mỗi cánh hoa tồn tại trong không gian 3 chiều thực `(X, Y, Z)` với `Z ∈ [-220, +520]` và Camera tiêu cự `F = 620`, hệ số chiếu phối cảnh `perspectiveScale = F / (F + Z)`:
     - **Tầng Cận Cảnh Bokeh 3D (`Z < -40`):** Cánh hoa bay sát ống kính máy ảnh (`scale 1.15..1.55`, nướng sẵn bản sprite mờ ống kính Depth-of-Field `blur bokeh`), lướt qua nhanh tạo chiều sâu điện ảnh cực kỳ chân thực!
     - **Tầng Trung Tiêu Điểm (`Z ∈ [-40, +240]`):** Cánh hoa và bông mai/đào 5 cánh sắc nét từng chi tiết.
     - **Tầng Xa Sâu Thẳm (`Z > +240`):** Nhỏ thanh thoát trôi bồng bềnh cùng vảy vàng kim.
   - **Ma Trận Xoay 3 Trục Euler `(pitch, yaw, roll)` + Ánh Nắng Phản Chiếu (`3D Specular Highlight`):**
     - Mỗi frame, cánh hoa xoay mềm quanh cả 3 trục `pitch` (lật đầu–cuối), `yaw` (nghiêng trái–phải), `roll` (xoay tròn).
     - Dùng phép biến đổi affine 3D chiếu lên Canvas (`ctx.setTransform` theo `cos(pitch)`, `sin(yaw)`, `roll`) khiến cánh hoa **thực sự uốn cong, lật nghiêng mặt trước – mặt sau trong không gian 3 chiều**!
     - Tính vector pháp tuyến mặt cánh hoa `nz = cos(pitch) * cos(yaw)`: mỗi khi cánh hoa lật đúng góc đón ánh mặt trời xuân (`nz > 0.86`), vẽ chồng nhẹ một đốm sáng `glowSprite(champagne)` lóe lên mượt mà như ánh nắng phản chiếu trên cánh hoa tươi và lá vàng thật!
3. **Tương Tác Hầm Gió 3D Khi Cuộn Trang (`3D Scroll Parallax Tunnel`) & Khi Vuốt / Di Chuột (`3D Cone Wind Gust`):**
   - Khi cuộn trang: vận tốc cuộn đẩy các cánh hoa theo tỷ lệ `perspectiveScale^1.6` (cánh hoa gần mắt vọt nhanh gấp 3 lần cánh hoa xa) kèm lực xoáy gió ngang 3D.
   - Khi di chuột hoặc chạm vuốt màn hình: tạo **sóng gió hình nón 3D** quanh điểm chạm đẩy các cánh hoa bay dạt và xoay tít nhanh hơn quanh trục `pitch/yaw`, đồng thời nhả ra **chùm 4–6 cánh hoa mai/đào non & bụi vàng 3D** bay tỏa theo quán tính ngón tay!

---

## 2. ĐẠI TIỆC PHÁO HOA GIAO THỪA HÌNH CẦU 3D (`True 3D Spherical Volumetric Fireworks`)

Nâng cấp `apps/storefront/src/components/celebration-fireworks-provider.tsx` lên chuẩn **Pháo Hoa Khối Cầu 3 Chiều**:

1. **Vật Lý Nổ Hình Cầu 3D (`Fibonacci 3D Sphere Projection`):**
   - Mỗi tia pháo hoa có vận tốc không gian 3 chiều `(vx, vy, vz)` phân bố đều trên mặt cầu 3D (thay vì vòng tròn phẳng 2D!).
   - Tại thời điểm `ageMs`, vị trí 3D của tia pháo là `(rx, ry, rz)` chịu lực cản không khí và trọng lực `fall`, sau đó chiếu qua Camera 3D `pScale = F / (F + rz)`:
     - Những tia pháo nổ **lao thẳng về phía người xem (`rz < 0`)** phóng to rực sáng và mở rộng tốc độ cao, còn những tia bay ra phía sau bầu trời (`rz > 0`) nhỏ dịu và mờ hơn theo chiều sâu `depthAlpha` — tạo cảm giác **một quả cầu pháo hoa 3D khổng lồ nở bung lơ lửng ngay trước mắt**!
2. **4 Tuyệt Kỹ Đạn Pháo Hoa Tết 3D:**
   - **Đại Cúc Hoàng Kim Cầu Kép (`3D Double-Sphere Imperial Chrysanthemum`):** Cầu ngoài vàng rực `#FCD34D`, cầu nhân trong đỏ ruby `#FB7185` & ngọc trai `#FFFDF7`.
   - **Liễu Rủ Tơ Vàng Đêm Giao Thừa (`3D Weeping Gold Brocade + Crackling Strobe`):** Tơ vàng buông rủ mềm trong không gian 3D, nửa cuối vòng đời đầu tia nhấp nháy sao kim tuyến lấp lánh kèm tiếng nổ lách tách.
   - **Pháo Hoa Song Hỷ Đào – Mai (`3D Peach Blossom & Jade Peony`):** Sắc hồng đào thắm hòa vàng kim và ngọc lục bảo.
   - **Pháo Sao Thổ Vành Đai Nghiêng 3D (`3D Tilted Saturn Ring Shell`):** Nhân cầu đỏ son ở tâm bao quanh bởi một **vành đai sao vàng nghiêng góc 32 độ trong không gian 3D** cực kỳ mãn nhãn!
3. **Kịch Bản Khai Hỏa Sống Động:**
   - Tự động bắn **2 quả pháo 3D Chào Xuân** ở hai sườn màn hình ngay lần đầu khách ghé Trang chủ trong phiên (`sessionStorage`, sau `850ms` không cản trở đọc nội dung).
   - Bắn **Pháo Mừng Lộc** khi Lưu Voucher hoặc mở Phong Bao Hái Lộc 3D.
   - Bắn **Đại Tiệc Giao Thừa 5 Quả 3D Liên Hoàn** (tăng dần tầm cao và độ hoành tráng trong `3.8s`) khi Đặt đơn hàng thành công hoặc bấm `✓ Đã nhận được hàng`.
   - Có nút **`🎆 Pháo hoa`** ngay trên Header để khách bấm thưởng thức bất cứ lúc nào!

---

## 3. SÂN KHẤU VÒNG XOAY 3D CAROUSEL "HÁI LỘC ĐẦU XUÂN" & PHONG BAO LÌ XÌ 3D MỞ NẮP THẬT (`Tet3DLixiCarouselModal`)

Tạo `apps/storefront/src/components/tet-3d-lixi-modal.tsx` và gắn nút mở nổi bật **`🧧 Hái Lộc 3D`** (với huy hiệu bao lì xì nghiêng 3D ánh kim lấp lánh) trên Hero/Gian hàng Tết Trang chủ, trên dải lối tắt Mobile và trong trang `/vouchers`:

1. **Vòng Xoay 3D Carousel 5 Phong Bao Lì Xì Hoàng Gia (`CSS 3D Ring perspective: 1200px` + `preserve-3d`):**
   - 5 Phong bao đỏ sơn mài ép kim vàng mang 5 chữ thư pháp nổi khối **`Phúc · Lộc · Thọ · An · Khang`** xếp thành một **vòng tròn 3D thực thụ trong không gian** (`transform: rotateY(calc(var(--idx) * 72deg + var(--ring-angle))) translateZ(210px)` trên Desktop / `translateZ(145px)` trên Mobile).
   - Người dùng có thể **kéo/vuốt ngang bằng chuột hoặc ngón tay** để xoay vòng quay 3D 5 phong bao mượt theo quán tính vật lý, hoặc bấm mũi tên trái/phải để chọn phong bao ưng ý!
   - Mỗi phong bao có **cấu trúc 3 lớp chiều sâu `preserve-3d`**: Lớp nền gấm đỏ vân mây (`Z=0`) → Khung viền kim tuyến & đồng xu vàng đúc nổi (`translateZ(16px)`) → Lớp ánh nhũ kim loại Holographic chạy theo góc nghiêng 3D!
2. **Hoạt Cảnh Mở Nắp Phong Bao 3D & Bay Thiệp Voucher Thật Từ Lòng Bao:**
   - Khi khách bấm **`Mở Lộc Ngay`** vào phong bao đang chọn:
     1. Phong bao bay tiến về chính diện gần mắt người xem (`translateZ(130px) scale(1.08)`), lắc 3D ba nhịp hào hứng trong quầng tia sáng mặt trời xoay tròn.
     2. **Nắp tam giác ép kim phía trên thực sự mở lật 180 độ quanh trục bản lề 3D (`transform-origin: top center; transform: rotateX(180deg)`)**, lộ lớp lót nhung vàng bên trong!
     3. Từ trong lòng phong bao, **Tấm Thiệp Lộc Xuân Đinh Mùi 2027** trượt bay vọt lên xoay nhẹ ra chính giữa màn hình giữa cơn mưa pháo giấy & đồng xu vàng 3D, trao tặng:
        - **Lời chúc Tết Đinh Mùi may mắn cát tường** + **1 Mã Voucher Ưu Đãi Thật Đang Mở Của Cửa Hàng** (tải trực tiếp từ `sfFetch("vouchers")`, ưu tiên mã khách chưa lưu và còn lượt).
        - Nút **`🧧 Nhận Lộc & Lưu Vào Ví Voucher`** gọi thẳng API claim voucher thật 1 chạm và đồng bộ toàn Shop! (Nếu khách đã lưu trọn bộ voucher hiện có, trao Thiệp Đại Cát + dẫn thẳng sang Kho Voucher / Giỏ hàng để dùng lộc ngay).

---

## 4. CỔNG ĐÈN LỒNG LỤA ĐỎ 3D ĐA MÚI, ĐỒNG HỒ LẬT SỐ 3D GIAO THỪA & HIỆU ỨNG MUA SẮM 3D TOÀN TRANG

1. **Đôi Đèn Lồng Lụa Đỏ 3D Đa Múi & Cành Mai – Đào Tương Tác Góc Trang (`apps/storefront/src/components/site-tet-3d-garland.tsx`):**
   - Treo tinh tế ở hai mép góc trên dưới thanh Header (thu gọn khéo ở rìa trên Mobile không che bất kỳ chữ hay nút bấm nào): bên trái **Cành Đào Phai + Đèn Lồng chữ `Phúc` 3D**, bên phải **Cành Mai Vàng + Đèn Lồng chữ `Lộc` 3D**.
   - Bầu đèn lồng dựng hiệu ứng **khối cầu lụa 3D đa múi phát sáng ấm từ lõi nến bên trong**, đung đưa con lắc 3 chiều (`rotateZ` + `rotateY` nhẹ) kèm tua rua vàng vẫy lệch pha.
   - **Tương tác chạm / gẩy đèn lồng:** Khi khách lướt chuột hoặc chạm tay vào bầu đèn lồng, chiếc đèn lồng nảy đung đưa lò xo 3D mạnh hơn, làm rụng xuống **5 cánh hoa mai / đào xoay 3D** và ngân vang tiếng chuông gió đúng phía tai trái hoặc tai phải!
2. **Đồng Hồ Sơn Mài Lật Lá Số 3D Đếm Ngược Tới Giao Thừa Đinh Mùi 2027 (`apps/storefront/src/components/tet-3d-flip-countdown.tsx`):**
   - Đặt nổi bật trong khu Gian hàng Tết / ngay dưới Hero Tết Trang chủ, đếm ngược chính xác tới **`00:00:00 Mùng 1 Tết Đinh Mùi (06/02/2027 Giờ VN UTC+7)`** (qua Giao thừa tự đổi sang đại cảnh chúc mừng Năm Mới Đinh Mùi).
   - 4 cụm **`NGÀY` · `GIỜ` · `PHÚT` · `GIÂY`** thiết kế dạng **hộp cơ khí Split-Flap 3D sơn mài đỏ chữ vàng hoàng kim**: mỗi khi giây/phút đổi số, nửa lá bài trên gập xuống `rotateX(-90deg)` và nửa lá dưới lật mở `rotateX(90deg -> 0deg)` với bóng đổ bản lề 3D sắc sảo!
3. **Thẻ Sản Phẩm Tết Nghiêng Từ Tính 3D & Tem Nổi Ép Kim (`ProductCard` 3D Upgrade):**
   - Các sản phẩm nhóm Tết (`Quà Tết & Đặc Sản Xuân`, `Bánh kẹo`, `Bia & đồ uống tiệc`, món quà xuân/mứt/hạt/trà/bánh chưng) có **Tem Nổi Ép Kim Đỏ – Vàng lướt ánh kim loại (`🧧 Quà Xuân` / `✿ Lộc Tết`)**; trên Desktop khi di chuột lên thẻ, thẻ nghiêng nhẹ theo góc 3D từ tính tinh tế (`max ±3.5deg`) kèm vầng phản sáng vàng ấm trên mặt thẻ.
4. **Chạm Đâu Nở Hoa 3D Đấy (`tap-ripple.ts`) & Chuyến Bay "Rước Lộc Về Giỏ" Có Đồng Xu Vàng Xoay 3D (`cart-motion-provider.tsx`):**
   - Mỗi cú chạm `Thêm vào giỏ` / `Mua ngay` / `Lưu Voucher` bung vòng sóng ánh vàng và **6 cánh hoa mai – đào xoay nghiêng 3D** từ đầu ngón tay.
   - Khi sản phẩm bay vòng cung về Giỏ hàng, kéo theo **dải đuôi sao chổi kim tuyến vàng – đỏ**, và ngay khoảnh khắc đáp vào Giỏ hàng sẽ **tung lên 2–3 Đồng Xu Vàng Khắc Chữ `Lộc` xoay 3D quanh trục dọc (`rotateY 0 -> 720deg` nhìn rõ ánh cạnh đồng xu dày!)** rồi rơi lấp lánh vào giỏ!
5. **Dải Lụa Đỏ Chuyền Tin Chợ Tết (`live-promo-ticker.tsx`) & Nền Đèn Trời 3D Bay Lên (`ambient-page-backdrop.tsx`):**
   - Thanh băng chuyền tin chợ Tết khoác sắc lụa đỏ chỉ vàng ánh nhũ chạy mượt lời chúc Xuân Đinh Mùi xen ưu đãi thật; lớp nền trang điểm thêm các đốm **Đèn Trời Lễ Hội 3D** ấm áp bay chậm lên cao theo nhiều lớp chiều sâu.

---

## 5. DÀN HÒA ÂM TẾT NGŨ CUNG ĐỊNH VỊ KHÔNG GIAN ÂM THANH NỔI 3D (`3D Spatial Stereo Web Audio Engine`)

Nâng cấp `apps/storefront/src/lib/sound-effects.ts` (100% Web Audio API tổng hợp trực tiếp, `0` file âm thanh ngoài):
1. **Định Vị Âm Thanh Không Gian Trái – Phải (`StereoPannerNode` Spatialization):**
   - Hỗ trợ tham số `panX` (`-0.85` trái → `0` giữa → `+0.85` phải, tính tự động từ tọa độ `x / window.innerWidth` của quả pháo hoa, chiếc đèn lồng vừa chạm hoặc nút sản phẩm vừa bấm!): pháo nổ bên trái vang bên tai trái, đèn lồng góc phải ngân chuông bên tai phải cực kỳ chân thực!
2. **Trọn Bộ Âm Sắc Lễ Hội Tết Cổ Truyền Êm Tai, Sang Trọng:**
   - **`playTetDanTranhGlissando()`:** Lướt 6 dây Đàn Tranh thang âm Ngũ cung Việt Nam (`C5 – D5 – F5 – G5 – A5 – C6`) thanh tao khi mở Sân khấu Hái Lộc 3D.
   - **`playTet3DFireworkSound(panX, intensity)`:** Đủ 3 pha sống động: tiếng pháo thăng thiên *vút* xé gió bay lên → tiếng nổ *bùm* sub-bass trầm ấm có chiều sâu bầu trời → tràng pháo kim tuyến *lách tách* rải nhẹ trong không gian stereo!
   - **`playLixi3DUnfoldAndCoinSound()`:** Tiếng xóc phong bao giấy gấm + hợp âm chuông khánh vàng & đồng xu ngân vang khi nắp lì xì 3D mở ra Voucher.
   - **`playTetDrumAndGongFinale()`:** Tiếng Trống hội *"Tùng! Tùng – Tùng!"* ấm hào hùng điểm chiêng vàng khi đặt đơn thành công.
   - **`playSpringLanternWindChime(panX)`:** Tiếng chuông gió xuân trong vắt khẽ ngân khi chạm đèn lồng (có cooldown `800ms`, tôn trọng tuyệt đối nút tắt/bật âm thanh `SoundToggle`).

---

## 6. TRUNG TÂM ĐIỀU KHIỂN KHÔNG KHÍ LỄ HỘI 3D TRÊN HEADER (`Festive3DControlBar`)

Tạo `apps/storefront/src/lib/festive-atmosphere.ts` & `apps/storefront/src/components/festive-atmosphere-control.tsx`, tích hợp gọn đẹp vào Header `SiteShell` (cả Desktop & Mobile):
- Cho phép chuyển mượt tức thì giữa 3 chế độ (lưu `localStorage`, mặc định là **`"tet_3d"`**):
  1. **`🌸 Xuân 3D`** *(Mặc định)*: Bật trọn bộ Mưa Hoa Mai Đào 3D, Đèn lồng 3D, Đèn trời, Sóng nở hoa & Đuôi lộc vàng.
  2. **`❄️ Tuyết 3D`**: Chuyển sang màn Tuyết Xuân pha lê tương tác gió.
  3. **`🌿 Tối giản`**: Tắt các hạt bay nền cho người muốn giao diện tĩnh.
- Đi kèm nút **`🧧 Hái Lộc`**, nút **`🎆 Pháo hoa`** (bấm bắn ngay màn pháo hoa cầu 3D mừng xuân) và nút **`🔊 Âm thanh`**.

---

## 7. KIỂM THỬ NGHIÊM NGẶT & DEPLOY LÊN PRODUCTION (`https://shop.ducnamdev.site`)

1. **Kiểm thử Code, Unit Tests & Build Production:**
   - Chạy `npm run test:unit`, `npm run lint`, `npx tsc --noEmit` và `npm run build` trong `apps/storefront` đạt **PASS 100%** tuyệt đối không lỗi.
2. **Kiểm chứng Thực tế Trên Trình duyệt (Cả Desktop `1440×900` & Mobile `375×812`):**
   - Kiểm tra độ mượt `60–120fps` của Mưa Hoa Mai Đào 3D (nhìn rõ cánh hoa uốn lật 3D và lóe ánh nắng), Pháo hoa hình cầu 3D nổ có chiều sâu lao về phía mắt, Vòng xoay 3D Carousel 5 bao lì xì mở nắp gập 180 độ rút ra đúng Mã Voucher thật từ API, Đèn lồng 3D gẩy rụng hoa + chuông gió stereo, Đồng hồ lật lá bài 3D đếm ngược Giao thừa Đinh Mùi 2027, và Đồng xu vàng xoay 3D khi thêm giỏ hàng.
   - Đảm bảo trên Điện thoại `375px` không có `1px` tràn ngang nào và không một hiệu ứng nào che khuất hay cản trở thao tác tìm kiếm, thêm giỏ, thanh toán.
3. **Deploy Hoàn Chỉnh Lên `server-pc` (`https://shop.ducnamdev.site`):**
   - Đồng bộ toàn bộ mã nguồn `apps/storefront` lên `server-pc`, rebuild container `storefront` trong Compose project `infra`.
   - Kiểm tra trực tiếp `https://shop.ducnamdev.site` trả HTTP 200 và vận hành rực rỡ, mượt mà; xác nhận `9router` (`localhost:20128`) và các container `tp-*` trên `server-pc` nguyên vẹn 100%.
</unified_3d_festival_architecture>
