# Hệ Thống Thiết Kế (Design System) — Bán Lẻ Thông Minh

> **Cập nhật phạm vi trọng tâm đề tài (`THESIS-FOCUS-CLEANUP`, 2026-12-06/07):** Tên hiển thị sản phẩm thống nhất là **Bán Lẻ Thông Minh** (giữ nguyên tên đề tài và các định danh nội bộ/DB/API). Thanh điều hướng chính rút gọn còn **6 nhóm theo phân quyền** (`Tổng quan`, `Dữ liệu & Sản phẩm`, `Phân tích & Báo cáo`, `Dự báo & Quyết định`, `Trợ lý AI`, `Quản trị`), Dashboard mặc định tập trung vào chuỗi dữ liệu → phân tích → dự báo → quyết định → AI/báo cáo và loại bỏ các widget/màn hình ngoài trọng tâm khỏi luồng chính. Đặc tả mở rộng v4 trước đó được giữ làm tài liệu tham chiếu lịch sử.

> Tài liệu hướng dẫn triển khai giao diện cho **Bán Lẻ Thông Minh** theo định hướng **Retail Signal — Enterprise Retail Analytics Dashboard** (sáng, tương phản đạt WCAG AA, tiếng Việt chuẩn xác).
>
> **Nguồn chuẩn token & ý đồ thiết kế:** [DESIGN.md](../DESIGN.md) (generated sang CSS Tailwind v4 tại [apps/web/src/styles/design-tokens.generated.css](../apps/web/src/styles/design-tokens.generated.css) bằng `@google/design.md@0.4.0`). Tài liệu này ánh xạ trực tiếp từ `DESIGN.md`, không duy trì bảng màu riêng mâu thuẫn.

---

## 1. Nguyên Tắc Cốt Lõi

1. **Product-first, không làm landing page:** Bố cục bàn điều hành số liệu, phân cấp rõ giữa KPI chủ đạo (`Navy Hero`), chỉ số đối chiếu (`Cobalt`/`Teal`), biểu đồ xu hướng và bảng xếp hạng.
2. **Nhận diện thống nhất — Retail Signal:** Khung điều hướng Navy `#102A43`, hành động và chuỗi chính Cobalt `#2457D6`, dữ liệu đối ứng Teal `#0F766E`, điểm nhấn Amber `#F59E0B` tiết chế.
3. **Trình bày trung tính theo Revision 2 (`AGENTS.md` mục 6.2):** Không gắn badge/chú thích `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, tên file nội bộ (`data/demo_sales.csv`) hay tên phase triển khai lên giao diện người dùng cuối. Dùng copy nghiệp vụ chuẩn (`Tổng doanh thu`, `Số đơn hàng`, `Kỳ phân tích`, `Nguồn dữ liệu`); giữ nguyên provenance trong API structured metadata và tài liệu kỹ thuật.
4. **Đầy đủ trạng thái dữ liệu:** Mọi khối phụ thuộc API phải xử lý **Loading** (skeleton), **Empty**, và **Error** (kèm hướng dẫn khắc phục và nút thử lại thật). Control chưa triển khai backend (như form đăng nhập tài khoản) đặt trạng thái `disabled` kèm giải thích trung thực.

---

## 2. Mapping Color Tokens (`DESIGN.md` → Tailwind v4)

Toàn bộ token trong `DESIGN.md` được xuất thành biến CSS `@theme` trong `apps/web/src/styles/design-tokens.generated.css` và nạp qua `apps/web/src/app/globals.css`:

| Token trong `DESIGN.md` | Giá trị Hex | Biến CSS / Class Tailwind v4 | Mục đích sử dụng |
|---|---|---|---|
| `navy-900` | `#102A43` | `--color-navy-900` (`bg-navy-900`) | Nền Sidebar, panel thương hiệu `/login`, thẻ KPI chủ đạo |
| `navy-800` | `#1B3A5C` | `--color-navy-800` (`bg-navy-800`) | Mục điều hướng active trên Sidebar |
| `navy-700` | `#244B73` | `--color-navy-700` (`hover:bg-navy-700`) | Hover trên Sidebar tối |
| `primary` | `#2457D6` | `--color-primary` (`bg-primary`, `text-primary`) | Nút CTA chính, chuỗi doanh thu biểu đồ, focus ring |
| `primary-hover` | `#1D44B8` | `--color-primary-hover` (`hover:bg-primary-hover`) | Hover nút chính |
| `primary-soft` | `#EBF2FF` | `--color-primary-soft` (`bg-primary-soft`) | Nền icon KPI chính, badge default |
| `secondary` | `#0F766E` | `--color-secondary` (`text-secondary`) | Chỉ số đơn hàng / AOV / đường dự báo ML |
| `secondary-soft` | `#E6F7F5` | `--color-secondary-soft` (`bg-secondary-soft`) | Nền icon KPI phụ, badge teal |
| `tertiary` | `#F59E0B` | `--color-tertiary` | Điểm beacon trên logo & điểm nhấn đồ họa tiết chế |
| `neutral` | `#F4F7FB` | `--color-neutral` (`bg-neutral`) | Nền tổng thể vùng nội dung chính & header bảng |
| `surface` | `#FFFFFF` | `--color-surface` (`bg-surface`) | Thẻ dữ liệu, card biểu đồ, bảng, Header |
| `surface-subtle` | `#EDF2F7` | `--color-surface-subtle` (`bg-surface-subtle`) | Nhãn trung tính, thanh nền nhẹ |
| `on-surface` | `#132238` | `--color-on-surface` (`text-on-surface`) | Tiêu đề, giá trị KPI, nội dung chính (tương phản 15.99:1) |
| `text-secondary` | `#43556B` | `--color-text-secondary` (`text-text-secondary`) | Mô tả phụ, tiêu đề cột bảng (tương phản 7.64:1) |
| `text-muted` | `#526177` | `--color-text-muted` (`text-text-muted`) | Metadata thời gian, chú thích trục biểu đồ (tương phản 6.30:1) |
| `border` / `border-strong` | `#DCE5EF` / `#C5D2E0` | `--color-border` / `--color-border-strong` | Viền card, phân tách bảng, viền input/nút |
| `warning-bg` / `warning-text` | `#FFFBEB` / `#92400E` | `--color-warning-bg` / `--color-warning-text` | Cảnh báo quy tắc `TRIGGERED`, đầu ra AI chưa xác minh |
| `success-bg` / `success-text` | `#ECFDF5` / `#065F46` | `--color-success-bg` / `--color-success-text` | Trạng thái API trực tuyến, Quality Gate đạt |
| `danger-bg` / `danger-text` | `#FEF2F2` / `#B91C1C` | `--color-danger-bg` / `--color-danger-text` | Thông báo lỗi API, bản ghi bị cách ly |

---

## 3. Typography & Spacing

- **Font chính:** `Be Vietnam Pro` (`next/font/google`, subsets `vietnamese`, `latin`), bật `tabular-nums` cho mọi số tiền, số đơn hàng, phần trăm và ngày tháng.
- **Font kỹ thuật:** `JetBrains Mono` chỉ dùng cho mã SKU, checksum hoặc endpoint API.
- **Cấp độ chữ:**
  - `h1` Header trang: `15px`–`17px` (`font-semibold tracking-tight text-on-surface`), ngắn gọn (`<= 28` ký tự) để không bao giờ bị cắt `...` trên `1280px`/`1440px`; `/login` heading `28px`–`30px`.
  - KPI Hero (`/dashboard` Tổng doanh thu): `30px`–`34px` (`font-bold tabular-nums`).
  - KPI Standard: `26px`–`28px` (`font-bold tabular-nums`).
  - Section Title (`h2`): `16px` (`font-semibold`).
  - Body & Table Cell: `14px` / line-height `1.55`.
  - Sidebar Nav Item: `13px` / line-height `20px` (`text-[13px] leading-5 font-medium`, icon `16px` `h-4 w-4`, dòng desktop `~34px`, dòng mobile drawer `>= 42px`).
  - Sidebar Group Header: `11.5px` / line-height `16px` (`text-[11.5px] leading-4 font-semibold`, chữ thường tiếng Việt chuẩn xác, không viết hoa toàn bộ `ALL-CAPS`, không gắn số đếm bên phải).
  - Meta / Caption / Axis: `12px` / line-height `1.4`.
- **Khung & Container:**
  - Sidebar desktop: `240px` (`bg-navy-900`, thu gọn `68px`), thanh cuộn mảnh trong suốt `.sidebar-scroll` (`5px`), mục **Trao đổi nội bộ** đặt trong khu điều hướng chính phía trên cùng các mục chức năng; chân sidebar cố định một hàng gọn gồm ảnh đại diện (ảnh thật hoặc chữ viết tắt) và tên hiển thị, bấm mở menu bật lên gồm đúng 2 mục **Quản lý tài khoản** (`/account`) và **Đăng xuất** (không hiển thị vai trò, `@username`, nút thường trực hay lặp slogan).
  - Header ứng dụng: 1 dòng cố định `h-14` (`56px`), tinh giản `ApiStatusBadge` (chip gọn khi ổn định, badge rõ khi suy giảm/ngắt kết nối) và nút tắt `Trợ lý AI` sạch gọn khi tài khoản có quyền `assistant:use`.
  - Chuẩn hóa control lọc `<select>`: đặt `align-self: center` mặc định trong `@layer base` tại `globals.css` để thẻ `<select>` không bị kéo giãn chiều cao bất thường trong flex/grid.
  - Vùng nội dung chính AppShell: `max-w-[1560px]` với padding `px-3.5 py-4 sm:px-5 sm:py-5 xl:px-7` để tận dụng hợp lý màn hình `1280px`, `1440px` và `1920px`; token khoảng cách dùng `space-1`/`space-2`/`space-4`/`space-6`/`space-8` để không trùng key `max-w-sm`/`max-w-md`/`max-w-xl` của Tailwind v4.
  - Lưới Dashboard: `grid-cols-1 gap-6 xl:grid-cols-12 items-start` (biểu đồ `xl:col-span-7`, Top 5 sản phẩm `xl:col-span-5`), không kéo `h-full` gây khoảng trắng trống.

---

## 4. Accessibility, Responsive & Thành Phần Dùng Chung

- **Breakpoints kiểm chứng:** `375×812` (mobile drawer có focus trap, Escape và trả focus về nút mở), `768×1024` (tablet), `1280×800`, `1440×900` và `1920×1080` (desktop), zoom `200%`, `prefers-reduced-motion: reduce`.
- **Phân tách Layout công khai và Ứng dụng:**
  - `apps/web/src/app/layout.tsx`: Server Component gốc chỉ nạp fonts, `globals.css` và metadata.
  - `apps/web/src/app/login/page.tsx`: trang `/login` công khai không gắn `AppShell`.
  - `apps/web/src/components/layout/app-section-layout.tsx` (nhúng qua `layout.tsx` từng phân hệ): bọc `AppShell` trên Server Component; `ProtectedShellFallback` render khung giữ chỗ đồng màu khớp hệt `AppShell` (`aside` Navy `240px` + `header` `h-14` + skeleton nội dung) để triệt tiêu hoàn toàn hiện tượng chớp trắng khi chuyển trang.
- **Thành phần chính:**
  - `components/brand/brand-logo.tsx`: logo vector thống nhất (`light | dark | mono`).
  - `components/auth/login-view.tsx`: trang `/login` xác thực phiên làm việc thật.
  - `components/layout/nav-items.ts`: tổ chức các màn hình lõi và quản trị vào **6 nhóm điều hướng trọng tâm** (`Tổng quan`, `Dữ liệu & Sản phẩm`, `Phân tích & Báo cáo`, `Dự báo & Quyết định`, `Trợ lý AI`, `Quản trị`, tối đa `13` mục cho `admin` / `7` mục cho `viewer`), tách `5` tuyến vận hành mở rộng (`EXTENSION_ROUTE_ITEMS`) truy cập theo ngữ cảnh từ trang liên quan.
  - `components/layout/app-shell.tsx`: Sidebar Navy `240px`/`68px` + Mobile Drawer focus trap + Header `h-14` gọn + `ApiStatusBadge`.
  - `components/ui/{badge,button,card,password-input,skeleton}.tsx`: sử dụng semantic tokens từ `DESIGN.md`.
