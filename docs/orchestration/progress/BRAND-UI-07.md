# Tiến Độ Triển Khai — BRAND-UI-07

- **Task ID:** `BRAND-UI-07` — Nhận diện thương hiệu, trang đăng nhập và nâng cấp giao diện
- **Cập nhật gần nhất:** 2026-11-22 17:33 (Asia/Saigon)
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (Hoàn thành **M0–M6**, sẵn sàng bàn giao nghiệm thu)
- **Branch / HEAD:** `main`, HEAD `UNBORN`
- **Tình trạng phối hợp DS-06:** Đã đọc [bàn giao DS-06](../handovers/DS-06.md) (`READY_FOR_REVIEW`). Giữ nguyên toàn bộ logic nghiệp vụ DS-06 (`/decisions`, API recommendations), không sửa công thức/rule/API contract; đồng bộ giao diện và copy trình bày trung tính theo Revision 2.

---

## M0 — Audit, Start Snapshot, Ảnh Before & Định Hướng Cụ Thể

- **Thời gian hoàn thành:** 2026-11-22 16:28 (Asia/Saigon)
- **Tệp tạo mới:**
  - [BRAND_UI_07_START_SNAPSHOT.json](../evidence/BRAND_UI_07_START_SNAPSHOT.json) — `115` file source/config/tests và `26` file dữ liệu/model gốc (`data/`).
  - [dashboard-1440.png](../evidence/brand_ui_07/before/dashboard-1440.png) (`1440×900`)
  - [dashboard-1920.png](../evidence/brand_ui_07/before/dashboard-1920.png) (`1920×1080`)
  - [dashboard-768.png](../evidence/brand_ui_07/before/dashboard-768.png) (`768×1024`)
  - [dashboard-375.png](../evidence/brand_ui_07/before/dashboard-375.png) (`375×812`)
- **Lệnh đã chạy:**
  - `python` (tạo `BRAND_UI_07_START_SNAPSHOT.json`, `cwd = D:\luufilecode\DoAnTotNghiep`, exit `0`): ghi nhận `115` source files, `26` protected data files.
  - `playwright-cli.cmd -s=ui07-before run-code` (chụp `http://127.0.0.1:3000/dashboard`, exit `0`): thu đủ 4 ảnh BEFORE trên server pre-existing `:3000` (PID `22064`) / `:8000` (PID `15336`), đóng session sạch.

### 1. Quan Sát Thực Tế Từ Ảnh Before & Source Hiện Có

1. **Bố cục bị bó hẹp ở màn hình rộng (`1920×1080`):** `main` dùng `max-w-7xl` (`1280px`) đẩy khoảng trống trắng lớn bên phải trên `1920px`.
2. **Card kéo chiều cao gây vùng trắng lớn:** Cả `RevenueTrendChart` và `TopProductsTable` đều gắn `h-full` trong lưới `xl:grid-cols-12`, khiến thẻ biểu đồ bị kéo dài theo chiều cao bảng sản phẩm và để trống phần dưới.
3. **Thiếu phân cấp thị giác & nhận diện:** Sidebar, header, banner nguồn, 3 KPI card và 2 card chính đều cùng nền trắng `#FFFFFF`, viền mảnh `slate-200`, radius giống nhau; brand chỉ dùng icon Lucide `Store` trong ô vuông `bg-blue-800` và `apps/web/public/` vẫn còn 5 SVG mặc định của Next.js + `favicon.ico` mặc định.
4. **Metadata kỹ thuật và nhãn demo/giả lập chiếm ưu thế:** Header có badge `Dữ liệu giả lập`, footer sidebar có hộp `Chế độ dữ liệu hiện tại / DEMO_SYNTHETIC_DATA`, trên `/dashboard` có banner dài hiển thị `Dữ liệu giả lập (DEMO_SYNTHETIC_DATA)`, `data/demo_sales.csv`, `Quy ước Phase 01`, hậu tố `mẫu` trên KPI/tooltip/bảng.
5. **Thiếu cổng vào có thương hiệu (`/login`):** `/` đang redirect thẳng sang `/dashboard`, `AppShell` bọc toàn bộ root layout.

### 2. Inventory Vị Trí Render Nhãn Demo / Giả Lập / Phase 01 Trên Presentation

| Phạm vi | Tệp | Nội dung đang hiển thị cần loại bỏ ở lớp presentation |
|---|---|---|
| Shell / Nav | `apps/web/src/components/layout/app-shell.tsx` | Footer `Hiển thị dữ liệu giả lập (DEMO_SYNTHETIC_DATA)`, Header badge `Dữ liệu giả lập`, title `Dữ liệu mẫu thử nghiệm Phase 01` |
| Shell / Nav | `apps/web/src/components/layout/nav-items.ts` | `description` chứa `từ dữ liệu mẫu`, `(NOT_IMPLEMENTED)` |
| UI Primitive | `apps/web/src/components/ui/badge.tsx` | Variant tên `demo` (thay bằng `warning` semantic) |
| Dashboard | `apps/web/src/components/dashboard/dashboard-view.tsx` | `summary.source_label`, `summary.data_mode`, `summary.source_name` (`data/demo_sales.csv`), `dòng giao dịch mẫu`, `Nguồn dữ liệu mẫu hiện đang trống`, `Chỉ số tổng quan mẫu`, `Tổng doanh thu mẫu`, `Quy ước Phase 01`, `Số đơn hàng mẫu` |
| Dashboard | `apps/web/src/components/dashboard/revenue-trend-chart.tsx` | `Doanh thu mẫu:`, `từ dữ liệu giả lập`, `nguồn dữ liệu mẫu` |
| Dashboard | `apps/web/src/components/dashboard/top-products-table.tsx` | `doanh thu mẫu` |
| Analytics | `apps/web/src/components/analytics/analytics-view.tsx` | `{data.source_label} ({data.data_mode})`, `{data.source_name}` |
| Quality | `apps/web/src/components/quality/data-quality-view.tsx` | `qr.source_name` (`data/demo_sales.csv`), `qr.data_classification` (`DEMO_SYNTHETIC_DATA`), `variant="demo"`, `data.operational_db_status` raw |
| Forecasting | `apps/web/src/components/forecasting/forecasting-view.tsx` | `Lịch sử (Giả lập)`, `Dữ liệu giả lập (${forecast.data_classification})`, `Mẫu hiệu chuẩn`, `evaluation.limitations` chứa chuỗi `tập benchmark giả lập` |
| Assistant | `apps/web/src/components/assistant/assistant-helpers.ts`, `assistant-view.tsx` | `Dữ liệu giả lập (DEMO_SYNTHETIC_DATA)`, `variant="demo"` |
| Decisions | `apps/web/src/components/decisions/decision-helpers.ts`, `decisions-view.tsx` | `Dữ liệu giả lập`, `CSV mẫu`, `variant="demo"` |
| Placeholders | `placeholder-module.tsx`, `sales/page.tsx`, `settings/page.tsx` | `Trạng thái Phase 01: NOT_IMPLEMENTED`, `giả lập`, `tệp mẫu` |
| Backend Public Strings | `services/api/app/ai/guardrails/validator.py`, `ai/prompts/retail_assistant.py`, `core/errors.py`, `modules/analytics/service.py` | `build_ai_disclaimer()` chứa `dữ liệu giả lập (DEMO_SYNTHETIC_DATA)`, system rule 4 luôn nhắc `DEMO_SYNTHETIC_DATA`, error default chứa `mẫu` / `Phase 01` |

*(Ghi chú: Giữ nguyên toàn bộ trường structured metadata trong JSON/API như `data_mode`, `data_classification`, `is_demo`, `source_name`, `source_layer` để bảo toàn provenance và tương thích test Backend/API.)*

### 3. Định Hướng Thiết Kế Đã Chọn — **“Retail Signal”**

- **Lý do chọn hướng:** Quản lý bán lẻ cần độ rõ ràng cao (Executive SaaS Dashboard nền sáng), khung điều hướng Navy tạo neo thị giác chắc chắn, Cobalt `#2457D6` cho hành động chính và đường doanh thu, Teal `#0F766E` cho dữ liệu bổ trợ/đơn hàng/dự báo, Amber `#F59E0B` tiết chế cho điểm nhấn biểu tượng & cảnh báo quy tắc. Không sử dụng glassmorphism/glow/gradient nặng.
- **Wireframe `/login` (Desktop `lg:grid-cols-12` / Mobile `375px`):**
  ```text
  Desktop (>= 1024px):
  +-----------------------------------+-----------------------------+
  | LEFT BRAND PANEL (7 cols, #102A43)| RIGHT ACCESS PANEL (5 cols) |
  | [Logo Dark + Wordmark + Slogan]   | +-------------------------+ |
  | H1: Chào mừng đến Retail Decision | | [CTA chính (Cobalt)]    | |
  | Mô tả ngắn năng lực hiện có       | |  Mở không gian phân tích| |
  | [SVG Retail Signal Flow]          | |-------------------------| |
  | (không KPI giả, không testimonial)| | Form tài khoản (disabled) | |
  +-----------------------------------+-----------------------------+
  Mobile (375px): Brand compact header -> CTA "Mở không gian phân tích" -> Form tài khoản (disabled)
  ```
- **Wireframe `/dashboard` (Executive Grid):**
  ```text
  +------------+----------------------------------------------------------+
  | SIDEBAR    | STICKY HEADER: Breadcrumb + H1 | API Status Badge        |
  | (#102A43)  |----------------------------------------------------------|
  | [Logo Dark]| CONTEXT BAR: Kỳ phân tích | Nguồn dữ liệu | Dòng | Tải lại|
  |            |----------------------------------------------------------|
  | Nav Group1 | [HERO KPI (Navy): Tổng doanh thu] [KPI2 Teal] [KPI3 Blue]|
  | Nav Group2 |----------------------------------------------------------|
  | Nav Group3 | [AREA CHART (7 cols, cobalt)] | [TOP 5 TABLE (5 cols,    |
  |            |  height: 340px, items-start    |  tỷ trọng thanh ngang)]  |
  | Footer:    +----------------------------------------------------------+
  | /login link|
  +------------+
  ```
- **Palette & Type Scale:**
  - Navy `#102A43` (`#1B3A5C` hover/active), Primary Cobalt `#2457D6` (`#1D44B8` hover), Secondary Teal `#0F766E`, Accent Amber `#F59E0B` (warning text `#92400E` trên `#FFFBEB`), Canvas `#F4F7FB`, Surface `#FFFFFF`, Text `#132238` / `#43556B` / `#526177`, Border `#DCE5EF`.
  - Font: `Be Vietnam Pro` (`h1` `28–30px`, `h2` `16–18px`, `KPI` `30–34px tabular-nums`, `body` `14px`, `meta` `12px`), `JetBrains Mono` cho mã SKU/ID kỹ thuật.
  - Spacing & Container: Sidebar `260px`, main max-width `1560px`, padding `16px`/`24px`/`32px`, gap `16px`/`24px`.

- **Blocker:** Không có.
- **Bước tiếp theo:** **M1** — Vẽ logo vector nguyên gốc SVG, tạo lockup/bản sáng/bản tối/bản đơn sắc, xuất PNG 512px & 180px, thay favicon mặc định, tạo `brand-logo.tsx` và `docs/brand/brand-sheet.html`.

---

## M1 — Bộ Nhận Diện Vector Nguyên Gốc, Favicon & Brand Sheet

- **Thời gian hoàn thành:** 2026-11-22 16:32 (Asia/Saigon)
- **Thiết kế & Assets đã tạo:**
  - Chọn hướng **Signal R Monogram** (phương án A trong 3 phác thảo cùng Shelf Matrix Grid và Pulse Ledger): trụ dọc biểu trưng sổ dữ liệu bán lẻ (`#102A43`), vòng cung chữ `R` định hướng tín hiệu (`#2457D6`), chân chéo tăng tiến (`#0F766E`) và điểm tín hiệu quyết định (`#F59E0B`). Khoảng hở tối thiểu >= 3.5 đơn vị trên lưới `48×48` giúp tách nét rõ ở `16px`–`24px`.
  - [logo-mark.svg](../../../apps/web/public/brand/logo-mark.svg), [logo-mark-dark.svg](../../../apps/web/public/brand/logo-mark-dark.svg), [logo-mark-mono.svg](../../../apps/web/public/brand/logo-mark-mono.svg), [logo-lockup.svg](../../../apps/web/public/brand/logo-lockup.svg) (`viewBox`, nền trong suốt, không `<script>`, không `<href>` ngoài, không raster nhúng).
  - [logo-mark-512.png](../../../apps/web/public/brand/logo-mark-512.png) (512×512 nền trong suốt), [apple-icon-180.png](../../../apps/web/public/brand/apple-icon-180.png) (180×180), [apple-icon.png](../../../apps/web/src/app/apple-icon.png) và [icon.svg](../../../apps/web/src/app/icon.svg) (hỗ trợ `prefers-color-scheme: dark`).
  - Xóa asset mặc định Next.js không còn tham chiếu (`favicon.ico`, `public/{file,globe,next,vercel,window}.svg`).
  - Tạo [brand-logo.tsx](../../../apps/web/src/components/brand/brand-logo.tsx) dùng chung đúng hình học vector của SVG xuất với các biến thể `light | dark | mono` và `sm | md | lg | xl`, `aria-hidden` chuẩn khi đi kèm wordmark.
  - Tạo [brand-sheet.html](../../brand/brand-sheet.html) hiển thị 3 phác thảo, preview ở `16/24/32/64/128px` trên nền sáng/tối, lockup + slogan `"Hiểu dữ liệu. Vững quyết định."`, clear space, bảng màu/type scale và ghi chú nguyên gốc chưa đăng ký trademark.
- **Lệnh đã chạy:** `playwright-cli.cmd -s=ui07-brand` (`cwd = D:\luufilecode\DoAnTotNghiep`, exit `0`) xuất PNG 512px/180px và chụp [brand-sheet-preview.png](../evidence/brand_ui_07/brand-sheet-preview.png); đã đọc trực tiếp ảnh PNG `512px`, `180px` và `brand-sheet-preview.png` để kiểm tra quang học các kích thước `16px`–`512px`.
- **Blocker:** Không có.
- **Bước tiếp theo:** **M2** — Viết root `DESIGN.md` hợp spec `@google/design.md@0.4.0`, chạy `designmd lint` & `designmd export --format css-tailwind`, kiểm tra tương phản WCAG AA, cập nhật `globals.css`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` và `AGENTS.md`.

---

## M2 — Root DESIGN.md, Kiểm Chứng CLI & Tokens Tailwind v4

- **Thời gian hoàn thành:** 2026-11-22 16:35 (Asia/Saigon)
- **Đã thiết kế & thực hiện:**
  - Tạo [DESIGN.md](../../../DESIGN.md) theo đúng thứ tự mục spec `@google/design.md@0.4.0` (commit tham khảo `db977b3c1d1f309269f43d5d17ae828d54bd6ae3`, Apache-2.0) với YAML frontmatter duy nhất (33 colors, 10 typography levels, 6 rounded, 9 spacing, 19 components) và 10 mục prose tiếng Việt.
  - Xuất CSS Tailwind v4 vào [design-tokens.generated.css](../../../apps/web/src/styles/design-tokens.generated.css) (UTF-8, không BOM) và tích hợp vào [globals.css](../../../apps/web/src/app/globals.css) kèm biến `:root`, `@theme inline` cho `next/font/google` và `@media (prefers-reduced-motion: reduce)`.
  - Đồng bộ [docs/DESIGN_SYSTEM.md](../../DESIGN_SYSTEM.md), tạo [docs/BRAND_GUIDELINES.md](../../BRAND_GUIDELINES.md), bổ sung chỉ dẫn đọc `DESIGN.md` vào [AGENTS.md](../../../AGENTS.md) và [apps/web/AGENTS.md](../../../apps/web/AGENTS.md) (bên ngoài block tự sinh Next.js).
- **Lệnh & kết quả kiểm chứng:**
  - `npx.cmd --yes --package="@google/design.md@0.4.0" designmd lint DESIGN.md --format json` (`cwd = D:\luufilecode\DoAnTotNghiep`, exit `0`): `errors: 0`, `warnings: 5` (toàn bộ 5 cảnh báo là `orphaned-tokens` cho `*border*` do schema `0.4.0` chưa hỗ trợ property `borderColor` trong `components`; cả 5 token đều xuất sang CSS và dùng trực tiếp trong components). Lưu tại [BRAND_UI_07_DESIGNMD_LINT.json](../evidence/BRAND_UI_07_DESIGNMD_LINT.json).
  - `npx.cmd --yes --package="@google/design.md@0.4.0" designmd export DESIGN.md --format css-tailwind` (`cwd = D:\luufilecode\DoAnTotNghiep`, exit `0`).
  - Kiểm chứng tương phản WCAG AA bằng Python (`ALL_AA_PASS: True`, `19/19` cặp màu đạt ngưỡng từ `4.95:1` đến `15.99:1` cho văn bản thường và `8.77:1` cho đồ họa beacon trên navy). Lưu tại [BRAND_UI_07_CONTRAST_REPORT.json](../evidence/BRAND_UI_07_CONTRAST_REPORT.json).
- **Blocker:** Không có.
- **Bước tiếp theo:** **M3** — Tách route groups `(auth)` / `(app)`, chuyển `/` sang `/login`, xây dựng `/login` không có sidebar Dashboard với nút **“Mở không gian phân tích”** và form tài khoản ở trạng thái chưa khả dụng trung thực.

---

## M3 — Phân Tách Layout Server Component & Trang Công Khai `/login`

- **Thời gian hoàn thành:** 2026-11-22 16:52 (Asia/Saigon)
- **Thay đổi cấu trúc & giao diện:**
  - Tách `AppShell` khỏi root Server Component [layout.tsx](../../../apps/web/src/app/layout.tsx) (chỉ giữ fonts, metadata, `globals.css`) bằng Server Component layout dùng chung [app-section-layout.tsx](../../../apps/web/src/components/layout/app-section-layout.tsx) và `layout.tsx` tại 8 phân hệ `apps/web/src/app/{dashboard,analytics,data-quality,forecasting,assistant,decisions,sales,settings}/layout.tsx`. Giải pháp này bảo toàn 100% đường dẫn route gốc (tránh xung đột `.next/types/validator.ts` của server `:3000` đang chạy), đồng thời giữ ranh giới layout Server Component rõ ràng.
  - Chuyển [page.tsx](../../../apps/web/src/app/page.tsx) redirect `/` → `/login`.
  - Tạo [login/page.tsx](../../../apps/web/src/app/login/page.tsx), [login-view.tsx](../../../apps/web/src/components/auth/login-view.tsx) và [login-illustration.tsx](../../../apps/web/src/components/auth/login-illustration.tsx).
  - `/login` render hoàn toàn không cần Backend, chia 2 vùng trên desktop (`7` cột Navy `#102A43` với logo, slogan `"Hiểu dữ liệu. Vững quyết định."` và minh họa vector Retail Signal Flow + `5` cột thẻ truy cập), gọn trên mobile `375px` để nút CTA chính **“Mở không gian phân tích”** (`/dashboard`) hiển thị ngay phía trên.
  - Form email/mật khẩu đặt `disabled` kèm giải thích trung thực *“Đăng nhập tài khoản chưa khả dụng.”*, không Remember me, không Google login, không fake submit/token/localStorage, không nhãn demo/giả lập.
- **Blocker:** Không có.
- **Bước tiếp theo:** **M4** — Nâng cấp UI primitives, thiết kế lại `AppShell` (Sidebar Navy, focus-trap Mobile Drawer, Header gọn), thiết kế lại `/dashboard`, đồng bộ theme trên `/analytics`, `/data-quality`, `/forecasting`, `/assistant`, `/decisions`, `/sales`, `/settings` và loại bỏ toàn bộ nhãn demo/giả lập trên presentation Web + public message Backend.

---

## M4 — Thiết Kế Lại App Shell, Dashboard, Đồng Bộ Toàn Màn Hình & Audit Copy

- **Thời gian hoàn thành:** 2026-11-22 16:46 (Asia/Saigon)
- **Thay đổi đã thực hiện:**
  - **UI Primitives:** Cập nhật [badge.tsx](../../../apps/web/src/components/ui/badge.tsx) (bỏ variant `demo`, thêm `teal` và `warning` theo token `DESIGN.md`), [button.tsx](../../../apps/web/src/components/ui/button.tsx) (hỗ trợ React 19 `ref`, token `primary`/`border-strong`), [card.tsx](../../../apps/web/src/components/ui/card.tsx), [skeleton.tsx](../../../apps/web/src/components/ui/skeleton.tsx) (`motion-reduce:animate-none`).
  - **App Shell & Navigation:**
    - [nav-items.ts](../../../apps/web/src/components/layout/nav-items.ts): phân nhóm điều hướng (`operations`, `intelligence`, `system`), giữ đúng cờ `implemented` (`/sales` và `/settings` vẫn `false`), trung tính hóa mô tả.
    - [app-shell.tsx](../../../apps/web/src/components/layout/app-shell.tsx): Sidebar Navy `#102A43` rộng `260px` gắn `BrandLogo`, thanh active bên trái rõ nét, footer có link thật `Trang đăng nhập` → `/login`, bỏ badge `Dữ liệu giả lập` ở header và khối footer `DEMO_SYNTHETIC_DATA`, mở rộng `main` tới `max-w-[1560px]`, thêm focus-trap + `Escape` + trả focus về nút mở trên Mobile Drawer.
    - [api-status-badge.tsx](../../../apps/web/src/components/layout/api-status-badge.tsx): giữ trạng thái kết nối thực tế và tôn trọng `prefers-reduced-motion`.
  - **Dashboard (`/dashboard`):**
    - [kpi-card.tsx](../../../apps/web/src/components/dashboard/kpi-card.tsx): phân cấp `emphasis="hero"` (Navy `#102A43` cho Tổng doanh thu) và vạch nhấn trên cùng cho KPI đồng hành.
    - [dashboard-view.tsx](../../../apps/web/src/components/dashboard/dashboard-view.tsx), [revenue-trend-chart.tsx](../../../apps/web/src/components/dashboard/revenue-trend-chart.tsx), [top-products-table.tsx](../../../apps/web/src/components/dashboard/top-products-table.tsx): bỏ kéo `h-full` gây vùng trắng trống (`items-start`), tắt animation vẽ lại chậm (`isAnimationActive={false}`), biểu đồ Cobalt `#2457D6`, bảng Top 5 có thanh tỷ trọng tính từ số liệu API thật và rank pills rõ thứ bậc; bỏ `source_label`, `data_mode`, `source_name` và mọi chữ `mẫu`/`giả lập`/`Phase 01`.
  - **Đồng bộ các màn hình còn lại:**
    - Cập nhật theme Retail Signal và kiểm tra copy trung tính trên [analytics-view.tsx](../../../apps/web/src/components/analytics/analytics-view.tsx), [data-quality-view.tsx](../../../apps/web/src/components/quality/data-quality-view.tsx), [forecast-helpers.ts](../../../apps/web/src/components/forecasting/forecast-helpers.ts), [forecasting-view.tsx](../../../apps/web/src/components/forecasting/forecasting-view.tsx), [assistant-helpers.ts](../../../apps/web/src/components/assistant/assistant-helpers.ts), [assistant-view.tsx](../../../apps/web/src/components/assistant/assistant-view.tsx), [decision-helpers.ts](../../../apps/web/src/components/decisions/decision-helpers.ts), [decisions-view.tsx](../../../apps/web/src/components/decisions/decisions-view.tsx), [placeholder-module.tsx](../../../apps/web/src/components/dashboard/placeholder-module.tsx), [sales/page.tsx](../../../apps/web/src/app/sales/page.tsx) và [settings/page.tsx](../../../apps/web/src/app/settings/page.tsx).
  - **Backend Public Copy (`services/api/app/`):**
    - Trung tính hóa chuỗi hiển thị/lỗi công khai trong [validator.py](../../../services/api/app/ai/guardrails/validator.py), [retail_assistant.py](../../../services/api/app/ai/prompts/retail_assistant.py) (vẫn trả lời trung thực khi hỏi trực tiếp nguồn gốc theo `data_classification`/`source_layer`), [errors.py](../../../services/api/app/core/errors.py) và [service.py](../../../services/api/app/modules/analytics/service.py). Giữ nguyên 100% schema và metadata provenance (`data_mode`, `data_classification`, `is_demo`).
- **Kiểm tra nhanh:** Rà soát toàn bộ `apps/web/src` bằng `Select-String` xác nhận không còn component nào render chữ `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `Phase 01`, `source_name` hay raw `DEMO_SYNTHETIC_DATA` ra UI.
- **Blocker:** Không có.
- **Bước tiếp theo:** **M5** — Cập nhật unit tests & pytest assertions, chạy `check.ps1`, chạy 5 kịch bản Playwright trên stack cô lập `:8001`/`:3001`, tự phê bình hình ảnh 2 vòng và cập nhật tài liệu dự án.

---

## M5 — Kiểm Thử Tự Động, Tự Phê Bình Hình Ảnh 2 Vòng & Đồng Bộ Tài Liệu

- **Thời gian hoàn thành:** 2026-11-22 17:30 (Asia/Saigon)
- **Tự phê bình hình ảnh Vòng 1 & Chỉnh sửa đã áp dụng:**
  - Chụp 14 ảnh màn hình Vòng 1 tại [evidence/brand_ui_07/round1/](../evidence/brand_ui_07/round1/) (`login-{1440,1920,768,375}`, `dashboard-{1440,1920,768,375}`, `{analytics,data-quality,forecasting,assistant,decisions,sales}-1440`).
  - Phát hiện và xử lý dứt điểm 4 điểm thị giác khi soi ảnh thật Vòng 1:
    1. **Xung đột spacing token Tailwind v4 làm sụp `max-w-md` / `max-w-xl` trên `/login`:** đổi `xs/sm/md/lg/xl` dưới `spacing:` trong [DESIGN.md](../../../DESIGN.md) sang `space-1`..`space-8`, chạy lại `designmd lint` (`0` errors, `5` warnings) và `designmd export --format css-tailwind` vào [design-tokens.generated.css](../../../apps/web/src/styles/design-tokens.generated.css).
    2. **Ngắt giữa số trên KPI Hero (`19.126.00` / `0 ₫`) ở `/analytics` và `/assistant`:** sửa [kpi-card.tsx](../../../apps/web/src/components/dashboard/kpi-card.tsx) dùng `whitespace-nowrap` và cỡ chữ `text-2xl xl:text-[26px]` khi `isHero && compact`.
    3. **Ngắt nhãn `Ngày` / `+4..+7` trên lưới 7 ngày của `/forecasting`:** sửa [forecasting-view.tsx](../../../apps/web/src/components/forecasting/forecasting-view.tsx) dùng `flex-wrap` + `whitespace-nowrap` để tất cả 7 thẻ hiển thị đồng nhất.
    4. **Cân bằng chiều cao biểu đồ / bảng trên `/dashboard` & khoảng đệm mobile 375px:** nâng chiều cao vùng biểu đồ [revenue-trend-chart.tsx](../../../apps/web/src/components/dashboard/revenue-trend-chart.tsx) lên `h-[380px]` và thu gọn padding [top-products-table.tsx](../../../apps/web/src/components/dashboard/top-products-table.tsx) (`py-2.5`, cột hạng `pl-2.5 pr-1.5 sm:pl-3.5 sm:pr-2`).
- **Tự phê bình hình ảnh Vòng 2 (`after/`):**
  - Chụp đủ 14 ảnh AFTER tại [evidence/brand_ui_07/after/](../evidence/brand_ui_07/after/) (`login-{1440,1920,768,375}`, `dashboard-{1440,1920,768,375}`, `{analytics,data-quality,forecasting,assistant,decisions,sales}-1440`) và đọc kiểm chứng trực tiếp bằng `read_file`: `/login` hai cột cân đối trên desktop và gọn rõ nút CTA ở mobile `375px`, `/dashboard` `1440`/`1920`/`375` thoáng cân đối, `/analytics` & `/assistant` hết ngắt số KPI Hero, `/forecasting` đồng đều 7 bước, `/decisions` & toàn bộ màn hình đồng bộ theme Retail Signal và sạch nhãn demo/giả lập.
- **Lệnh & kết quả kiểm thử sau lần sửa code cuối cùng:**
  - `npx.cmd --yes --package="@google/design.md@0.4.0" designmd lint DESIGN.md --format json` → exit `0` (`errors: 0`, `warnings: 5`).
  - `npx.cmd --yes --package="@google/design.md@0.4.0" designmd export DESIGN.md --format css-tailwind` → exit `0`.
  - `$env:NEXT_DIST_DIR='.next-ui07-preview'; $env:NEXT_PUBLIC_API_BASE_URL='http://127.0.0.1:8001'; .\scripts\check.ps1` → exit `0`:
    - Backend `pytest`: **`103 passed, 0 failed, 0 skipped, 2 warnings`** (`16.66s`) — cập nhật assertions wording trung tính tại `test_phase03_mvp.py` và `tests/ai/test_ai_insights.py` (giữ nguyên assertions `DEMO_SYNTHETIC_DATA` / `is_demo` trong metadata JSON).
    - Frontend `npm.cmd run test:unit`: **`17 passed, 0 failed`** (`retail-formatters`, `forecast-helpers`, `assistant-helpers`, `decision-helpers`).
    - Frontend `npm.cmd run lint`: exit `0` (bỏ qua `.next-*/**` trong `eslint.config.mjs`).
    - Frontend `npm.cmd run typecheck`: exit `0` (và chạy lại `npm.cmd run typecheck` độc lập sau khi khôi phục `apps/web/tsconfig.json` → exit `0`).
    - Frontend `npm.cmd run build` (`.next-ui07-preview`): exit `0` (`14/14` routes tĩnh).
  - Playwright CLI trên preview stack cô lập (`http://127.0.0.1:3001` ↔ `http://127.0.0.1:8001`, `0 pageErrors` trên cả 5 kịch bản):
    - [brand-ui-07.playwright.txt](../../../apps/web/tests/e2e/brand-ui-07.playwright.txt): exit `0`, **`88 passed`** (assets 200, `/` redirect `/login`, auth disabled thật không fake token/request, CTA `/login` ↔ `/dashboard`, 0 banned demo text ở visible DOM & `aria-label`/`title`/`alt` trên 9 routes, responsive 1920/1440/768/375 & zoom 200%, mobile drawer focus-trap + Escape + trả focus, provenance JSON bảo toàn).
    - [dashboard-currency.playwright.txt](../../../apps/web/tests/e2e/dashboard-currency.playwright.txt): exit `0`, **`15 passed`**.
    - [decision-support.playwright.txt](../../../apps/web/tests/e2e/decision-support.playwright.txt): exit `0`, **`32 passed`** (DS-06 nguyên vẹn).
    - [ai-assistant.playwright.txt](../../../apps/web/tests/e2e/ai-assistant.playwright.txt): exit `0`, **`33 passed`**.
    - [forecasting-ui.playwright.txt](../../../apps/web/tests/e2e/forecasting-ui.playwright.txt): exit `0`, **`26 passed`**.
- **Tài liệu đã cập nhật:** [README.md](../../../README.md), [REPOSITORY_STRUCTURE.md](../../REPOSITORY_STRUCTURE.md), [PROJECT_STATUS.md](../../PROJECT_STATUS.md), [DESIGN_SYSTEM.md](../../DESIGN_SYSTEM.md).
- **Blocker:** Không có.
- **Bước tiếp theo:** **M6** — Tạo `BRAND_UI_07_SOURCE_SNAPSHOT.json` (xác nhận `26/26` tệp `data/` giữ nguyên SHA-256), `BRAND_UI_07_ASSETS_MANIFEST.json`, `BRAND_UI_07_RESULTS.json`, kiểm tra HTTP 200 stack preview & server gốc, hoàn tất bàn giao `READY_FOR_REVIEW`.

---

## M6 — Bằng Chứng Toàn Vẹn, Preview Sống & Bàn Giao (`READY_FOR_REVIEW`)

- **Thời gian hoàn thành:** 2026-11-22 17:33 (Asia/Saigon)
- **Bằng chứng & đối chiếu:**
  - Sinh [BRAND_UI_07_ASSETS_MANIFEST.json](../evidence/BRAND_UI_07_ASSETS_MANIFEST.json) (đầy đủ 8 tệp brand/favicon + `brand-sheet.html` + `DESIGN.md` + `design-tokens.generated.css` kèm kích thước & SHA-256).
  - Sinh [BRAND_UI_07_RESULTS.json](../evidence/BRAND_UI_07_RESULTS.json) và [BRAND_UI_07_SOURCE_SNAPSHOT.json](../evidence/BRAND_UI_07_SOURCE_SNAPSHOT.json), đối chiếu `26/26` `protected_data_files` trong `data/` khớp SHA-256 100% (`data_diffs: []`).
  - Kiểm tra HTTP trực tiếp:
    - Preview FastAPI `:8001/health` (`task-326`, CORS cho `:3001`): `200`, `data_mode: DEMO_SYNTHETIC_DATA`, `auth_status: NOT_IMPLEMENTED`.
    - Preview Next.js `:3001` (`task-442`, `.next-ui07-preview`): `/` trả `307` → `/login`; toàn bộ 9 routes (`/login`, `/dashboard`, `/analytics`, `/data-quality`, `/forecasting`, `/assistant`, `/decisions`, `/sales`, `/settings`) trả `200`.
    - Server pre-existing `:8000/health` và `:3000/dashboard`: vẫn hoạt động (`200`), không can thiệp `.next/` của `:3000`.
    - Đã xóa sạch `.playwright-cli/` tạm và kiểm tra `apps/web/tsconfig.json` không chứa `.next-ui07-preview`.
  - Lập bàn giao [handovers/BRAND-UI-07.md](../handovers/BRAND-UI-07.md) với trạng thái **`READY_FOR_REVIEW`**.
- **Blocker:** Không có (Auth Backend, PostgreSQL, Gemini network calls thuộc mục ngoài phạm vi `NOT_IMPLEMENTED` / `NOT_RUN`).
- **Bước tiếp theo:** Chờ người dùng và Codex rà soát preview sống tại `http://127.0.0.1:3001/login` và bàn giao `BRAND-UI-07.md`.
