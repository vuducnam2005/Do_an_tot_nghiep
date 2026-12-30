# Gian hàng: thẻ bay từ hai mép, rung giọt nước, và nút Trang chủ (2026-12-28)

**Đã được thay thế ngày 2026-12-29** bằng làn sóng nâng 3D và vệt sáng lụa, chạy ở mọi kệ hàng: xem [STOREFRONT-VELVET-WAVE.md](STOREFRONT-VELVET-WAVE.md). Phần dưới chỉ còn giá trị lịch sử.

Trạng thái: bản đang chạy tại `https://shop.ducnamdev.site` là `retail-storefront:20270121-zoom-shake-scroll-place` từ 19:19 ngày 2026-12-28 (xem phần cuối). Các phần ngay dưới đây mô tả bản trước đó, `20270121-water-drop-fly-in`, chạy từ 18:29. API và web quản trị giữ `20270121-live-today-stream`. Không có migration. Chưa commit.

## Đã đổi

- `src/lib/card-flight.ts`: quỹ đạo 8 tư thế theo đặc tả, nối bằng đường cong trơn thành 36 khung hình. Không đụng DOM nên có unit test riêng.
- `src/lib/liquid-splash.ts`: một vòng gợn 420 ms và 4 giọt (điện thoại) hoặc 6 giọt (máy tính) trong 460 ms, tự xóa. Tối đa 10 lần bắn cùng lúc.
- `src/components/reveal-grid.tsx`: dùng hai mô-đun trên. Thẻ cất cánh khi đã lộ 30%, hoặc sau 240 ms nếu mới ló ra, để người xem thấy trọn chuyến bay.
- `src/components/site-shell.tsx`: năm chỗ bấm về trang chủ dùng chung `handleHomeNavClick`; thêm lớp chứa giọt nước.
- `src/app/globals.css`, `package.json`, `tests/unit/card-flight.test.mjs`.

## Khác đặc tả

- Lớp giọt nước nằm trong trang (`absolute`) chứ không `fixed`: khách thường vẫn đang cuộn lúc thẻ đáp, lớp `fixed` sẽ để giọt nước trôi khỏi thẻ.
- Thẻ rộng (hai banner, danh sách dạng hàng) xoay và phồng ngang ít hơn để không đè lên thẻ bên cạnh.
- Trong ngăn giỏ hàng, thẻ chỉ bay 56 px từ trái và không phồng ngang, để không sinh thanh cuộn ngang.

## Kết quả đo (bản production tại máy, Chromium, 1440×900 và 390×844)

| Việc | Kết quả |
| --- | --- |
| `typecheck`, `lint`, `test:unit`, `build` | 0 lỗi, 27 cảnh báo `<img>` có từ trước, 51/51, 24/24 trang |
| Cỡ và khoảng cách xuất phát | 0,36; 180–360 px (máy tính), 150–165 px (điện thoại) |
| Tràn ngang, thẻ kẹt ẩn, `transform` còn sót | 0 ở mọi trang đã đo |
| Trang chủ và logo | cuộn mượt về 0 khi ở `/`; từ trang khác mở ngay tại 0; Ctrl+bấm và nút Quay lại giữ hành vi cũ |
| Khung hình khi cuộn trang chủ | 57–60; lần mở đầu tiên của trình duyệt mới khựng một lần khoảng 0,2–0,4 giây (bản cũ 0,1–0,17) |
| CPU giả lập chậm 4 lần | 17–23, bản cũ 20 |

Tại máy không có voucher đang mở, nên `/vouchers` được đo với dữ liệu voucher công khai lấy từ trang thật. Chưa thử trên điện thoại thật.

## Kết quả trên địa chỉ thật

- 6 trang (thêm `/wishlist`), máy tính và điện thoại: không tràn ngang, không thẻ kẹt ẩn, 0 lỗi console, lỗi trang và HTTP từ 400 trở lên; CLS 0,004–0,023 khi cuộn thường.
- 10/10 lượt bấm Trang chủ và logo về `scrollY = 0`.
- Hover, thêm vào giỏ (giỏ khách vãng lai, chỉ nằm trong trình duyệt), ngăn giỏ hàng, giảm chuyển động: đạt.
- Cuộn trang chủ 55 khung/giây ở lần mở đầu tiên (một cú khựng 183 ms), 59–60 ở các lần sau.
- `/dashboard` của trang quản trị khi chưa đăng nhập vẫn chuyển về `/login`. Mười container khác, gồm `tp-9router`, không khởi động lại.

## Triển khai và quay lại bản cũ

Kịch bản: `D:\RetailReleases\deploy-water-drop-fly-in.ps1`, chỉ thay container `storefront`. Thư mục `D:\RetailReleases\20270121-water-drop-fly-in` ghép mã API/web của `20270121-live-today-stream` với mã gian hàng mới nhất, nên bản `20270121-convoy-fly-in` được chép từ thư mục này. Không lấy gian hàng từ thư mục `20270121-live-today-stream`: mã gian hàng trong đó là bản cũ.

Quay lại bản trước, chạy trên máy chủ từ `D:\RetailReleases\20270121-scroll-fly-in-spotlight\retail-decision-ai-source`:

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f infra\compose.deploy.yml -f infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build storefront
```

Mã trước khi sửa: `tmp/storefront-fly-in-backup-20261228/`.

## Đợt sau: đoàn thẻ nối đuôi, bay lại mỗi lần lướt tới, và lỗi tự tải liên tục

Trạng thái: chạy thật từ 18:59 đến 19:19 ngày 2026-12-28, ảnh `retail-storefront:20270121-convoy-fly-in`; đã được bản ở phần cuối thay thế.

Yêu cầu của người dùng (thay đặc tả cũ): lướt lúc nào cũng có hiệu ứng, kể cả kéo lên rồi lướt lại; nhẹ và mượt hơn; hàng từ hai lề màn hình bay ra, phóng to dần, nối đuôi nhau về vị trí.

- `card-flight.ts`: thẻ xuất phát ngay ngoài mép màn hình, cỡ 0,34, đi theo một đường cong chậm dần và chỉ phồng tối đa 2% khi về ô. Bỏ lắc, bóp và rung. Mỗi bên là một hàng: thẻ có ô xa nhất dẫn đầu, các thẻ sau cách nhau 112 ms (cuộn chậm), 72 ms hoặc 34 ms (cuộn nhanh); điện thoại hai cột thì hai bên xen kẽ.
- `reveal-grid.tsx`: thẻ ra khỏi màn hình (kể cả khuất dưới thanh đầu trang) thì chờ để bay lại. Kéo lên thì hàng dưới dẫn đầu và thẻ đi từ trên xuống. Ngăn giỏ hàng chỉ bay khi mở; dải trượt ngang không bay lại khi vuốt ngang.
- `liquid-splash.ts`, `globals.css`: vòng nước mờ và mảnh hơn, 4 giọt, bắn khi thẻ còn cách ô không quá 4 px. Khi in trang, thẻ đang chờ vẫn hiện.
- `.sf-below-list` (`overflow-anchor: none`) cho phần "Xem thêm" và chân trang. Trước đó trình duyệt giữ yên chân trang khi sản phẩm mới chèn phía trên, nên vùng "Xem thêm" không bao giờ rời màn hình và danh sách tự tải mãi.

| Việc | Kết quả |
| --- | --- |
| `typecheck`, `lint`, `test:unit`, `build` | 0 lỗi, 27 cảnh báo `<img>` có từ trước, 53/53, 24/24 trang |
| Lướt xuống, lên, xuống, lên ở 4 trang × 2 cỡ màn hình | lượt nào cũng bay, xuất phát ngoài mép; 0 thẻ kẹt ẩn, 0 tràn ngang, 0 `transform` sót, 0 lỗi console/HTTP |
| Nhảy xuống cuối `/products` trên điện thoại | 1 đợt tải (24 sản phẩm); trước khi sửa là 3 đợt sau lần nhảy đầu và 4 đợt sau lần hai |
| CLS sau hai lần nhảy, điện thoại | 1,76; trước khi sửa 13,26. Phần còn lại là chân trang bị đẩy xuống một lần mỗi đợt |
| Khung hình khi cuộn, xuống và lên | 60; lần mở đầu tiên 56 (khựng 100 ms); CPU chậm 4 lần 58–59. Bản `water-drop` đo cùng cách: 60, 54 (khựng 167 ms), 59 |
| Trang chủ và logo, hover, thêm vào giỏ, ngăn giỏ, giảm chuyển động | đạt |

Chưa thử trên điện thoại thật. Trong lúc kiểm tra, máy chủ Next tôi bật ở cổng 3100 tự tắt hai lần (mã 127 của Git Bash, không có thông báo lỗi hay bản ghi sự cố); bật lại qua PowerShell thì chạy ổn qua toàn bộ các lượt đo còn lại. Chưa rõ nguyên nhân.

### Đưa lên và kiểm tra trên địa chỉ thật

- So mã băm cả thư mục gian hàng với bản đang chạy: chênh đúng 8 file của đợt này. Kịch bản `D:\RetailReleases\deploy-convoy-fly-in.ps1` chỉ thay container `storefront`; 15 container khác, gồm `tp-9router`, không khởi động lại.
- Bay lại khi lướt xuống, lên, xuống, lên ở 4 trang × 2 cỡ màn hình: đạt. Tải thêm: đạt 4/4. Trang chủ và logo, hover, thêm vào giỏ (giỏ khách vãng lai trong trình duyệt), ngăn giỏ, giảm chuyển động: đạt.
- Khung hình 60 khi lướt xuống và lên; lần mở đầu tiên 56 (khựng 100 ms); CPU chậm 4 lần 57–59.
- `/dashboard` của trang quản trị khi chưa đăng nhập chuyển về `/login`.
- Bốn mục báo FAIL khi chạy nhiều kịch bản cùng lúc. Chạy riêng thì đạt cả bốn, nhưng hai mục ở trang chủ lộ ra lỗi "trang chủ bị đẩy xuống" ghi bên dưới.

Quay lại bản `water-drop`, chạy trên máy chủ từ `D:\RetailReleases\20270121-water-drop-fly-in\retail-decision-ai-source`, dùng đúng lệnh `docker compose` ở phần "Triển khai và quay lại bản cũ".

Mã trước khi sửa đợt này: `tmp/storefront-load-more-backup-20261228/`, `tmp/storefront-convoy-backup-20261228/`.

## Đợt cuối: nhỏ hơn, phóng to khi tới ô, rung nhẹ; và các lỗi vị trí cuộn

Trạng thái: đang chạy thật từ 19:19 ngày 2026-12-28, ảnh `retail-storefront:20270121-zoom-shake-scroll-place`. Chưa commit.

Hiệu ứng, theo yêu cầu của người dùng (`card-flight.ts`, `reveal-grid.tsx`):

- Cỡ xuất phát 0,17 (trước là 0,34). Thẻ còn nhỏ trong phần lớn quãng bay, đi được 3/4 đường vẫn dưới nửa cỡ, rồi phóng to khi tới ô.
- Vào ô thì rung một nhịp khoảng 1,8 độ rồi tắt dần. Thẻ rộng rung ít hơn. Thời gian 1400, 1040 hoặc 680 ms tùy tốc độ cuộn, trong đó 26% cuối là nhịp rung.

Vị trí cuộn:

- Bỏ `scroll-behavior: smooth` của cả trang. Nó làm trang sản phẩm mở lệch xuống 202 px (máy tính) hoặc 212 px (điện thoại), và làm nút Quay lại trượt từ đầu trang xuống. Nút Trang chủ tự yêu cầu cuộn mượt nên không đổi. Muốn trượt ở đâu thì ghi `behavior: "smooth"` ngay tại đó, đừng bật lại cho cả trang.
- `/products`: vị trí được ghi lúc rời trang, khi danh sách còn trên màn hình (trước đó ghi trễ nên thành 330). Chỉ Quay lại và tải lại mới về chỗ cũ; bấm liên kết thì mở từ đầu. Giữ tối đa 480 món thay vì 144; danh sách dài hơn thì tải tiếp từ chỗ cắt, không bỏ sót.
- `/sale`: khung chờ dài bằng đợt đầu (48 thẻ), nên trình duyệt đủ chỗ để về đúng vị trí.
- Trang chủ: có khung chờ cho các kệ hàng, các khối dưới kệ mang `.sf-below-list`, và dữ liệu xem lần cuối hiện ngay khi quay lại rồi mới làm mới.

| Việc | Trước | Sau |
| --- | --- | --- |
| Quay lại `/products` từ 2000, 4250, 17000 (máy tính) và 5000 (điện thoại) | 330 và 709 | đúng chỗ |
| Quay lại `/sale` từ 1800 (máy tính) và 7500 (điện thoại) | 1621; điện thoại chưa đo | đúng chỗ |
| Trang chủ khi kệ hàng về trễ 2,5 giây (máy tính) và 1,5 giây (điện thoại) | 2200 thành 8255; 3600 thành 16223 | đứng yên |
| Trang sản phẩm mở ở | 202 và 212 | 0 |

Kiểm tra: `typecheck` và `lint` 0 lỗi, `test:unit` 53/53, `build` 24/24 trang; tại máy mọi kịch bản đạt. Trên địa chỉ thật: bay lại 8/8, tải thêm 4/4, liên kết Trang chủ 13/13, giỏ và giảm chuyển động 8/8; vị trí cuộn 14/16, hai mục còn lại (lọc nhóm hàng, quay lại trang chủ) đạt khi chạy riêng. Khung hình 60, lần mở đầu tiên 57 (khựng 133 ms), CPU chậm 4 lần 56–59. Chưa thử trên điện thoại thật.

Còn lại: ở trang chủ, món đang xem có thể dịch khoảng 425 px khi khách vừa xem món đầu tiên, vì kệ "Sản phẩm bạn vừa xem" xuất hiện phía trên; khi mạng chậm có lúc lệch khoảng 117 px.

Máy chủ Next chạy thử trên máy Windows này đã tắt đột ngột ba lần, không có thông báo; lần thứ ba ghi được mã thật là `0xC0000409` (tiến trình Node tự sập). Container thật chạy Linux, `RestartCount` 0.

**Lần đưa lên tiếp theo lấy từ `D:\RetailReleases\20270121-zoom-shake-scroll-place`.** Kịch bản: `D:\RetailReleases\deploy-zoom-shake.ps1`. Quay lại bản trước: chạy đúng lệnh `docker compose` ở phần "Triển khai và quay lại bản cũ" từ `D:\RetailReleases\20270121-convoy-fly-in\retail-decision-ai-source`. Mã trước khi sửa: `tmp/storefront-scroll-place-backup-20261228/`.

## Đợt 2026-12-29: bay mượt hơn, có chiều sâu

Trạng thái: **đang chạy thật** từ 13:59 ngày 2026-12-29, chưa commit. Công cụ khác dùng chung thư mục mã đã đưa phần này lên trong bản `20261229-tet2027-optflow-zero-stutter`; xem mục "Tình trạng trên shop thật" ở cuối.

Vì sao bản trước chưa mượt (đo bằng vết ghi của trình duyệt; bộ đếm 60 khung hình trước đây chỉ đo phía mã chạy nên không thấy):

- Thẻ xuất phát ngay ở 1411 px/giây, phóng to và rung là các nhịp tách rời, rung khoảng 3 lần mỗi giây.
- Mã đọc và ghi bố cục xen kẽ, nên mỗi thẻ rời màn hình là một lần tính lại bố cục.
- Giọt nước được tạo đúng lúc thẻ chạm ô, 2,7 ms mỗi lần, 5 lớp hình mỗi thẻ.
- Biểu tượng trợ lý động bên trong SVG, nên cả trang tính lại bố cục ở mỗi khung hình, kể cả khi đứng yên.

Đã đổi:

- `card-flight.ts`: mọi giá trị chạy trên một đường cong liền. Thẻ tăng tốc êm, lượn vòng cung, xoay nghiêng 38 độ rồi mở dần ra mặt trước; nhịp rung là đuôi tắt dần của cú nghiêng lúc bay (khoảng 1,7 độ, chậm hơn trước hai lần). Thẻ không bao giờ vượt quá cỡ thật nên chữ không bị nhòe rồi nét lại. Thời gian 1500 đến 740 ms, đổi liền theo tốc độ cuộn.
- `reveal-grid.tsx`: thẻ luôn ló ra ở độ cao nhìn thấy được, cất cánh khi lộ 15% (trước 30%), dãy sau chờ dãy trước đi hết (tối đa 260 ms). Đọc hết rồi mới ghi; cả dãy trả lớp hình cùng lúc.
- `liquid-splash.ts`: gợn nước của cả dãy dựng một lần trước khi thẻ tới, 2 lớp hình mỗi thẻ. Lệch ô tối đa 0,4 px.
- `ai-lumina-orb.tsx`: bong bóng và mắt thành lớp HTML riêng, hình vẽ giữ nguyên.
- Thẻ đang bay không được làm mốc giữ vị trí cuộn. Đây là nguyên nhân thật của lỗi "lệch khoảng 117 px" mà phần trên ghi là do mạng chậm; bản chạy thật vẫn còn lỗi này. Khung chờ của "Sản phẩm bạn vừa xem" cao bằng nội dung thật.

| Đo cùng lúc, cùng máy | Bản chạy thật | Bản mới |
| --- | --- | --- |
| Khung hình hỏng mỗi lượt lướt `/products` (không tính lượt mở nguội) | 60 và 75 | 11 và 11 |
| Khung hình hỏng mỗi lượt lướt trang chủ (như trên) | 47 và 171 | 20 và 21 |
| Lượt mở nguội, `/products` và trang chủ | 104 và 229 | 57 và 55 |
| CPU chậm 4 lần, lướt xuống và lên (màn hình 90 Hz) | 47 và 35 khung/giây | 66 và 53 khung/giây |

Kiểm tra tại máy: `typecheck` và `lint` 0 lỗi, `test:unit` 55/55, `build` 24/24 trang; vị trí cuộn 16/16, bay lại 8/8, tải thêm 4/4, liên kết Trang chủ 13/13 khi chạy riêng, giỏ và giảm chuyển động 7/8. Mục còn lại đòi `/vouchers` bay từ hai bên, nhưng lúc đo chỉ có 2 voucher trên lưới 3 cột nên cả hai thuộc nửa trái. Chưa thử trên điện thoại thật.

Còn lại: ở trang chủ, món đang xem vẫn dịch 216 px (máy tính) hoặc 378 px (điện thoại) khi khách vừa xem món đầu tiên, vì kệ "Sản phẩm bạn vừa xem" xuất hiện phía trên.

Mã trước khi sửa: `tmp/storefront-smooth-flight-backup-20261229/`.

### Tình trạng trên shop thật (kiểm tra 15:14 đến 15:27 ngày 2026-12-29)

Người dùng bảo "Đưa lên đi". Khi so mã thì phần bay mượt đã có sẵn trên shop, nên **không đưa thêm bản nào**. Mã trong thư mục lúc đó có 15 file khác bản đang chạy, là việc dở của công cụ kia (giao diện điện thoại, giao diện Tết); đưa lên sẽ kéo theo phần đó.

- **Chỉ trang chủ còn bay.** Bản sửa lúc 13:00 của công cụ kia thêm `flyEnabled = pathname === "/"` vào `reveal-grid.tsx` (gói `shipping-home-flyin`). `/products`, `/sale`, `/vouchers`, `/combos`: 0 khung bay. **Người dùng chốt ngày 2026-12-29: chỉ trang chủ bay.** Giữ nguyên điều kiện này, không bật lại ở trang khác.
- **Trang chủ bay đúng:** 114 lượt bay khi lướt xuống và lên, đều xuất phát ở mép; 0 thẻ bị ẩn, 0 tràn ngang, 0 thẻ sót. `replay-home.mjs` báo sai "edge false" vì còn tính theo cỡ thẻ cũ.
- **(Đã đính chính, xem mục cuối: kết luận này không đứng vững.)** Tuyết làm trang chủ rớt khung hình. `interactive-chill-snowfall.tsx` vẽ lại cả màn hình ở mỗi khung hình. Khung hình hỏng mỗi lượt lướt: để nguyên 64 đến 145; tắt video 88 đến 111; tắt tuyết 20 đến 36; tắt cả hai 8 đến 11 (hai lượt mỗi loại; các lượt đo lúc mạng chập chờn đã bỏ).
- **Lỗi 404 lặp lại:** mọi trang đều gọi `/api/storefront/realtime/stream`, nhưng API đang chạy chưa có địa chỉ này (mã nằm trong `services/api/app/modules/realtime/` ở máy, chưa đưa lên). Vì vậy các kịch bản có mục "không lỗi mạng" đều báo trượt.
- **Sắp đổi trên điện thoại:** `reveal-grid.tsx` ở máy (15:06) thay hiệu ứng bay dưới 768 px bằng hiện dần 0,2 giây, chạy một lần, không giọt nước. Chưa đưa lên.
- **Hướng làm nhẹ (chưa áp dụng):** lớp tuyết sắp được phiên "Tết 2027 3D Festival" thay bằng mưa hoa mai đào làm mặc định, nên phần này do phiên đó làm. Thử trong trình duyệt trên trang thật, khung hình hỏng mỗi lượt: như hiện nay 226; vẽ nửa nhịp 458; dừng khi cuộn 380; vẽ trong Web Worker bằng `OffscreenCanvas` 47; không tuyết 22. Mới có một lượt hợp lệ mỗi kiểu, các lượt sau hỏng vì máy bận.

### Sau bản `20261229-tet-3d-festival` (16:23, phiên Tết 3D đưa lên; kiểm tra 16:28)

- Shop chạy `20261229-tet-3d-festival`; API và web chạy `20261229-omnichannel-realtime-pulse`. Lần đưa shop lên tiếp theo lấy bản này làm gốc.
- Máy tính, trang chủ: 109 lượt bay đủ đường bay, 0 thẻ bị ẩn. **Điện thoại đã đổi sang hiện dần 14 px, không còn bay**; đang chờ người dùng chọn có giữ thẻ bay trên điện thoại không.
- Lỗi 404 của `/api/storefront/realtime/stream` đã hết (200).
- Tuyết chỉ chạy khi khách chọn; mặc định là mưa hoa, cũng vẽ cả màn hình trên luồng chính. Phiên Tết sẽ thử chuyển sang worker. Chưa đo độ giật của bản này vì máy bận.

### Đính chính số "khung hình hỏng" (17:05 ngày 2026-12-29)

Phiên Tết 3D nghi số đếm bị trùng. Kiểm tra lại: bản ghi trùng không ảnh hưởng (778 so với 777), nhưng số "khung hình hỏng" gộp hai loại: khung **không hiện** (`DROPPED`, mắt thấy khựng khi cuộn) và khung **có hiện nhưng phần vẽ trên luồng chính đến trễ** (`PRESENTED_PARTIAL`; cuộn và thẻ bay vẫn trôi). Chỉ tính khung không hiện, mỗi lượt lướt:

| Đo | Khung không hiện | Số cũ (gộp cả hai loại) |
| --- | --- | --- |
| `/products`, bản trước và bản bay mượt | 8 và 6, còn 0 và 0 | 60 và 75, còn 11 và 11 |
| Trang chủ, bản trước và bản bay mượt | 7 và 20, còn 13 và 14: không kết luận được là tốt hơn | 47 và 171, còn 20 và 21 |
| Mở nguội `/products`, trang chủ | 27 và 75, còn 20 và 57 | 104 và 229, còn 57 và 55 |
| Tuyết: để nguyên / tắt tuyết / tắt cả tuyết và video | 14 đến 44 / 14 và 42 / 17 và 20: không khác nhau | 64 đến 145 / 20 và 36 / 8 và 11 |
| Vẽ trong Web Worker (một lượt) so với hiện trạng | 46 so với 60: không đủ để kết luận | 47 so với 226 |

- Vậy **tuyết không phải nguyên nhân làm khựng khi cuộn**, và gợi ý chuyển sang worker không có cơ sở. Phiên Tết đã thử worker với mưa hoa, đo theo số khung khác nhau hiện ra mỗi giây và thấy chậm hơn (28 so với 42), nên không dùng.
- Nút thắt có khả năng cao là GPU: Cốc Cốc của người dùng, tab đang mở là trang shop (theo phiên Tết), chiếm 96% GPU Iris Xe trên màn hình 90 Hz. Phiên Tết đang đưa lên `20261229-tet-light-backdrop` (nền ngừng trôi), họ đo 34 lên 42 khung/giây trên máy tính.
- Từ nay dùng số khung thật sự hiện ra mỗi giây và phần trăm GPU, không dùng `affects_smoothness` một mình.
- 17:03: shop chạy `20261229-tet-light-backdrop` (gốc cho lần đưa lên tiếp theo). Kiểm tra 17:07: máy tính 109 lượt bay đủ đường bay, điện thoại hiện dần, 0 thẻ bị ẩn, 4 trang trả 200. GPU của Cốc Cốc còn 89,5%; chưa biết tab đã tải lại bản mới hay chưa.
