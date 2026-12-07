# Tiến độ OVERVIEW-55 — Nâng AppShell và Tổng quan theo ảnh (Wave A)

- **Task:** `OVERVIEW-55` (Prompt 02/45, Đợt A — v4)
- **Ngày thực hiện:** `2026-11-24` (Asia/Saigon)
- **Trạng thái hiện tại:** **`READY_FOR_REVIEW`** (hoàn thành `M0`–`M6`, chưa tự `USER_APPROVED` hay `commit`/`push`)

---

## M0 — Kiểm tra điều kiện tiên quyết, Design System & Baseline (`DONE`)

- Xác minh `BASE-40` đã `READY_FOR_REVIEW` qua source (`schemas.py`, `repository.py`, `test_lakehouse_operational_status.py`), handover `handovers/BASE-40.md` và kết quả `check.ps1` (`211 pytest`, `44 Web unit`).
- Đọc `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`, `apps/web/AGENTS.md`, skills `retail-frontend-design` / `retail-dashboard-builder`, ảnh tham chiếu `docs/orchestration/evidence/dashboard_reference_20261124/user-dashboard-reference.png` và `DASHBOARD_OVERVIEW_SPEC_V4.md`.
- Xác nhận stack đang chạy read-only tại `:8000` & `:3000` với `student_retail_v2_1` (`41.136` đơn / `4.618.756.400 VND`).

## M1 — Thiết kế bố cục Wave A (`D01–D12`, `D16`) & Ranh giới quyền/scope (`DONE`)

- **AppShell (`app-shell.tsx`):** Sidebar Navy (`#102A43`), thu gọn/mở rộng desktop (`260px` ↔ `76px`), mobile drawer focus-trap, Header gọn gồm tiêu đề trang, trạng thái Trợ lý AI thực (chỉ hiển thị khi có `assistant:use`), `ApiStatusBadge` và thông tin tài khoản liên kết `/settings` (không chuông thông báo giả).
- **Dashboard `/dashboard` (`D01–D12`, `D16`):** Tái sử dụng `/api/v1/` hiện có qua Same-Origin BFF, truyền cờ quyền từ `getServerAuthState()` trong `app/dashboard/page.tsx`:
  - Core Analytics (`analytics:view`): Doanh thu (Hero Navy), Số đơn hàng, Số lượng đã bán, Giá trị đơn TB (từ Backend `average_order_value`), chuỗi xu hướng, Top 5 sản phẩm, Phân bổ theo danh mục (Donut).
  - Forecast (`forecasting:view`): Sai số dự báo (`WAPE` kỳ đánh giá, không `100-WAPE`), ghép đường dự báo 7 ngày + khoảng `80%` chỉ khi xem số đo `Doanh thu`, không lọc danh mục và forecast đồng bộ nguồn (`Dự báo 7 ngày`).
  - Decisions (`decisions:view`): `Việc cần ưu tiên` dùng nhãn ưu tiên tất định (`Ưu tiên cao` / `Cần xem xét` / `Theo dõi`), không `%` giả.
  - Quality (`data_quality:view`): `Chất lượng dữ liệu` ẩn hoàn toàn với `viewer`.
- Loại bỏ các khối chưa sẵn sàng (`D09` chi nhánh, `D13` chuông cảnh báo, `D04` tăng trưởng so kỳ).

## M2 — Triển khai giao diện Wave A & Helpers (`DONE`)

- Tạo `apps/web/src/components/dashboard/dashboard-helpers.ts`, `category-breakdown-card.tsx`, `dashboard-side-widgets.tsx` và unit test `apps/web/tests/unit/dashboard-helpers.test.mjs`.
- Nâng cấp `apps/web/src/components/layout/app-shell.tsx`, `kpi-card.tsx`, `revenue-trend-chart.tsx`, `top-products-table.tsx`, `dashboard-view.tsx`, `apps/web/src/app/dashboard/page.tsx`.
- Bổ sung các file mới vào `apps/web/tests/unit/plain-language.test.mjs` và `apps/web/package.json`.

## M3 — Kiểm tra tĩnh & Suite toàn dự án sau lần sửa cuối (`DONE`)

- Tinh chỉnh khoảng cách sidebar ở chiều cao `800px`, cân đối lưới KPI (`3+2` ở `1280/1440`, `5-across` ở `2xl`/`1920`), cân đối 2 hàng card dưới và thu gọn padding `TopProductsTable` để hiển thị trọn vẹn cột doanh thu trên `1280x800`.
- Chạy lại `.\scripts\check.ps1 -EnvFile .env.auth.local`: **211 pytest passed (`91,90s`, `0` skipped)**, **48/48 Web unit tests**, **ESLint `0`**, **TypeScript `0`**, **`next build` `18/18` routes**.

## M4 — Kiểm thử trình duyệt thật đa viewport, tương tác, RBAC & cô lập lỗi (`DONE`)

- Khởi tạo môi trường kiểm thử cô lập trên schema PostgreSQL tạm (`auth_test_*` thuộc `retail_decision_ai_test`) + `:18055`/`:13055`, chạy `playwright-cli` kiểm tra:
  - `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `zoom 200% (640×480)`: **`overflowX: false`** và **`hasBannedText: false`** trên 6/6 viewport; `0` lỗi console/page/HTTP 5xx ngoài dự kiến.
  - Tương tác thật: thu gọn sidebar, chuyển `Doanh thu | Đơn hàng | Sản lượng`, chuyển `Toàn bộ kỳ | 90 ngày | 30 ngày | 7 ngày`, lọc theo danh mục (`Bánh kẹo`) -> ẩn dự báo (`Không áp dụng`) -> `Bỏ lọc` khôi phục `12,04%`, nút `Tải lại`, xuất CSV (`bao-cao-doanh-thu-theo-ngay-20261124.csv`).
  - Cô lập lỗi widget (`503` trên `/api/v1/forecast/status`): khối KPI/biểu đồ doanh thu giữ nguyên `4.618.756.400 ₫` khi card dự báo báo lỗi + nút `Thử lại`.
  - RBAC `viewer`: ẩn card `Chất lượng dữ liệu` & badge `Trợ lý AI`, `0` request `403`.
  - Lưu **11 ảnh thật** + báo cáo JSON tại `docs/orchestration/evidence/overview_55/` và đọc kiểm trực quan bằng `read_file`.

## M5 — Bảo toàn Baseline & Runtime `:3000/:8000` (`DONE`)

- Kiểm tra lại `http://127.0.0.1:8000/health` (`200`) và `http://127.0.0.1:3000/login` (`200`), dọn sạch `.playwright-cli/`, tiến trình tạm và schema tạm.
- Đối chiếu read-only `retail_decision_ai`: Alembic `20261123_0006`, `1` user `admin`, Gold manifests (`5065d5d6...` / `671f2687...`), model pointers (`6ccea152...` / `bc315e74...`) khớp 100% với baseline `BASE-40`.

## M6 — Bàn giao (`DONE`)

- Hoàn thành `progress/OVERVIEW-55.md`, `handovers/OVERVIEW-55.md`, `evidence/OVERVIEW-55_RESULTS.json`, cập nhật `PROJECT_STATUS.md`, `TASK_BOARD.md`, `PROGRESS_SUMMARY.md`, `PROMPT_CATALOG_V4.md` và `PROMPT_BACKLOG_V4.json`.
