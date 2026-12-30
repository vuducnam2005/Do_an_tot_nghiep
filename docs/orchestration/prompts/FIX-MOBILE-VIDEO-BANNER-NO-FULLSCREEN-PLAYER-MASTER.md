# SIÊU PROMPT — KHÓA CỨNG VIDEO BANNER TẾT "RỒNG BAY PHƯỢNG MÚA" THÀNH BANNER NỀN THUẦN TÚY TRÊN MỌI ĐIỆN THOẠI (CHỐNG 100% BẤM MỞ TRÌNH PHÁT VIDEO / TUA VIDEO TRÊN SAFARI · CHROME · ZALO · CỐC CỐC · SAMSUNG)

<context>
Bạn là Principal Mobile Web Media & Graphics Engineer thực hiện sửa dứt điểm lỗi tương tác trên điện thoại cho **Video Banner Tết 2027 "Rồng Bay Phượng Múa"** (`apps/storefront/src/components/tet-dragon-phoenix-stage.tsx`, `tet-2027-season-banner.tsx` và `home-hero-carousel.tsx`) trên **Storefront (`https://shop.ducnamdev.site`)** thuộc dự án **Retail Decision AI** (`D:\luufilecode\DoAnTotNghiep`).

### Nguyên nhân gốc rễ gây ra lỗi trên điện thoại hiện tại
Trong `apps/storefront/src/components/tet-dragon-phoenix-stage.tsx` (dòng 250–329):
1. Phần tử `<video>` đang được render trực tiếp phủ toàn bộ diện tích khung banner (`h-full w-full absolute inset-0 z-10`) mà không có tấm khiên chặn cảm ứng ở trên, đồng thời đang gắn `src={blob:...}` và `aria-label`.
2. Trên trình duyệt di động thực tế tại Việt Nam (**iOS Safari, Cốc Cốc Mobile, Zalo / Messenger In-App WebView, Samsung Internet, Xiaomi Browser**), trình duyệt có cơ chế **"Native Video Assistant / Media Hit-Test"** ở tầng hệ điều hành: hễ phát hiện thẻ `<video>` có kích thước lớn hiển thị trên màn hình, CSS `pointer-events: none` trên thẻ cha **bị bỏ qua**, khiến khi người dùng chạm tay vào vùng banner Rồng Phượng là trình duyệt lập tức **bật mở trang/cửa sổ trình phát video gốc toàn màn hình có thanh tua thời gian (scrubbable player)**, phá vỡ hoàn toàn trải nghiệm Banner thương mại điện tử!
</context>

<strict_rules>
1. **Bảo vệ tuyệt đối hạ tầng & quy tắc dự án (`AGENTS.md`):**
   - **TUYỆT ĐỐI KHÔNG** tắt, restart hoặc chạm vào tiến trình `9router` tại `http://localhost:20128/` (local) và `tp-9router` cùng toàn bộ container `tp-*` trên `server-pc`.
   - **TUYỆT ĐỐI KHÔNG** chạy `git push` hoặc `git push --force`.
2. **Tiêu chuẩn nghiệm thu bắt buộc:**
   - Trên **100% trình duyệt điện thoại và máy tính** (iPhone Safari, Chrome Android, Zalo WebView, Messenger, Cốc Cốc, Samsung Internet), khi người dùng **chạm 1 lần, chạm đúp, nhấn giữ (long-press) hoặc vuốt cuộn ngang/dọc** trực tiếp lên hình Rồng Bay Phượng Múa:
     - **TUYỆT ĐỐI KHÔNG BAO GIỜ** mở ra trang xem video, không bật trình phát fullscreen, không hiện thanh tua video, không hiện nút Play `▶` đè lên banner, không hiện menu *"Mở video trong tab mới / Tải video"*!
     - Nó phải hành xử **giống hệt 100% một tấm Banner động liền khối với trang web** (vuốt lên là cuộn trang mượt mà, giữ nguyên tốc độ lặp vô tận 0 khựng như hiện tại!).
</strict_rules>

---

<implementation_blueprint>

## KIẾN TRÚC 3 LỚP KHÓA CỨNG (`HIDDEN 2×2 HARDWARE DECODER` → `GPU CANVAS PAINTER` → `TOUCH-PAN SHIELD`)

Nâng cấp trực tiếp **`apps/storefront/src/components/tet-dragon-phoenix-stage.tsx`** (và kiểm tra đồng bộ `tet-2027-season-banner.tsx` + `home-hero-carousel.tsx`) theo kiến trúc chuẩn công nghiệp sau:

### 1. Lớp 1 — Giấu Bộ Giải Mã `<video>` Xuống Kích Thước `2×2px` Chìm Dưới Đáy (`z-[-1]`, Không Trình Duyệt Nào Bắt Được!)
- **Lưu ý sống còn về hiệu năng phần cứng trên iOS/Android:** Không đặt `display: none`, `visibility: hidden` hay `left: -9999px` (vì WebKit/Blink sẽ ngắt bộ giải mã phần cứng khi nghĩ video nằm ngoài màn hình!).
- Thay vào đó, đặt thẻ `<video>` nằm gọn bên trong khung stage nhưng thu về **`width: 2px; height: 2px; opacity: 0.001; position: absolute; top: 0; left: 0; z-index: -1; pointer-events: none;`**:
  - Vì kích thước `< 32×32px` và nằm ở `z-index: -1` dưới cả ảnh Poster lẫn Canvas, **100% bộ dò Video Assistant của Cốc Cốc, Zalo, Samsung Internet, Xiaomi và iOS Safari đều bỏ qua hoàn toàn**, đồng thời **không bao giờ lộ nút Play gốc của iOS khi bật Chế độ nguồn điện thấp**, nhưng bộ giải mã phần cứng GPU vẫn giải mã đủ 100% khung hình khi banner nằm trong màn hình!
- Khóa đầy đủ mọi thuộc tính và sự kiện trên thẻ `<video>` giải mã ngầm này:
  - `muted`, `autoPlay`, `loop`, `playsInline`
  - Thuộc tính mở rộng cho WebView di động (truyền qua props/ref an toàn chuẩn TypeScript): `webkit-playsinline="true"`, `x5-playsinline="true"`, `x5-video-player-type="h5-page"`
  - `controls={false}`, `controlsList="nodownload nofullscreen noremoteplayback noplaybackrate"`
  - `disablePictureInPicture`, `disableRemotePlayback`, `tabIndex={-1}`, `aria-hidden="true"`
  - Phòng vệ kép bằng JS trên phần tử `video`: lắng nghe `webkitbeginfullscreen` và `fullscreenchange` — nếu bất kỳ WebView dị biệt nào tự gọi fullscreen thì lập tức gọi `webkitExitFullscreen?.()` / `document.exitFullscreen?.()` ngay trong cùng tick; chặn `onClick`, `onContextMenu` với `e.preventDefault()`.
  - Thêm cơ chế tự đánh thức êm khi chạm cuộn trang lần đầu (`pointerdown` / `touchstart` `{ once: true, passive: true }` trên `document`) nếu trình duyệt di động đang bật tiết kiệm pin chặn autoplay lần đầu: vừa chạm lướt trang là video tự chạy ngầm và vẽ lên Canvas mượt mà!

### 2. Lớp 2 — Vẽ Khung Hình Lên Bề Mặt `<canvas>` Sắc Nét (`Zero Video Hit-Target & Zero Loop Blink`)
- Đặt phần tử **`<canvas role="img" aria-label={alt}>`** phủ khít khung hiển thị (`absolute inset-0 z-10 h-full w-full pointer-events-none select-none ${mediaPositionClass} ${mediaClassName}`), nằm ngay trên ảnh tĩnh `<img src={TET_POSTER_SRC} />` (`z-0`).
- Thiết lập kích thước buffer `<canvas>` chuẩn sắc nét (`1280×720` khớp tỷ lệ gốc của video hoặc cắt khung `object-cover` chuẩn `72% 50%` cho biến thể `mobile` nếu muốn vẽ khớp tuyệt đối khung `aspect-[21/9]` / `aspect-[16/10]` mà không méo hình!). *(Mẹo cực gọn & chuẩn xác 100%: giữ nguyên buffer `<canvas width={1280} height={720} className={`${mediaPositionClass} ${mediaClassName} ...`} />` — CSS `object-cover object-[72%_50%]` hoạt động trên `<canvas>` giống hệt 100% trên `<img>` và `<video>`, nên `ctx.drawImage(vid, 0, 0, 1280, 720)` chỉ tốn `< 0.25ms` trên GPU mà giữ nguyên bố cục Rồng – Phượng từng pixel trên cả Desktop lẫn Mobile!).*
- Sử dụng **`vid.requestVideoFrameCallback`** (kèm fallback `requestAnimationFrame` cho trình duyệt cũ không có `requestVideoFrameCallback`) để chỉ vẽ lại đúng khi có frame video mới giải mã xong, và dừng hoàn toàn khi `paused === true` (cuộn khuất màn hình hoặc ẩn tab = `0% CPU/GPU`!).
- **Lợi ích kép cực lớn:** Vì `<canvas>` giữ nguyên bức hình vừa vẽ ở frame cuối trong vài mili-giây bộ giải mã vòng về `0.00s`, hiện tượng nháy khung hình lúc lặp vòng cũng biến mất tuyệt đối 100%!

### 3. Lớp 3 — Tấm Khiên Chặn Cảm Ứng Trong Suốt Cho Banner (`Transparent Banner Touch Shield`)
- Phủ một lớp `<div aria-hidden="true" data-testid="sf-tet-banner-touch-shield" />` ở trên cùng của vùng hình ảnh/video (`absolute inset-0 z-20 pointer-events-auto touch-pan-y select-none`, style `WebkitTouchCallout: "none"`, `onContextMenu={(e) => e.preventDefault()}` — đặt dưới `z-index` của các nút bấm CTA `Sắm Quà Tết` / `Hái Lộc 3D` / `Bộ Combo` để các nút CTA vẫn bấm cực nhạy 100%!):
  - Khi người dùng chạm, nhấn giữ hay vuốt lên vùng hình Rồng Phượng trên điện thoại, ngón tay chỉ chạm vào lớp `div` thuần túy này với `touch-action: pan-y` giúp cuộn trang dọc mượt như lụa, tuyệt đối không bao giờ xuyên xuống bất kỳ phần tử media nào!

---

## KIỂM THỬ BẮT BUỘC & DEPLOY LÊN PRODUCTION (`https://shop.ducnamdev.site`)

1. **Kiểm tra Code & Build:**
   - Chạy `npm run test:unit`, `npm run lint`, `npx tsc --noEmit` và `npm run build` trong `apps/storefront` đạt **PASS 100%**.
2. **Kiểm thử Thực tế trên Playwright Chế Độ Điện Thoại (`isMobile: true`, `hasTouch: true`, `375×812`):**
   - Mở Trang chủ `/`, đợi Banner Rồng Phượng chạy động trên `<canvas>`.
   - Thực hiện thao tác `tap()`, `dblclick()`, nhấn giữ (`contextmenu`) trực tiếp vào chính giữa vùng Rồng Phượng trên Mobile:
     - Xác nhận URL trang không đổi (không nhảy sang `/videos/...` hay `blob:...`), `document.fullscreenElement === null`, không có thẻ `<video>` nào nhận được sự kiện click/tap, và các nút `Sắm Quà Tết`, `Hái Lộc 3D`, `Bộ Combo` vẫn bấm chuyển trang / mở modal bình thường 100%!
3. **Deploy lên `server-pc` (`https://shop.ducnamdev.site`):**
   - Đồng bộ mã nguồn lên `server-pc`, rebuild container `storefront` trong project `infra`.
   - Kiểm tra trực tiếp `https://shop.ducnamdev.site` trả HTTP 200; xác nhận `9router` (`localhost:20128`) và toàn bộ container `tp-*` trên `server-pc` nguyên vẹn 100%.
</implementation_blueprint>
