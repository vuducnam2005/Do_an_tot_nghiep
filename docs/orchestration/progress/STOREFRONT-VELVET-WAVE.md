# Gian hàng: làn sóng nâng 3D và vệt sáng lụa (2026-12-29)

Trạng thái: đang chạy thật tại `https://shop.ducnamdev.site` từ 21:51 ngày 2026-12-29, ảnh `retail-storefront:20261229-velvet-wave`. API và web giữ `20261229-ultimate-decision-center`. Chưa commit.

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

Kịch bản: `D:\RetailReleases\deploy-velvet-wave.ps1`, chỉ thay container `storefront`. **Lần đưa lên tiếp theo lấy từ `D:\RetailReleases\20261229-velvet-wave`.**

Quay lại bản trước, chạy trên máy chủ từ `D:\RetailReleases\20261229-goat-silk-smooth\retail-decision-ai-source`:

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f infra\compose.deploy.yml -f infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build storefront
```

Mã trước khi sửa: `tmp/storefront-velvet-backup-20261229/`, hoặc commit `0f18b01`.
