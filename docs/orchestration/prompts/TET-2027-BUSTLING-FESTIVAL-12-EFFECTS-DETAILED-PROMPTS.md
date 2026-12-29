# BỘ SIÊU PROMPT CHI TIẾT 12 HIỆU ỨNG LỄ HỘI TẾT ĐINH MÙI 2027 — BIẾN STOREFRONT THÀNH KHÔNG GIAN CHỢ TẾT NHỘN NHỊP · RỰC RỠ · MƯỢT 120FPS (HOA MAI ĐÀO · ĐẠI TIỆC PHÁO HOA · ÂM THANH NGŨ CUNG · HÁI LỘC LÌ XÌ · ĐÈN LỒNG TƯƠNG TÁC)

<context>
Bạn là Principal Creative Technologist, Web Audio Synthesizer & High-Frame-Rate Canvas/UI Architect thực hiện nâng cấp toàn diện bầu không khí lễ hội Tết Nguyên Đán Đinh Mùi 2027 cho trang bán hàng trực tuyến **Storefront (`apps/storefront` — `https://shop.ducnamdev.site`)** của hệ thống **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`).

Tài liệu này chứa **12 PROMPT KỸ THUẬT CHI TIẾT CHO TỪNG HIỆU ỨNG MỘT (`HIỆU ỨNG #01` → `HIỆU ỨNG #12`)** được thiết kế đồng bộ với nhau thành một bản giao hưởng thị giác & âm thanh Tết Việt Nam sống động, nhộn nhịp, sang trọng và chân thực nhất. Khi được giao triển khai trọn bộ, bạn phải hoàn thành **đầy đủ cả 12 hiệu ứng** (hoặc khi người dùng chỉ định mã số hiệu ứng cụ thể thì triển khai chính xác các hiệu ứng đó).
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cùng toàn bộ container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`.
   - 100% câu chữ giao diện tiếng Việt chuẩn xác, giàu văn hóa Tết Việt; tuyệt đối không có bất kỳ nhãn cấm nào (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `SKU`, `AI generated`).
   - Mọi ưu đãi trong tính năng Hái Lộc / Lì Xì **BẮT BUỘC lấy từ API Voucher thật của hệ thống (`/api/v1/storefront/vouchers`)**, tuyệt đối không bịa mã giảm giá giả không dùng được khi thanh toán!
2. **Kỷ luật Độ Mượt 120fps & Tối Ưu Khung Hình Điện Thoại (`Zero-Lag & Mobile-Safe`):**
   - **CẤM TUYỆT ĐỐI** gọi `ctx.shadowBlur` hoặc tạo `createRadialGradient` mới bên trong vòng lặp `requestAnimationFrame`! Mọi cánh hoa mai, cánh hoa đào, bụi vàng, đốm sáng pháo hoa phải được **vẽ sẵn 1 lần duy nhất vào Offscreen Canvas (`bake` pattern như `apps/storefront/src/lib/glow-sprites.ts`)**, mỗi frame chỉ gọi `ctx.drawImage(...)`.
   - Mọi lớp phủ hạt bay, đèn lồng góc, pháo hoa phải giữ `pointer-events: none` (chỉ riêng phần tử nhỏ cần tương tác như thân đèn lồng ở góc an toàn hoặc nút Hái Lộc mới nhận click và tuyệt đối không che khuất ô Tìm kiếm, nút Giỏ hàng, nút `Mua ngay` hay thanh `Bottom Navigation` trên điện thoại!).
   - Tự động `pause` toàn bộ vòng lặp Canvas & `AudioContext` khi tab ẩn (`document.visibilityState !== "visible"`), tôn trọng `prefers-reduced-motion: reduce`, và cho phép khách chuyển chế độ / tắt bật 1 chạm.
</strict_rules>

---

## PROMPT HIỆU ỨNG #01 — MƯA CÁNH HOA MAI VÀNG · HOA ĐÀO PHAI & BỤI VÀNG LỘC XUÂN TƯƠNG TÁC GIÓ 3D (`TetBlossomPetalFall`)

- **File tạo mới / nâng cấp:**
  - `apps/storefront/src/lib/tet-blossom-sprites.ts`
  - `apps/storefront/src/components/tet-blossom-petal-fall.tsx` (phối hợp cùng `interactive-chill-snowfall.tsx` thông qua bộ chọn chế độ Hiệu ứng #12, đặt **`🌸 Mai Đào Xuân` làm chế độ mặc định** khi mở Shop!).
- **Thiết kế Đồ họa Offscreen Sprites (Nướng 1 lần duy nhất, sắc nét trên cả nền sáng lẫn nền tối):**
  1. **`maiPetalSprite` (`36×36px`) — Cánh Hoa Mai Vàng Hoàng Kim:** Vẽ cánh hoa hình giọt nước đầu khía mềm bằng đường cong Bézier, chuyển sắc từ vàng tươi rực rỡ `#FEF08A` → `#FACC15` → gốc cánh cam mật `#D97706`, có viền sáng mảnh và bóng đổ ấm cực nhẹ (`rgba(180, 83, 9, 0.18)`) để nổi bật rõ ràng trên nền trắng kem của trang sản phẩm!
  2. **`maiFullFlowerSprite` (`44×44px`) — Bông Mai 5 Cánh Xoay Tròn:** 5 cánh vàng tròn trịa đối xứng quanh nhụy đỏ cam chấm nhị vàng nhỏ xíu (chiếm ~15% số hạt để tạo điểm nhấn quý phái).
  3. **`daoPetalSprite` (`36×36px`) — Cánh Hoa Đào Phai Nhật Tân:** Dáng cánh thon mềm thanh tú, chuyển sắc hồng phấn `#FFF1F2` → `#FDA4AF` → gốc hồng đào thắm `#F43F5E`, viền sương hồng dịu.
  4. **`daoFullFlowerSprite` (`42×42px`) — Bông Đào 5 Cánh Xuân Bắc:** Hồng thắm tươi tắn có tâm nhụy vàng tơ.
  5. **`goldLeafMoteSprite` (`24×24px`) — Bụi Vàng Kim Tuyến Lộc Xuân:** Hạt vảy vàng kim lấp lánh như lá vàng mỏng bay lơ lửng trong nắng xuân.
- **Vật lý Lật Cánh 3D & Tương Tác Lướt / Vuốt Mượt Như Thật:**
  - Số lượng hạt tối ưu: Desktop `62` hạt (42% cánh mai/bông mai, 42% cánh đào/bông đào, 16% bụi vàng lộc xuân); Mobile `30` hạt thoáng đẹp.
  - **Hiệu ứng lật cánh 3D trong gió (`3D Petal Tumbling`):** Khi vẽ bằng `ctx.save(); ctx.translate(x, y); ctx.rotate(angle); ctx.scale(1, 0.32 + 0.68 * Math.abs(Math.cos(flutterPhase)));`, cánh hoa sẽ nghiêng mình lật mặt trước – mặt sau y hệt cánh hoa thật chao liệng trong gió xuân!
  - **Tương tác cuộn trang (`Scroll Spring Breeze`):** Khi khách lướt cuộn trang, toàn bộ màn hoa mai – đào dâng lượn theo chiều sâu thị sai 3D (`z = 0.4..1.0`) và xoáy nhẹ sang ngang.
  - **Tương tác di chuột / vuốt tay (`Aerodynamic Gust & Blossom Trail`):** Trong bán kính `120px` quanh con trỏ / ngón tay vuốt, các cánh hoa bị gió rẽ dạt mềm mại sang hai bên, đồng thời dọc theo đường vuốt nhả ra **3–5 cánh hoa đào/mai tí hon (`6–10px`) cùng hạt bụi vàng kim** xoay tản theo quán tính tay vuốt rồi mờ dần trong `650ms`!

---

## PROMPT HIỆU ỨNG #02 — ĐẠI TIỆC PHÁO HOA GIAO THỪA 4 KIỂU ĐẠN NGHỆ THUẬT & NÚT BẮN PHÁO MỪNG XUÂN (`TetGrandFireworksUpgrade`)

- **File nâng cấp:** `apps/storefront/src/components/celebration-fireworks-provider.tsx` & `apps/storefront/src/lib/glow-sprites.ts`.
- **Mở rộng Bảng Màu Pháo Hoa Tết Hoàng Gia (`GLOW_COLORS`):**
  - Bổ sung `rubyRed: "#FB7185"`, `crimsonCore: "#E11D48"`, `peachBlossom: "#F9A8D4"`, `imperialGold: "#FCD34D"`, `jadeSpring: "#34D399"`.
- **Thiết kế 4 Kiểu Đạn Pháo Hoa Vật Lý Dạng Đóng (`Closed-Form Physics`, 0 giật lag ở mọi tần số quét):**
  1. **Đạn 1 — Cúc Đại Hoàng Kim 2 Tầng (`Double-Ring Imperial Gold Chrysanthemum`):** Vòng ngoài tia vàng rực `#FCD34D`, nhụy trong tia trắng ngọc `#FFFDF7` xen hồng đào `#FB7185`, chớp sáng tâm ấm áp.
  2. **Đạn 2 — Liễu Rủ Tơ Vàng Kim Tuyến (`Brocade Weeping Willow with Crackling Tips`):** Hệ số rủ dài (`drag: 0.976`, `gravity: 0.12`, `trailStep: 2.6`), ở giai đoạn `55%–95%` vòng đời, đầu mỗi tia liễu chớp nhấp nháy hạt sao kim tuyến (`twinkle strobe`) cực kỳ chân thực!
  3. **Đạn 3 — Hoa Mẫu Đơn Đỏ Hồng Song Hỷ (`Crimson & Peach Peony`):** Nổ bung sắc đỏ hồng Tết rực rỡ kết hợp sao bốn cánh (`starSprite`) ở đầu tia.
  4. **Đạn 4 — Pháo Vút Chéo Khai Xuân (`Twin Crossed Comet Rockets`):** Hai quả pháo bắn chéo đối xứng từ hai bên sườn màn hình, để lại dải tàn lửa vàng rơi lả tả trước khi nở hoa trên đỉnh.
- **4 Thời Điểm Kích Hoạt Pháo Hoa Thông Minh (Vui Nhộn Mà Tinh Tế):**
  1. **Chào Xuân Đầu Phiên (`fireTetWelcomeSalute`):** Ngay lần đầu khách mở Trang chủ trong phiên (`sessionStorage.getItem("sf.tet2027.welcomed")`), sau `900ms` khi trang đã lên hình mượt, bắn nhẹ **2 quả pháo chào xuân đối xứng ở hai mép màn hình**!
  2. **Khi Lưu Voucher / Mở Phong Bao Hái Lộc:** Bắn pháo giấy kim tuyến đỏ – vàng & 2 quả pháo tầm trung rực rỡ.
  3. **Khi Đặt Đơn Hàng Thành Công hoặc Bấm `✓ Đã nhận được hàng` (`fireTetNewYearFinale`):** Mở màn **Đại Tiệc Pháo Hoa Giao Thừa 5 Quả Liên Hoàn** kéo dài `3.6 giây` theo nhịp leo thang (2 quả mở màn hai bên → 2 quả liễu rủ tầm cao → 1 quả đại cúc hoàng kim chính giữa đỉnh trời!).
  4. **Nút Tương Tác Chủ Động `🎆 Bắn pháo hoa`:** Cho phép khách bấm nút nhỏ trên thanh điều khiển Tết hoặc trên Banner Tết để tự tay kích hoạt màn pháo hoa mừng xuân bất cứ lúc nào (có cooldown `2.8s` chống spam).

---

## PROMPT HIỆU ỨNG #03 — DÀN HÒA ÂM & HIỆU ỨNG ÂM THANH TẾT CỔ TRUYỀN TỔNG HỢP BẰNG WEB AUDIO API (`TetPentatonicSoundEngine`)

- **File nâng cấp:** `apps/storefront/src/lib/sound-effects.ts`.
- **Nguyên tắc kỹ thuật:** Tổng hợp **100% bằng `AudioContext` (Oscillator + BiquadFilter + Filtered Noise Envelope)** — **0 KB file `.mp3`/`.wav` ngoài**, không bao giờ lỗi 404, độ trễ `< 5ms`, tự động ngắt hoàn toàn khi người dùng bấm tắt loa `SoundToggle` hoặc trước khi có tương tác đầu tiên của người dùng (`navigator.userActivation`).
- **6 Âm Sắc Tết Việt Nam Đặc Trưng Cần Bổ Sung:**
  1. **`playTetDanTranhGlissando()` (Tiếng Gảy Đàn Tranh Ngũ Cung Xuân):**
     - Gảy lướt nhanh 6 nốt thang Ngũ cung truyền thống (`C5: 523.25Hz` → `D5: 587.33Hz` → `F5: 698.46Hz` → `G5: 783.99Hz` → `A5: 880.00Hz` → `C6: 1046.50Hz`), mỗi nốt cách nhau `52ms`, kết hợp sóng `triangle` (thân dây tơ ấm) + sóng hài bậc 2 `sine` (tiếng ngân kim loại thanh tao của dây đàn tranh, `attack 4ms`, `decay 480ms`). Phát khi mở Hái Lộc Đầu Xuân hoặc mở Kho Voucher!
  2. **`playTetFireworkShowSound(shellCount)` (Âm Thanh Pháo Hoa Giao Thừa 3 Pha Chân Thực):**
     - *Pha 1 (Pháo vút lên):* `playBreath` quét dải tần `340Hz → 2050Hz` trong `0.38s` nghe đúng tiếng pháo thăng thiên xé gió.
     - *Pha 2 (Tiếng nổ trầm ấm trên cao):* Sóng `sine` trượt nhanh `128Hz → 38Hz` trong `0.26s` cộng xung `lowpass noise 420Hz` tạo tiếng *"Bùm!"* tròn ấm, vang xa mà không chói tai.
     - *Pha 3 (Tiếng pháo kim tuyến nổ lách tách):* 8–12 hạt xung `bandpass 2400–3800Hz` cực ngắn (`18ms`, biên độ nhỏ tinh tế `peak 0.024`) rải ngẫu nhiên từ `0.45s` đến `1.35s` sau tiếng nổ chính như mưa sao rơi lách tách!
  3. **`playLixiShakeSound()` & `playLixiRevealJackpotSound()` (Tiếng Xóc Bao Lì Xì & Mở Lộc Vàng):**
     - Tiếng lắc bao giấy đỏ xào xạc nhẹ (`bandpass noise 1400Hz` theo 3 nhịp lắc `0s, 0.11s, 0.22s`), tiếp nối bằng hợp âm chuông vàng ngân vang `F5 + A5 + C6 + F6` trong vắt khi mở ra Voucher!
  4. **`playTetFestivalDrumAndGong()` (Tiếng Trống Hội & Chiêng Vàng Mừng Đơn Hoàn Tất):**
     - 3 tiếng trống hội ấm (`sine` `98Hz → 48Hz` theo tiết tấu *"Tùng! Tùng – Tùng!"*) khép lại bằng tiếng khánh/chiêng đồng ngân ấm (`440Hz + 660Hz + 880Hz` decay `1.1s`) khi đặt đơn thành công!
  5. **`playSpringWindChime()` (Tiếng Chuông Gió Xuân Khẽ Ngân):**
     - Phát 2 nốt chuông pha lê cao khẽ khàng (`A5 → E6` hoặc `G5 → D6`, âm lượng dịu `peak 0.028`, có cooldown tối thiểu `900ms`) khi khách chạm/di chuột đung đưa chiếc đèn lồng Tết!

---

## PROMPT HIỆU ỨNG #04 — CỔNG ĐÈN LỒNG LỤA ĐỎ & CÀNH MAI – CÀNH ĐÀO TƯƠNG TÁC GÓC TRANG (`SiteTetHeaderGarland`)

- **File tạo mới & tích hợp:**
  - `apps/storefront/src/components/site-tet-header-garland.tsx` (tích hợp khéo léo vào `SiteShell` ngay sát mép dưới Header trên Desktop, và phiên bản siêu gọn sát hai mép rìa trên Mobile không che bất kỳ chữ hay nút bấm nào!).
- **Thiết kế Thẩm mỹ & Tương tác Vật lý:**
  - **Góc trên bên trái:** Một nhánh **Đào Phai miền Bắc** nở hoa hồng phấn kèm **1 chiếc Đèn Lồng Lụa Đỏ Hoàng Gia** có tua rua vàng đung đưa nhịp con lắc êm ái (`3.8s ease-in-out infinite`).
  - **Góc trên bên phải:** Một nhánh **Mai Vàng miền Nam** rực rỡ kèm **1 chiếc Đèn Lồng Đỏ khắc chữ `Phúc / Lộc` ánh kim** phát vầng hào quang ấm dịu.
  - **Tương tác thú vị (`Hover / Tap Pendulum Kick + Petal Drop`):**
    - Riêng bầu đèn lồng có vùng tương tác gọn (`pointer-events-auto cursor-pointer`, còn cành lá xung quanh `pointer-events-none`): khi khách di chuột lướt qua hoặc lấy ngón tay gẩy nhẹ vào đèn lồng:
      1. Chiếc đèn lồng nảy đung đưa biên độ lớn hơn bằng vật lý lò xo giảm chấn (`spring swing animation`), tua rua vẫy nhịp theo sau!
      2. Ngân nhẹ 1 tiếng **Chuông gió xuân (`playSpringWindChime()`)** trong vắt!
      3. Rơi lả tả xuống **4–5 cánh hoa mai / hoa đào nhỏ** xoay tròn từ cành hoa ngay phía trên chiếc đèn lồng đó!

---

## PROMPT HIỆU ỨNG #05 — SÂN KHẤU "HÁI LỘC ĐẦU XUÂN" RUNG CÀNH MAI MỞ PHONG BAO LÌ XÌ SĂN VOUCHER THẬT (`InteractiveLuckyLixiModal`)

- **File tạo mới:** `apps/storefront/src/components/tet-lucky-lixi-experience.tsx` (gắn nút mở nổi tinh tế **`🧧 Hái Lộc Xuân`** trên Banner Tết / dải lối tắt nhanh trang chủ và trong trang `/vouchers`).
- **Trải nghiệm "Rồng Bay Phượng Múa — Hái Lộc Đầu Năm" 100% Nối Nghiệp Vụ Thật:**
  1. Khi bấm **`🧧 Hái Lộc Xuân`**, mở Modal Sân Khấu Đỏ Son – Vàng Kim sang trọng (hoặc Bottom-Sheet mượt trên điện thoại), phát tiếng lướt **Đàn Tranh Ngũ Cung (`playTetDanTranhGlissando()`)**.
  2. Trên cành mai vàng rực rỡ có treo **5 Phong Bao Lì Xì Đỏ Ép Kim** mang 5 chữ vàng: **`Phúc` · `Lộc` · `Thọ` · `An` · `Khang`** đang khẽ đung đưa lấp lánh.
  3. Khi khách chạm chọn bất kỳ 1 phong bao nào:
     - Phong bao đó bay ra giữa sân khấu, **lắc mạnh 3 nhịp (`playLixiShakeSound()`)** trong luồng tia sáng mặt trời xoay tròn (`raysSprite` vàng kim).
     - Nắp phong bao bật mở mượt mà kèm pháo giấy kim tuyến nổ bung (`fireConfettiBurst` + `playLixiRevealJackpotSound()`), rút ra tấm **Thiệp Lộc Xuân Đinh Mùi 2027** gồm:
       - **Câu chúc Tết may mắn ngẫu nhiên tinh tuyển** (VD: *"Xuân Đinh Mùi vạn sự hanh thông — Tài lộc dồi dào, gia đạo an khang!"*).
       - **1 Mã Voucher Ưu Đãi Thực Tế Đang Còn Lượt Của Cửa Hàng** (lấy trực tiếp từ `sfFetch<PublicVoucherWalletResponse>("vouchers")`, ưu tiên mã khách chưa lưu và còn lượt!).
       - Nút **`🧧 Nhận Lộc & Lưu Voucher Ngay`** gọi thẳng API claim voucher thật (`POST vouchers/{code}/claim`), cập nhật luôn ví Voucher toàn hệ thống! (Nếu khách đã lưu hết mọi mã đang mở, hiển thị tấm thẻ *Đã Thu Trọn Lộc Ví Voucher* kèm nút *Dùng Lộc Mua Sắm Ngay →* dẫn thẳng tới giỏ hàng / Gian hàng Quà Tết).

---

## PROMPT HIỆU ỨNG #06 — CHẠM ĐÂU NỞ HOA ĐẤY (`TetBlossomTapRipple`)

- **File nâng cấp:** `apps/storefront/src/lib/tap-ripple.ts` & `apps/storefront/src/app/globals.css`.
- **Chi tiết hiệu ứng:**
  - Khi chế độ không khí Tết đang bật, nâng cấp hàm `emitTapRipple(card, event)` (được gọi khi khách bấm `Thêm vào giỏ`, `Mua ngay`, `Lưu Voucher`, `Thêm trọn bộ Combo`):
  - Ngoài vòng gợn sóng ánh vàng champagne mượt (`radial-gradient` vàng kim ấm), sinh thêm **6 phần tử vector siêu nhẹ** (3 cánh mai vàng `#FACC15`, 2 cánh đào hồng `#FDA4AF`, 1 sao vàng 4 cánh `#FEF08A`, kích thước `8–11px`) bung tỏa theo 6 góc hướng tâm (`35px – 58px`) bằng Web Animations API (`element.animate(...)` chạy thẳng trên GPU Compositor, tự `.remove()` sạch sẽ sau `620ms`, **0 rò rỉ DOM**!).

---

## PROMPT HIỆU ỨNG #07 — CHUYẾN BAY "RƯỚC LỘC VỀ GIỎ" CÓ ĐUÔI SAO KIM TUYẾN & ĐỒNG XU LỘC NẢY VÀO GIỎ (`FestiveFlyToCartTrail`)

- **File nâng cấp:** `apps/storefront/src/components/cart-motion-provider.tsx`.
- **Chi tiết hiệu ứng:**
  - Trong suốt hành trình `~1150ms` khi bức ảnh sản phẩm bay vòng cung vào nút Giỏ hàng trên Header (hoặc Bottom Nav trên Mobile):
    - Đính kèm một **dải đuôi sao chổi Tết (`Golden & Crimson Stardust Trail`)** gồm các hạt kim tuyến vàng `#FCD34D`, cánh đào nhỏ `#FDA4AF` và sao trắng ngọc trai tỏa nhẹ dọc quỹ đạo bay rồi tan mượt.
    - Đúng khoảnh khắc vật phẩm đáp trúng nút Giỏ hàng (`impact moment`): nút Giỏ hàng co giãn đàn hồi, lóe vầng hào quang vàng kim ấm và **nảy lên 2 đồng xu vàng tròn khắc chữ `Lộc` nhỏ xinh** xoay nhẹ rồi rơi gọn vào miệng giỏ hàng cùng tiếng chuông vàng trong trẻo!

---

## PROMPT HIỆU ỨNG #08 — DẢI LỤA ĐỎ CHUYỀN TIN CHỢ TẾT & CÂU ĐỐI MỪNG XUÂN (`TetFestivalLiveTicker`)

- **File nâng cấp:** `apps/storefront/src/components/live-promo-ticker.tsx`.
- **Chi tiết hiệu ứng:**
  - Khoác áo Tết nhộn nhịp cho thanh băng chuyền thông báo đầu trang: nền chuyển sắc đỏ ruby – ngọc bích sang trọng hoặc kem ngọc viền chỉ vàng kim mảnh (`border-y border-[#F5D07A]/50 bg-gradient-to-r from-[#7F1D1D] via-[#991B1B] to-[#7F1D1D] text-[#FEF9C3]`), có ánh nhũ vàng chạy nhẹ ngang dải lụa.
  - Nội dung dòng chảy mượt mà (`GPU translate3d marquee`, tự dừng khi di chuột/chạm tay): đan xen hài hòa giữa **Câu chúc Tết Đinh Mùi 2027**, **Thông tin Voucher thật đang mở phát hành**, **Bộ Combo Mâm Cỗ / Quà Tết tiết kiệm** và **Chính sách giao hàng tận nhà / nhận quầy nhanh**, phân cách bởi biểu tượng hoa mai vàng `✿` và đèn lồng đỏ mini.

---

## PROMPT HIỆU ỨNG #09 — ĐỒNG HỒ SƠN MÀI ĐẾM NGƯỢC TỚI GIAO THỪA TẾT ĐINH MÙI 2027 (`TetNewYearCountdownCard`)

- **File tạo mới & tích hợp:** `apps/storefront/src/components/tet-countdown-strip.tsx` (tích hợp gọn đẹp ngay trong `TetFestiveShowcaseBanner` hoặc ngay dưới Hero Banner Tết trên Trang chủ).
- **Chi tiết hiệu ứng:**
  - Đếm ngược chính xác theo múi giờ Việt Nam (`Asia/Ho_Chi_Minh`, `UTC+7`) tới thời khắc **Giao Thừa Mùng 1 Tết Nguyên Đán Đinh Mùi 2027 (`2027-02-06T00:00:00+07:00`)**! (Khi đã bước qua mốc Giao thừa thì tự động chuyển sang thông điệp chúc mừng **`🎆 Chúc Mừng Năm Mới Xuân Đinh Mùi 2027 — Khai Xuân Đại Cát!`**).
  - Bố cục 4 ô số **`NGÀY` : `GIỜ` : `PHÚT` : `GIÂY`** thiết kế như **4 thẻ bài sơn mài đỏ thẫm viền vàng hoàng kim (`bg-[#450A0A] border border-[#FCD34D]/60 text-[#FEF08A] tabular-nums`)**; mỗi khi con số giây/phút nhảy, chữ số trượt lật nhẹ bằng CSS transform mượt mà, đứng cạnh nút **`🧧 Hái Lộc Ngay`** tạo không khí rộn ràng chuẩn lễ hội lớn!

---

## PROMPT HIỆU ỨNG #10 — TEM ÉP KIM "LỘC TẾT / QUÀ XUÂN" LƯỚT SÁNG & HÀO QUANG THẺ SẢN PHẨM TẾT (`TetProductCardFestiveAura`)

- **File nâng cấp:** `apps/storefront/src/components/product-card.tsx` & `apps/storefront/src/app/globals.css`.
- **Chi tiết hiệu ứng:**
  - Tự động nhận diện thông minh các sản phẩm mang không khí Tết (thuộc danh mục `Quà Tết & Đặc Sản Xuân`, `Bánh kẹo`, `Bia & đồ uống tiệc`, hoặc tên có từ khóa *Quà Tết, Bánh chưng, Mứt, Hạt điều, Trà sen, Lì xì, Giò*):
    - Đính một **Tem Nơ Ép Kim Góc Phải Dưới Khung Ảnh** (hoặc cạnh nhãn giảm giá, không đè nút Yêu thích): nền đỏ son viền vàng kim có vệt sáng kim loại chạy ngang định kỳ mỗi 4.5 giây (`sf-badge-sheen`), ghi ngắn gọn **`✿ Lộc Xuân`** hoặc **`🧧 Quà Tết`**.
    - Khi người mua di chuột hoặc chạm vào thẻ sản phẩm Tết, viền thẻ ửng sắc **Vàng Kim – Đỏ Hồng ấm áp (`hover:border-[#F59E0B]/70`)** kèm bóng đổ ánh hổ phách dịu, tôn vinh món quà Tết sang trọng hơn hẳn thẻ thường.

---

## PROMPT HIỆU ỨNG #11 — NỀN LỤA ÁNH XUÂN ẤM ÁP & ĐÈN TRỜI BAY CHẬM (`TetSilkAuroraBackdrop`)

- **File nâng cấp:** `apps/storefront/src/components/ambient-page-backdrop.tsx` & `apps/storefront/src/app/globals.css`.
- **Chi tiết hiệu ứng:**
  - Khi chế độ không khí Tết đang bật, nâng cấp lớp nền ánh sáng sống (`AmbientPageBackdrop`) phía sau toàn bộ các trang:
    - Hòa quyện 3 vầng sáng lụa cực dịu: **Vàng Champagne Hoàng Kim (`rgba(253, 230, 138, 0.28)`)**, **Hồng Đào Xuân (`rgba(254, 205, 211, 0.20)`)** và **Ngọc Bích Tươi (`rgba(167, 243, 208, 0.22)`)** giữ nền trang vẫn sáng trong, sang trọng và độ tương phản chữ đạt chuẩn tuyệt đối.
    - Điểm xuyết **10–14 đốm Đèn Trời Lễ Hội (`Floating Sky Lantern Glow Motes`)** phát ánh cam vàng ấm áp trôi từ từ hướng lên cao (`translate3d` chu kỳ `22–32 giây`), hoàn toàn chạy trên GPU Compositor (`0% CPU`).

---

## PROMPT HIỆU ỨNG #12 — THANH ĐIỀU KHIỂN KHÔNG KHÍ TẾT 1 CHẠM TRÊN HEADER (`TetAtmosphereControlBar`)

- **File tạo mới & tích hợp:**
  - `apps/storefront/src/lib/festive-atmosphere.ts` (quản lý state đồng bộ bằng `useSyncExternalStore` + lưu `localStorage` key `"sf.festive_mode.v1"` với 3 chế độ: `"tet"` [mặc định!], `"snow"`, `"off"`).
  - `apps/storefront/src/components/festive-atmosphere-control.tsx` (thay thế vị trí của `SnowfallToggle` trong `SiteShell` cả trên thanh Top Strip Desktop lẫn thanh công cụ Mobile gọn đẹp).
- **Chi tiết trải nghiệm:**
  - Gồm cụm điều khiển nhỏ gọn, tinh xảo trên Header:
    1. **Nút Chuyển Chế Độ Không Khí (`🌸 Tết` / `❄️ Tuyết` / `🌿 Tắt`):** Bấm 1 chạm xoay vòng mượt giữa **Mưa Hoa Mai Đào & Đèn Lồng Tết** (mặc định mở sẵn cho mọi khách vào Shop thấy ngay không khí Tết rộn ràng!), **Tuyết Xuân Pha Lê**, hoặc **Tối Giản**.
    2. **Nút Bắn Pháo Hoa Nhanh (`🎆`):** Bấm 1 chạm bắn ngay 2 quả pháo hoa Giao thừa kèm âm thanh mừng xuân!
    3. **Nút Loa Âm Thanh Tết (`SoundToggle` sẵn có):** Bật/tắt toàn bộ dàn âm thanh Ngũ cung, tiếng pháo hoa và chuông gió.

---

## QUY TRÌNH KIỂM THỬ ĐỘ MƯỢT & DEPLOY LÊN PRODUCTION (`https://shop.ducnamdev.site`)

1. **Kiểm tra Chất lượng Code & Build:**
   - Chạy `npm run lint`, `npx tsc --noEmit` và `npm run build` trong `apps/storefront` đạt **PASS 100%** không một lỗi TypeScript hay ESLint.
2. **Kiểm thử Trải nghiệm Thực tế trên Trình duyệt (Desktop `1440×900` & Mobile `375×812`):**
   - Mở Trang chủ `Shop`: kiểm tra ngay khoảnh khắc vào trang thấy **Mưa cánh hoa Mai Vàng – Đào Phai lật 3D**, **Đèn lồng đỏ đung đưa hai góc** (chạm vào nảy đung đưa + rơi cánh hoa + ngân chuông gió), **Đồng hồ đếm ngược Giao thừa Đinh Mùi 2027**, **Dải lụa đỏ tin chợ Tết**, **2 quả pháo hoa chào xuân mượt 60fps+**.
   - Bấm **`🧧 Hái Lộc Xuân`**: kiểm tra hiệu ứng lắc bao lì xì, tiếng đàn tranh ngũ cung, pháo giấy nổ bung và **nhận được đúng Mã Voucher thật từ API**, bấm lưu vào ví thành công.
   - Bấm **`Thêm vào giỏ`**: kiểm tra sóng nở cánh hoa tại điểm chạm + sản phẩm bay kéo đuôi sao vàng + xu chữ `Lộc` nảy vào giỏ.
   - Kiểm tra nút chuyển chế độ **`🌸 Tết` ↔ `❄️ Tuyết` ↔ `🌿 Tắt`** và nút **`🎆 Bắn pháo hoa`** hoạt động tức thì trên cả máy tính lẫn điện thoại mà không che khuất bất kỳ nút mua hàng nào.
3. **Deploy lên `server-pc` (`https://shop.ducnamdev.site`):**
   - Đồng bộ mã nguồn lên `server-pc`, rebuild container `storefront` trong project `infra`.
   - Kiểm tra trực tiếp `https://shop.ducnamdev.site` trả HTTP 200 và toàn bộ 12 hiệu ứng Tết vận hành mượt mà, rực rỡ; xác nhận `9router` (`localhost:20128`) và các container `tp-*` trên `server-pc` nguyên vẹn 100%.
