# Báo Cáo Agent A1 — Design System & Navigation (`SR_20261204_1750` · M2)

- **Agent thực thi:** A1 (Design System & Navigation Lead)
- **Phạm vi khóa quyền sở hữu (Write Lock):**
  - `DESIGN.md`, `docs/DESIGN_SYSTEM.md`
  - `apps/web/src/styles/design-tokens.generated.css`, `apps/web/src/app/globals.css`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/components/layout/app-shell.tsx`
  - `apps/web/src/components/layout/app-section-layout.tsx`
  - `apps/web/src/components/layout/api-status-badge.tsx`
  - `apps/web/src/components/layout/notification-bell-menu.tsx`
  - `apps/web/tests/unit/nav-items.test.mjs`
- **Tuân thủ hàng rào an toàn:** Không dừng/restart `9router` (`:20128`) hay tiến trình `:3000`/`:8000`; không chạy `npm run build` ghi đè `.next`; giữ nguyên 100% tương thích ngược cho `apps/web/src/components/ui/*`, toàn bộ 28 `href` và `requiredPermission` gốc.

---

## 1. Tóm Tắt Các Thay Đổi Đã Thực Hiện

1. **Tổ chức lại điều hướng 28 route vào 5 nhóm nghiệp vụ phẳng (`nav-items.ts` & `nav-items.test.mjs`):**
   - Quy hoạch 7 nhóm cũ sang **5 nhóm nghiệp vụ phẳng, dễ tìm**, giữ nguyên đủ 28 `href` và toàn bộ `requiredPermission` gốc (không gãy deep link hay RBAC):
     1. `kinh_doanh` — **Tổng quan & Bán hàng** (`defaultOpen: true`, 4 mục): `/dashboard`, `/analytics`, `/reports`, `/sales`.
     2. `kho_cung_ung` — **Sản phẩm & Kho vận** (`defaultOpen: true`, 5 mục): `/products`, `/inventory`, `/purchasing`, `/finance`, `/replenishment`.
     3. `khach_hang` — **Khách hàng & Tiếp thị** (3 mục): `/customers`, `/marketing`, `/product-recommendations`.
     4. `du_bao_ai` — **Dự báo & Quyết định** (`defaultOpen: true`, 7 mục): `/forecasting`, `/decisions`, `/scenarios`, `/anomalies`, `/alerts`, `/experiments`, `/assistant`.
     5. `du_lieu_quan_tri` — **Dữ liệu & Quản trị** (9 mục): `/organization`, `/data-quality`, `/sources`, `/jobs`, `/lakehouse`, `/knowledge`, `/audit`, `/ops`, `/settings`.
   - Rút gọn toàn bộ `pageTitle` (`<= 24` ký tự, kiểm tra ràng buộc `<= 28` ký tự bằng unit test) và `description` rõ nghĩa, trung lập theo vai trò (ví dụ `/settings` dùng *"Quản lý thông tin tài khoản, bảo mật và phân quyền."*), triệt tiêu hoàn toàn lỗi cắt `<h1>` `...` trên `1280px`/`1440px` từng xảy ra ở `/customers` và `/marketing`.
2. **Thiết kế lại Sidebar & Header (`app-shell.tsx`, `api-status-badge.tsx`, `notification-bell-menu.tsx`):**
   - **Chiều rộng Sidebar:** Desktop `240px` (`w-[240px]`, `lg:pl-[240px]`), thu gọn `68px` (`w-[68px]`, `lg:pl-[68px]`); đổi khóa lưu trữ sang `rda.sidebar.expanded-sections.v2`.
   - **Typography & khoảng cách điều hướng:** Mục điều hướng dùng `text-[13px] leading-5 font-medium` (`13px`/`20px`), icon `h-4 w-4` (`16px`), dòng desktop gọn `py-1.5 px-2.5` (`~32–34px`), dòng mobile drawer giữ `min-h-[42px] py-2.5 px-3` đảm bảo vùng chạm cảm ứng.
   - **Tiêu đề nhóm:** Dùng `text-[11.5px] leading-4 font-semibold` chữ thường tiếng Việt chuẩn xác; bỏ hoàn toàn `uppercase`, `tracking-[0.07em]` và badge số đếm `4`/`5` bên phải để nhãn nhóm luôn hiển thị trọn vẹn 100%.
   - **Chân Sidebar:** Bỏ hoàn toàn dòng slogan lặp *"Retail Decision AI · Hiểu dữ liệu. Vững quyết định."*; bố cục lại khối thông tin người dùng (tên hiển thị riêng một dòng rộng rãi, không bao giờ cắt chữ *"Người xem QA SR"*, vai trò và `@username` ở dòng phụ) kèm 2 nút gọn `Đổi mật khẩu` / `Đăng xuất`.
   - **Header 1 dòng `h-14` (`56px`):** Đồng bộ đường viền ngang `h-14` giữa Sidebar và Header; loại bỏ việc hiển thị lặp 2 badge xanh (`Trợ lý AI: Ổn định 24h` + `Đang hoạt động`) bằng cách tinh giản `ApiStatusBadge` thành chip chấm trạng thái gọn `h-8 w-8` khi ổn định (chỉ bung badge cảnh báo khi `degraded`/`offline`) và đổi link AI thành nút tắt `Trợ lý AI` trung tính sạch đẹp khi `canUseAi === true`. Khi `!canUseAi`, tuyệt đối không gọi `/api/v1/ai/status` hay `/api/v1/ai/operational-summary`.
3. **Triệt tiêu chớp trắng khi chuyển trang (`app-section-layout.tsx`):**
   - Thay hộp trắng giữa màn hình *"Đang kiểm tra phiên làm việc..."* trong `ProtectedShellFallback` bằng khung giữ chỗ đồng màu khớp hệt tọa độ `AppShell` (`aside` trái `bg-navy-900 w-[240px]` kèm `BrandLogo` + `header` trên `h-14 bg-surface/95 border-b border-border` + skeleton nội dung nhẹ `aria-label="Đang tải không gian làm việc"`).
4. **Chuẩn hóa Thanh cuộn Sidebar, `<select>` & Design Tokens (`globals.css`, `design-tokens.generated.css`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`):**
   - Bổ sung `.sidebar-scroll` (`scrollbar-width: thin; scrollbar-color: rgba(148, 163, 184, 0.28) transparent;` và `::-webkit-scrollbar { width: 5px; background: transparent; }`) kèm `pb-4` cuối `<nav>` để xóa thanh cuộn trắng thô `16px` và không cắt chân chữ dòng cuối.
   - Bổ sung `@layer base { select:not([multiple]):not([size]) { align-self: center; } }` trong `globals.css` để ngăn thẻ `<select>` bị kéo giãn chiều cao bất thường trong flex/grid (như thanh lọc `/products`) mà vẫn tôn trọng mọi class Tailwind `@layer utilities`.
   - Cập nhật đồng bộ token `--spacing-sidebar-width: 240px`, `--spacing-sidebar-collapsed-width: 68px`, `--text-sidebar-item: 13px` / `20px`, `--text-sidebar-group: 11.5px` / `16px` trong `design-tokens.generated.css`, `DESIGN.md` và `docs/DESIGN_SYSTEM.md`.

---

## 2. Ma Trận Quyết Định Giao Diện (`KEEP / COMBINE / MOVE / REMOVE`) — Phạm Vi A1

| Thành phần / Khối UI | Quyết định | Trước khi sửa | Sau khi sửa | Lý do nghiệp vụ & UX |
| --- | --- | --- | --- | --- |
| 28 `href` điều hướng & `requiredPermission` (`nav-items.ts`) | **KEEP** | 28 route thực tế gắn quyền RBAC riêng | Giữ nguyên 100% 28 `href` và `requiredPermission` | Bảo toàn tuyệt đối deep links, bookmark và phân quyền 4 vai trò |
| Cấu trúc nhóm Sidebar (`NAV_SECTIONS`) | **COMBINE** | 7 nhóm phân mảnh (`overview_reports`, `supply_finance`, `customer_operations`, `ai_forecast`, `optimization_simulation`, `data_platform`, `system`) | 5 nhóm nghiệp vụ phẳng (`kinh_doanh`, `kho_cung_ung`, `khach_hang`, `du_bao_ai`, `du_lieu_quan_tri`) | Giảm độ sâu tìm kiếm, gom đúng mạch công việc bán lẻ |
| `/replenishment` (`Đề xuất nhập hàng`) | **MOVE** | Nằm ở nhóm `Tối ưu & Mô phỏng` | Chuyển về nhóm `Sản phẩm & Kho vận` (`kho_cung_ung`) | Gắn liền trực tiếp với tồn kho, mua hàng và điều chuyển kho vận |
| `/product-recommendations` (`Gợi ý mua kèm`) | **MOVE** | Nằm ở nhóm `Tối ưu & Mô phỏng` | Chuyển về nhóm `Khách hàng & Tiếp thị` (`khach_hang`) | Phục vụ bán chéo / tiếp thị giỏ hàng cùng khách hàng & khuyến mãi |
| `/alerts` (`Cảnh báo & Công việc`) | **MOVE** | Nằm ở nhóm `Khách hàng & Vận hành` | Chuyển về nhóm `Dự báo & Quyết định` (`du_bao_ai`) | Đi liền mạch với phát hiện bất thường và hỗ trợ ra quyết định |
| `/organization` (`Chi nhánh & Cửa hàng`) | **MOVE** | Nằm ở nhóm `Khách hàng & Vận hành` | Chuyển về nhóm `Dữ liệu & Quản trị` (`du_lieu_quan_tri`) | Thuộc cấu hình đơn vị/cửa hàng nền tảng và quản trị hệ thống |
| Định dạng `ALL-CAPS` & badge số đếm `4`/`5` ở tiêu đề nhóm Sidebar | **REMOVE** | `uppercase tracking-[0.07em]` + cục đếm số mục làm cắt chữ `KHÁCH HÀNG & VẬN H...` | Chữ thường tiếng Việt `11.5px`/`16px` `font-semibold`, chỉ giữ mũi tên đóng/mở | Đọc tiếng Việt có dấu tự nhiên, hiển thị trọn 100% tên nhóm trên `240px` |
| Slogan lặp ở chân Sidebar (`app-shell.tsx`) | **REMOVE** | Dòng *"Retail Decision AI · Hiểu dữ liệu. Vững quyết đị..."* bị cắt cụt ở đáy Sidebar | Bỏ hoàn toàn slogan chân Sidebar (giữ slogan chuẩn tại `/login`) | Tiết kiệm chiều cao cho danh sách điều hướng, xóa chữ thừa bị cắt |
| Khối tài khoản & nút thao tác chân Sidebar | **COMBINE** | Hộp user hẹp ép tên hiển thị cùng hàng với badge vai trò + 2 nút + slogan | Dòng tên hiển thị riêng rộng rãi + dòng phụ `Vai trò · @username` + lưới 2 nút `Đổi mật khẩu` / `Đăng xuất` | Không cắt tên *"Người xem QA SR"*, thao tác tài khoản gọn rõ |
| Hai badge xanh lặp trên Header (`Trợ lý AI: Ổn định 24h` + `Đang hoạt động`) | **COMBINE** | Hai pill nền xanh lá đứng cạnh nhau chiếm diện tích lớn làm hẹp `<h1>` | Nút tắt `Trợ lý AI` nền sáng kèm chấm trạng thái nhỏ (chỉ khi `canUseAi`) + `ApiStatusBadge` chấm gọn `32px` khi online | Giảm nhiễu thị giác trên Header `h-14`, mở rộng không gian cho `<h1>` |
| Gọi API `/api/v1/ai/*` khi `!canUseAi` | **REMOVE** | Nguy cơ phát sinh probe không cần thiết nếu thiếu chặn | Chặn cứng ngay đầu `useEffect` và `loadAiStatus` khi `!canUseAi` | Tránh tuyệt đối lỗi `403` trên tài khoản `viewer` hoặc gói không bật AI |
| `ProtectedShellFallback` (`app-section-layout.tsx`) | **KEEP & REFINE** | Khung trắng giữa màn hình *"Đang kiểm tra phiên làm việc..."* gây chớp trắng khi đổi trang | Khung giữ chỗ đồng màu `AppShell` (`aside` Navy `240px` + `header` `h-14` + skeleton nội dung) | Giữ neo thị giác cố định mượt mà giữa các lần chuyển route |

---

## 3. Các Tệp Đã Chỉnh Sửa

1. `DESIGN.md`
2. `docs/DESIGN_SYSTEM.md`
3. `apps/web/src/styles/design-tokens.generated.css`
4. `apps/web/src/app/globals.css`
5. `apps/web/src/components/layout/nav-items.ts`
6. `apps/web/src/components/layout/app-shell.tsx`
7. `apps/web/src/components/layout/app-section-layout.tsx`
8. `apps/web/src/components/layout/api-status-badge.tsx`
9. `apps/web/src/components/layout/notification-bell-menu.tsx`
10. `apps/web/tests/unit/nav-items.test.mjs`
11. `docs/qa/SYSTEM-REFINEMENT/SR_20261204_1750/agents/A1_REPORT.md`

---

## 4. Lệnh Kiểm Thử Đã Chạy & Kết Quả Thực Tế

- `node --test apps/web/tests/unit/nav-items.test.mjs` → **PASS** (`1/1` test pass, xác nhận đủ 28 route không trùng lặp, khớp 1-1 `ALLOWED_INTERNAL_PATHS` và `page.tsx`, đủ 5 nhóm phẳng, `pageTitle <= 28` ký tự).
- `node --test apps/web/tests/unit/nav-items.test.mjs apps/web/tests/unit/plain-language.test.mjs` → **PASS** (`4/4` tests pass, xác nhận không lọt bất kỳ thuật ngữ kỹ thuật/demo bị cấm nào vào UI copy).
- `npx eslint src/components/layout/nav-items.ts src/components/layout/app-shell.tsx src/components/layout/app-section-layout.tsx src/components/layout/api-status-badge.tsx src/components/layout/notification-bell-menu.tsx tests/unit/nav-items.test.mjs` → **PASS** (`0` errors, `0` warnings).
- `npx tsc --noEmit --incremental false` → **0 lỗi TypeScript trên toàn bộ file của A1** *(ghi nhận trung thực: chỉ có lỗi tạm thời tại `src/components/dashboard/dashboard-toolbar.tsx` thuộc phạm vi đang sửa song song của Agent A2, A1 không chạm vào).*

---

## 5. Vấn Đề Tồn Tại / Đề Xuất Cho M4–M5

- **Blocker của A1:** Không có (`0` blocker).
- **Bước tiếp theo cho Coordinator / A7 (M4–M5):** Sau khi toàn đội A2–A6 hoàn tất và build cô lập được kích hoạt ở M4/M5, dùng trình duyệt kiểm chứng trực quan 5 nhóm Sidebar (`240px` mở / `68px` thu gọn / `375px` mobile drawer), thanh cuộn `.sidebar-scroll`, chuyển trang không chớp trắng và Header `h-14` trên tài khoản `qa_sr_admin` và `qa_sr_viewer`.
