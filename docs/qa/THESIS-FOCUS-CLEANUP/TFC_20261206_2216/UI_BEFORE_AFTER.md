# UI BEFORE – AFTER REVIEW — THESIS-FOCUS-CLEANUP (`TFC_20261206_2216`)

> Toàn bộ ảnh Trước (`screenshots/before/`) và Sau (`screenshots/after/`) đều được mở đọc trực tiếp trên cùng nguồn dữ liệu chuẩn `student_retail_v2_1` (`24/11/2024 – 23/11/2026`, `4.618.756.400 ₫`, `41.136` đơn, `4.039` tồn trên `3` kho/cửa hàng) và cùng vai trò/khung hình (`1440×900` & `375×812`). Không sử dụng phần trăm cảm tính; chỉ ghi nhận thay đổi định lượng đo thực tế và quan sát trực tiếp từ ảnh.

---

## 1. Bảng Đối Chiếu Định Lượng (Cùng Vai Trò / Phạm Vi / Khung Hình)

| Chỉ số đo trên trình duyệt | Trước (`before_baseline_metrics.json`) | Sau (`after`, `BUILD_ID: d18JkYNwZ8HtNL-JwMRpA`) | Ghi chú kiểm chứng |
|---|---:|---:|---|
| Tên hiển thị sản phẩm trên UI & `<title>` | `Retail Decision AI` | **`Bán Lẻ Thông Minh`** | Sạch `0` chuỗi `Retail Decision AI`, `demo`, `giả lập`, `mock`, `synthetic` |
| Số nhóm điều hướng Sidebar | `5` nhóm phẳng | **`6` nhóm trọng tâm đề tài** | `Tổng quan`, `Dữ liệu & Sản phẩm`, `Phân tích & Báo cáo`, `Dự báo & Quyết định`, `Trợ lý AI`, `Quản trị` |
| Tổng mục menu chính (Admin) | `28` tuyến | **`13` mục** (`-53,6%`, mặc định hiện `9` mục lõi + `Quản trị` thu gọn) | `5` tuyến mở rộng truy cập theo ngữ cảnh (`EXTENSION_ROUTE_ITEMS`); `6` tuyến hợp nhất redirect giữ query; `4` tuyến ngoài trọng tâm xóa thật (`404`) |
| Tổng mục menu chính (Viewer) | `13` tuyến hiển thị | **`7` mục** (`/dashboard`, `/products`, `/analytics`, `/reports`, `/forecasting`, `/decisions`, `/settings`) | Ẩn hoàn toàn quản trị, nhập liệu bán hàng và Trợ lý AI; `0` lỗi `403` |
| Lượt gọi API `/api/v1/*` khi mở `/dashboard` (Admin) | `51` lượt | **`20` lượt (`-60,8%`)** | Gỡ bỏ hoàn toàn các lệnh fetch ngầm của `6` khối đã loại khỏi mặc định |
| Thẻ phân tích chuyên sâu trên `/dashboard` (Admin) | `5` tab (`11` khối) | **`2` tab (`5` khối): `Mục tiêu & Chi nhánh (3)` & `Tồn kho & Chất lượng (2)`** | Nạp lười khi người dùng bấm chọn; bỏ hoàn toàn tab `Khách hàng & Tiếp thị (3)`, `Dữ liệu & Hệ thống (2)`, `Trợ lý phân tích (1)` |
| Pill gói SaaS / tổ chức đơn trên Header | Có (`Hệ thống Bán lẻ Mặc định`) | **Gỡ khỏi Header khi chỉ có 1 tổ chức** | Header thoáng hơn, chỉ giữ `Trợ lý AI`, trạng thái API, chuông thông báo và hồ sơ |
| Cắt ngang thanh tab `/assistant` (`1440×900`, Admin) | **Bị cắt chữ:** `Vận hành &` bị xén ngang | **Hiển thị đủ `5/5` tab, `0` nút bị cắt (`clippedButtons: []`)** | Hàng tab và hàng chip trạng thái xếp tách sạch sẽ không đè nhau |
| Tràn ngang (`overflowX`) qua 6 khung hình + zoom `200%` | `0px` (`1440`) | **`0px` trên `1920`, `1440`, `1280`, `768`, `375`, `720×450` (zoom `200%`)** | Bảo toàn toàn bộ chất lượng responsive & a11y (`Escape`, `prefers-reduced-motion`) |
| Lượt gọi LLM tính phí thụ động khi mở/tương tác `/dashboard` | `0` | **`0`** | Chỉ gọi `9router` khi người dùng chủ động gửi câu hỏi trên `/assistant` |

---

## 2. Đối Chiếu Ảnh Trực Tiếp Từng Màn Hình

### 2.1. Đăng nhập (`/login`, `1440×900`)
- **Ảnh trước:** `screenshots/before/before_01_login_1440.png`
- **Ảnh sau:** `screenshots/after/after_01_login_1440.png` *(xác thực chéo thêm qua trình duyệt Antigravity `BROWSER_HOST_FACTS` trên cả local & HTTPS công khai)*
- **Khác biệt đã duyệt:** Wordmark góc trên trái và `<title>` chuyển sang **`Bán Lẻ Thông Minh`** (*“Hiểu dữ liệu. Vững quyết định.”*), giữ nguyên 3 trụ cột phân tích – chất lượng – dự báo/quyết định, `overflowX = 0`, `overflowY = 0`, giữ nguyên trạng thái trung thực `Chưa cấu hình` cho Google/Microsoft SSO.

### 2.2. Tổng quan — Admin (`/dashboard`, `1440×900` màn hình đầu & toàn trang)
- **Ảnh trước:** `screenshots/before/before_02_dashboard_admin_1440.png`, `screenshots/before/before_03_dashboard_admin_full_1440.png`
- **Ảnh sau:** `screenshots/after/after_02_dashboard_admin_1440.png`, `screenshots/after/after_03_dashboard_admin_full_1440.png`
- **Khác biệt đã duyệt:**
  - Sidebar đổi sang **6 nhóm theo chuỗi đề tài** (`Tổng quan`, `Dữ liệu & Sản phẩm`, `Phân tích & Báo cáo`, `Dự báo & Quyết định`, `Trợ lý AI`, `Quản trị` thu gọn mặc định), bỏ hẳn nhóm `Khách hàng & Tiếp thị`, `Mô phỏng phương án`, `Đánh giá tác động`, `Sổ kho`/`Mua hàng`/`Trả hàng`/`Đề xuất nhập hàng` khỏi menu chính.
  - Header bỏ badge tổ chức đơn `Hệ thống Bán lẻ Mặc định`, giảm nhiễu thị giác.
  - Màn hình đầu hiển thị đủ **6 KPI** (`4.618.756.400 ₫`, `41.136` đơn, `181.756` sản lượng, `112.280 ₫` AOV, `Biến động kỳ`, `Sai số dự báo: 14,31%` — giữ đúng bản chất WAPE là sai số), biểu đồ **Xu hướng doanh thu** kèm đường **Dự báo 7 ngày** và vùng **Khoảng dự kiến (80%)** có vạch `Bắt đầu dự báo`, cùng **Phân bổ theo danh mục** đối soát `100%`.
  - Phần dưới tập trung **Top 5 sản phẩm bán chạy** và **Việc cần xử lý & Tín hiệu dự báo** (`49` bất thường, cảnh báo tồn thấp kèm nút `Thử phương án` / `Giao việc xử lý`, dự báo 7 ngày `45.388.931 ₫`); dải chuyên sâu rút gọn từ `5` tab (`11` khối) còn `2` tab (`Mục tiêu & Chi nhánh 3`, `Tồn kho & Chất lượng 2`, `Tất cả 5`).

### 2.3. Tổng quan — Viewer (`/dashboard`, `1440×900`) & Di động (`375×812`)
- **Ảnh trước:** `screenshots/before/before_07_dashboard_viewer_1440.png`, `screenshots/before/before_06_dashboard_mobile_375.png`
- **Ảnh sau:** `screenshots/after/after_07_dashboard_viewer_1440.png`, `screenshots/after/after_06_dashboard_mobile_375.png`
- **Khác biệt đã duyệt:**
  - Viewer chỉ thấy đúng `7` mục hợp quyền (`Tổng quan`, `Sản phẩm & Tồn kho`, `Phân tích doanh thu`, `Báo cáo & Xuất tệp`, `Dự báo nhu cầu`, `Hỗ trợ quyết định`, và `Cài đặt & Tài khoản` trong `Quản trị`), không còn mục ERP kho/mua hàng hay các mục ngoài quyền; `0` lỗi `403`.
  - Mobile `375×812` giữ nguyên độ rõ ràng của các thẻ KPI xếp dọc, `0px` tràn ngang, mobile drawer mở/đóng `Escape` ổn định.

### 2.4. Hỗ trợ quyết định hợp nhất (`/decisions`, `1440×900`)
- **Ảnh trước:** `screenshots/before/before_04_decisions_admin_1440.png`
- **Ảnh sau:** `screenshots/after/after_04_decisions_admin_1440.png`
- **Khác biệt đã duyệt:** Hợp nhất trọn vẹn `5` tab trong một luồng điều hành rõ ràng (`Cảnh báo & Tồn kho`, `Biến động bất thường`, `Hộp thư & Giao việc`, `Đề xuất & Phê duyệt`, `Theo dõi kết quả`), loại bỏ liên kết trùng `Hàng đợi công việc →`, không cắt chữ ở `1440px`, đưa 2 lối tắt mở rộng (`Đề xuất bổ sung hàng`, `Thử phương án`) tách gọn ở hàng dưới theo ngữ cảnh.

### 2.5. Trợ lý phân tích & AI Live (`/assistant`, `1440×900`)
- **Ảnh trước:** `screenshots/before/before_05_assistant_admin_1440.png` *(lỗi cắt chữ `Vận hành &` trên hàng tab)*
- **Ảnh sau:** `screenshots/after/after_05_assistant_admin_1440.png`, `screenshots/after/after_12_assistant_ai_live_turn2_1440.png` (local `:3000`), `screenshots/after/after_13_public_https_assistant_ai_1440.png` (HTTPS công khai)
- **Khác biệt đã duyệt:** Sửa dứt điểm lỗi cắt chữ thanh tab (`5/5` tab đầy đủ: `Hội thoại phân tích`, `Tài liệu quy chuẩn`, `Quy trình tự động`, `Vận hành & Hạn mức`, `Kiểm định chất lượng`), đưa dải hạn mức/công cụ/lưu trữ/trạng thái gọn xuống hàng 2. Xác minh trực quan hội thoại live 2 lượt đều hiển thị huy hiệu xanh **`✓ Số liệu khớp nguồn đối chiếu`** kèm dẫn chứng `[C10]` (`Gạo và ngũ cốc đóng gói: 874.855.400 ₫`, `18,94%`) và `[C5]` (`Gạo thơm túi 5kg: 285.627.400 ₫`, `6,18%`).

### 2.6. Các Màn Hình Hành Trình Lõi & Quản Trị Hợp Nhất Bổ Sung (`1440×900`)
- `screenshots/after/after_08_sales_admin_1440.png` (`/sales`): `41.136` đơn, `4.618.756.400 ₫`, sạch liên kết CRM/marketing.
- `screenshots/after/after_09_forecasting_admin_1440.png` (`/forecasting`): `45.388.931 ₫` dự kiến 7 ngày, `Sai số kiểm chứng 14,3%`, biểu đồ thực tế + dự kiến + khoảng tham khảo `80%`, `Đã kiểm chứng lùi đa cửa sổ`.
- `screenshots/after/after_10_ops_admin_1440.png` (`/ops`): Hợp nhất `4` phân khu quản trị hạ tầng (`Giám sát dịch vụ`, `Tiến trình nền`, `Kết nối nguồn`, `Kho dữ liệu & Từ điển`), `4/4` probe `Ổn định`, `0.00%` lỗi máy chủ.
- `screenshots/after/after_11_reports_admin_1440.png` (`/reports`): Khớp `4.618.756.400 ₫` / `41.136` đơn / `730` ngày có giao dịch; tải thật `.csv` (`19.775 B`, `731` dòng) và `.xlsx` (`22.063 B`). *Ghi nhận nhỏ thẩm mỹ (không chặn nghiệm thu):* dải nút loại báo cáo trên `/reports` có cuộn ngang nhẹ cho nút cuối `Tồn kho` ở `1440px` và tiêu đề xem trước còn mã `snap_ace19adddebb442dca41` cho mục đích truy vết phiên bản báo cáo.
