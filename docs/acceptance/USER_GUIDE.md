# Hướng Dẫn Sử Dụng — Bán Lẻ Thông Minh

> Tài liệu hướng dẫn thao tác dành cho người quản lý cửa hàng/chuỗi bán lẻ sử dụng **Bán Lẻ Thông Minh** trên trình duyệt máy tính, máy tính bảng và điện thoại.

---

## 1. Truy Cập & Đăng Nhập

1. Mở trình duyệt và truy cập địa chỉ local chuẩn: **`http://127.0.0.1:3000`** (hệ thống tự chuyển tới `/login`).
2. Nhập **Tên đăng nhập** (ví dụ `admin`) và **Mật khẩu** của bạn (`<mật_khẩu_của_bạn>`), rồi bấm **Đăng nhập**.
3. Nếu tài khoản được đánh dấu yêu cầu đổi mật khẩu lần đầu, hệ thống tự mở trang **Đổi mật khẩu** (`/change-password`): nhập mật khẩu hiện tại, mật khẩu mới và xác nhận để tiếp tục vào trang **Tổng quan**.
4. Khi kết thúc làm việc, bấm **Đăng xuất** ở cuối thanh điều hướng bên trái (hoặc góc trên trên điện thoại) để thu hồi phiên đăng nhập hiện tại.

### Thanh Điều Hướng Sau Thu Gọn (6 Nhóm Nghiệp Vụ)

1. **Tổng quan:** Tổng quan (`/dashboard`)
2. **Dữ liệu & Chất lượng:** Dữ liệu bán hàng (`/sales`), Chất lượng dữ liệu (`/data-quality`), Sản phẩm & Tồn kho (`/products`)
3. **Phân tích & Báo cáo:** Phân tích (`/analytics`), Báo cáo (`/reports`)
4. **Dự báo & Quyết định:** Dự báo (`/forecasting`), Hỗ trợ quyết định (`/decisions` — hợp nhất đề xuất, bất thường và hộp thư cảnh báo)
5. **Trợ lý phân tích:** Trợ lý phân tích (`/assistant` — hợp nhất hỏi đáp số liệu và thư viện tri thức nội bộ)
6. **Quản trị & Hệ thống:** Chi nhánh (`/organization`), Vận hành (`/ops` — hợp nhất lịch nền, nguồn dữ liệu và lưu trữ), An toàn (`/security`), Cài đặt (`/settings`)

*Các tính năng mở rộng theo nghiệp vụ (Sổ kho `/inventory`, Mua hàng `/purchasing`, Bổ sung hàng `/replenishment`, Tài chính `/finance`, Mô phỏng `/scenarios`) được truy cập theo ngữ cảnh từ trang liên quan để giữ menu chính gọn gàng.*

### Phân Quyền Theo Vai Trò

| Vai trò | Quyền sử dụng chính |
|---|---|
| **Quản trị viên (`admin`)** | Toàn quyền xem và thao tác 6 nhóm nghiệp vụ (`13` mục), nhập dữ liệu, điều chỉnh tồn kho, phê duyệt đề xuất/mô hình, dùng trợ lý phân tích, xuất báo cáo và quản trị tài khoản/hệ thống |
| **Quản lý (`manager`)** | Xem tổng quan, phân tích, dự báo, quản lý sản phẩm & điều chỉnh tồn kho, xử lý cảnh báo/đề xuất, xuất báo cáo và dùng trợ lý phân tích |
| **Phân tích viên (`analyst`)** | Xem tổng quan, phân tích chuyên sâu, báo cáo (`.xlsx`/`.csv`/in PDF), chất lượng dữ liệu, dự báo, hỗ trợ quyết định và trợ lý phân tích (chỉ đọc ở Dữ liệu bán hàng & Sản phẩm) |
| **Người xem (`viewer`)** | Xem 7 mục đọc cốt lõi (Tổng quan, Phân tích, Báo cáo tải `.xlsx`/`.csv`/PDF, Dự báo, Hỗ trợ quyết định, Chi nhánh, Cài đặt cá nhân); các thao tác ghi và quản trị được ẩn theo quyền |

---

## 2. Chức Năng Từng Màn Hình Chính

### 2.1. Tổng quan (`/dashboard`)
- **Mặc định hiển thị 30 ngày dữ liệu chốt gần nhất** (ví dụ `25/10/2026 – 23/11/2026`), giúp người quản lý tập trung ngay vào nhịp kinh doanh hiện tại thay vì gộp toàn bộ 2 năm. Có thể bấm nút chọn khoảng ngày trên thanh công cụ để chuyển nhanh sang **7 ngày**, **30 ngày**, **90 ngày** hoặc **Toàn bộ** (730 ngày).
- Hàng KPI trên cùng tóm tắt 6 chỉ số: **Tổng doanh thu**, **Số đơn hàng** (đơn duy nhất), **Số lượng đã bán**, **Giá trị đơn TB**, **Biến động kỳ** (bật nhanh so sánh kỳ liền trước) và **Sai số dự báo**.
- **Biểu đồ xu hướng doanh thu/đơn hàng/sản lượng** nối liền dữ liệu thực tế với đường dự báo cho khoảng ngày kế tiếp mốc chốt (ví dụ **`Dự báo cho 24–30/11/2026`**) kèm vùng dao động tham khảo `80%`.
- Khu vực dưới gồm **Cơ cấu danh mục**, **Sản phẩm bán chạy** và khối **Việc cần xử lý & Tín hiệu dự báo** (chuyển nhanh kỳ hạn `7N` / `14N` / `30N`).

### 2.2. Dữ liệu bán hàng (`/sales`) & Chất lượng dữ liệu (`/data-quality`)
- **`/sales`:** Tra cứu đơn hàng, lọc ngày/kênh bán, mở ngăn chi tiết đơn và chạy wizard **Nhập dữ liệu** 2 bước (CSV/Excel): *Xem trước kiểm tra lỗi/trùng/xung đột → Xác nhận nhập dữ liệu* và tự động cập nhật tầng phân tích qua worker nền.
- **`/data-quality`:** Kiểm tra độ đầy đủ, độ mới dữ liệu, tỷ lệ bản ghi hợp lệ và danh sách bản ghi lỗi được cách ly riêng (không xóa âm thầm dữ liệu gốc).

### 2.3. Sản phẩm & Tồn kho (`/products`)
- Hai tab chính: **Danh mục sản phẩm** và **Tồn kho hiện tại** theo từng địa điểm (giữ đúng số chốt từng kho/cửa hàng, không cộng trùng).
- Quản trị viên/Quản lý có thể thêm/sửa sản phẩm, điều chỉnh tồn kho (chặn tồn âm) và xem nhật ký điều chỉnh bất biến.

### 2.4. Phân tích (`/analytics`)
- Lọc linh hoạt theo khoảng ngày, chi nhánh, danh mục, mặt hàng, kênh bán và chế độ so sánh kỳ.
- Hỗ trợ các góc nhìn chuyên sâu: Tổng quan chỉ số, phân rã chênh lệch doanh thu giữa hai kỳ, phân loại ABC/XYZ và theo dõi mục tiêu doanh thu.

### 2.5. Dự báo (`/forecasting`)
- Chọn phạm vi (**Toàn hệ thống**, **Danh mục**, **Mặt hàng**, **Chi nhánh**), chỉ tiêu (**Doanh thu**, **Sản lượng**, **Số đơn hàng**) và kỳ hạn (**7 ngày**, **14 ngày**, **30 ngày**).
- Màn hình chính trình bày rõ mốc **Dữ liệu chốt đến** (ví dụ `23/11/2026`), khoảng ngày dự báo cụ thể (**`Dự báo cho 24–30/11/2026`**), tổng mức dự kiến, bình quân mỗi ngày, ngày cao nhất, sai số kiểm chứng, biểu đồ nối liền và chi tiết từng ngày.
- Mở mục thu gọn **"Chi tiết phương pháp & kiểm chứng mô hình"** để xem phương pháp được chọn, nhận định đối chứng trung thực và bảng so sánh các mô hình trên nhiều cửa sổ thời gian (mở rộng & trượt).
- Nếu dữ liệu nguồn vừa thay đổi sau lần huấn luyện gần nhất hoặc chuỗi chưa đủ lịch sử/chưa ánh xạ chi nhánh, hệ thống thông báo rõ và dừng dự báo trung thực.

### 2.6. Hỗ trợ quyết định (`/decisions`)
- Hợp nhất theo tab: **Tổng hợp đề xuất & quy tắc** (cảnh báo biến động doanh thu, sản phẩm tồn thấp/hết hàng, mức độ tập trung), **Bất thường** (`?tab=anomalies`) và **Hộp thư cảnh báo & Giao việc** (`?tab=inbox`).
- Hiển thị rõ **Chưa đủ thông tin để đề xuất** số lượng đặt mua khi thiếu tham số tồn an toàn/thời gian giao hàng từ doanh nghiệp.

### 2.7. Trợ lý phân tích (`/assistant`)
- Hỏi đáp nhiều lượt bằng tiếng Việt về doanh thu, đơn hàng, sản phẩm, chi nhánh, dự báo, báo cáo và chất lượng dữ liệu trong phạm vi quyền của bạn (kèm tab **Thư viện tri thức** cho tài liệu/quy định nội bộ).
- Mọi con số kinh doanh trong câu trả lời đối thoại được đối chiếu tự động với sổ dẫn chứng `[C1]`, `[C2]` từ hệ thống trước khi hiển thị trạng thái **Số liệu khớp nguồn đối chiếu** (hoặc tự chặn nếu phát hiện con số lệch nguồn).

### 2.8. Báo cáo (`/reports`)
1. Chọn trực tiếp một trong các mẫu báo cáo hiển thị trọn vẹn (Doanh thu theo ngày, Doanh thu tuần/tháng, Hiệu quả sản phẩm, Hiệu suất chi nhánh, Đối chiếu biến động kỳ, Chất lượng dữ liệu, Tồn kho hiện tại, Dự báo doanh thu 7 ngày).
2. **Tải Excel (.xlsx)** hoặc **Tải CSV** (UTF-8 BOM mở chuẩn bằng Microsoft Excel, xuất đủ toàn bộ dòng thỏa bộ lọc; nếu dữ liệu vừa thay đổi sau khi mở xem trước, hệ thống nhắc bấm **Tải lại bản xem trước** để đồng bộ).
3. **In / Lưu PDF:** Mở hộp thoại in trình duyệt (khổ **Ngang / Landscape**, **A4**) cho bản in sạch lặp tiêu đề bảng đa trang.
4. **Tóm tắt nhanh bằng trợ lý thông minh:** Chỉ chạy khi người dùng bấm **Xem tóm tắt**, bám đúng bảng dữ liệu đang lọc (luôn đối chiếu trực tiếp với bảng số liệu ngay phía trên).

### 2.9. Cài đặt (`/settings`) & Quản trị
- Quản lý tài khoản cá nhân, đổi mật khẩu, xem và thu hồi phiên đăng nhập; Quản trị viên có thêm mục quản lý thành viên, phân quyền chi nhánh (`/organization`), giám sát lịch nền/lưu trữ (`/ops`) và cấu hình an toàn (`/security`).

---

## 3. Xử Lý Sự Cố Thường Gặp

- **Màn hình báo không kết nối được máy chủ dữ liệu / nút "Thử lại":** Kiểm tra dịch vụ nền tại `http://127.0.0.1:8000/health/ready` và `http://127.0.0.1:3000/login`; nếu cần khởi chạy lại bản production cục bộ bằng `.\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -LocalOnly`, sau đó bấm **Thử lại**.
- **Bấm "Tải Excel" / "Tải CSV" nhận thông báo dữ liệu báo cáo vừa thay đổi:** Bấm **Tải lại bản xem trước** để đồng bộ phiên bản mới nhất rồi tải lại.
- **Trợ lý phân tích báo tạm gián đoạn hoặc hết thời gian chờ:** Kiểm tra dịch vụ AI cục bộ (`http://localhost:20128/v1/models`) và thử lại sau vài giây; toàn bộ bảng số liệu, dự báo và xuất báo cáo hoạt động hoàn toàn độc lập.
- **Không thấy mục quản trị hoặc nút nhập liệu:** Kiểm tra vai trò tài khoản hiện tại ở cuối thanh điều hướng hoặc trong **Cài đặt**.
