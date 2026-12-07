# Handover — QA-46A: Kiểm Thử Toàn Hệ Thống Trên Antigravity, Ưu Tiên Giao Diện (Giai Đoạn 1)

- **Run ID:** `QA46_20261128_1548`
- **Phán quyết Giai đoạn 1:** **`AUDIT_COMPLETE_WITH_FINDINGS`**
- **Trạng thái Giai đoạn 2 (`QA-46B`):** **`NOT_STARTED`** *(dừng đúng ranh giới Giai đoạn 1; chờ người dùng gửi prompt `QA-46B`)*
- **Bảo toàn mã nguồn ứng dụng:** `app_code_sha256 = a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a` (**0 chỉnh sửa mã ứng dụng**)

## 1. Tóm Tắt Thực Thi
- Đã điều khiển trực tiếp trình duyệt tích hợp sẵn của **Antigravity** tại `http://127.0.0.1:3000` (xác thực qua `BROWSER_HOST_FACTS`) mở và kiểm tra **toàn bộ `31 / 31` route (`100%`)**, đọc trực tiếp bằng mắt **`85` ảnh chụp PNG** đã làm sạch bí mật tại `docs/qa/QA-46/QA46_20261128_1548/evidence/`.
- Đã kiểm tra đa khung hình (`1920×1080`, `1440×900`, `1280×800`, `1024×768`, `768×1024`, `375×812`, `720×450`), hover đa điểm trên các biểu đồ Recharts, kiểm thử âm/biên, tải tệp `.xlsx`/`.csv` thật, đối chiếu số liệu độc lập `SQL`/`DuckDB` và kiểm thử cách ly quyền `admin` / `manager` / `viewer` / khách chưa đăng nhập.
- Đã dọn dẹp hoàn toàn dữ liệu/tài khoản QA tạm (`active_admins == ["admin"]`, `41.136` đơn hàng, `4.039` tồn kho nguyên vẹn) và bảo vệ tuyệt đối `9router` tại `http://localhost:20128/`.

## 2. Sổ Lỗi Hợp Nhất (`39` Phát Hiện: `1 P0`, `16 P1`, `18 P2`, `4 P3`)
- Kế thừa đầy đủ `24/24` phát hiện từ `VERIFY-45` qua `origin_issue_refs` và bổ sung **`15` phát hiện mới trực tiếp từ kiểm định giao diện/trình duyệt**:
  - **`QA46-0001` (`P0`):** Chuyển kho/kiểm kê `STOCK-28` chưa kết chuyển bể giá vốn bình quân sang `FINANCE-31`.
  - **`QA46-0002` (`P1`):** Trình nhập CSV `/sales` bỏ lọt công thức `=CMD|' /C calc'!A0` vào dòng hợp lệ.
  - **`QA46-0003` (`P1`, UI CRITICAL):** React StrictMode làm liệt 100% `/analytics` trên khung xương `<AnalyticsSkeleton />`, treo lần mở đầu `/dashboard` & `/sources` desktop, và hủy chuyển kỳ hạn `14N`/`30N` trên `D12`.
  - **`QA46-0004` (`P1`, UI CRITICAL):** Ba trang `/inventory`, `/alerts`, `/knowledge` thiếu `layout.tsx` (`AppSectionLayout`) nên mất hoàn toàn Sidebar + Header khi đã đăng nhập và lộ lỗi khi chưa đăng nhập.
  - **`QA46-0005` (`P1`, UI CRITICAL):** `55` vị trí dùng lớp màu Tailwind v4 không tồn tại (`bg-surface-muted`, `bg-warning`, `bg-danger`, ...) tính ra `rgba(0,0,0,0)` làm vô hình rãnh thanh hạn mức trên `/organization` và nền tab phụ.
  - **`QA46-0006` (`P1`, HIGH):** Vi phạm tương phản WCAG AA (`text-neutral-400` `2.52:1`, series `#F59E0B` `2.15:1` trên `/forecasting` Tab 2).
  - **`QA46-0007` (`P1`, HIGH):** `22/23` modal/drawer thiếu bẫy Tab, `7` hộp thoại bỏ qua phím `Escape`, `5` bảng thiếu điều hướng bàn phím, và `9` ô OIDC/ABAC trên `/settings` Tab 5 không có `<label>`.
  - **`QA46-0008` (`P1`, HIGH):** Lệch số liệu `D08` (bỏ qua `locationId`), `D09` (giữ tổng khi lọc kênh) và `DashboardSnapshotModal` (`Khả dụng: 0` so với `4.039`, `0` bất thường so với `49`).
  - **`QA46-0018..QA46-0027`, `QA46-0036` (`P2`/`P3` UI/UX/Chart/Motion):** Chữ tâm Donut `D08` đè tooltip, Header rớt dòng 2 che nội dung & đè nút trên `/sales` mobile, cắt dấu `"Chưa đủ giá von"` / `"Tra cı"`, khoảng trắng `300–430px` trên `/dashboard`, chớp chữ sai `"Chưa xuất bản"` trên `/jobs`, lộ mã `CỬA_HÀNG_*`/`location_id`/lỗi lặp từ `"kiểm kiểm kê"`, bảng 360 dòng không phân trang `/replenishment`, giữ thẻ tìm kiếm cũ sau xóa tài liệu `/knowledge`, trùng `<h1>`/lồng `<main>`, cảnh báo `<Suspense>` & thiếu `prefers-reduced-motion`.

## 3. Liên Kết Hồ Sơ Bàn Giao Đầy Đủ
- Báo cáo tổng kết Giai đoạn 1: [PHASE1_REPORT.md](../../qa/QA-46/QA46_20261128_1548/PHASE1_REPORT.md)
- Hồ sơ giao việc sửa lỗi Giai đoạn 2: [PHASE2_FIX_BRIEF.md](../../qa/QA-46/QA46_20261128_1548/PHASE2_FIX_BRIEF.md)
- Sổ lỗi chi tiết: [FINDINGS.md](../../qa/QA-46/QA46_20261128_1548/FINDINGS.md) & [FINDINGS.json](../../qa/QA-46/QA46_20261128_1548/FINDINGS.json)
- Đánh giá giao diện & biểu đồ: [UI_REVIEW.md](../../qa/QA-46/QA46_20261128_1548/UI_REVIEW.md)
- Báo cáo luồng xuyên module: [BUSINESS_FLOW_REPORT.md](../../qa/QA-46/QA46_20261128_1548/BUSINESS_FLOW_REPORT.md)
- Kiểm kê & Độ bao phủ: [ROUTE_INVENTORY.csv](../../qa/QA-46/QA46_20261128_1548/ROUTE_INVENTORY.csv), [CONTROL_INVENTORY.csv](../../qa/QA-46/QA46_20261128_1548/CONTROL_INVENTORY.csv), [COVERAGE_MATRIX.csv](../../qa/QA-46/QA46_20261128_1548/COVERAGE_MATRIX.csv), [FEATURE_TRACEABILITY.csv](../../qa/QA-46/QA46_20261128_1548/FEATURE_TRACEABILITY.csv), [TEST_DATA_LEDGER.csv](../../qa/QA-46/QA46_20261128_1548/TEST_DATA_LEDGER.csv)

## 4. Bước Tiếp Theo Đề Xuất
- Người dùng gửi prompt **`QA-46B`** (`docs/orchestration/prompts/QA-46B-fix-and-visual-polish.md`) để đội ngũ khắc phục triệt để cả `39` phát hiện theo thứ tự ưu tiên trong `PHASE2_FIX_BRIEF.md`, mở khóa và kiểm định lại `/analytics` cùng toàn bộ ảnh chụp before–after.
