# Hồ Sơ Bàn Giao Sửa Lỗi & Chuẩn Hóa Giao Diện Cho Giai Đoạn 2 — PHASE2_FIX_BRIEF (`QA-46B`)

> **Trạng thái:** Chỉ lập hồ sơ bàn giao từ kết quả kiểm định Giai đoạn 1 (`QA46_20261128_1548`). **Chưa thực hiện bất kỳ chỉnh sửa mã ứng dụng nào.** Người dùng sẽ gửi prompt **`QA-46B`** để kích hoạt giai đoạn sửa và kiểm thử lại trước–sau.

---

## 1. Nguyên Tắc Bắt Buộc Khi Thực Thi `QA-46B`

1. **Bảo vệ tuyệt đối `9router` tại `http://localhost:20128/`**, giữ cổng chuẩn Web `http://127.0.0.1:3000` và FastAPI `http://127.0.0.1:8000`, bảo toàn dữ liệu gốc `retail_decision_ai` (`student_retail_v2_1`: `41.136` đơn, `4.039` tồn; `admin` gốc).
2. **Xử lý trọn vẹn cả `39` mã `QA46-0001..QA46-0039`**, bao gồm toàn bộ các nhược điểm thị giác, biểu đồ, tương phản, bàn phím/trợ năng và copy tiếng Việt (`P2`/`P3`), không bỏ sót lỗi giao diện dưới danh nghĩa "cosmetic".
3. **Sau khi mở khóa `QA46-0003` (`/analytics` StrictMode hang), bắt buộc kiểm định trực tiếp bằng trình duyệt Antigravity toàn bộ các tab của `/analytics`** vốn đang `BLOCKED` ở Giai đoạn 1, chụp ảnh before/after cho mọi lỗi giao diện đã sửa.

---

## 2. Phân Nhóm Công Việc Theo Root Cause, Thứ Tự Phụ Thuộc & Owner Role

### Workstream 1 — Khôi Phục Khung Ứng Dụng, Tải Dữ Liệu StrictMode & Hệ Thống Design Tokens (`Ưu tiên chạy đầu tiên — mở khóa UI`)
- **Owner:** `Frontend Lead & Design System Engineer`
- **Danh sách lỗi (`4` P1 CRITICAL/HIGH):** `QA46-0003`, `QA46-0004`, `QA46-0005`, `QA46-0006`
- **Phạm vi sửa cụ thể:**
  1. **`QA46-0003` (`analytics-view.tsx`, `dashboard-view.tsx`, `forecast-summary-card.tsx`, `sources-view.tsx`):** Sửa vòng đời `useEffect` + `AbortController` dưới React StrictMode sao cho lượt cleanup giả lần 1 không khóa vĩnh viễn trạng thái `loading` hoặc hủy nhầm request của lượt mount thật lần 2; khôi phục chuyển kỳ hạn `14N`/`30N` trên `D12`.
  2. **`QA46-0004` (`apps/web/src/app/{inventory,alerts,knowledge}/layout.tsx` + `knowledge-view.tsx`):** Tạo `layout.tsx` bọc `AppSectionLayout` có kiểm tra phiên máy chủ (redirect sạch về `/login` khi chưa đăng nhập, hiển thị đầy đủ `AppShell` Sidebar + Header khi đã đăng nhập) và bổ sung `<h1>` chuẩn trên `/knowledge`.
  3. **`QA46-0005` (`apps/web/src/app/globals.css` + 4 component, 55 vị trí):** Khai báo đầy đủ `--color-surface-muted`, `--color-warning`, `--color-danger`, `--color-success` trong `@theme` (hoặc ánh xạ đúng token chuẩn) để khôi phục rãnh nền xám & màu cảnh báo cho 7 thanh hạn mức `/organization`, nền tab phụ và các banner lỗi.
  4. **`QA46-0006` (Contrast WCAG AA):** Nâng độ tương phản chữ phụ/placeholder/nhãn trục biểu đồ đạt `>= 4.5:1` và đổi series `#F59E0B` trên nền sáng ở `/forecasting` Tab 2 sang `--color-chart-accent` (`#B45309`, `5.02:1`).

### Workstream 2 — Bất Biến Giá Vốn, Bảo Mật CSV, Phân Quyền Đa Tổ Chức & Quản Trị AI/Backend (`Song song tầng API`)
- **Owner:** `Backend Domain, Security & AI Engineers`
- **Danh sách lỗi (`1` P0 + `10` P1 + `7` P2 + `3` P3):** `QA46-0001`, `QA46-0002`, `QA46-0009`..`QA46-0017`, `QA46-0028`..`QA46-0033`, `QA46-0035`, `QA46-0037`..`QA46-0039`
- **Phạm vi sửa cụ thể:**
  1. **`QA46-0001` (`P0`, `inventory/service.py` ↔ `finance/`):** Kết chuyển nguyên tử bể giá vốn bình quân khi xuất/nhận chuyển kho nội bộ và điều chỉnh kiểm kê.
  2. **`QA46-0002` + `QA46-0033` (`sales/`):** Chặn toàn bộ tiền tố công thức nguy hiểm (`=`, `+`, `-`, `@`) trên cả tệp `.csv` lẫn `.xlsx` trong bước preview/import; mở rộng tìm kiếm `/sales?q=` khớp cả cột `category`.
  3. **`QA46-0010`..`QA46-0015`, `QA46-0028`..`QA46-0031`:** Sửa lỗi `500` duyệt `LOCATION_SCOPE`, khóa quyền `saas:manage` trên `PATCH /tenant/admin/tenants/{id}` + sửa nhãn vai trò của `manager` trên `/organization` Tab 4, đóng rò rỉ `shareable_users`/lịch `jobs` chéo tổ chức, sửa lỗi `ce.status` trong cổng chất lượng `ANOMALY-49`, khóa phạm vi `SCOPED` đa chi nhánh trên công cụ AI, nối `EvidenceLedger`/quota vào `/api/v1/ai/insights`, kiểm tra lại ACL tài liệu phiên cũ `AGENT-61`, thực thi `require_mfa_for_roles` và sửa `verify-restore` gói không kèm auth.
  4. **`QA46-0016`, `QA46-0017`, `QA46-0032`, `QA46-0035`:** Sửa ghim snapshot & biên tính toán `SIMULATION-66`/`DECISION-50`/`REPLENISH-34`, chồng lấn khuyến mãi/đồng thuận `MARKETING-62`/`CAUSAL-64`/`CUSTOMER-38`, đối soát trả hàng `FINANCE-31` với tầng phân tích và kiểm chồng lấn ngày bảng giá `PRODUCT-57`.
  5. **`QA46-0009` (`apps/mobile/`):** Đồng bộ 5 điểm lệch đường dẫn/payload giữa `apps/mobile` và `/api/v1`.

### Workstream 3 — Biểu Đồ, Bố Cục Responsive, Trợ Năng Bàn Phím & Độ Tinh Xảo Giao Diện (`Sau Workstream 1`)
- **Owner:** `Principal UI/UX, Chart & Accessibility Engineers`
- **Danh sách lỗi (`1` P1 + `11` P2 + `1` P3):** `QA46-0007`, `QA46-0008`, `QA46-0018`..`QA46-0027`, `QA46-0034`, `QA46-0036`
- **Phạm vi sửa cụ thể:**
  1. **Đồng bộ số liệu & Biểu đồ (`QA46-0008`, `QA46-0018`, `QA46-0034`):** Truyền `locationId` vào `D08`, đồng bộ văn bản thân thẻ `D09` theo chip kênh, sửa trường `sellable_quantity` (`4.039`) & `anomaly_total` (`49`) trong `DashboardSnapshotModal`, mở khóa chọn chi nhánh sau đổi tổ chức, sửa z-index chữ tâm Donut `D08` đè tooltip, thêm khoảng cách sau `:` ở tooltip `/forecasting` và thêm `₫` cho trục biểu đồ Monte Carlo `/scenarios`.
  2. **Header, Lưới thẻ, Cắt chữ & Phân trang (`QA46-0019`..`QA46-0022`, `QA46-0024`, `QA46-0036`):** Thu gọn huy hiệu trên Header để không rớt dòng 2 ở `1440px` và không đè nút CTA trên `/sales` `375x812`; rút gọn tự nhiên 3 nhãn Sidebar; bỏ kéo giãn `items-stretch` gây khoảng trắng `300–430px` trên `/dashboard`; sửa cắt dấu `"Chưa đủ giá vốn"` (`/marketing`), `"4.618.756.400 ₫"` (`/sales`), `"Tra cứu"` (`/customers`), placeholder `/products` và `<textarea>` `/assistant` mobile; thay chữ chớp `"Chưa xuất bản"` bằng skeleton trên `/jobs`; thêm phân trang 25/50 dòng & khóa nút Lưu nháp rỗng trên `/replenishment`; khử lặp `"admin\nadmin"` trên `/audit` & đồng bộ chiều cao `h-10` các ô lọc.
  3. **Trợ năng bàn phím, Ngữ nghĩa HTML, Copy tiếng Việt & Chuyển động (`QA46-0007`, `QA46-0023`, `QA46-0025`..`QA46-0027`):** Bổ sung `Escape` + focus-trap + focus-restore cho toàn bộ modal/drawer, gắn `<label htmlFor>` cho 9 ô OIDC/ABAC trên `/settings` Tab 5, hỗ trợ bàn phím cho 5 bảng dữ liệu, khử trùng thẻ `<h1>`/lồng `<main>`, sửa toàn bộ 7 nhóm lỗi copy/mã thô/dấu thập phân (`"dữ liệu thật"`, `"location_id"`, `CỬA_HÀNG_*`, `"kiểm kiểm kê"`, copy cũ `/scenarios`, dấu phẩy thập phân tiếng Việt), làm sạch state sau xóa tài liệu `/knowledge` & quay lại `/login`, bọc `<Suspense>` xử lý cảnh báo RSC và tôn trọng `prefers-reduced-motion` trên 13 series Recharts.

---

## 3. Điều Kiện Nghiệm Thu Đóng `QA-46B`

1. Toàn bộ `39/39` mã `QA46-0001..QA46-0039` có kiểm chứng trước–sau rõ ràng và chuyển sang `VERIFIED_FIXED` (hoặc ghi rõ giới hạn hạ tầng ngoài nếu thuộc `EXTERNAL_EFFECT_NOT_EXECUTED`).
2. Điều khiển trực tiếp trình duyệt Antigravity kiểm tra lại `/analytics` (toàn bộ tab/biểu đồ/mục tiêu), `/dashboard`, `/inventory`, `/alerts`, `/knowledge`, `/organization`, `/sales`, `/marketing`, `/customers`, `/replenishment`, `/forecasting`, `/scenarios`, `/jobs`, `/settings` trên cả desktop `1440x900` và mobile `375x812`.
3. Toàn bộ `pytest`, Web unit + `eslint` + `tsc` + `next build`, Mobile unit + `tsc`, `ops_security_scan.py` và `ops_verify_release.py` đạt `PASS` sau lần sửa cuối cùng, bảo toàn nguyên vẹn `9router` (`:20128`) và dữ liệu chuẩn `retail_decision_ai`.
