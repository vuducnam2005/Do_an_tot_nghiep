# Bàn Giao Task BRAND-UI-07 (`READY_FOR_REVIEW`)

> **Cập nhật runtime sau bàn giao (2026-11-22):** Người dùng đã chốt giao diện tại **http://127.0.0.1:3000/login**, API nội bộ8000. Codex đã build lại source mới cho địa chỉ này và dừng preview3001/8001. Các URL/PID preview trong báo cáo gốc bên dưới được giữ làm lịch sử kiểm thử, không còn là địa chỉ để người dùng mở. Xem [kiểm chứng cổng cố định](../evidence/LOCAL_PORT_08_RESULTS.json).

- **Task ID:** `BRAND-UI-07` — Nhận diện thương hiệu, trang đăng nhập và nâng cấp giao diện
- **Ngày hoàn thành bàn giao:** 2026-11-22 (Asia/Saigon)
- **Branch / HEAD:** `main`, HEAD `UNBORN`
- **Baseline & Bằng chứng đầu/cuối:** [BRAND_UI_07_START_SNAPSHOT.json](../evidence/BRAND_UI_07_START_SNAPSHOT.json) → [BRAND_UI_07_SOURCE_SNAPSHOT.json](../evidence/BRAND_UI_07_SOURCE_SNAPSHOT.json)
- **Trạng thái cuối:** **`READY_FOR_REVIEW`** (chưa commit/push/merge; chưa `USER_APPROVED` hay `CLOSED`)

---

## 1. Tóm Tắt Kết Quả `BRAND-UI-07`

1. **Xây dựng bộ nhận diện thương hiệu nguyên gốc *Retail Decision AI*:**
   - Logo vector nguyên gốc *Signal R Monogram* kèm wordmark **Retail Decision AI** và slogan chính thức **“Hiểu dữ liệu. Vững quyết định.”** (lưu ý đây là copy nhận diện, không phải tuyên bố hiệu năng AI hay hiệu quả kinh doanh đã kiểm chứng).
   - Bộ SVG nền trong suốt (`logo-mark.svg`, `logo-mark-dark.svg`, `logo-mark-mono.svg`, `logo-lockup.svg`), PNG 512×512 & 180×180, app icon `icon.svg` (hỗ trợ `prefers-color-scheme: dark`) & `apple-icon.png`, component dùng chung [brand-logo.tsx](../../../apps/web/src/components/brand/brand-logo.tsx) và bảng trình diễn [docs/brand/brand-sheet.html](../../brand/brand-sheet.html).
2. **Chuẩn hóa hệ thống thiết kế *Retail Signal* (`DESIGN.md` → Tailwind v4):**
   - Tạo root [DESIGN.md](../../../DESIGN.md) theo cấu trúc YAML tokens + prose của `google-labs-code/design.md` (commit `db977b3c1d1f309269f43d5d17ae828d54bd6ae3`, Apache-2.0), lint bằng `@google/design.md@0.4.0` (`0` errors, `5` warnings `orphaned-tokens` ở `*border*`), export sang CSS Tailwind v4 [design-tokens.generated.css](../../../apps/web/src/styles/design-tokens.generated.css) và kiểm tra `19/19` cặp màu đạt WCAG AA (`ALL_AA_PASS: True`, tỷ lệ từ `4.95:1` đến `15.99:1`).
   - Đồng bộ [docs/DESIGN_SYSTEM.md](../../DESIGN_SYSTEM.md), tạo [docs/BRAND_GUIDELINES.md](../../BRAND_GUIDELINES.md) và cập nhật [AGENTS.md](../../../AGENTS.md) cùng [apps/web/AGENTS.md](../../../apps/web/AGENTS.md).
3. **Tạo trang công khai `/login` và tách ranh giới Layout Server Component:**
   - Redirect `/` → `/login`; rút `<AppShell>` ra khỏi root [layout.tsx](../../../apps/web/src/app/layout.tsx) thông qua Server Component dùng chung [app-section-layout.tsx](../../../apps/web/src/components/layout/app-section-layout.tsx) cho 8 route ứng dụng mà giữ nguyên 100% URL hiện hữu.
   - Trang `/login` chia 2 vùng cân đối trên desktop (panel thương hiệu Navy `#102A43` + minh họa vector Retail Signal Flow + thẻ truy cập sáng), ưu tiên CTA **“Mở không gian phân tích”** (`/dashboard`) và đặt form email/mật khẩu ở trạng thái `disabled` kèm thông báo trung thực *“Đăng nhập tài khoản chưa khả dụng.”* (không giả đăng nhập/token/session).
4. **Thiết kế lại App Shell, `/dashboard` và đồng bộ toàn màn hình theo Revision 2:**
   - Sidebar Navy `#102A43` rộng `260px` phân 3 nhóm điều hướng, Mobile Drawer hỗ trợ focus-trap/`Escape`/trả focus, header gọn sạch, mở rộng vùng nội dung tới `max-w-[1560px]`.
   - `/dashboard`: Hero KPI card nền Navy (`Tổng doanh thu`), các KPI đồng hành nền trắng viền nhấn vai trò dữ liệu, biểu đồ Cobalt `#2457D6` (`h-[380px]`, `isAnimationActive={false}`) và bảng Top 5 sản phẩm có thanh tỷ trọng tính từ dữ liệu API thật, dùng `items-start` tránh khoảng trắng dư.
   - Đồng bộ theme & trạng thái Loading/Empty/Error trên `/analytics`, `/data-quality`, `/forecasting`, `/assistant`, `/decisions` (giữ nguyên 100% logic/rule/contract `DS-06`), `/sales`, `/settings`.
   - Áp dụng **Revision 2 (`AGENTS.md` §6.2):** loại bỏ toàn bộ chữ/badge/tooltip/aria-label/title/footer nói `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `Phase 01`, hoặc đường dẫn CSV mẫu ở lớp hiển thị UI & thông báo công khai Backend, đồng thời bảo toàn nguyên vẹn `data_mode: "DEMO_SYNTHETIC_DATA"`, `data_classification`, `is_demo: true` trong API JSON, manifest, lineage và tests nội bộ.

---

## 2. Quyết Định Nhận Diện & Thiết Kế Chính

- **Concept *Retail Signal*:** Executive Analytics Dashboard nền sáng (`#F4F7FB` canvas / `#FFFFFF` surface / `#DCE5EF` border) neo bằng Navy `#102A43`, hành động chính & doanh thu dùng Cobalt `#2457D6`, chỉ số đối ứng & dự báo tương lai dùng Teal `#0F766E`, điểm nhấn Amber `#F59E0B` (`#92400E` trên `#FFFBEB` cho cảnh báo) dùng tiết chế.
- **Typography:** `Be Vietnam Pro` (`tabular-nums` cho toàn bộ số tiền/số lượng/tỷ lệ/ngày) kết hợp `JetBrains Mono` cho mã SKU/checksum/API.
- **Kiến trúc Layout:** Dùng `AppSectionLayout` trên từng phân hệ thay route group `(app)` để giữ nguyên route tree tương thích `.next/types/validator.ts` khi server preview và server `:3000` cùng tồn tại trên workspace.
- **Khắc phục xung đột Tailwind v4:** Đặt tên spacing tokens trong `DESIGN.md` là `space-1`..`space-8` (thay `xs/sm/md/lg/xl`) để không ghi đè `max-w-sm`/`max-w-md`/`max-w-xl` của Tailwind v4.

---

## 3. Danh Sách Tệp Đã Tạo Mới / Chỉnh Sửa / Xóa

### 3.1. Tạo mới
- **Nhận diện & Tài liệu thiết kế:** `DESIGN.md`, `docs/BRAND_GUIDELINES.md`, `docs/brand/brand-sheet.html`
- **Assets tĩnh (`apps/web/public/brand/`):** `logo-mark.svg`, `logo-mark-dark.svg`, `logo-mark-mono.svg`, `logo-lockup.svg`, `logo-mark-512.png`, `apple-icon-180.png`
- **Favicon / App Icon (`apps/web/src/app/`):** `icon.svg`, `apple-icon.png`
- **Auth & Layout (`apps/web/src/`):** `app/login/page.tsx`, `components/auth/login-view.tsx`, `components/auth/login-illustration.tsx`, `components/brand/brand-logo.tsx`, `components/layout/app-section-layout.tsx`, và 8 tệp `layout.tsx` tại `app/{analytics,assistant,dashboard,data-quality,decisions,forecasting,sales,settings}/layout.tsx`
- **Generated CSS Tokens:** `apps/web/src/styles/design-tokens.generated.css`
- **Tests, Tiến độ & Bằng chứng:** `apps/web/tests/e2e/brand-ui-07.playwright.txt`, `docs/orchestration/progress/BRAND-UI-07.md`, `docs/orchestration/handovers/BRAND-UI-07.md`, `docs/orchestration/evidence/BRAND_UI_07_{START_SNAPSHOT,SOURCE_SNAPSHOT,ASSETS_MANIFEST,DESIGNMD_LINT,CONTRAST_REPORT,RESULTS}.json`, và ảnh tại `docs/orchestration/evidence/brand_ui_07/{before,round1,after}/` + `brand-sheet-preview.png`

### 3.2. Xóa (Tài nguyên khởi tạo mặc định Next.js không còn dùng)
- `apps/web/src/app/favicon.ico`, `apps/web/public/{file,globe,next,vercel,window}.svg`

### 3.3. Chỉnh sửa
- **Quy tắc & Docs dự án:** `AGENTS.md`, `apps/web/AGENTS.md`, `README.md`, `docs/DESIGN_SYSTEM.md`, `docs/REPOSITORY_STRUCTURE.md`, `docs/PROJECT_STATUS.md`
- **Cấu hình ignore/lint:** `.gitignore`, `apps/web/eslint.config.mjs` (bỏ qua `.next-*/**` cho bản build preview)
- **Web App (`apps/web/src/`):**
  - `app/{layout,globals,page,sales/page,settings/page}.{ts,tsx,css}`
  - `components/ui/{badge,button,card,skeleton}.tsx`
  - `components/layout/{app-shell,api-status-badge,nav-items}.{ts,tsx}`
  - `components/dashboard/{dashboard-view,kpi-card,placeholder-module,revenue-trend-chart,top-products-table}.tsx`
  - `components/analytics/analytics-view.tsx`, `components/quality/data-quality-view.tsx`, `components/forecasting/{forecast-helpers.ts,forecasting-view.tsx}`, `components/assistant/{assistant-helpers.ts,assistant-view.tsx}`, `components/decisions/{decision-helpers.ts,decisions-view.tsx}`
- **Web Tests:** `apps/web/tests/unit/{assistant-helpers,decision-helpers,forecast-helpers}.test.mjs`, `apps/web/tests/e2e/{ai-assistant,dashboard-currency,decision-support,forecasting-ui}.playwright.txt`
- **Backend Public Wording & Tests (`services/api/`):** `app/ai/guardrails/validator.py`, `app/ai/prompts/retail_assistant.py`, `app/core/errors.py`, `app/modules/analytics/service.py`, `tests/test_phase03_mvp.py`, `tests/ai/test_ai_insights.py` (không đổi API schema, công thức KPI/ML/Rule DS-06, hay giá trị `data_mode`/`data_classification`/`is_demo`)

---

## 4. Lệnh & Kết Quả Kiểm Thử Sau Lần Sửa Cuối Cùng

| Kiểm tra | Lệnh thực thi | Kết quả | Chi tiết quan sát thực tế |
|---|---|---|---|
| `DESIGN.md` Lint | `npx.cmd --yes --package="@google/design.md@0.4.0" designmd lint DESIGN.md --format json` | **PASS** (exit `0`) | `0` errors, `5` warnings (`orphaned-tokens` ở 5 `*border*` do schema `0.4.0`), `33` colors, `19` components (`BRAND_UI_07_DESIGNMD_LINT.json`) |
| Export Tokens | `npx.cmd --yes --package="@google/design.md@0.4.0" designmd export DESIGN.md --format css-tailwind` | **PASS** (exit `0`) | Sinh 84 dòng `@theme` chuẩn Tailwind v4 vào `apps/web/src/styles/design-tokens.generated.css` |
| WCAG AA Contrast | Script Python kiểm tra tỷ lệ tương phản | **PASS** | `all_required_aa_pairs_pass: true`, `19/19` cặp đạt (`4.95:1`–`15.99:1` text; `8.77:1` logo beacon trên navy) |
| Full Suite (`check.ps1`) | `$env:NEXT_DIST_DIR='.next-ui07-preview'; $env:NEXT_PUBLIC_API_BASE_URL='http://127.0.0.1:8001'; .\scripts\check.ps1` | **PASS** (exit `0`) | `[1/5]` `103 passed, 0 failed, 0 skipped, 2 warnings` (`pytest` `16.66s`); `[2/5]` `17 passed, 0 failed` (`node --test`); `[3/5]` `lint` `0`; `[4/5]` `typecheck` `0`; `[5/5]` `next build` `14/14` static pages |
| Post-restore Typecheck | Khôi phục `apps/web/tsconfig.json` & chạy `npm.cmd run typecheck` | **PASS** (exit `0`) | `apps/web/tsconfig.json` sạch khỏi `.next-ui07-preview`, `tsc --noEmit` exit `0` |
| E2E `brand-ui-07` | `playwright-cli.cmd -s=ui07 run-code --filename=apps/web/tests/e2e/brand-ui-07.playwright.txt` | **PASS** (exit `0`) | **`88/88` checks**, `0` pageErrors (assets 200, `/` → `/login`, auth disabled thật, `0` leak Revision 2 trên 9 routes, 1920/1440/768/375 & zoom 200%, drawer focus-trap/Escape, provenance JSON giữ nguyên) |
| E2E `dashboard-currency` | `playwright-cli.cmd -s=ui07 run-code --filename=apps/web/tests/e2e/dashboard-currency.playwright.txt` | **PASS** (exit `0`) | **`15/15` checks**, `0` pageErrors |
| E2E `decision-support` | `playwright-cli.cmd -s=ui07 run-code --filename=apps/web/tests/e2e/decision-support.playwright.txt` | **PASS** (exit `0`) | **`32/32` checks**, `0` pageErrors |
| E2E `ai-assistant` | `playwright-cli.cmd -s=ui07 run-code --filename=apps/web/tests/e2e/ai-assistant.playwright.txt` | **PASS** (exit `0`) | **`33/33` checks**, `0` pageErrors (`2` intentional network fault checks đã clean) |
| E2E `forecasting-ui` | `playwright-cli.cmd -s=ui07 run-code --filename=apps/web/tests/e2e/forecasting-ui.playwright.txt` | **PASS** (exit `0`) | **`26/26` checks**, `0` pageErrors (`MOCK_FOR_TEST_ONLY` giả lập trạng thái `target-aware-h7-v1` khi server giữ artifact `legacy` trên đĩa) |
| Bảo toàn dữ liệu `data/` | Đối chiếu SHA-256 `BRAND_UI_07_START_SNAPSHOT.json` vs `SOURCE_SNAPSHOT` | **PASS** | `26/26` tệp `data/` và `data/models/` khớp SHA-256 100% (`data_diffs: 0`) |

---

## 5. Tóm Tắt Tự Phê Bình Hình Ảnh (Before → Round 1 → Round 2 After)

- **Ảnh Before (`:3000/dashboard` trước sửa):** `docs/orchestration/evidence/brand_ui_07/before/dashboard-{1440,1920,768,375}.png`
  - Nhận xét ban đầu: card kéo `h-full` tạo khoảng trống lớn dưới biểu đồ, `max-w-7xl` thừa lề trên `1920px`, mọi card/sidebar dùng nền trắng thiếu phân cấp, banner/header/footer hiển thị nhiều nhãn `Dữ liệu giả lập (DEMO_SYNTHETIC_DATA)` và icon `Store` mặc định.
- **Ảnh Round 1 (`:3001` vòng kiểm thử đầu):** `docs/orchestration/evidence/brand_ui_07/round1/` (`14` ảnh) + `brand-sheet-preview.png`
  - Phát hiện khi soi trực tiếp ảnh thật:
    1. `--spacing-xs/sm/md/lg/xl` từ `DESIGN.md` ghi đè `max-w-md` (`16px`) / `max-w-xl` (`32px`) làm bó hẹp cột thẻ trên `/login`.
    2. Giá trị KPI Hero `19.126.000 ₫` bị gãy giữa số (`19.126.00` / `0 ₫`) trong lưới 4 cột ở `/analytics` và `/assistant`.
    3. Thẻ ngày `+4..+7` trên `/forecasting` bị ngắt giữa chữ `Ngày` và `+4`.
    4. Biểu đồ `/dashboard` (`340px`) thấp hơn đáng kể so với cột Top 5 và padding bảng ở `375px` còn hơi dày.
- **Ảnh Round 2 (`after/` sau sửa và build lại):** `docs/orchestration/evidence/brand_ui_07/after/` (`14` ảnh: `{login,dashboard}-{1440,1920,768,375}.png` và `{analytics,data-quality,forecasting,assistant,decisions,sales}-1440.png`)
  - Đã kiểm chứng trực tiếp bằng `read_file`: `/login` bố cục 2 cột rộng chuẩn trên desktop và đưa CTA lên trên ở mobile `375px`; `/analytics` và `/assistant` hiển thị trọn `19.126.000 ₫` trên 1 dòng; `/forecasting` 7 ngày đồng đều 100%; `/dashboard` `1440`/`1920`/`375` cân đối, sạch nhãn `demo`/`giả lập` và zero overflow ngang.

---

## 6. Preview Sống & Giới Hạn / Mục Ngoài Phạm Vi

- **Stack preview đang chạy cô lập (chỉ mở để reviewer nghiệm thu):**
  - Web UI Next.js (`task-442`, `.next-ui07-preview`, `127.0.0.1:3001`):
    - Cổng vào: `http://127.0.0.1:3001/login` (`http://127.0.0.1:3001/` redirect `307` → `/login`)
    - Các màn hình: `/dashboard`, `/analytics`, `/data-quality`, `/forecasting`, `/assistant`, `/decisions`, `/sales`, `/settings` (tất cả `200`)
  - Backend API FastAPI (`task-326`, `127.0.0.1:8001`, CORS đã mở cho `:3001`): `http://127.0.0.1:8001/health` (`200`)
  - Brand sheet tĩnh trên đĩa: [docs/brand/brand-sheet.html](../../brand/brand-sheet.html)
  - Server gốc trước đó (`:8000` PID `15336`, `:3000` PID `22064` & `apps/web/.next/`) được giữ nguyên trạng thái hoạt động (`200`), không bị kill hay ghi đè.
- **Hạn chế / Mục chưa triển khai (trung thực theo `AGENTS.md`):**
  - **Authentication / RBAC:** `NOT_IMPLEMENTED` — form tài khoản trên `/login` ở trạng thái `disabled` với giải thích rõ ràng, không tạo session/token/user giả.
  - **PostgreSQL & `/sales`, `/settings` CRUD:** `NOT_IMPLEMENTED`.
  - **Google Gemini Network Calls:** `NOT_RUN` (chưa cấu hình `GEMINI_API_KEY` / `GEMINI_MODEL`, `GEMINI_GENERATION_ENABLED=false`).
  - **Active Model trong `data/models/`:** Vẫn giữ nguyên `model_ridge_20261121_183627` (`legacy`, không `target-aware-h7-v1`) theo đúng ràng buộc không sửa `data/`.

---

## 7. Bước Tiếp Theo Đề Xuất

1. Người dùng và Codex xem trước giao diện sống tại `http://127.0.0.1:3001/login` → `/dashboard` và đối chiếu ảnh Before/After trong `docs/orchestration/evidence/brand_ui_07/`.
2. Kiểm tra [BRAND_UI_07_RESULTS.json](../evidence/BRAND_UI_07_RESULTS.json) và quyết định phê duyệt (`USER_APPROVED`) hoặc yêu cầu chỉnh sửa thêm trước khi tạo commit đầu tiên cho nhánh `main` (lưu ý `tmp/ui07-*.log` hay cache `tmp/` không nằm trong git commit).
