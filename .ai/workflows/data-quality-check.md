# Workflow: Data Quality Check (Đánh Giá Chất Lượng & Cách Ly Bản Ghi Lỗi)

> Tài liệu quy trình kiểm tra chất lượng dữ liệu tầng **Silver**, cách ly bản ghi lỗi và quyết định chặn/mở cổng publish sang tầng **Gold**.

## Trigger
Sau khi có batch mới ở tầng **Bronze**, trước khi xây dựng hoặc cập nhật dữ liệu phân tích ở tầng **Gold**, hoặc khi cần bổ sung quy tắc kiểm tra dữ liệu mới.

## Preconditions
- Tồn tại batch Bronze hợp lệ (`bronze_metadata.json` và `raw.csv`).
- Quy tắc kiểm tra và các giả định nghiệp vụ đã được khai báo rõ trong `services/api/app/data_pipeline/validation/rules.py` và `docs/DATA_QUALITY.md`.

## Steps
1. **Kiểm tra cấu trúc cột (Schema Check):** Xác minh header chứa đủ toàn bộ cột bắt buộc (`order_id`, `order_date`, `product_id`, `product_name`, `category`, `quantity`, `unit_price`).
2. **Chuẩn hóa & Kiểm tra từng bản ghi:**
   - Làm sạch khoảng trắng, chuẩn hóa `category`/`channel` mặc định nếu trống.
   - Kiểm tra ngày hợp lệ ISO `YYYY-MM-DD`, `quantity` nguyên `> 0`, `unit_price >= 0`.
   - Phát hiện bản ghi trùng `(order_id, product_id)` (`DUPLICATE_LINE_ITEM`) và gắn cảnh báo với giá bằng 0 (`ZERO_PRICE_PROMO_WARNING`).
3. **Phân tách Valid & Rejected:**
   - Ghi bản ghi đạt chuẩn vào `valid_sales.parquet`.
   - Ghi toàn bộ bản ghi không đạt vào `rejected_records.parquet` kèm `row_number`, `error_code`, `error_reason` và payload gốc (**không xóa âm thầm**).
4. **Tính chỉ số chất lượng & Quality Gate:**
   - Tính `input_row_count`, `valid_row_count`, `rejected_row_count`, `rejection_rate`, `error_breakdown`.
   - Đánh giá `quality_gate_passed`: thất bại nếu thiếu cột bắt buộc, tập dữ liệu rỗng, `valid_row_count == 0`, hoặc `rejection_rate > max_rejection_rate`.
5. **Xuất báo cáo:** Ghi `data/quality/<batch_id>_quality_report.json` và cập nhật `data/quality/latest_quality_report.json`.

## Testing
- Chạy `pytest` với đầy đủ dữ liệu lỗi giả lập: thiếu cột, thiếu giá trị, sai kiểu số/ngày, số lượng âm, trùng dòng, file rỗng và vượt ngưỡng rejection rate.

## Deliverables
- Tệp `valid_sales.parquet` và `rejected_records.parquet` tại `data/lake/silver/sales/batch=<batch_id>/`.
- Tệp báo cáo chất lượng JSON tại `data/quality/`.

## Completion Criteria
- [ ] `valid_row_count + rejected_row_count == input_row_count` (khi header hợp lệ).
- [ ] Không có bản ghi lỗi bị bỏ qua im lặng mà không có lý do trong `rejected_records.parquet`.
- [ ] Nếu `quality_gate_passed == false`, pipeline phải dừng và không được ghi đè Gold đang hoạt động.
