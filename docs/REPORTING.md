# REPORTING.md — Hợp Đồng Kỹ Thuật Module Báo Cáo Kinh Doanh (`REPORTS-24` & `REPORT-46`)

> Tài liệu này định nghĩa chuẩn kỹ thuật cho các loại báo cáo kinh doanh (bao gồm **Báo cáo tổng quan quản trị đa trang `executive_overview`** bằng `XlsxWriter==3.2.2` và các báo cáo chi tiết OpenXML `.xlsx` / CSV UTF-8 BOM / In PDF), mẫu báo cáo có phiên bản, lịch sử xuất nền và quản trị gửi thư điện tử fail-closed tại `/api/v1/reports/*` và giao diện `/reports` + `/dashboard`, dùng chung cho cả Web App (`Next.js`) và Mobile App tương lai.

---

## 1. Phạm vi & Nguyên tắc chung

- **Tính chất dữ liệu nghiệp vụ:** Các truy vấn tổng hợp số liệu báo cáo là **chỉ đọc (read-only)** đối với sổ đơn hàng, tồn kho, cấu hình nguồn, Gold Parquet và artifact dự báo; cấu hình mẫu báo cáo, nhật ký xuất tệp và kiểm toán gửi thư được lưu riêng trong PostgreSQL (`report_templates`, `report_template_versions`, `report_export_runs`, `report_delivery_policies`, `report_delivery_logs` — migration `20261125_0015`).
- **Nguồn runtime & Phiên bản chỉ số:** Đọc từ `source_namespace` đang cấu hình trong Backend `Settings`, gắn `metric_registry_version` (`1.0.0`) và `snapshot_token` (SHA-256 hex) để ghim phiên chụp đối chiếu (`409 REPORT_SNAPSHOT_CHANGED`).
- **Phân loại & Nguồn gốc dữ liệu:** Mọi payload JSON và sheet `Thông tin đối chiếu` trong tệp `.xlsx` đều mang chính xác `data_classification`, `is_demo`, `source_layer`. Giao diện người dùng cuối dùng tiếng Việt đời thường, không hiển thị nhãn demo/mock/giả lập hay thuật ngữ kỹ thuật nội bộ.
- **Định dạng thật & Kiểm tra quyền lúc chạy:**
  - `.xlsx` là workbook OpenXML ZIP chuẩn (`PK\x03\x04`):
    - Các loại báo cáo bảng chi tiết dùng `xlsx_writer.py` gồm 2 sheet (`Báo cáo ...` + `Thông tin đối chiếu`).
    - Loại **`executive_overview`** dùng `executive_xlsx_builder.py` (`XlsxWriter==3.2.2`) kết xuất workbook quản trị tối đa **8 sheet** theo quyền RBAC (`Tổng quan`, `Xu hướng`, `Sản phẩm`, `Nhóm hàng`, `Chi nhánh` [chỉ khi `org:view`], `Tồn kho & hạn dùng` [chỉ khi `inventory:view`], `Việc ưu tiên`, `Thông tin báo cáo`) kèm **4 biểu đồ Excel gốc chỉnh sửa được**, tắt gridlines ở `Tổng quan`, AutoFilter, Freeze Panes, Conditional Formatting, Print Area/Footer và liên kết nội bộ giữa các sheet.
    - Tuyệt đối không đổi đuôi tệp CSV thành `.xlsx` và không dùng ảnh chụp màn hình thay cho dữ liệu/biểu đồ gốc.
  - Mọi tác vụ nền (`REPORT_SNAPSHOT` trên `PlatformJobWorker`), lượt tải tệp lưu trữ và yêu cầu gửi thư đều kiểm tra lại trực tiếp trạng thái hoạt động, quyền RBAC và phạm vi `ORG-45` (`UserLocationScope`) hiện hành của người dùng tại thời điểm thực thi.
  - Gửi thư điện tử tuân thủ **fail-closed**: chỉ gửi khi SMTP đã cấu hình & bật `REPORT_EMAIL_DELIVERY_ENABLED=true`, chính sách không gian bật và người nhận thuộc `authorized_recipients`; lỗi máy chủ thư ghi `FAILED_PROVIDER` (`delivered_at = NULL`), không bao giờ đánh dấu `DELIVERED`.

---

## 2. Các loại báo cáo được hỗ trợ (`report_type`)

| Mã loại (`report_type`) | Tên hiển thị UI | Quyền bắt buộc | Nguồn dữ liệu | Phạm vi lọc hỗ trợ |
|---|---|---|---|---|
| `executive_overview` | Báo cáo tổng quan quản trị (Excel đa trang) | `analytics:view` (tự động lọc cột/sheet theo `finance:view_cost`, `org:view`, `inventory:view`) | Tổng hợp 1 lượt đồng nhất từ `metrics/query`, `analytics/overview`, `advisor/service` & `branch_performance` | `start_date`, `end_date`, `grain`, `compare_mode`, `category`, `channel`, `product_id`, `location_id` |
| `multi_branch_consolidated` | Tổng hợp đa chi nhánh | `analytics:view` + `org:view` | `ORG-45` + `Sales` | `start_date`, `end_date`, `compare_mode`, `location_id` |
| `branch_profitability` | Lợi nhuận theo sản phẩm & chi nhánh | `analytics:view` + `finance:view_cost` | `FINANCE-31` + `Sales` | `start_date`, `end_date`, `category`, `location_id`, `margin_band`, `q` |
| `daily_revenue` | Doanh thu theo ngày | `analytics:view` | Gold / Silver / CSV | `start_date`, `end_date`, `category`, `channel`, `product_id`, `location_id` |
| `period_revenue` | Doanh thu tuần và tháng | `analytics:view` | Semantic Metric / Deep BI (`grain=week\|month`) | `start_date`, `end_date`, `grain`, `compare_mode`, `category`, `channel`, `product_id`, `location_id` |
| `product_performance` | Hiệu quả sản phẩm | `analytics:view` | Gold / Silver / CSV | `start_date`, `end_date`, `category`, `channel`, `product_id`, `location_id`, `q` |
| `store_performance` | Hiệu suất chi nhánh | `analytics:view` + `org:view` | `ORG-45` Branch Performance + Sales | `start_date`, `end_date`, `compare_mode`, `category`, `channel`, `product_id`, `location_id` |
| `variance_comparison` | Đối chiếu biến động kỳ | `analytics:view` | Deep BI Price-Volume-Mix Bridge (`Decimal`) | `start_date`, `end_date`, `compare_mode` (`previous_period`\|`same_period_last_year`), `category`, `channel`, `product_id`, `location_id` |
| `data_quality_governance` | Chất lượng dữ liệu | `data_quality:view` (`ALL_LOCATIONS`) | `QUALITY-42` Quality Overview & Contracts | Phiên chụp đang hiệu lực toàn không gian dữ liệu |
| `current_inventory` | Tồn kho hiện tại | `products:view` + `inventory:view` | PostgreSQL `products` + `inventory_location_stocks` / `inventory_items` | `category`, `location`, `stock_level`, `status`, `q` |
| `revenue_forecast_7d` | Dự báo doanh thu 7 ngày | `forecasting:view` (`ALL_LOCATIONS`) | `ForecastRepository` (`SOURCE_MISMATCH` guard) | Toàn hệ thống (`overall_revenue`, chặn bộ lọc con `422`) |

### Quy tắc nghiệp vụ bắt buộc

1. **Xuất đủ toàn bộ dòng sau lọc (`<= 5.000` dòng):** Khi tải `.xlsx`, `.csv`, chạy job nền hoặc chuẩn bị in PDF (`include_all_rows=true`), Backend trả đủ toàn bộ kết quả khớp bộ lọc thay vì cắt Top 5/25. Nếu kết quả vượt `5.000` dòng, từ chối rõ ràng với `422 REPORT_ROW_LIMIT_EXCEEDED`.
2. **Bảo vệ kỳ chưa trọn lịch & Đối chiếu chi nhánh / cầu nối số học:**
   - `period_revenue`: kỳ thiếu ngày lịch được gắn `PARTIAL_BUCKET` / `INCOMPLETE_CURRENT_BUCKET` (`pct_change = null`).
   - `store_performance`: tổng `mapped_revenue_vnd + unmapped_revenue_vnd == total_revenue` khớp 100%.
   - `variance_comparison`: giữ hằng đẳng thức kế toán số học chính xác từng đồng VND (`ARITHMETIC_ACCOUNTING_BRIDGE`) và ghi chú rõ không suy diễn quan hệ nhân quả.
3. **An toàn bảng tính & XML:**
   - Số tiền VND xuất dưới dạng số nguyên chính xác (`Decimal` / numeric cell trong `.xlsx`), không chèn ký hiệu tiền tệ làm hỏng công thức tính tổng.
   - Mọi chuỗi văn bản không tin cậy bắt đầu bằng `=`, `+`, `-`, `@`, `\t`, `\r` (kể cả sau khoảng trắng đầu dòng) đều được thêm tiền tố `'` trong cả `.csv` và `.xlsx`, đồng thời loại bỏ ký tự điều khiển XML bất hợp lệ.

---

## 3. Hợp đồng API REST (`/api/v1/reports/*`, `/api/v1/jobs/*` & `/api/v1/ai/insights`)

- `GET /api/v1/reports/preview`: Xem trước có phân trang (hoặc `include_all_rows=true` cho in PDF) cho cả 8 `report_type`.
- `GET /api/v1/reports/export.xlsx`: Tải trực tiếp workbook OpenXML `.xlsx` 2 sheet (`Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Report-Snapshot-Token`), hỗ trợ `expected_snapshot_token`, `template_id`, `record_history=true`.
- `GET /api/v1/reports/export.csv`: Tải trực tiếp tệp CSV UTF-8 BOM (`Content-Type: text/csv; charset=utf-8`), hỗ trợ cùng tham số ghim phiên bản và lưu lịch sử.
- `GET /api/v1/reports/workspace`: Trả danh sách mẫu báo cáo trong phạm vi quyền, lịch sử kết xuất gần nhất, các lịch chụp `REPORT_SNAPSHOT`, chính sách ủy quyền thư điện tử và nhật ký kiểm toán gửi thư.
- `POST /api/v1/reports/templates`, `PATCH /api/v1/reports/templates/{template_id}`, `DELETE /api/v1/reports/templates/{template_id}`: Quản lý mẫu báo cáo và tạo phiên bản bất biến tăng dần (`v1, v2, ...`).
- `POST /api/v1/reports/exports` & `GET /api/v1/reports/exports/{export_id}/download` (cùng `GET /api/v1/jobs/{job_id}/artifact`): Đưa yêu cầu tạo tệp `.xlsx`/`.csv` vào hàng đợi nền `PlatformJobWorker` và tải lại tệp sau khi kiểm tra SHA-256 + quyền truy cập hiện hành.
- `PUT /api/v1/reports/delivery-policy` & `POST /api/v1/reports/exports/{export_id}/deliver`: Cấu hình danh sách người nhận được ủy quyền (`reports:manage`) và thực thi gửi thư điện tử có kiểm toán fail-closed.
- `POST /api/v1/ai/insights` (`context_scope="reports"`): Tóm tắt theo yêu cầu cho cả 8 loại báo cáo (`assistant:use` + quyền đọc báo cáo tương ứng).
