# Gian hàng: chuyển động, âm thanh và ưu đãi chạy (2026-12-28)

Trạng thái: đang chạy tại `https://shop.ducnamdev.site`, ảnh `retail-storefront:20270121-cinematic-motion` từ 16:10. API và web quản trị giữ `20270120-combo-hub-percent-voucher`. Không có migration. Chưa commit.

Đặc tả gốc: `docs/orchestration/prompts/CLAUDE-STOREFRONT-CINEMATIC-MOTION-AUDIO-AMBIENT-MASTER.md`.

## Hai chỗ khác đặc tả, theo yêu cầu sau đó của người dùng

- **Thêm vào giỏ:** đặc tả ghi đường bay 1,15 giây. Bản này dài 1,7 giây gồm ba nhịp: phóng to ra giữa màn hình 400 ms, lắc hai cái 540 ms, bay vào giỏ và nhỏ dần 760 ms. Giỏ phồng tới 1,55 lần rồi thu về. Combo xếp hàng tối đa bốn món rồi lần lượt bay.
- **Hai thẻ Kho Voucher / Combo ở trang chủ:** thẻ combo đổi từ kem sang đỏ ruby, thẻ voucher xanh ngọc, có tia vàng, vé, đồng xu và ảnh món thật.

## Cách giữ mượt

- Đường bay chạy bằng Web Animations trên `transform` và `opacity`. Vệt sáng trên canvas dùng chung đồng hồ với món đang bay.
- Quầng, tia và sao vẽ sẵn một lần ở `src/lib/glow-sprites.ts`. Mã nguồn không còn `shadowBlur` hay `shadowColor`.
- Mở bộ âm thanh lần đầu từng làm trang khựng 110–240 ms trên Windows. Nay dịch vụ âm thanh được gọi sẵn lúc trang rảnh và bộ âm thanh mở khi nhấn chuột xuống.
- Ảnh món được vẽ từ ảnh đã tải trên thẻ, nên không bị trắng lúc cất cánh.

## Kết quả kiểm tra

| Việc | Kết quả |
| --- | --- |
| `tsc --noEmit`, `eslint src`, `next build` | 0 lỗi, 27 cảnh báo lint (chủ yếu là thẻ `<img>`), 24/24 trang |
| `npm run test:unit` | 44/44 đạt |
| Thêm một món, bản dựng tại máy | 82–86 khung/giây trên màn hình 90 Hz, không có tác vụ dài trong lúc bay |
| Thêm một món, địa chỉ thật | 75–80 khung/giây |
| Thêm combo bốn ảnh, địa chỉ thật | 63 khung/giây |
| Thêm một món, bộ xử lý giả lập chậm 4 lần | 43 khung/giây, chưa đạt 60 |
| Pháo hoa (đơn giả lập tại máy) | đúng 2 quả, khoảng 2,6 giây, 85 khung/giây |
| 9 trang, máy tính và điện thoại | 0 lỗi console, HTTP, CSP; không tràn ngang; CLS từ 0,015 trở xuống |
| Bật giảm chuyển động | không bay, không tiếng, nền đứng yên |
| Khách đăng nhập (giả lập), máy chủ từ chối | món tan đi, giỏ không nảy, số đếm không tăng |

Chưa thử trên trang thật: đăng nhập và thanh toán thật. Chưa thử trên điện thoại thật, mới thử bằng khung điện thoại trong trình duyệt.

Chế độ tối chưa dùng được ở gian hàng vì `theme-toggle.tsx` không được gắn vào trang nào. Có sẵn từ trước, không đổi trong đợt này.

## Bản tiếp theo cùng ngày: `20270121-no-buy-again`

Bỏ khối "Mua lại nhanh — Món nhà bạn hay dùng" khỏi trang chủ theo yêu cầu người dùng. Chỉ đổi ảnh `storefront`. Mã đã gỡ còn ở `tmp/storefront-remove-buy-again-20261228/`. Muốn hiện lại khối này thì quay về ảnh `20270121-cinematic-motion`.

## Quay lại bản cũ

Ảnh cũ còn trên máy chủ. Chạy từ `D:\RetailReleases\20270120-combo-hub-percent-voucher\retail-decision-ai-source`:

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f infra\compose.deploy.yml -f infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build storefront
```

Lần đưa lên tiếp theo phải lấy mã từ `D:\RetailReleases\20270121-no-buy-again` hoặc thư mục làm việc này. Kịch bản mới nhất: `D:\RetailReleases\deploy-no-buy-again.ps1`. Kịch bản dừng nếu bản đang chạy khác bản mong đợi.
