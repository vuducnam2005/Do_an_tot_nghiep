# Gian hàng: làn sóng nâng 3D và vệt sáng lụa (2026-12-29)

Trạng thái: chạy thật tại `https://shop.ducnamdev.site` từ 21:51 ngày 2026-12-29 đến 10:04 ngày 2026-12-30, ảnh `retail-storefront:20261229-velvet-wave`. API và web giữ `20261229-ultimate-decision-center`. Mã của bản này ở commit `db68230`.

**Cập nhật 2026-12-30:** người dùng báo không thấy hiệu ứng. Bản làm rõ hiệu ứng (xem phần cuối) đang chạy trên shop từ 10:04 trong ảnh `20261230-backdrop-firework`; cách triển khai và quay lại bản cũ ở `STOREFRONT-BACKDROP-FIREWORK.md`. Các số đo và thông số ngay dưới đây là của bản trước.

Đặc tả: `docs/orchestration/prompts/CLAUDE-3D-VELVET-WAVE-REVEAL-REPLACE-SIDE-FLYIN-MASTER.md`. Đợt này thay hẳn hiệu ứng thẻ bay từ hai mép và giọt nước (`STOREFRONT-FLY-IN-DROPLET.md`), và thay quyết định cũ "chỉ trang chủ bay": hiệu ứng mới chạy ở mọi kệ hàng.

## Khách thấy gì

- Thẻ đứng đúng cột, nâng 26 px (điện thoại 16 px, trong ngăn cuộn 12 px), mở phẳng từ góc nghiêng 7,5 độ (điện thoại 4,5 độ), không bao giờ lớn hơn cỡ thật. Các thẻ nối nhau theo đường chéo, trái sang phải, trên xuống dưới.
- Cuộn càng nhanh, sóng càng ngắn: 560 xuống 320 ms (điện thoại 420 xuống 320 ms); cả đợt trễ tối đa 420 xuống 240 ms.
- Khi thẻ gần yên, một dải lụa mờ lướt chéo qua trong 480 ms. Cuộn từ 1800 px/giây trở lên thì không có dải này.
- Thẻ đã hiện thì đứng yên, cuộn lên xuống bao nhiêu lần cũng không diễn lại. Đổi danh mục, bộ lọc, sắp xếp, tab hoặc chi nhánh thì sóng chạy lại.
- Thẻ có sẵn trên màn hình lúc mở trang, bấm Quay lại hoặc tải lại giữa trang đều hiện ngay.
- Cuộn ngược lên vào vùng chưa xem (sau khi nhảy xuống cuối trang) thì thẻ hạ từ trên xuống 16 px.

## Đã đổi

- `src/lib/card-flight.ts`: viết lại, thuần toán học.
- `src/components/reveal-grid.tsx`: bỏ giới hạn trang chủ, bỏ việc ẩn lại thẻ khi ra khỏi màn hình; mỗi thẻ chỉ được theo dõi tới khi nó hiện.
- `ShelfMemory`: `/products`, `/sale`, `/combos`, `/vouchers` và kệ "Khám phá" ở trang chủ gỡ lưới ra trong lúc tải bộ lọc mới, nên trang giữ một `ref` nhớ danh sách vừa hiện. Nhờ đó lưới biết đây là đổi bộ lọc (chạy sóng) chứ không phải mới mở trang (hiện ngay).
- Hai dải trượt ngang thêm `overflow-y-hidden`: thẻ nâng lên trong dải không làm dải cuộn dọc và giữ mất thao tác cuộn trang.
- Xóa `src/lib/liquid-splash.ts`, lớp chứa giọt nước trong `site-shell.tsx` và các class `.sf-splash*`, `.sf-droplet*`.

## Khác đặc tả

- Đặc tả vừa đòi dải lụa lướt trọn 480 ms từ mốc 55%, vừa đòi gỡ cùng lúc thẻ nâng xong. Hai điều này chênh nhau khoảng 230 ms, nên dải lụa được lướt hết rồi mới gỡ; `transform` và `will-change` của thẻ vẫn sạch ngay khi thẻ nâng xong.
- Dải lụa chạy bằng Web Animations API trên `::after`, không bằng `@keyframes`, để dựng sẵn từ đầu đợt sóng thay vì dựng đúng lúc thẻ đang đáp.
- Thẻ được cắt mép (`overflow: clip`) trong lúc dải lụa chạy, vì một số loại thẻ không tự cắt.

## Kiểm tra tại máy

| Việc | Kết quả |
| --- | --- |
| `test:unit` | 90/90 |
| `typecheck`, `lint` | 0 lỗi; 28 cảnh báo có từ trước |
| `build` | đạt |
| 5 trang × máy tính 1440×900 và điện thoại 375×812, cuộn xuống, lên, xuống, lên, nhảy cuối và về đầu | mỗi thẻ hiện đúng một lần, không thẻ kẹt ẩn, không dịch ngang, không tràn ngang |
| Đổi bộ lọc, sắp xếp, tab ở `/products`, `/sale`, `/combos`, `/vouchers`, "Khám phá" | sóng chạy lại |
| Quay lại `/products` ở 3000 px, tải lại `/sale` ở 2000 px | về đúng chỗ, thẻ hiện ngay |
| Thêm vào giỏ, ngăn giỏ, `/wishlist`, giảm chuyển động | đạt |
| Khung hình hiện ra mỗi giây khi cuộn trang chủ, cửa sổ thật 1440×810 @2 | 64 đến 66; bản trước 58 đến 60 |
| Như trên, `/products` | 67 đến 68; bản trước (không có hiệu ứng) 69 |

Trang chủ rớt 4 khung mỗi lượt cuộn khoảng 4 giây (lượt đầu, lúc trình duyệt còn nguội, 29); bản trước rớt 0 đến 4. Dữ liệu trong lúc thử đọc từ các địa chỉ công khai của shop.

## Kiểm tra trên shop thật

- `/`, `/products`, `/sale`, `/combos`, `/vouchers`, `/wishlist` trả 200. Container `storefront` khỏe; 15 container khác, gồm `tp-9router` và các `tp-*`, không khởi động lại. 9router trên laptop vẫn trả lời.
- 5 trang × máy tính và điện thoại, cùng kịch bản như tại máy: mỗi thẻ hiện đúng một lần, không thẻ kẹt ẩn, không dịch ngang, không tràn ngang, không lỗi console. Kịch bản vẫn báo 2 vé voucher "không sạch": đó là `will-change` của chính kiểu `.sf-voucher-tilt`, có cả khi không sóng nào chạy.
- Đổi bộ lọc và tab, Quay lại, tải lại, thêm vào giỏ, ngăn giỏ, `/wishlist`, giảm chuyển động: 17/17 mục đạt.
- `/dashboard` của trang quản trị khi chưa đăng nhập chuyển về `/login`.

Chưa kiểm tra: điện thoại thật (mới giả lập trong Chromium), Safari và Firefox.

## Triển khai và quay lại bản cũ

Kịch bản: `D:\RetailReleases\deploy-velvet-wave.ps1`, chỉ thay container `storefront`. Lần đưa lên tiếp theo: xem `STOREFRONT-BACKDROP-FIREWORK.md`.

Quay lại bản trước, chạy trên máy chủ từ `D:\RetailReleases\20261229-goat-silk-smooth\retail-decision-ai-source`:

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f infra\compose.deploy.yml -f infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build storefront
```

Mã trước khi sửa: `tmp/storefront-velvet-backup-20261229/`, hoặc commit `0f18b01`.

## Làm rõ hiệu ứng (2026-12-30, đang chạy trên shop)

**Vì sao không thấy.** Hiệu ứng có chạy, nhưng với đúng thông số của đặc tả thì phần lớn quãng nâng đã xong khi thẻ còn trong suốt. Đo trên shop thật: lúc thẻ rõ được một nửa và có ít nhất một phần ba nằm trong màn hình, nó chỉ còn nhích 1 đến 7 px. Dải lụa màu kem thì chìm trên thẻ nền trắng và bị khung ảnh che. Lần kiểm tra trước chỉ xác nhận hiệu ứng có chạy, không đo xem có nhìn thấy không.

| Thông số | Đặc tả, bản trước | Bản mới |
| --- | --- | --- |
| Quãng nâng, máy tính / điện thoại / trong ngăn cuộn / cuộn ngược | 26 / 16 / 12 / -16 px | 64 / 40 / 16 / -36 px |
| Góc nghiêng, máy tính / điện thoại | 7,5 / 4,5 độ | 16 / 10 độ |
| Cỡ lúc đầu | 0,962 | 0,92 |
| Độ gắt của đường giảm tốc | 4,2 | 2,6 |
| Thẻ rõ hẳn sau | 38% | 28% |
| Thời gian nâng, chậm đến nhanh (điện thoại) | 560 đến 320 ms (420 đến 320) | 700 đến 400 ms (600 đến 400) |
| Trễ giữa hai cột / hai hàng / cả đợt | 38 / 56 / 420 ms | 70 / 90 / 520 ms |
| Thẻ bắt đầu nâng khi ló ra | 8% (hoặc sau 240 ms) | 25% (hoặc sau 400 ms) |
| Dải lụa | từ mốc 55%, 480 ms, màu kem, dưới ảnh | từ mốc 96%, 650 ms, vàng champagne và ngọc, trên ảnh |

Giữ nguyên: không dịch ngang, không phóng quá cỡ thật, mỗi thẻ diễn một lần, thẻ có sẵn trên màn hình lúc mở trang hiện ngay.

- Dải lụa chỉ chạy khi thẻ đã phẳng. Chạy lúc thẻ còn nghiêng làm trang chủ rớt 8 đến 32 khung mỗi lượt cuộn, vì trình duyệt phải cắt một lớp đang chuyển động theo khung đang xoay.
- Hàng thẻ chỉ ló ở mép dưới lúc vừa mở trang hoặc bấm Quay lại nay cũng hiện ngay.
- `card-flight.test.mjs` có thêm một bài kiểm tra chặn việc này lặp lại: khi thẻ đã rõ hẳn, nó vẫn phải còn một quãng nâng và góc nghiêng đáng kể.

| Kiểm tra bản mới, tại máy | Kết quả |
| --- | --- |
| `test:unit` / `lint`, `typecheck` / `build` | 91/91 / 0 lỗi, 28 cảnh báo có từ trước / đạt |
| Quãng nâng mắt thấy được ở `/`, cuộn 400 / 1000 / 2500 px mỗi giây | 22 / 28 / 34 px (bản trước 2 / 2 / 5) |
| Như trên, `/products` | 9 / 28 / 34 px (bản trước 1 / 3 / 7) |
| 5 trang × máy tính và điện thoại giả lập | mỗi thẻ hiện một lần, không kẹt ẩn, không dịch ngang, không tràn ngang; kịch bản vẫn báo 2 vé voucher vì kiểu nghiêng sẵn có |
| Bộ lọc, Quay lại, giỏ, `/wishlist`, giảm chuyển động | 16/17; mục `/sale` chụp đúng lúc hàng cuối còn đang nâng, lặp lại 15 lần thì không thẻ nào kẹt |
| Khung rớt mỗi lượt cuộn trang chủ | 2 đến 4 (bản trước 1 đến 6); lượt đầu của trình duyệt mới mở 15 đến 17 |

Chưa kiểm tra: điện thoại thật, Safari, Firefox.
