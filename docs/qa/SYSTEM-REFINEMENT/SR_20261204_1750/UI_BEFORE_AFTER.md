# UI BEFORE vs. AFTER — Đối Chiếu Diện Mạo, Bố Cục & Hiệu Năng (`SR_20261204_1750`)

> Toàn bộ ảnh chụp gốc trước tinh chỉnh (`82` ảnh tại `screenshots/before/`) và sau tinh chỉnh (`60` ảnh tại `screenshots/after/` + `9` ảnh tại `screenshots/deploy/`) được chụp trực tiếp từ trình duyệt thật trên dữ liệu chuẩn (`4.618.756.400 ₫` · `41.136` đơn · `120` sản phẩm · `4.039` tồn kho), không chứa bất kỳ khóa bí mật nào.

---

## 1. Bảng Chỉ Số Đo Đạc Định Lượng (Trước vs. Sau Thanh Lọc)

| Hạng mục đo lường | Trước thanh lọc (`M1 Baseline`) | Sau thanh lọc (`M5 Verified`) | Cải thiện thực tế |
| --- | --- | --- | --- |
| **Chiều rộng Sidebar Desktop / Thu gọn** | `260px` / `72px` (thanh cuộn trắng thô `16px`) | **`240px` / `68px`** (`.sidebar-scroll` mảnh `5px`) | Tăng `+20px` chiều ngang vùng nội dung, hết thanh cuộn thô |
| **Cỡ chữ & Dòng mục menu Sidebar** | `14px` / `20px` + 7 nhóm `IN HOA` kèm badge số đếm (cắt chữ `KHÁCH HÀNG & VẬN H...`) | **`13px` / `20px`** + **5 nhóm chữ thường** không badge đếm, bỏ slogan chân trang bị cắt | **0%** nhãn bị cắt chữ; quét mắt nhanh hơn |
| **Chuyển trang giữa các phân hệ** | Chớp màn hình trắng `"Đang kiểm tra phiên làm việc..."` | **Skeleton đồng màu Navy `240px` + Header `h-14`** | Xóa hoàn toàn hiện tượng nháy trắng (`flash`) |
| **Thời gian hiện KPI `/dashboard` sau đăng nhập** | `~15.600 ms` (`~32` request bắn đồng loạt làm nghẽn kết nối) | **`835 ms`** từ lúc vào route (`1.149 ms` tính cả đăng nhập; Tầng 1 chỉ `10` request đầu) | **Nhanh hơn `-92,6%`**, hết nghẽn pool HTTP |
| **Vị trí Biểu đồ chính trên `/dashboard` (`1440×900`)** | Khuất dưới màn hình đầu (`y > 880px`) do thanh lọc 3 dòng + KPI dày | **`y = 466px` (Donut) & `y = 502px` (Xu hướng)** — trọn vẹn **trên màn hình đầu** | Đọc ngay Kết quả + Xu hướng + Cơ cấu không cần cuộn |
| **Trang `/login` tại `1280×800` & `1440×900`** | Tràn chiều dọc cột trái, cắt ngang dòng chữ 3 trụ cột dưới đáy | **`overflowY = 0px`** (`scrollHeight = innerHeight` ở cả `1280×800` & `1440×900`) | Hiển thị trọn vẹn 100% trên 1 khung hình |
| **Trang `/assistant` (`1440×900`)** | 2 thanh đầu dày lộ `Chỉ dẫn v1`/`model_name`, ô nhập bị đẩy khuất dưới đáy | **1 thanh mảnh + Khung hội thoại hợp nhất + Ô nhập dính đáy thấy ngay** | Nhập câu hỏi ngay lập tức, sạch nhãn kỹ thuật |
| **Tài khoản `viewer` (`SCOPED`) trên `/dashboard` & `/assistant`** | Phát sinh lỗi đỏ `403` ngầm và lộ cảnh báo tồn kho toàn chuỗi | **`0` request `403`**, hiện ngay thẻ hướng dẫn phân quyền lịch sự | Bảo mật & trải nghiệm phân quyền sạch 100% |
| **Cấu trúc ngữ nghĩa & Tràn ngang trên `31/31` route** | Lồng `<main>` kép ở 6 route, cắt chữ `<select>`/`₫`, lộ mã `snap_...`/`aevt_...` | **`mainsCount = 1`, `h1Truncated = false`, `overflowX = 0px`** (cả `375px` & zoom `200%` `720×450`) | Đồng bộ chuẩn SaaS doanh nghiệp toàn hệ thống |

---

## 2. Đối Chiếu Chi Tiết Theo Từng Nhóm Phân Hệ

### 2.1. Khung điều hướng toàn cục (`AppShell`, `Sidebar`, `Header`)
- **Trước:** `screenshots/before/a1_shell_1440x900_all_sections_open.png`, `screenshots/before/route_customers_1440x900.png` — 7 nhóm IN HOA kèm số lượng mục làm cắt chữ nhóm, chân trang lặp câu khẩu hiệu dài bị cắt dấu ba chấm, Header hiện lặp 2 huy hiệu xanh làm hẹp tiêu đề trang.
- **Sau:** `screenshots/after/dashboard_1440x900_top.png`, `screenshots/after/sidebar_collapsed_1440x900.png`, `screenshots/after/sidebar_mobile_drawer_375x812.png` — 5 nhóm nghiệp vụ rõ nghĩa (`Tổng quan & Bán hàng`, `Sản phẩm & Kho vận`, `Khách hàng & Tiếp thị`, `Dự báo & Quyết định`, `Dữ liệu & Quản trị`), chữ `13px`/`20px` gọn sắc nét, thu gọn `68px` mượt và ngăn kéo di động `375px` không tràn.

### 2.2. Trang Tổng quan điều hành (`/dashboard`) & Biểu đồ
- **Trước:** `screenshots/before/route_dashboard_1440x900.png`, `screenshots/before/route_dashboard_375x812.png` — Thanh lọc rớt 3 hàng, 5 hộp ngữ cảnh bị cắt chữ, biểu đồ bị đẩy xuống dưới, 9+ thẻ phụ xếp chồng dài dưới chân trang.
- **Sau:**
  - Desktop `1440×900` (vùng nhìn đầu + tooltip biểu đồ): `screenshots/after/dashboard_1440x900_top.png`, `screenshots/after/dashboard_1440x900_chart_tooltip.png`
  - Hàng đợi hành động & Top sản phẩm (`7/12` + `5/12`): `screenshots/after/dashboard_1440x900_mid_actions.png`
  - Workspace 5 Tab phân tích chuyên sâu (lazy-load): `screenshots/after/dashboard_1440x900_deep_tabs.png`
  - Đa khung hình & Trợ năng: `screenshots/after/dashboard_1920x1080.png`, `screenshots/after/dashboard_1280x800.png`, `screenshots/after/dashboard_1024x768.png`, `screenshots/after/dashboard_768x1024_tablet.png`, `screenshots/after/dashboard_375x812_mobile.png`, `screenshots/after/dashboard_zoom_200pct.png`, `screenshots/after/dashboard_reduced_motion.png`, `screenshots/after/viewer_dashboard_1440x900.png`.

### 2.3. Luồng nghiệp vụ Bán hàng, Sản phẩm, Kho vận, Mua hàng, Lợi nhuận & Đề xuất nhập (`A3`)
- **Trước:** `screenshots/before/route_sales_1440x900.png`, `screenshots/before/route_products_1440x900.png`, `screenshots/before/route_replenishment_1440x900.png` — Card tiêu đề lớn lặp lại Header, 2 ô `<select>` trên `/products` cao bất thường `80px`, nhãn `z = 1,2816` học thuật trên `/replenishment`, badge `Hết hàng` gãy 2 dòng trên `/inventory`.
- **Sau:** `screenshots/after/route_sales_1440x900.png`, `screenshots/after/route_products_1440x900.png`, `screenshots/after/route_inventory_1440x900.png`, `screenshots/after/route_purchasing_1440x900.png`, `screenshots/after/route_finance_1440x900.png`, `screenshots/after/route_replenishment_1440x900.png` — Thanh công cụ quy trình 1 dòng + nút `Quy tắc nghiệp vụ ▾` thu gọn, hàng lọc `36px` đồng nhất, `Mức phục vụ 80%/90%/95%` thân thiện, giữ nguyên 100% logic CRUD/nhập tệp/kiểm kê/giá vốn.

### 2.4. Phân tích, Báo cáo, Dự báo, Quyết định, Mô phỏng & Tăng trưởng (`A4`)
- **Trước:** `screenshots/before/route_forecasting_1440x900.png`, `screenshots/before/route_decisions_1440x900.png`, `screenshots/before/route_scenarios_1440x900.png`, `screenshots/before/route_customers_1440x900.png` — Ký tự `₫` rớt dòng riêng và thanh 5 tab gãy 3 hàng trên `/forecasting`; 3 card đầu dày `520px` trên `/decisions`; lộ 20 mã `snap_...` thô trên `/scenarios`; câu thông báo khách lẻ lặp đôi trên `/customers`.
- **Sau:** `screenshots/after/route_forecasting_1440x900.png`, `screenshots/after/route_analytics_1440x900.png`, `screenshots/after/route_reports_1440x900.png`, `screenshots/after/route_decisions_1440x900.png`, `screenshots/after/route_scenarios_1440x900.png`, `screenshots/after/route_customers_1440x900.png` — Số tiền VND liền dòng sắc nét, thanh tab 1 hàng, nhãn `Phiên dữ liệu hiện hành` sạch mã nội bộ, thuật ngữ thống kê/ML sâu được cất gọn vào `<details>`.

### 2.5. Đăng nhập, Trợ lý phân tích AI & Quản trị dữ liệu/hệ thống (`A5`)
- **Trước:** `screenshots/before/route_login_1440x900.png`, `screenshots/before/route_assistant_1440x900.png`, `screenshots/before/route_ops_1440x900.png` — Cột trái `/login` bị cắt đáy, ô nhập `/assistant` khuất dưới màn hình đầu và lộ `Chỉ dẫn v1`, các trang quản trị lặp card tiêu đề lớn.
- **Sau:** `screenshots/after/route_login_1280x800.png`, `screenshots/after/route_login_1440x900.png`, `screenshots/deploy/public_https_06_assistant_turn2_1440x900.png`, `screenshots/after/route_data_quality_1440x900.png` (`route_data-quality_1440x900.png`), `screenshots/after/route_lakehouse_1440x900.png`, `screenshots/after/route_organization_1440x900.png`, `screenshots/after/route_settings_1440x900.png`, `screenshots/after/route_audit_1440x900.png`, `screenshots/after/route_ops_1440x900.png` — Bố cục thoáng sạch, không lộ bí mật quản trị trên bất kỳ ảnh chụp nào.
