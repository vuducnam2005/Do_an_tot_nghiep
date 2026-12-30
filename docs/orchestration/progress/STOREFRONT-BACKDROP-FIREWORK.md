# Gian hàng: pháo hoa thưa ở lớp nền (2026-12-30)

Trạng thái: đang chạy thật tại `https://shop.ducnamdev.site` từ 10:04 ngày 2026-12-30, ảnh `retail-storefront:20261230-backdrop-firework` (gồm cả bản sóng thẻ rõ hơn, xem `STOREFRONT-VELVET-WAVE.md`). API và web giữ `20261229-ultimate-decision-center`. Chưa commit. Yêu cầu của người dùng: lâu lâu nền bắn một quả pháo hoa, chỉ ở nền, không ảnh hưởng việc mua hàng.

## Cách chạy

- Mỗi lần một quả, không tiếng. Quả đầu sau khoảng 6 đến 25 giây (nền càng kín càng lâu), các quả sau cách nhau 22 đến 38 giây (cộng thêm vài giây nếu phải chờ chỗ trống).
- Nằm trong lớp nền (`ambient-page-backdrop.tsx`), sau mọi thẻ, nút và chữ, không nhận chuột.
- Thẻ hàng che 75 đến 93% nền, nên trước mỗi quả trang dò xem nền lộ ở đâu và chọn chỗ thấy được nhiều nhất. Nếu chỗ tốt nhất thấy dưới 25% quả pháo thì chờ, tối đa 3 lần dò, rồi vẫn bắn.
- Không bắn khi đang cuộn, ở `/checkout`, khi mở Hái Lộc, khi tab bị ẩn, hoặc khi máy đặt giảm chuyển động.
- Màu đậm hơn các màn pháo hoa khác và có quầng sáng hắt ra khe giữa các thẻ, vì tia vàng nhạt chìm trên nền màu đào.

## Mã

- `src/components/backdrop-firework.tsx`: hẹn giờ, dò nền, vẽ. Khung vẽ chỉ rộng bằng quả pháo và ẩn hẳn giữa hai lần bắn.
- `src/lib/backdrop-firework.ts`: chọn chỗ bắn, thuần toán học.
- `src/lib/tet-3d-fireworks.ts`: thêm `buildBackdropShow`, `burstReach`; các màn pháo hoa cũ không đổi.
- Hỏi trình duyệt từng điểm trên màn hình tốn khoảng 0,14 ms, cả màn hình khoảng 70 ms, nên việc dò chia thành lượt 3 ms.

## Kiểm tra tại máy

| Việc | Kết quả |
| --- | --- |
| `test:unit` / `lint`, `typecheck` / `build` | 97/97 / 0 lỗi, 28 cảnh báo có từ trước / đạt |
| Khung rớt ở `/vouchers`, đang cuộn | có pháo 0 đến 1 trên 330, không pháo 0 đến 1 trên 330 |
| Như trên, trang đứng yên | 0 và 0 |
| Lượt dò lâu nhất | 3,7 đến 5,4 ms |
| Thêm vào giỏ lúc pháo đang nổ; điểm bị pháo chặn chuột | được; 0 |
| Lặp lại, không tiếng; không có ở `/checkout` và khi giảm chuyển động; tắt khi mở Hái Lộc; chờ khi đang cuộn; điện thoại không tràn ngang | đạt |
| Bộ kiểm tra sóng thẻ và thao tác mua hàng | 17/17 thao tác; kệ hàng như trước |

Ở `/products` khe giữa các thẻ chỉ khoảng 15 px nên chủ yếu thấy ánh sáng hắt ra, không thấy trọn quả pháo. Chưa kiểm tra: điện thoại thật, Safari, Firefox.

## Kiểm tra trên shop thật

- 8 trang của shop trả 200. Container `storefront` khỏe; 15 container khác, gồm `tp-9router` và các `tp-*`, không khởi động lại. 9router trên laptop vẫn trả lời. Trang quản trị: `/login` 200, `/dashboard` khi chưa đăng nhập chuyển về `/login`.
- Pháo hoa nền: 7/7 mục đạt (thêm vào giỏ lúc đang nổ, lặp lại, không tiếng, không có ở `/checkout`, giảm chuyển động, Hái Lộc, đang cuộn, điện thoại).
- Sóng thẻ, 5 trang × máy tính và điện thoại giả lập: mỗi thẻ hiện một lần, không kẹt ẩn, không tràn ngang. Quãng nâng mắt thấy được: 14 đến 25 px ở `/`, 11 đến 25 px ở `/products` (bản trước 1 đến 7 px).
- Thao tác mua hàng: 15/17 ở lượt đầu; hai mục còn lại (tải lại `/sale`, `/wishlist`) lúc đó dữ liệu chưa về, chạy riêng thì đạt.
- Phát hiện riêng, có từ trước lần đưa lên này: API `/api/storefront/catalog` thỉnh thoảng đứng rất lâu (8,9 giây trước khi triển khai; 12,7 giây ở 1 trong 45 lần gọi khi máy chủ rảnh, trung bình các lần còn lại khoảng 0,3 giây). Chưa tìm nguyên nhân.

## Triển khai và quay lại bản cũ

Kịch bản: `D:\RetailReleases\deploy-backdrop-firework.ps1`, chỉ thay container `storefront`. **Lần đưa lên tiếp theo lấy từ `D:\RetailReleases\20261230-backdrop-firework`.**

Quay lại bản trước, chạy trên máy chủ từ `D:\RetailReleases\20261229-velvet-wave\retail-decision-ai-source`:

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f infra\compose.deploy.yml -f infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build storefront
```
