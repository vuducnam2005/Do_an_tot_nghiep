# Đại Lễ Hội Tết Đinh Mùi 2027 đồ họa 3D (cửa hàng)

- **Đặc tả:** `docs/orchestration/prompts/CLAUDE-TET-2027-3D-FESTIVAL-UNIFIED-MASTER.md`
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, 2026-12-29 16:23, https://shop.ducnamdev.site
- **Bản đầu:** cửa hàng `retail-storefront:20261229-tet-3d-festival`; API và web giữ `20261229-omnichannel-realtime-pulse`.
- **Bản 17:03:** cửa hàng `retail-storefront:20261229-tet-light-backdrop`; API và web `20261229-mobile-ipad-ux-overhaul` (công cụ khác đưa lên 16:32). Xem mục "Làm nhẹ nền".
- **Bản 17:40:** cửa hàng `retail-storefront:20261229-tet-landscape`. Xem mục "Cảnh nền Tết, bỏ tuyết".
- **Bản đang chạy từ 17:48:** cửa hàng `retail-storefront:20261229-clean-category-photos`: xóa vạch đen ở mép trên 12 ảnh danh mục (ảnh gốc ở `tmp/category-images-before/`). API và web không đổi. Không có migration. Chưa commit, chưa `git push`.

## Đã có gì

| Tầng | Nội dung | File chính (`apps/storefront/src`) |
|---|---|---|
| 1 | Hoa mai, hoa đào, lá vàng rơi, lật theo ba trục, có gió khi cuộn, rê chuột và vuốt | `components/tet-3d-blossom-fall.tsx`, `lib/tet-3d-math.ts`, `lib/tet-3d-blossom-sprites.ts`, `lib/blossom-bursts.ts` |
| 2 | Pháo hoa hình cầu và vành đai: 2 quả chào ở trang chủ mỗi phiên, chùm may mắn khi mở lì xì hoặc lưu voucher, 5 quả khi đặt hàng xong hoặc bấm "Đã nhận được hàng", nút bắn ở đầu trang | `lib/tet-3d-fireworks.ts`, `components/celebration-fireworks-provider.tsx` |
| 3 | Vòng xoay 5 bao lì xì, nắp gập 180 độ, voucher lấy từ API thật | `components/tet-3d-lixi-modal.tsx`, `lib/tet-lixi.ts` |
| 4 | Đèn lồng, đồng hồ lật đến 00:00 ngày 06/02/2027, tem "Quà Xuân" và "Lộc Tết", thẻ nghiêng tối đa 3,5 độ, sóng vàng khi bấm, xu "Lộc" rơi vào giỏ, ruy băng lụa đỏ, cảnh nền Tết | `components/site-tet-3d-garland.tsx`, `components/tet-3d-flip-countdown.tsx`, `lib/tet-products.ts`, `lib/tap-ripple.ts`, `components/cart-motion-provider.tsx`, `components/live-promo-ticker.tsx`, `components/ambient-page-backdrop.tsx`, `app/tet-3d.css` |
| 5 | Âm thanh ngũ cung đặt trái/phải theo vị trí trên màn hình | `lib/sound-effects.ts` |
| 6 | Thanh điều khiển: Xuân 3D (mặc định), Tối giản, Hái Lộc, Pháo hoa, Âm thanh | `components/festive-atmosphere-control.tsx`, `lib/festive-atmosphere.ts` |

`festive-atmosphere-layers.tsx` gắn lớp phủ theo chế độ đang chọn. Hai file `snowfall-toggle.tsx` và `sound-toggle.tsx` đã bỏ vì thanh điều khiển thay thế.

## Quyết định khi làm

- Không còn voucher để nhận thì bao mở ra "Thiệp Đại Cát". Không bao giờ tự tạo mã.
- Khách chưa đăng nhập được đưa tới trang đăng nhập, mã được giữ lại để tự vào ví.
- Đặt hàng bằng VNPAY không bắn pháo hoa lúc đặt, vì trình duyệt rời trang ngay.
- Sau "Đã nhận được hàng", phiếu đánh giá mở trễ 2,9 giây để không bị pháo hoa che.
- Đèn lồng kéo lên khi cuộn. Màn hình từ 1680 px có lề trống nên đèn ở lại.
- Trên điện thoại giỏ nằm sát mép trên, nên xu bật xuống dưới giỏ thay vì lên trên.
- Không dùng `mix-blend-mode` hay `opacity` trên cả phong bao: trình duyệt sẽ ép phẳng khối 3D.

## Kiểm tra đã chạy

- Trên mã cuối: test đơn vị 74/74 đạt (19 bài mới), typecheck 0 lỗi, lint 0 lỗi và 27 cảnh báo, build production đạt.
- Trình duyệt, 1440×900 và 375×812: 10 trang khác nhau không tràn ngang; trang chủ xem thêm ở 768 và 1920.
- Hành vi (phiên đăng nhập và đơn hàng giả lập trong bài thử): nhận voucher gọi đúng API, khách vãng lai, hết voucher, lỗi mạng, bàn phím và Escape, giảm chuyển động, pháo hoa rồi mới tới phiếu đánh giá.
- Âm thanh: đèn trái −0,8, đèn phải +0,81, pháo hoa trải từ −0,85 đến +0,85, ẩn tab thì tạm dừng.
- Bản công khai: HTTP 200, pháo hoa chào chạy, bao lì xì trả `GIAM10PCT` và `GIAM15K`, 12 tem "Quà Xuân", không có nút nào ở đầu trang bị che, không có lỗi console.

## Làm nhẹ nền (2026-12-29, 17:03, `20261229-tet-light-backdrop`)

> **Đính chính (17:30):** các số ms trong mục này đo bằng trình duyệt chạy ẩn, thấp hơn thực tế khoảng ba lần. Trên máy thật của người dùng, bản này gần như không giảm tải GPU (94% còn khoảng 92%). Mục tiếp theo đo bằng cửa sổ thật.

Tắt thử từng lớp của trang chủ cho thấy canvas hoa chỉ tốn khoảng 0,1 ms GPU mỗi khung hình. Nền phía sau tốn khoảng 1,6 ms, chủ yếu vì ba quầng màu 700 px trôi liên tục nên GPU phải trộn ba lớp rất lớn ở mọi khung hình. Ba quầng nay đứng yên và vẽ chung một lớp. Màu không đổi. Chỉ sửa `globals.css` và `ambient-page-backdrop.tsx`.

| Đo trên trang chủ, GPU máy đang kín | Trước | Sau |
|---|---|---|
| GPU mỗi khung hình, máy tính (trang công khai) | 4,5 ms | 3,2 ms |
| GPU mỗi khung hình, cỡ điện thoại (trang công khai) | 1,65 ms | 1,0 ms |
| Khung hình/giây khi cuộn, máy tính (8 lượt, trung vị) | 34 | 42 |
| Khung hình/giây khi cuộn, cỡ điện thoại (3 lượt, trung vị) | 52 | 70 |

Đã thử vẽ hoa trong Web Worker (OffscreenCanvas) và bỏ. Hoa bay đều hơn, nhưng cuộn trang chậm đi: máy tính 28, điện thoại 65 khung hình/giây. Nghẽn nằm ở GPU, và worker vẽ hoa 50 đến 60 lần mỗi giây nên giành GPU của phần cuộn.

Khôi phục: chạy lệnh ở cuối tài liệu với thư mục `D:\RetailReleases\20261229-mobile-ipad-ux-overhaul`, rồi chép `D:\RetailReleases\20261229-tet-light-backdrop\current-release.before.json` đè lên `current-release.json`.

## Cảnh nền Tết, bỏ tuyết (2026-12-29, 17:40, `20261229-tet-landscape`)

Theo yêu cầu người dùng: bỏ hiệu ứng tuyết, và thay đèn lồng bay bằng nền đẹp, sống động hơn.

- **Cảnh nền** (`components/ambient-page-backdrop.tsx`, `app/tet-3d.css`, `public/images/tet-scene/`): trời, mặt trời, núi, mái đình và thuyền là một lớp tĩnh. Mây vàng trôi, chim én bay ngang, cành đào bên trái và cành mai bên phải đung đưa, quầng nắng thở, bụi vàng bay. Cuộn trang thì cành hoa nhích lên. Máy tính tải khoảng 470 KB ảnh, điện thoại khoảng 200 KB.
- Dưới 1600 px cành hoa nằm sau tiêu đề, nên cành nhạt đi còn 62% và chữ sẫm có quầng sáng quanh nét.
- Chế độ Tối giản giữ nền lụa cũ (đã bỏ ở đợt sau). Máy bật "giảm chuyển động" thấy cảnh đứng yên.
- **Tuyết:** xóa `interactive-chill-snowfall.tsx`, `lib/snow-sprites.ts` và CSS liên quan. Ai từng chọn Tuyết 3D nay thấy Xuân 3D. Bản sao hai file ở `tmp/tet3d-backup/snow-removed/`.
- **Nhẹ GPU:** nền gộp thành một lớp đục, banner không còn cắt góc tròn trên cả khối, đồng hồ lật chỉ tạo lớp 3D khi đang lật, hoa vẽ cách khung trên màn hình nhanh hơn 80 Hz.
- Ảnh vẽ bằng mã trong `tmp/tet-backdrop-art/` (`node make.cjs out`), không lấy ảnh ngoài.

| GPU mỗi khung hình, trang chủ, cửa sổ thật 1440 px @2, Iris Xe 90 Hz | Trung vị |
|---|---|
| Bản trước, trang công khai | 13,9 ms |
| Bản mới, trang công khai (đo sau deploy) | 10,3 ms |
| Bản mới, máy phát triển | 8,2 ms |

Kiểm tra trên mã cuối: 74/74 test đơn vị, typecheck 0 lỗi, lint 0 lỗi và 27 cảnh báo, build đạt. Bài thử hành vi lì xì trượt 2 mục khi chạy cùng lúc với việc khác, chạy riêng thì đạt hết. Trang công khai ở cỡ máy tính và điện thoại: HTTP 200, không tràn ngang, không lỗi console, lì xì trả mã thật. 15 container còn lại giữ nguyên thời điểm khởi động.

Khôi phục: chạy lệnh ở cuối tài liệu với thư mục `D:\RetailReleases\20261229-tet-light-backdrop`, rồi chép `D:\RetailReleases\20261229-tet-landscape\current-release.before.json` đè lên `current-release.json`.

## Đợt sau: chú dê chạy nhảy, bỏ Tối giản, số liệu nhanh hơn (2026-12-29 tối)

Yêu cầu của người dùng: một chú dê giống thật chạy nhảy khắp phần Hái Lộc, bỏ chế độ Tối giản, giảm lag toàn hệ thống và tận dụng máy chủ.

- `20261229-goat-run-fast-figures` (19:00): API, web và cửa hàng, dựng trên `20261229-decisions-transfer-first-v2`.
- `20261229-goat-run-steady`: chỉ cửa hàng, sửa quầng sáng làm màn Hái Lộc dư tối đa 10 điểm chiều cao.

**Chú dê** (`components/tet-lucky-goat.tsx`, `lib/goat-routine.ts`, `public/videos/tet-lucky-goat.mp4`): phim H.264 1,6 MB, nửa trên là màu, nửa dưới là độ trong suốt; một đoạn WebGL nhỏ ghép lại, vị trí do trình duyệt tự chuyển động theo giờ của phim. Mỗi vòng 25 giây: chạy, bật nhảy, dừng ngó, chạy ngược lại. Chú luôn ở sau phong bao, chữ và nút. Máy bật "giảm chuyển động", tiết kiệm dữ liệu hoặc không có WebGL thấy ảnh đứng yên. Clip gốc tạo từ mô tả chữ bằng Canva (video `VAHfG5f0XxQ`), tách nền và dựng trên máy phát triển, không dựng bằng card của máy chủ. Nguồn dựng: `tmp/tet-goat/`.

**Bỏ Tối giản:** cửa hàng chỉ còn một không khí Xuân 3D, thanh chọn chế độ bỏ luôn. Bản sao mã cũ ở `tmp/tet3d-backup/minimal-removed/`.

**Phim rồng phượng ở trang chủ:** 4,5 MB xuống 2,1 MB, tải sau khi trang hiện xong. Bản gốc ở `tmp/tet3d-backup/dragon/`.

**Số liệu quản trị:** đơn bán gần đây từ PostgreSQL trước đây chép sang DuckDB từng dòng một, mất hơn nửa giây cho khoảng 1.700 dòng ở mỗi lần xem. `app/data_pipeline/duckdb_rows.py` chép theo cột. `profit_overview.py` đọc tệp bán hàng một lần thay vì tới 8 lần.

| Đo trong container API trên máy chủ, trung vị | Trước | Sau |
|---|---|---|
| Doanh thu và lãi gộp 30 ngày | 1.411 ms | 327 ms |
| Bảng quyết định | chưa đo trên máy chủ (máy phát triển: 645 ms) | 119 ms |

Kết quả so với cách cũ trên dữ liệu máy phát triển: 13 kiểu lọc lãi gộp, bảng quyết định, tư vấn và sức khỏe kinh doanh giống hệt.

**Trang Tổng quan:** giữ sẵn chỗ cho dòng tiền và nhãn "Vừa cộng…", các khối không còn nhảy khi số liệu về.

**Máy chủ:** API được 6 luồng xử lý thay vì 1,25. Chi tiết ở `docs/SERVER_PERFORMANCE_2026-12-15.md`.

Kiểm tra: cửa hàng 80/80 test, typecheck 0 lỗi, lint 0 lỗi và 28 cảnh báo; web 153/153 test, build đạt; API 228 test của các nhóm liên quan đạt, sau lần sửa cuối của `profit_overview.py` chạy lại 21 test đạt. Bốn test trong `test_business_advisor_and_lots.py` trượt khi chạy trong thư mục thật, kể cả với cách chép cũ, và đạt trong bản sao sạch.

## Đợt sau: chú dê chạy mượt (2026-12-29 tối, `20261229-goat-silk-smooth`)

Người dùng báo chú dê giật. Đo trên cửa sổ thật, màn 2880×1800, tìm ra hai nguyên nhân:

1. Màn Hái Lộc che kín trang, nhưng trang chủ phía sau vẫn vẽ: phim rồng phượng, hoa rơi, lồng đèn, 194 khung chờ nhấp nháy. Phần này chiếm gần hết GPU.
2. Phim 40 hình/giây lệch nhịp với màn 60 và 90 Hz. Máy bận thì phim rớt hình, vị trí bị chỉnh giật để đuổi theo. Lúc nhảy, phim quay chậm đột ngột 4 lần.

Đã sửa:

- **Bỏ phim, dùng dáng dựng sẵn.** 134 dáng trong 9 tấm WebP (`public/images/tet-goat/`, cỡ lớn 2,1 MB, cỡ điện thoại 1,3 MB) nằm sẵn trên GPU. `lib/goat-painter.ts` vẽ, trộn hai dáng kề nhau nên khớp mọi tần số màn hình. `lib/goat-routine.ts` tính dáng và vị trí từ cùng một đồng hồ, nên khung trễ vẫn đúng dáng, không có bước chỉnh.
- **Nhịp phi 64 dáng nối liền:** bước từ dáng cuối về dáng đầu bằng một bước thường. Cú nhảy theo đường parabol, vào và ra khỏi cú nhảy ở đúng tốc độ chạy.
- **Trang phía sau dừng hẳn** khi Hái Lộc mở: ẩn, hoạt ảnh CSS đứng yên, phim và canvas dừng qua `lib/page-in-sight.ts`. Đóng lại thì trang ở nguyên chỗ cũ.
- Bụi vàng bung ở mỗi lần tiếp đất.

| Cửa sổ thật 1440×810 @2, Iris Xe | Bản trước | Bản này |
|---|---|---|
| GPU mỗi khung hình | 5,8 đến 7,1 ms | 0,8 đến 1,1 ms |
| Khung trễ trong một vòng 17 giây | có lần chỉ đạt 28 đến 44 hình/giây khi máy bận | 0 |
| Ép CPU chậm 6 lần, 12 giây | chưa đo | 60 hình/giây, 2 đến 10 khung trễ 33 ms ở chân, đường chạy không ảnh hưởng |

Cửa sổ đo nằm ngoài màn hình nên chạy 60 Hz, chưa đo được ở đúng 90 Hz. Kiểm tra: 82/82 test, typecheck 0 lỗi, lint 0 lỗi, build đạt, bộ thử hành vi lì xì đạt hết.

Dựng lại dáng: `python poses.py out out 74` trong `tmp/tet-goat/`. Mã và phim cũ ở `tmp/tet3d-backup/goat-film/`. Khi đổi ảnh, tăng `?v=` trong `goat-painter.ts`.

## Chưa kiểm chứng

- Mức GPU của Cốc Cốc trên máy người dùng với bản 17:40: tab đang mở vẫn là bản cũ (92%), cần tải lại rồi đo.
- Pháo hoa khi đặt hàng thành công: mã đã gắn, chưa đặt đơn thật để xem.
- Nhận voucher bằng tài khoản thật trên bản công khai.
- Số khung hình khi máy rảnh. Mọi lần đo đều có tab Cốc Cốc đang mở trang shop, chiếm khoảng 94% GPU. Bản trước của tài liệu này ghi đó là "tiến trình khác"; thực ra đó là chính trang shop trên màn hình 2880×1800, 90 Hz.
- Điện thoại thật (chỉ thử bằng trình duyệt giả lập kích thước).

## Deploy và khôi phục

Kịch bản: `D:\RetailReleases\deploy-tet-3d.ps1`. Lần này đổi 11 file so với bản trước đó. Bản trước đã chứa phần dở dang của việc này vì công cụ khác đóng gói cả thư mục lúc 15:52. Năm trong 11 file là chỉnh giao diện điện thoại của công cụ đó (`account`, `combos`, `sale`, `support`, `account-orders-section`).

15 container còn lại, gồm `tp-9router` và mọi `tp-*`, giữ nguyên thời điểm khởi động.

Khôi phục về trước lễ hội Tết, chạy trên `server-pc`. Lưu ý: API và web nay đã mới hơn bản này.

```powershell
$s='D:\RetailReleases\20261229-omnichannel-realtime-pulse\retail-decision-ai-source'
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f "$s\infra\compose.deploy.yml" -f "$s\infra\compose.release.override.yml" -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build storefront
```

Sau đó chép `D:\RetailReleases\20261229-tet-3d-festival\current-release.before.json` đè lên `C:\Deploy\retail-decision-ai\current-release.json`.
