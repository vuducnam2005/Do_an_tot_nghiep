# Tiến độ AI-UI-13 — Thiết kế lại Trợ lý phân tích, xoá chú thích kỹ thuật

> Trạng thái hiện tại: **M6 Hoàn tất — `READY_FOR_REVIEW`**
> Ngày: `2026-11-23` (Asia/Saigon)

---

## M0 — Đọc source, ảnh và baseline (Hoàn tất)

### Đã làm
1. Đọc toàn bộ đặc tả `docs/orchestration/prompts/AI-UI-13-assistant-redesign-no-annotations.md`, `AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` và các skills `retail-frontend-design`, `retail-quality-assurance`.
2. Kiểm tra `git status --short` và các cổng runtime hiện có (`3000`, `8000`, `5433`, `20128` đang chạy).
3. Rà soát toàn bộ mã nguồn `apps/web/src/` bằng tìm kiếm từ khoá kỹ thuật (310 dòng kết quả trên toàn bộ `apps/web/src`), đọc chi tiết `assistant-view.tsx`, `assistant-helpers.ts`, `app-shell.tsx`, `api-status-badge.tsx`, `nav-items.ts`, `settings/page.tsx`, `placeholder-module.tsx`, `dashboard-view.tsx`, `analytics-view.tsx`, `data-quality-view.tsx`, `decisions-view.tsx`, `decision-helpers.ts`, `forecasting-view.tsx`, `login-view.tsx`, `change-password-view.tsx`, `auth-service-unavailable.tsx`, và toàn bộ phân hệ `sales/`.
4. Đối chiếu ảnh baseline tại `docs/orchestration/evidence/ai_12/01_assistant_ready_1440.png` — không sửa Backend hay dữ liệu.

### Files
- `docs/orchestration/progress/AI-UI-13.md` (cập nhật M0).

### Commands + cwd + exit
- `git status --short`, `Get-NetTCPConnection`, `Select-String` quét `apps/web/src` (`D:\luufilecode\DoAnTotNghiep`, exit `0`).

### Blocker
- Không có.

### Next
- **M1:** Lập bản đồ toàn bộ chú thích kỹ thuật và từ bị cấm trong UI để chuẩn hoá copy tiếng Việt tự nhiên.

---

## M1 — Lập bản đồ chú thích cần xoá (Đang triển khai)

### Bản đồ chú thích kỹ thuật cần xoá / thay thế ở UI
1. **Trang `/assistant` (`assistant-view.tsx`, `assistant-helpers.ts`, `nav-items.ts`, `app/assistant/page.tsx`):**
   - Xoá hoàn toàn thẻ giới thiệu `(Grounded AI)`, `Backend Python/DuckDB`, đoạn giải thích dài và hộp `Minh bạch dữ liệu gửi đi` (`Google Gemini`, `khóa API`, `công tắc`, `Backend`).
   - Xoá hoàn toàn thẻ `Trạng thái dịch vụ Google Gemini`, `GET /api/v1/ai/status`, 4 thẻ kỹ thuật (`Khóa & Model Backend`, `Kết nối SDK / Gateway`, `Công tắc sinh diễn giải`, `Khả năng gửi câu hỏi`), và dòng `Endpoint: .../api/v1/ai/status`. Thay bằng một status chip gọn ở góc phải header: `Sẵn sàng` / `Đang xử lý` / `Tạm thời chưa sẵn sàng`.
   - Xoá `Analytics API`, `Gold Parquet (DuckDB)`, `Xem trước số liệu Backend...`, `Dữ liệu đầu vào từ Analytics API`, `Căn cứ số liệu từ Backend`, `Số liệu Backend (Python / DuckDB)`, `UNVERIFIED_LLM_OUTPUT`, badge `provider`/`model`, `errorCode` badge, `Hạn mức cục bộ...`, thông báo chờ `Google Gemini diễn giải`.
   - Không hiển thị raw `aiStatus.message` hoặc raw `error.message` có chứa từ kỹ thuật từ Backend ra UI; map sang copy nghiệp vụ sạch bằng tiếng Việt.
2. **Khung ứng dụng & Điều hướng (`app-shell.tsx`, `api-status-badge.tsx`, `nav-items.ts`):**
   - `app-shell.tsx`: bỏ `/api/v1` ở footer sidebar, bỏ `Backend/PostgreSQL` trong thông báo lỗi đăng xuất.
   - `api-status-badge.tsx`: bỏ chữ `API` trong badge trạng thái (`Đang kiểm tra kết nối...`, `Hệ thống trực tuyến`, `Mất kết nối hệ thống`).
   - `nav-items.ts`: sửa `Trợ lý phân tích AI` → `Trợ lý phân tích`, bỏ `Backend`, `Google Gemini`, `Lakehouse`, `Bronze`, `Silver`, `Gold` trong `pageTitle`/`description`.
3. **Các phân hệ khác (`M4` audit toàn UI):**
   - `/login`, `/change-password`, `auth-service-unavailable`: bỏ `PostgreSQL`, `Backend`, `FastAPI`, `Argon2id`, `Bronze → Silver → Gold`, `errorCode` badge kỹ thuật.
   - `/dashboard`, `/analytics`: bỏ `Backend API`, `FastAPI`, `Gold Parquet (DuckDB)`, `Gold/Silver`, dòng `Endpoint: ...`, `/health`, raw `errorCode` badge.
   - `/data-quality`: bỏ `Medallion Lakehouse`, `Backend API`, `services/api`, `Bronze / Silver / Gold`, `PostgreSQL`, `Apache Parquet`, `Silver`, `Quality Gate`, mã lỗi raw, đường dẫn nội bộ.
   - `/forecasting`: bỏ `Backend AI Forecasting`, `LEGACY`, `target-aware-h7-v1`, raw status badge kỹ thuật.
   - `/decisions`: bỏ `Backend API`, `Tầng Gold Parquet`, `GOLD`.
   - `/sales`: bỏ `PostgreSQL & Lakehouse`, `PostgreSQL`, `Gold`, `Backend` trong các tiêu đề/mô tả/cột bảng.
   - `/settings` & `placeholder-module.tsx`: bỏ `Backend`, `Authentication / RBAC`, `PostgreSQL`.
4. **Metadata kỹ thuật được giữ nguyên:**
   - Giữ nguyên `apps/web/src/types/*.ts`, `apps/web/src/lib/api/client.ts` (API paths & provenance types), `apps/web/src/lib/auth/*`, toàn bộ Backend `services/api/`, tests và tài liệu kiến trúc.


---

## M2 & M3 — Thiết kế lại layout `/assistant` và kết nối hành vi thật (Hoàn tất)

### Đã làm
1. **Thiết kế lại hoàn toàn `apps/web/src/components/assistant/assistant-view.tsx` theo Retail Signal (`DESIGN.md`):**
   - Header gọn gồm subtitle `"Hỏi về doanh thu, đơn hàng và sản phẩm trong kỳ phân tích."` và một status chip nhỏ ở góc phải (`Sẵn sàng` / `Đang xử lý` / `Tạm thời chưa sẵn sàng` + nút `Thử lại` khi chưa sẵn sàng hoặc lỗi).
   - Xoá toàn bộ các card kỹ thuật thừa (`Grounded AI`, `Minh bạch dữ liệu gửi đi`, `Trạng thái dịch vụ Google Gemini`, 4 card trạng thái SDK/Gateway/API key/Công tắc, `Xem trước số liệu Backend...`, `Căn cứ số liệu từ Backend`, `Gold Parquet (DuckDB)`, `UNVERIFIED_LLM_OUTPUT`, `provider`/`model` badges, raw `errorCode` badges).
   - Bố cục desktop hai cột cân đối (`lg:col-span-4` ~34% cho `Phạm vi phân tích` gồm kỳ hiện có, `Từ ngày`, `Đến ngày`, `Danh mục`, tóm tắt ngắn doanh thu/đơn hàng kỳ chọn và nút `Đặt lại`; `lg:col-span-8` ~66% cho `Đặt câu hỏi` với textarea lớn rỗng mặc định, bộ đếm ký tự `0/500`, chip `Gợi ý câu hỏi` điền câu hỏi không tự gửi, nút `Xoá câu hỏi` và CTA cobalt `Gửi câu hỏi`).
   - Bố cục mobile 1 cột theo thứ tự tiêu đề → trạng thái → phạm vi (có thể thu gọn/mở rộng, hiển thị tóm tắt kỳ đang chọn) → đặt câu hỏi (chip cuộn ngang hỗ trợ bàn phím, nút gửi full-width) → kết quả.
   - Card `Kết quả phân tích` hiển thị icon trợ lý, câu trả lời dạng text thuần an toàn (`whitespace-pre-wrap break-words`), hàng 4 chỉ số compact (`Doanh thu`, `Đơn hàng`, `Sản lượng`, `Giá trị đơn TB`), `Cập nhật lúc` và dòng ngắn `Kết quả AI mang tính tham khảo.`
2. **Kết nối hành vi thật & chuẩn hoá copy (`assistant-helpers.ts`, `nav-items.ts`, `app/assistant/page.tsx`, `app-shell.tsx`, `api-status-badge.tsx`):**
   - Giữ nguyên gọi thật `GET /api/v1/ai/status`, `GET /api/v1/analytics/overview`, `POST /api/v1/ai/insights`.
   - Giữ nguyên textarea rỗng ban đầu, không tự gửi khi mount/đổi filter/chọn chip, huỷ request cũ và xoá kết quả cũ khi đổi filter, guard chống double-submit và scope rỗng, loading skeleton, empty state, error/timeout/rate-limit với copy nghiệp vụ sạch và nút `Thử lại`.
   - Bỏ `/api/v1` ở footer sidebar `AppShell`, bỏ chữ `API` ở `ApiStatusBadge`, bỏ `Backend`/`Google Gemini`/`Lakehouse`/`Bronze`/`Silver`/`Gold` ở `nav-items.ts`.

### Files
- `apps/web/src/components/assistant/assistant-helpers.ts` (sửa).
- `apps/web/src/components/assistant/assistant-view.tsx` (thiết kế lại).
- `apps/web/src/app/assistant/page.tsx` (sửa metadata title).
- `apps/web/src/components/layout/nav-items.ts` (sửa copy `/assistant` & `/data-quality`).
- `apps/web/src/components/layout/app-shell.tsx` (xoá `/api/v1` ở footer và `Backend/PostgreSQL` ở lỗi logout).
- `apps/web/src/components/layout/api-status-badge.tsx` (đổi nhãn trạng thái không dùng `API`).
- `docs/orchestration/progress/AI-UI-13.md` (cập nhật M2 & M3).

### Blocker
- Không có.

### Next
- **M4:** Audit toàn bộ UI các phân hệ còn lại (`/login`, `/change-password`, `/dashboard`, `/analytics`, `/data-quality`, `/forecasting`, `/decisions`, `/sales`, `/settings`) để xoá sạch mọi chú thích kỹ thuật và từ bị cấm, đồng bộ unit/E2E tests.


---

## M4 — Audit toàn bộ UI và đồng bộ kiểm thử (Hoàn tất)

### Đã làm
1. **Rà soát và làm sạch toàn bộ user-facing copy trên tất cả phân hệ Web:**
   - `/settings` (`apps/web/src/app/settings/page.tsx`) & `placeholder-module.tsx`: xoá `Backend`, `Authentication / RBAC`, `PostgreSQL`.
   - `/login` & `/change-password` & `auth-service-unavailable.tsx`: xoá `PostgreSQL`, `Backend`, `FastAPI`, `Argon2id`, `Bronze → Silver → Gold`, `API`, `fail-closed`, badge `errorCode`.
   - `/dashboard` (`dashboard-view.tsx`) & `/analytics` (`analytics-view.tsx`): xoá `Backend API`, `FastAPI`, `Gold Parquet (DuckDB)`, `Gold/Silver`, `Endpoint: ...`, `/health`, badge `errorCode`.
   - `/data-quality` (`data-quality-view.tsx`): xoá `Medallion Lakehouse`, `Backend API`, `services/api`, `Bronze / Silver / Gold`, `PostgreSQL`, `Apache Parquet`, `Silver`, `Quality Gate`, `Gold Run`, `parquet_relpath`, badge `errorCode`.
   - `/decisions` (`decisions-view.tsx`, `decision-helpers.ts`): xoá `Backend API`, `Tầng Gold Parquet`, `Gold`.
   - `/forecasting` (`forecasting-view.tsx`): xoá `Backend AI Forecasting`, `NOT_TRAINED`, `LEGACY`, `target-aware-h7-v1`, `Artifact/cache`, `CLI`, `RELEASED`, raw `data_readiness`.
   - `/sales` (`sales-view.tsx`, `sales-orders-panel.tsx`, `sales-import-wizard.tsx`, `sales-import-history-panel.tsx`, `order-detail-drawer.tsx`) & `lib/api/client.ts`: xoá `PostgreSQL`, `Lakehouse`, `Gold`, `Backend`, `gold_run_id` trên UI.
2. **Kiểm toán chuỗi cấm bằng `Select-String` trên `apps/web/src/components/` và `apps/web/src/app/` (trừ `route.ts`):** 0 chuỗi kỹ thuật/từ cấm còn sót lại trong phần render UI (chỉ còn tên biến/kiểu/enum nội bộ TypeScript).
3. **Cập nhật & bổ sung kiểm thử:**
   - `apps/web/tests/unit/assistant-helpers.test.mjs`: cập nhật test cho status/error copy mới và bổ sung kiểm tra regex cấm từ kỹ thuật + kiểm tra textarea rỗng mặc định.
   - `apps/web/tests/unit/decision-helpers.test.mjs`: đồng bộ tiêu đề lỗi sạch từ `decision-helpers.ts`.
   - `apps/web/tests/e2e/ai-assistant.playwright.txt` & tạo mới `apps/web/tests/e2e/ai-ui-13-live.playwright.txt`: kiểm tra 3 viewport (`1440×900`, `768×1024`, `375×812`), accessibility tree, body, ARIA/title/placeholder, live AI call, filter cancellation và audit toàn bộ sibling routes.

### Files
- `apps/web/src/app/settings/page.tsx` (sửa).
- `apps/web/src/components/dashboard/{dashboard-view,placeholder-module}.tsx` (sửa).
- `apps/web/src/components/auth/{login-view,change-password-view,auth-service-unavailable}.tsx` (sửa).
- `apps/web/src/components/analytics/analytics-view.tsx` (sửa).
- `apps/web/src/components/quality/data-quality-view.tsx` (sửa).
- `apps/web/src/components/decisions/{decisions-view,decision-helpers}.ts` (sửa).
- `apps/web/src/components/forecasting/forecasting-view.tsx` (sửa).
- `apps/web/src/components/sales/{sales-view,sales-orders-panel,sales-import-wizard,sales-import-history-panel,order-detail-drawer}.tsx` (sửa).
- `apps/web/src/lib/api/client.ts` (sửa fallback message sạch kỹ thuật).
- `apps/web/tests/unit/{assistant-helpers,decision-helpers}.test.mjs` (sửa).
- `apps/web/tests/e2e/ai-assistant.playwright.txt` (sửa), `apps/web/tests/e2e/ai-ui-13-live.playwright.txt` (tạo mới).
- `docs/orchestration/progress/AI-UI-13.md` (cập nhật M4).

### Blocker
- Không có.

### Next
- **M5:** Dừng tiến trình Next.js `:3000` giữ khoá `.next`, chạy full gate `.\scripts\check.ps1 -EnvFile .env.auth.local`, khởi chạy lại Next.js `:3000`, chạy Playwright thật (`ai-ui-13-live.playwright.txt`) & regression (`ai-assistant.playwright.txt`), kiểm tra ảnh 3 viewport bằng mắt.


---

## M5 — Kiểm thử và Visual QA (Hoàn tất)

### Đã làm
1. Dừng tiến trình Next.js `:3000` cũ, chạy full gate `.\scripts\check.ps1 -EnvFile .env.auth.local`, khởi chạy lại Next.js production server (`next start --hostname 127.0.0.1 --port 3000`).
2. Chạy kịch bản Playwright thật `apps/web/tests/e2e/ai-ui-13-live.playwright.txt` trên Web `:3000` + FastAPI `:8000` + PostgreSQL `:5433` + Gateway thật `:20128` với tài khoản tạm `ai13_e2e_*`:
   - Phát hiện thêm chuỗi `"Gold"` trả về từ dữ liệu `/data-quality` (`publish Gold`, `gold_...`, `silver_...`, `daily_revenue`), đã bổ sung formatter hiển thị sạch trong `data-quality-view.tsx` và chạy lại `.\scripts\check.ps1 -EnvFile .env.auth.local` đạt 100%.
   - Xác minh **71/71 checks PASS** trên `/login`, `/assistant` (`1440×900`, `768×1024`, `375×812`, ready & live result), `/dashboard`, `/analytics`, `/data-quality`, `/forecasting`, `/decisions`, `/sales`, `/settings`: `0` từ kỹ thuật/bị cấm trong body, ARIA/title/placeholder, `document.title`; `0` overflow ngang; textarea rỗng khi mở; chip gợi ý chỉ điền không tự gửi; nút `Xoá câu hỏi`; empty filter khoá gửi; gọi AI thật HTTP `200` (`21.487 ms`); đổi filter huỷ/xoá kết quả cũ ngay lập tức; `0` lỗi console/page/5xx; `0` `localStorage`; cookie `HttpOnly`; logout chuyển về `/login`.
3. Chạy kịch bản kiểm chứng accessibility tree (`locator('body').ariaSnapshot()` trên `/assistant`): `2.655` ký tự YAML, **0** từ kỹ thuật bị cấm (`assistant_aria_snapshot.txt`).
4. Chạy bộ regression lỗi/XSS `apps/web/tests/e2e/ai-assistant.playwright.txt` (`MOCK_FOR_TEST_ONLY`): **19/19 checks PASS** (trạng thái tắt, double-submit guard, XSS render text thuần, 422/429/504/502 sạch raw error code + retry, outage UI sạch).
5. Kiểm tra trực tiếp 5 ảnh chụp màn hình (`01_assistant_ready_1440.png` .. `05_assistant_result_mobile_375.png`): bố cục Retail Signal gọn, thoáng, cân đối 2 cột desktop / 1 cột mobile, không có chú thích kỹ thuật.
6. Dọn sạch tài khoản tạm, phiên trình duyệt và thư mục `.playwright-cli`; xác nhận PostgreSQL chỉ còn `admin` (`sales_orders = 0`) và **26/26** tệp dữ liệu/mô hình phân tích khớp SHA-256 `AI_12_BASELINE.json`.

### Files
- `apps/web/src/components/quality/data-quality-view.tsx` (bổ sung `formatAssumptionForUi`, `formatRunCodeForUi`, `DATASET_DISPLAY_NAMES`).
- `docs/orchestration/evidence/ai_ui_13/01_assistant_ready_1440.png` .. `05_assistant_result_mobile_375.png` (5 ảnh chứng cứ).
- `docs/orchestration/evidence/ai_ui_13/browser_e2e_run.json`, `assistant_aria_snapshot.txt`.
- `docs/orchestration/progress/AI-UI-13.md` (cập nhật M5).

### Commands + cwd + exit
- `.\scripts\check.ps1 -EnvFile .env.auth.local` (`D:\luufilecode\DoAnTotNghiep`, exit `0`).
- `run_ai_ui_13_e2e.py` (`playwright-cli` live + regression, `D:\luufilecode\DoAnTotNghiep`, exit `0`).
- `verify_a11y_and_hashes.py` (`ariaSnapshot` + 26/26 SHA-256 + DB audit, `D:\luufilecode\DoAnTotNghiep`, exit `0`).

### Tests observed
- **Backend `pytest`:** `157 passed, 2 warnings in 47.79s` (0 failed, 0 skipped).
- **Web unit tests:** `31 pass, 0 fail, 0 skipped` (`6` tests `assistant-helpers.test.mjs`, `4` tests `decision-helpers.test.mjs`).
- **Web `lint` / `typecheck` / `build`:** exit `0` (`0` lỗi, `16` routes).
- **Live Browser E2E (`ai-ui-13-live.playwright.txt`):** **71/71 checks PASS** (`1` live AI call, `consoleErrors=0`, `pageErrors=0`, `serverErrors=0`).
- **Accessibility tree (`ariaSnapshot`):** **0** chuỗi cấm.
- **Fault/XSS Regression (`ai-assistant.playwright.txt`, `MOCK_FOR_TEST_ONLY`):** **19/19 checks PASS**.

### Blocker
- Không có.

---

## M6 — Bàn giao (Hoàn tất — `READY_FOR_REVIEW`)

### Đã làm
1. Cập nhật `docs/orchestration/progress/AI-UI-13.md`, lập `docs/orchestration/handovers/AI-UI-13.md` và `docs/orchestration/evidence/AI_UI_13_RESULTS.json`.
2. Đồng bộ trạng thái tại `docs/PROJECT_STATUS.md`, `docs/orchestration/CURRENT_STATE.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`.
3. Không commit, không push, không deploy, không tự gán `USER_APPROVED`.
