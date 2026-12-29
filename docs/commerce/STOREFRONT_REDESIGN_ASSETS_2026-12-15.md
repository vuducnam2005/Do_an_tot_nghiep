# Hồ Sơ Nguồn Tài Nguyên Hình Ảnh Storefront Redesign (`2026-12-15`)

> **Phân loại nguồn:** `AI_GENERATED_EDITORIAL` (tạo bằng công cụ tạo ảnh cục bộ `image-generator` trên máy phát triển, tối ưu bằng Pillow sang WebP nhẹ; không chạy mô hình AI tạo ảnh trên `server-pc`).
> **Quy tắc trình bày:** Mọi ảnh banner đều không chứa chữ, không số giá, không nút bấm và không mang logo hay nhãn hiệu thương mại cụ thể nào. Chữ và CTA được render bằng HTML/CSS thật.

---

## 1. Danh sách Banner Hero & Sub-banner (lưu tại `apps/storefront/public/images/`)

| Tệp | Kích thước (px) | Dung lượng (bytes) | SHA-256 | Nguồn gốc & Quyền sử dụng | Vị trí sử dụng |
|---|---:|---:|---|---|---|
| `banners/hero-desktop-1.webp` | `1440×460` | `40,380` | `cd97d8b5192c06f85aef479163f5cea0ed8f8e789f726050f2b47e5347e3bb50` | `AI_GENERATED_EDITORIAL` — Ảnh bếp sáng & nhu yếu phẩm không thương hiệu (tạo mới cho dự án Retail Decision AI) | Slide 1 Hero Trang chủ (Desktop `>= 768px`) |
| `banners/hero-mobile-1.webp` | `760×480` | `23,052` | `931295b8565967f9f2e6070ade720d664a8e7985d485dd6dc8edb7cff27a76ff` | `AI_GENERATED_EDITORIAL` — Bố cục riêng cho màn hình dọc/nhỏ (vùng trên thoáng đặt chữ HTML, vùng dưới bày sản phẩm) | Slide 1 Hero Trang chủ (Mobile `< 768px`) |
| `banners/hero-desktop-2.webp` | `1440×460` | `32,554` | `681e6777df78bf6cd45ec0c2a5f879cbabb81368e4eaa39c91fbfeff2b22656c` | `AI_GENERATED_EDITORIAL` — Nhóm sữa, ngũ cốc & bữa sáng không thương hiệu | Slide 2 Hero Trang chủ (Desktop `>= 768px`) |
| `banners/hero-mobile-2.webp` | `760×480` | `18,424` | `14697d97efb87df2f529d09a507e204f15330afd8380fcbc509b3008b697420b` | `AI_GENERATED_EDITORIAL` — Bố cục riêng cho màn hình nhỏ nhóm sữa & đồ uống | Slide 2 Hero Trang chủ (Mobile `< 768px`) |
| `banners/promo-essentials.webp` | `720×340` | `16,272` | `23a6dfd0ebeb7327f05cc2ba081c9e72f1164c48dab85456a8d65e593a943e7c` | `AI_GENERATED_EDITORIAL` — Bao gạo & bát gạo trên nền xanh bạc hà nhạt không chữ | Banner phụ 1 (`Thực phẩm thiết yếu` -> `Gạo và ngũ cốc đóng gói`) |
| `banners/promo-dairy-drinks.webp` | `720×340` | `6,810` | `057edcb875d26325d5a24ed20930fc15eab53e3d74ef61f9c60704e1b817c037` | `AI_GENERATED_EDITORIAL` — Sữa, nước cam & bánh quy trên nền kem ấm không chữ | Banner phụ 2 (`Sữa & Đồ uống hằng ngày` -> `Sữa và sản phẩm sữa`) |
| `banners/promo-home-care.webp` | `720×340` | `6,580` | `c788c7326c53dbba57b179af02e7e77caa82f766eb0f5bbea006654ce6400b38` | `AI_GENERATED_EDITORIAL` — Chai tẩy rửa/chăm sóc tối giản không nhãn & chanh tươi trên nền xanh lá nhạt | Banner phụ 3 (`Chăm sóc & Vệ sinh gia đình` -> `Vệ sinh gia đình`) |
| `storefront-hero.webp` | `1440×460` | `40,380` | `cd97d8b5192c06f85aef479163f5cea0ed8f8e789f726050f2b47e5347e3bb50` | `AI_GENERATED_EDITORIAL` — Đồng bộ cùng `banners/hero-desktop-1.webp` | Fallback tương thích ngược cho cấu hình CMS cũ (`v1`) |
| `banners/xmas-desktop-1344.webp` | `1344×756` | `60,492` | `624bc2e08a53a0eb73a3e816bb3f15f64df91f36d0c8f12b718264c062244f59` | `AI_GENERATED_EDITORIAL` — Ảnh bàn bếp mùa Giáng sinh với hàng thiết yếu không thương hiệu, khoảng trống trái cho chữ HTML, không chữ/logo trong ảnh (tạo ngày `2026-12-16`) | Banner Giáng sinh đầu trang chủ Desktop (`>= 1024px`, `ChristmasSeasonBanner`) |
| `banners/xmas-desktop-960.webp` | `960×540` | `33,190` | `9cfc1df1222a73aa20e74e7712e98db9c1aa02e11c505c1db65f40ff457725cd` | `AI_GENERATED_EDITORIAL` — Bản nén responsive từ `xmas-desktop-1344.webp` | Banner Giáng sinh đầu trang chủ Tablet/Desktop vừa (`768px..1023px`) |
| `banners/xmas-mobile-760.webp` | `760×655` | `41,548` | `a70549a9adb997726f93387527ca7297feeb74602534b3f3aeac7b776711a0ea` | `AI_GENERATED_EDITORIAL` — Cắt bố cục dành riêng cho màn hình dọc giữ trọn cụm sản phẩm & phụ kiện Giáng sinh từ bản desktop (do nhánh sinh ảnh mobile riêng của `gemini-nano-banana-3` trả `503 UNAVAILABLE` hết năng lực sau 3 lượt thử); hiển thị tách khối phía dưới vùng chữ HTML trên mobile để không đè chữ | Banner Giáng sinh đầu trang chủ Mobile (`< 768px`, `ChristmasSeasonBanner`) |

---

## 2. Minh họa danh mục & Tài sản được giữ nguyên

- **Minh họa 10 danh mục:** Render bằng vector SVG nguyên gốc ngay trong ứng dụng (`apps/storefront/src/components/category-illustrations.tsx`), không phụ thuộc tệp tải ngoài và không chứa chữ trong ảnh.
- **80/80 ảnh SKU sản phẩm (`data/commerce_catalog_assets/products/*.webp`):** Giữ nguyên toàn bộ (`80/80` SHA-256 duy nhất, `source_type: AI_GENERATED_STUDIO`, `match_level: GENERIC_UNBRANDED_SKU_EXACT_PACK`).
- **Ảnh QR thanh toán MB (`services/api/app/modules/commerce/assets/mb-bank-transfer-qr.png`):** Giữ nguyên tuyệt đối (`SHA-256: aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`).
