---
name: retail-analytics-engineering
description: >
  Mô hình hóa KPI bán lẻ, viết SQL phân tích với DuckDB trên Apache Parquet,
  xây dựng Gold datasets (daily_revenue, product_performance, sales_summary,
  forecasting_dataset), định nghĩa Data Dictionary và tích hợp truy vấn qua FastAPI.
---

# Retail Analytics Engineering

## 1. Trigger Conditions (Khi nào được kích hoạt)

Kích hoạt skill này khi:
- Thiết kế hoặc bổ sung các bảng tổng hợp tầng **Gold** trong `services/api/app/data_pipeline/aggregation/`.
- Viết truy vấn DuckDB SQL đọc trực tiếp từ các tệp `.parquet` tầng Silver/Gold.
- Chuẩn hóa định nghĩa KPI, công thức tính, từ điển dữ liệu (`docs/DATA_DICTIONARY.md`) hoặc chuẩn bị dataset chuỗi thời gian phục vụ AI sau này.
- Kết nối tầng truy cập dữ liệu của FastAPI (`AnalyticsDataRepository`) với Gold Parquet mà không làm gãy API contract hiện tại.

### Ví dụ kích hoạt
- *"Xây dựng câu lệnh DuckDB tổng hợp product_performance.parquet từ Silver valid_sales.parquet."*
- *"Bổ sung quy tắc kiểm tra chéo tổng doanh thu giữa daily_revenue và sales_summary trước khi publish."*
- *"Chuẩn hóa điều kiện tạo forecasting_dataset và cập nhật docs/DATA_DICTIONARY.md."*

## 2. Required Inputs

- Schema dữ liệu Silver (`valid_sales.parquet`) và yêu cầu đầu ra của Dashboard / API / AI.
- Các giả định nghiệp vụ trong `docs/UNCONFIRMED_REQUIREMENTS.md`.
- Interface repository và Pydantic schemas trong `services/api/app/modules/analytics/`.

## 3. Workflow (Các bước xử lý)

1. **Mô hình hóa KPI & Dataset Gold:**
   - Chỉ tính các chỉ số có dữ liệu thực tế hỗ trợ (`revenue = quantity * unit_price`, `order_count`, `quantity_sold`).
   - Không tự chế cột tồn kho, giá vốn, lợi nhuận hay khách hàng nếu nguồn đầu vào không có.
2. **Tổng hợp bằng DuckDB → Apache Parquet:**
   - Truy vấn Silver Parquet bằng DuckDB SQL rõ ràng, sắp xếp nhất quán (`ORDER BY date ASC`, `ORDER BY total_revenue DESC`).
   - Xuất kết quả sang vùng staging dưới định dạng Parquet.
3. **Kiểm tra điều kiện Dataset dự báo AI (`forecasting_dataset`):**
   - Chỉ tạo khi đáp ứng ngưỡng lịch sử tối thiểu (mặc định `>= 30` ngày dữ liệu phân biệt); nếu chưa đủ, ghi nhận trạng thái `SKIPPED_INSUFFICIENT_HISTORY` thay vì tạo dữ liệu dự báo giả.
4. **Đối chiếu số liệu & Expose an toàn qua FastAPI:**
   - Kiểm tra khớp 100% tổng doanh thu/số lượng giữa các bảng Gold trước khi promote.
   - Đọc Gold Parquet qua interface `AnalyticsDataRepository` (DuckDB read-only), trả `503 LAKEHOUSE_NOT_READY` nếu Gold chưa sẵn sàng, giữ nguyên contract `/api/v1/dashboard/*`.
5. **Cập nhật Data Dictionary:** Ghi rõ tên bảng, cột, kiểu dữ liệu, ý nghĩa, nguồn gốc và giả định nghiệp vụ vào `docs/DATA_DICTIONARY.md`.

## 4. Expected Output

- Các tệp Gold `.parquet` chuẩn hóa và manifest xác nhận hợp lệ.
- Lớp truy cập dữ liệu DuckDB sạch sẽ cho FastAPI mà không phá vỡ Web App.
- Tài liệu `docs/DATA_DICTIONARY.md` đầy đủ, trung thực.

## 5. Validation Checklist

- [ ] Mọi KPI đều có công thức tính và truy vết rõ về nguồn dữ liệu.
- [ ] `SUM(daily_revenue.revenue) == sales_summary.total_revenue == SUM(product_performance.total_revenue)`.
- [ ] Không tạo số liệu tồn kho/lợi nhuận/khách hàng giả khi nguồn không có.
- [ ] API `/api/v1/dashboard/*` giữ nguyên contract cho cả Web App và Mobile tương lai.
- [ ] Có unit/integration test đối chiếu kết quả truy vấn DuckDB trên Gold với dữ liệu nguồn.

## 6. Safety Rules (Không được thực hiện)

- Không chạy pipeline tổng hợp lại toàn bộ Bronze → Gold bên trong request API đọc dữ liệu.
- Không huấn luyện hoặc suy luận mô hình AI dự báo khi dữ liệu chưa đạt điều kiện chất lượng tối thiểu.
- Không tự sửa công thức KPI chính thức của doanh nghiệp khi chưa xác nhận; ghi rõ là giả định tạm thời nếu chưa được duyệt.
