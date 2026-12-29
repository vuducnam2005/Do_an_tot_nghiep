---
version: alpha
name: Retail Signal — Bán Lẻ Thông Minh
description: Hệ thống thiết kế cho nền tảng phân tích dữ liệu và ra quyết định kinh doanh bán lẻ Bán Lẻ Thông Minh.
colors:
  primary: "#2457D6"
  primary-hover: "#1D44B8"
  primary-soft: "#EBF2FF"
  on-primary: "#FFFFFF"
  secondary: "#0F766E"
  secondary-soft: "#E6F7F5"
  on-secondary: "#FFFFFF"
  tertiary: "#F59E0B"
  navy-900: "#102A43"
  navy-800: "#1B3A5C"
  navy-700: "#244B73"
  on-navy: "#FFFFFF"
  on-navy-muted: "#CBD5E1"
  neutral: "#F4F7FB"
  surface: "#FFFFFF"
  surface-subtle: "#EDF2F7"
  on-surface: "#132238"
  text-secondary: "#43556B"
  text-muted: "#526177"
  border: "#DCE5EF"
  border-strong: "#C5D2E0"
  success-bg: "#ECFDF5"
  success-text: "#065F46"
  success-border: "#A7F3D0"
  warning-bg: "#FFFBEB"
  warning-text: "#92400E"
  warning-border: "#FDE68A"
  danger-bg: "#FEF2F2"
  danger-text: "#B91C1C"
  danger-border: "#FECACA"
  chart-primary: "#2457D6"
  chart-secondary: "#0F766E"
  chart-accent: "#B45309"
typography:
  headline-lg:
    fontFamily: Be Vietnam Pro
    fontSize: 30px
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: -0.02em
  headline-md:
    fontFamily: Be Vietnam Pro
    fontSize: 20px
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: -0.015em
  section-title:
    fontFamily: Be Vietnam Pro
    fontSize: 16px
    fontWeight: 600
    lineHeight: 1.4
  kpi-hero:
    fontFamily: Be Vietnam Pro
    fontSize: 34px
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: -0.025em
    fontFeature: '"tnum" 1'
  kpi-value:
    fontFamily: Be Vietnam Pro
    fontSize: 28px
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: -0.02em
    fontFeature: '"tnum" 1'
  body-md:
    fontFamily: Be Vietnam Pro
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.55
  body-sm:
    fontFamily: Be Vietnam Pro
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.5
  label-md:
    fontFamily: Be Vietnam Pro
    fontSize: 14px
    fontWeight: 500
    lineHeight: 1.4
  label-sm:
    fontFamily: Be Vietnam Pro
    fontSize: 12px
    fontWeight: 500
    lineHeight: 1.4
  sidebar-item:
    fontFamily: Be Vietnam Pro
    fontSize: 13px
    fontWeight: 500
    lineHeight: 20px
  sidebar-group:
    fontFamily: Be Vietnam Pro
    fontSize: 11.5px
    fontWeight: 600
    lineHeight: 16px
  mono-sm:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: 500
    lineHeight: 1.45
spacing:
  base: 4px
  space-1: 4px
  space-2: 8px
  space-4: 16px
  space-6: 24px
  space-8: 32px
  gutter: 24px
  sidebar-width: 240px
  sidebar-collapsed-width: 68px
  container-max: 1560px
rounded:
  none: 0px
  sm: 6px
  md: 8px
  lg: 12px
  xl: 16px
  full: 9999px
components:
  sidebar-nav:
    backgroundColor: "{colors.navy-900}"
    textColor: "{colors.on-navy-muted}"
    typography: "{typography.sidebar-item}"
    width: 240px
  sidebar-nav-active:
    backgroundColor: "{colors.navy-800}"
    textColor: "{colors.on-navy}"
    typography: "{typography.sidebar-item}"
    rounded: "{rounded.md}"
  sidebar-nav-hover:
    backgroundColor: "{colors.navy-700}"
    textColor: "{colors.on-navy}"
    typography: "{typography.sidebar-item}"
    rounded: "{rounded.md}"
  page-canvas:
    backgroundColor: "{colors.neutral}"
    textColor: "{colors.on-surface}"
  table-header:
    backgroundColor: "{colors.surface-subtle}"
    textColor: "{colors.text-secondary}"
    typography: "{typography.label-sm}"
  caption-meta:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text-muted}"
    typography: "{typography.label-sm}"
  kpi-icon-primary:
    backgroundColor: "{colors.primary-soft}"
    textColor: "{colors.primary}"
    rounded: "{rounded.md}"
  kpi-icon-secondary:
    backgroundColor: "{colors.secondary-soft}"
    textColor: "{colors.secondary}"
    rounded: "{rounded.md}"
  chart-series-primary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.chart-primary}"
  chart-series-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.chart-secondary}"
  chart-series-accent:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.chart-accent}"
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.label-md}"
    rounded: "{rounded.md}"
    padding: 14px
    height: 40px
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
    textColor: "{colors.on-primary}"
  button-outline:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    typography: "{typography.label-md}"
    rounded: "{rounded.md}"
    padding: 14px
    height: 36px
  card-surface:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    rounded: "{rounded.lg}"
    padding: 20px
  kpi-hero-card:
    backgroundColor: "{colors.navy-900}"
    textColor: "{colors.on-navy}"
    rounded: "{rounded.lg}"
    padding: 20px
  badge-warning:
    backgroundColor: "{colors.warning-bg}"
    textColor: "{colors.warning-text}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.full}"
  badge-success:
    backgroundColor: "{colors.success-bg}"
    textColor: "{colors.success-text}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.full}"
  badge-danger:
    backgroundColor: "{colors.danger-bg}"
    textColor: "{colors.danger-text}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.full}"
---

# Retail Signal — Design System (Bán Lẻ Thông Minh)

> Định dạng tài liệu tham khảo từ [google-labs-code/design.md](https://github.com/google-labs-code/design.md) (commit `db977b3c1d1f309269f43d5d17ae828d54bd6ae3`, Apache-2.0) cho cấu trúc prose + YAML tokens và kiểm tra CLI; toàn bộ nhận diện, tên sản phẩm hiển thị (**Bán Lẻ Thông Minh**), slogan và bảng màu thuộc phạm vi đồ án *“Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo”*.

## Overview

**Retail Signal** là ngôn ngữ thiết kế dành cho nền tảng phân tích dữ liệu và ra quyết định kinh doanh bán lẻ **Bán Lẻ Thông Minh** (slogan: *“Hiểu dữ liệu. Vững quyết định.”*). Giao diện hướng tới nhà quản lý bán lẻ theo chuỗi vận hành xuyên suốt: **Nhập dữ liệu → Kiểm tra/chuẩn hóa → Phân tích → Dự báo → Đề xuất quyết định → Giải thích bằng AI → Xuất báo cáo**, với mật độ thông tin rõ ràng, mạch lạc và đáng tin cậy.

- **Tính chất thị giác:** Bàn điều hành sáng thoáng (**Light Analytics Workspace**) neo bởi thanh điều hướng **Navy (`#102A43`)**, hành động chính và đường doanh thu **Cobalt (`#2457D6`)**, chỉ số đối ứng **Teal (`#0F766E`)**, điểm nhấn đồ họa **Amber (`#F59E0B`)** dùng tiết chế.
- **Không trang trí marketing:** Không dùng hiệu ứng kính mờ (glassmorphism), phát sáng neon hay KPI trang trí không có dữ liệu Backend thực.

## Colors

Bảng màu gán vai trò rõ ràng để tách biệt khung điều hướng, bề mặt dữ liệu, thao tác tương tác và trạng thái cảnh báo:

- **Khung thương hiệu & Điều hướng (`navy-900: #102A43`, `navy-800: #1B3A5C`):** Neo thị giác cho Sidebar cố định, vùng thương hiệu `/login` và thẻ KPI doanh thu nổi bật (`kpi-hero-card`). Chữ chính dùng `#FFFFFF` (tương phản ~14.8:1), chữ phụ `#CBD5E1` (tương phản ~10.0:1).
- **Tương tác & Chuỗi chính (`primary: #2457D6`, `primary-hover: #1D44B8`, `primary-soft: #EBF2FF`):** Nút CTA chính, biểu đồ doanh thu chính và liên kết trọng tâm.
- **Dữ liệu bổ trợ & Dự báo (`secondary: #0F766E`, `secondary-soft: #E6F7F5`):** Thẻ KPI đơn hàng/trung bình, đường dự báo ML tương lai và nhóm chỉ số đối chiếu.
- **Nhấn đồ họa & Trạng thái chú ý (`tertiary: #F59E0B`, `warning-text: #92400E` trên `warning-bg: #FFFBEB`):** Beacon trên logo, trạng thái `TRIGGERED` / `UNVERIFIED_LLM_OUTPUT` / `LEGACY`. Luôn đi kèm icon hoặc văn bản tiếng Việt, không dựa vào màu sắc đơn thuần.
- **Nền & Chữ (`neutral: #F4F7FB`, `surface: #FFFFFF`, `on-surface: #132238`, `text-secondary: #43556B`, `text-muted: #526177`, `border: #DCE5EF`):** Đảm bảo chữ thường đạt tối thiểu `4.5:1` (thực tế `>= 5.7:1`).

## Typography

Toàn bộ giao diện sử dụng tiếng Việt có dấu chuẩn xác với hai họ chữ chính:

- **Be Vietnam Pro:** Font chữ chủ đạo cho tiêu đề (`headline-lg` `30px`, `headline-md` `20px`), tiêu đề khối (`16px`), thân văn bản (`14px` / `1.55`), mục điều hướng Sidebar (`13px` / `20px`), tiêu đề nhóm điều hướng (`11.5px` / `16px`, chữ thường tiếng Việt không viết hoa toàn bộ) và nhãn (`12px`). Bắt buộc bật `font-variant-numeric: tabular-nums` cho mọi số tiền, số lượng, tỷ lệ phần trăm và ngày tháng.
- **JetBrains Mono:** Chỉ dùng cho mã sản phẩm (`SP0001`), mã chứng từ hoặc đường dẫn API khi cần đối chiếu kỹ thuật.

## Layout

- **Cổng vào `/login`:** Bố cục chia hai cột cân đối trên desktop (`12` cột: panel thương hiệu Navy `7` cột + panel truy cập sáng `5` cột); trên mobile `375px` hiển thị header thương hiệu gọn và đưa form đăng nhập lên vùng nhìn thấy ngay.
- **Khung ứng dụng (AppShell):** Sidebar cố định `240px` trên desktop (`>= 1024px`, thu gọn `68px`), thanh cuộn mảnh trong suốt `.sidebar-scroll` (`5px`), drawer có focus-trap trên tablet/mobile (vùng chạm `>= 42px`); vùng nội dung mở rộng tới `1560px` (`max-w-[1560px]`) với padding `14px`–`16px` (`mobile`), `20px` (`tablet/laptop`), `28px` (`desktop rộng`).
- **Tỷ lệ theo nội dung:** Không kéo căng `h-full` vô cớ cho card biểu đồ/bảng khi chiều cao hai khối lệch nhau; dùng `items-start` và khoảng cách lưới `24px` (`16px` giữa KPI cards).

## Elevation & Depth

Phân lớp ưu tiên **độ tương phản bề mặt và viền mảnh** (`#F4F7FB` canvas -> `#FFFFFF` surface với viền `1px solid #DCE5EF`) kết hợp đổ bóng rất nhẹ (`0 1px 3px rgba(16, 42, 67, 0.05)`) cho thẻ dữ liệu và (`0 12px 32px rgba(16, 42, 67, 0.08)`) cho thẻ truy cập `/login`. Không dùng đổ bóng nặng hay chồng lớp mờ.

## Shapes

Ngôn ngữ hình khối sắc gọn, nhất quán theo 3 cấp bo góc:

- **Thẻ & Container chính (`lg: 12px`, `xl: 16px`):** Card KPI, biểu đồ, bảng dữ liệu và khối truy cập `/login`.
- **Thành phần điều khiển (`md: 8px`, `sm: 6px`):** Nút bấm, input, select, nav item.
- **Badge & Chỉ báo (`full: 9999px`):** Nhãn trạng thái kết nối, kết quả đánh giá quy tắc và hạng sản phẩm.

## Motion & Micro-interaction

Chuyển động chỉ phục vụ phản hồi thao tác (hover nút, chuyển tab phạm vi ngày, mở/đóng mobile drawer) với thời lượng ngắn `150ms`–`200ms` (`cubic-bezier(0.2, 0.8, 0.2, 1)`). Tắt animation vẽ lại gây chậm trên biểu đồ chuỗi thời gian (`isAnimationActive={false}`) và tuân thủ `@media (prefers-reduced-motion: reduce)`.

**Riêng gian hàng công khai (`apps/storefront`, chốt 2026-12-28)** được dùng chuyển động và âm thanh giàu hơn, trong các giới hạn sau:

- Thêm vào giỏ gồm ba nhịp, tổng 1,7 giây: món phóng to ra giữa màn hình (400 ms), lắc hai cái (540 ms), bay vào giỏ và nhỏ dần (760 ms). Giỏ phồng tới 1,55 lần rồi thu về. Bấm liên tiếp thì các món sau bay thẳng, không chờ. Máy chủ từ chối thì món tan đi, giỏ không nảy.
- Thanh toán xong bắn đúng hai quả pháo hoa.
- Chỉ di chuyển bằng `transform` và `opacity`. Trong vòng lặp canvas không dùng `shadowBlur`, `shadowColor` hay tạo gradient; quầng sáng, tia và sao vẽ sẵn một lần ở `src/lib/glow-sprites.ts`.
- Âm thanh tạo bằng Web Audio ở `src/lib/sound-effects.ts`, không có tệp ngoài. Nút tắt tiếng luôn hiện ở đầu trang và nhớ lựa chọn.
- Bật giảm chuyển động thì bỏ toàn bộ đường bay, pháo hoa, nền động và âm thanh.
- Dải tin và thẻ nhắc ưu đãi chỉ dùng voucher, combo và chi nhánh lấy từ API. Không có dữ liệu thì ẩn.

## Voice & Content Strategy

- **Tiếng Việt tự nhiên, chuyên nghiệp và trung thực:** Dùng thuật ngữ nghiệp vụ chuẩn (`Tổng doanh thu`, `Số đơn hàng`, `Kỳ phân tích`, `Nguồn dữ liệu`).
- **Quy tắc hiển thị trung tính:** Không gắn nhãn/chú thích `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, đường dẫn nội bộ thô hoặc tên phase triển khai trên giao diện người dùng cuối. Vẫn giữ trung thực mọi cảnh báo về giới hạn dữ liệu (chưa có tồn kho, giá vốn, auth chưa khả dụng, đầu ra AI chưa được xác minh) và giữ nguyên provenance trong API/metadata nội bộ.

## Components

- **Navigation & Shell (`AppShell`, `ApiStatusBadge`):** Sidebar Navy `#102A43` rộng `240px` (thu gọn `68px`) chia **5 nhóm điều hướng theo phân quyền** (`Điều hành`, `Kinh doanh & Hàng hóa`, `Phân tích & Dự báo`, `Trợ lý thông minh`, `Quản trị`; nhóm `Điều hành` không có tiêu đề), không dùng `ALL-CAPS` hay số đếm nhóm, không lặp slogan ở chân sidebar; Header một dòng gọn `h-14` (`56px`) gồm tiêu đề `h1` ngắn gọn không bị cắt chữ, nút tắt `Trợ lý AI` sạch gọn (khi được cấp quyền), chuông thông báo trỏ về `/decisions?tab=inbox` và chỉ báo `ApiStatusBadge` tinh giản.
- **KPI Hierarchy (`KpiCard`):** Thẻ doanh thu chủ đạo dùng nền `#102A43` (`emphasis="hero"`) để tạo điểm neo; các KPI đồng hành dùng nền `#FFFFFF` kèm vạch nhấn trên cùng theo vai trò dữ liệu (`Cobalt` / `Teal`).
- **Charts & Tables:** Đường biểu đồ chính `#2457D6`, đường dự báo `#0F766E`, lưới ngang `#DCE5EF`, trục `#526177`, bảng dùng header `#F4F7FB` với cột số căn phải `tabular-nums` và thanh tỷ trọng trực quan tính từ số liệu API.
- **States (Loading / Empty / Error / Disabled):** Mọi khối gọi API xử lý đủ Skeleton, Empty kèm hướng dẫn, Error an toàn có nút thử lại; form đăng nhập khi Auth Backend chưa sẵn sàng đặt trạng thái `disabled` với giải thích rõ ràng.
- **Hai lớp thông tin (2026-12-25):** Lớp đầu chỉ có số, trạng thái và việc cần làm: tối đa 4 thẻ số (`KpiTile`), bộ lọc một hàng (`FilterBar`), phần lọc còn lại nằm trong `Bộ lọc nâng cao`. Công thức, chỉ số mô hình và quy định nằm trong `SideDrawer`, `Popover` hoặc mục đóng sẵn. Nhãn màu chỉ dành cho dòng bất thường.
- **Mỗi màn một câu hỏi (2026-12-26):** Màn hình mở đầu bằng câu trả lời cho chủ cửa hàng (đang lãi hay lỗ, cần nhập gì, cơ sở nào yếu). Chỉ số mô hình, chất lượng dữ liệu và nhật ký không nằm ở lớp đầu. Sản phẩm luôn hiện mã `SP0001`, không hiện mã gốc của nguồn dữ liệu.
- **Thẻ chính sách (`Trao đổi nội bộ`):** gồm tiêu đề, việc cần làm, cơ sở nhận, hạn và nút xác nhận. Trạng thái luôn có chữ (`Chưa xem`, `Đã xem`, `Đã xác nhận` kèm tên cơ sở và giờ), không chỉ dùng màu.

## Do's and Don'ts

- **Nên:** Giữ một hướng hành động chính mỗi màn hình bằng `#2457D6`; dùng `tabular-nums` cho mọi số liệu; kiểm tra tương phản WCAG AA (`>= 4.5:1` cho văn bản, `>= 3:1` cho đồ họa UI); kiểm tra `375px`, `768px`, `1440px`, `1920px`.
- **Không nên:** Không giả đăng nhập/session hoặc nút lọc không có API thật; không thêm tăng trưởng `%` hoặc KPI giả để lấp card; không render raw enum `DEMO_SYNTHETIC_DATA` hay chuỗi `giả lập` ra UI; không hardcode màu tùy tiện ngoài tokens đã chuẩn hóa.

## Storefront & Website Admin Light Commerce Extension

> Phạm vi mở rộng cho kênh bán hàng trực tuyến **`apps/storefront`** và khu quản trị website **`/website-admin`** trong `apps/web`. **Không** thay đổi bảng màu Navy sidebar (`#102A43`) và các màn hình phân tích Retail nội bộ hiện có.

- **Chính sách nền sáng bắt buộc (`color-scheme: light only`):** `apps/storefront` và khu `/website-admin` khai báo `color-scheme: light only` trên `:root` / `<html>` và `<meta name="color-scheme" content="light">` (kèm Next.js `viewport.colorScheme = "light"`) để đảm bảo giao diện luôn sáng kể cả khi hệ điều hành bật Dark Mode và không bị chớp nền tối khi hydration.
- **Bảng màu thương mại điện tử trắng – xanh lá tươi (`Fresh Grocery White & Green`):**
  - `commerce-canvas`: `#F7FAF8` (nền tổng thể trang mua sắm và khu quản trị website).
  - `commerce-surface`: `#FFFFFF` (thẻ sản phẩm, header, thanh điều hướng trái `/website-admin`, hộp thoại, ô tìm kiếm).
  - `commerce-mint-subtle`: `#EFF8F2` (vùng hero sáng, khối giới thiệu dịch vụ, chip nhẹ).
  - `commerce-ink`: `#0E2419` (chữ chính, tiêu đề sản phẩm — tương phản `> 15:1` trên `#FFFFFF`).
  - `commerce-text-secondary`: `#3E5649` (quy cách, nhãn phụ — tương phản `> 7.8:1`).
  - `commerce-text-muted`: `#5D7367` (ghi chú đơn vị, metadata — tương phản `>= 5.0:1`).
  - `commerce-border` / `commerce-border-strong`: `#E3EDE7` / `#C7DDD0`.
  - `commerce-primary`: `#15803D` (`hover: #126B32`, `deep: #0B5329`, `soft: #E9F7EE`) — nút thêm giỏ, đặt hàng, thanh điều hướng danh mục, giá và trạng thái đang chọn.
  - `commerce-accent-promo`: `#DC2626` / `#FEF2F2` — chỉ sử dụng khi có chương trình ưu đãi thời hạn thật từ Backend; tuyệt đối không tạo nhãn giảm giá hay đồng hồ giả.
- **Bố cục hướng tới sản phẩm & thiết kế riêng cho Mobile (`Product-first Desktop & Mobile`):**
  - Header Desktop 3 tầng (thanh chính sách gọn `#0B5329`, header chính có tìm kiếm viên thuốc + chi nhánh + yêu thích + giỏ hàng + tài khoản, thanh danh mục có Mega-Dropdown); Mobile có header riêng, tìm kiếm nổi bật, chọn chi nhánh gọn, ngăn kéo danh mục và thanh điều hướng dưới (ẩn ở `/products/[slug]`, `/cart`, `/checkout` để không che CTA mua hàng).
  - Hero carousel (`hero-desktop-{1,2}.webp` & `hero-mobile-{1,2}.webp`) có chữ HTML tách biệt vùng ảnh sản phẩm bên phải (Desktop) / phía dưới (Mobile), đưa hàng thông tin phục vụ, 10 ô danh mục pastel và 3 banner nhóm hàng phụ lên ngay sát vùng nhìn đầu.
  - Thẻ sản phẩm giữ khung ảnh vuông `aspect-square` nền trắng sạch (`object-contain`), nút yêu thích thật lưu `/wishlist`, tối đa 2 dòng tên, giá VND `tabular-nums`, tình trạng tồn theo đúng chi nhánh và không lặp nhãn `"Nổi bật"` hàng loạt. Desktop ưu tiên lưới `5` cột (`xl:grid-cols-5`), Mobile `2` cột (`grid-cols-2`, 4 thẻ `2×2` trên trang chủ để không lẻ hàng) với vùng chạm `>= 44px` và bộ lọc bottom sheet trên `/products`.
- **Quản trị website (`/website-admin`):** Header trắng – xanh lá (`#15803D`), thanh điều hướng trái sáng (`224px` desktop), hỗ trợ quản lý slide Hero (ảnh Desktop/Mobile riêng kèm tải ảnh `/api/v1/commerce/admin/cms/banners/upload`), 3 banner phụ, thứ tự khối, kệ danh mục trang chủ và xem trước Desktop/Mobile trước khi xuất bản; giữ nguyên ranh giới phân quyền chi nhánh (`BRANCH_LOCAL_NOTICE`).

## Notification Badges & Alert Pulse System

- **Badge đếm số dùng chung (`CountBadge`):**
  - Token màu chuẩn: `--badge-count-bg: #DC2626` (đỏ chủ đạo cho thông báo/tin nhắn/cảnh báo chưa đọc, tương phản `4.83:1` trên chữ `#FFFFFF`), `--badge-count-bg-critical: #B91C1C` (cảnh báo mức `CRITICAL`, tương phản `6.47:1`), `--badge-count-warning-bg: #B45309` (yêu cầu chờ phê duyệt / thiếu ảnh tách riêng với số chưa đọc, tương phản `5.02:1`).
  - Quy tắc hiển thị: ẩn hoàn toàn khi `<= 0`; hiển thị số thật từ `1` đến `99`; hiển thị `99+` khi `> 99` nhưng luôn giữ số chính xác đầy đủ trong `data-full-count`, `title` và `aria-label`.
  - Kích thước gọn, dùng `tabular-nums`, không làm lệch icon, không tăng chiều rộng sidebar (`240px` / `68px`), và vẫn hiển thị số thu gọn trực tiếp trên góc icon khi sidebar thu gọn.
- **Hiệu ứng nháy đỏ cảnh báo (`rda-alert-pulse-*`):**
  - Chu kỳ mềm `1.8s` (`CRITICAL`) và `2.0s` (`WARNING`), chạy hữu hạn **3 nhịp** (`animation-iteration-count: 3`) bằng vòng sáng nhẹ (`box-shadow` + viền/nền nhạt) khi có cảnh báo mới chưa đọc/chưa tiếp nhận xuất hiện, sau đó dừng ở trạng thái badge đỏ tĩnh để tránh gây mệt mắt.
  - Không rung bố cục (`transform` bằng `none`), không nháy toàn màn hình, không tự khởi động lại khi chuyển trang hoặc re-render.
  - Dừng ngay hiệu ứng khi người dùng đánh dấu đã đọc hoặc tiếp nhận; cảnh báo đã đọc nhưng chưa đóng (`OPEN` / `ACKNOWLEDGED`) vẫn giữ dấu hiệu trạng thái chưa xử lý tĩnh rõ ràng.
  - Tôn trọng `@media (prefers-reduced-motion: reduce)`: tắt hoàn toàn animation nhưng giữ nguyên badge đỏ và viền nhấn tĩnh.
