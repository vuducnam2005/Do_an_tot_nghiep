# Tài Liệu Chất Lượng Dữ Liệu & Truy Vết Nguồn (Data Quality & Lineage)

> Quy chuẩn kiểm tra chất lượng dữ liệu tầng Silver, cách ly bản ghi lỗi, đánh giá ngưỡng publish Gold và lưu vết nguồn gốc (Data Lineage).

---

## 1. Các Quy Tắc Kiểm Tra Tầng Silver (`validation/rules.py`)

| Mã kiểm tra | Điều kiện áp dụng | Hành động | Phân loại |
|---|---|---|---|
| `MISSING_HEADER` / `MISSING_REQUIRED_COLUMNS` | Tệp CSV trống header hoặc thiếu bất kỳ cột bắt buộc nào (`order_id`, `order_date`, `product_id`, `product_name`, `category`, `quantity`, `unit_price`) | Fail toàn batch (`quality_gate_passed = false`) | Schema Rule |
| `MISSING_REQUIRED_FIELD` | `order_id`, `product_id` hoặc `product_name` rỗng sau khi trim | Đưa bản ghi vào `rejected_records.parquet` | Completeness |
| `INVALID_DATE` | `order_date` không đúng ISO `YYYY-MM-DD` hoặc nhỏ hơn `2000-01-01` | Đưa bản ghi vào `rejected_records.parquet` | Validity |
| `INVALID_QUANTITY` | `quantity` không phải số nguyên hoặc `<= 0` | Đưa bản ghi vào `rejected_records.parquet` | `ASSUMPTION` (chưa hỗ trợ đơn hoàn/âm ở Phase 02) |
| `INVALID_UNIT_PRICE` | `unit_price` không phải số hợp lệ, NaN/Inf hoặc `< 0` | Đưa bản ghi vào `rejected_records.parquet` | Validity |
| `DUPLICATE_LINE_ITEM` | Trùng cặp `(order_id, product_id)` đã xuất hiện trước đó trong cùng batch | Giữ bản ghi đầu tiên, đưa bản ghi lặp vào `rejected_records.parquet` | `ASSUMPTION` (chống cộng trùng doanh thu) |
| `ZERO_PRICE_PROMO_WARNING` | `unit_price == 0` với `quantity > 0` | Giữ ở `valid_sales.parquet`, cộng vào `warning_breakdown` | Anomaly Warning |

> **Nguyên tắc vàng:** Tuyệt đối không xóa âm thầm các bản ghi không hợp lệ. Toàn bộ bản ghi bị loại đều được lưu cùng số dòng gốc (`row_number`) và payload JSON gốc trong `rejected_records.parquet`.

---

## 2. Chỉ Số Trong Báo Cáo Chất Lượng (`DataQualityReport`)

Mỗi lần chạy Silver tạo báo cáo JSON tại `data/quality/<batch_id>_quality_report.json` và cập nhật `data/quality/latest_quality_report.json` gồm các trường:
- `batch_id`, `silver_run_id`
- `source_name`, `source_checksum_sha256`, `data_classification`
- `checked_at`
- `input_row_count`, `valid_row_count`, `rejected_row_count`, `rejection_rate`
- `warning_count`, `error_breakdown`, `warning_breakdown`
- `assumptions_applied`
- `quality_gate_passed`, `failure_reason`

### Điều kiện vượt Quality Gate để được phép tạo Gold
1. Không thiếu cột bắt buộc (`missing_columns == []`).
2. `input_row_count > 0` và `valid_row_count > 0`.
3. `rejection_rate <= max_rejection_rate` (mặc định `0.5`).

---

## 3. Kiểm Tra Bất Biến Tầng Gold (`_verify_staged_gold_invariants`)

Trước khi promote từ `data/lake/gold/_staging/<gold_run_id>/` sang `data/lake/gold/`, DuckDB chạy kiểm tra bắt buộc trên các file Parquet staging:
- `SUM(daily_revenue.revenue) == sales_summary.total_revenue`
- `SUM(daily_revenue.quantity_sold) == sales_summary.total_quantity_sold`
- `SUM(product_performance.total_revenue) == sales_summary.total_revenue`
- `SUM(product_performance.total_quantity_sold) == sales_summary.total_quantity_sold`
- `sales_summary.total_revenue >= 0`, `total_orders > 0`, `total_quantity_sold > 0`.

---

## 4. Cơ Chế Data Lineage

Mỗi lần publish Gold thành công ghi một hồ sơ lineage tại `data/metadata/lineage/<gold_run_id>.json` và cập nhật `data/metadata/published_gold_manifest.json`:
- **Truy vết xuôi & ngược:** `source_name` (`source_checksum_sha256`) → `bronze_batch_id` → `silver_run_id` → `gold_run_id` → danh sách từng bảng Gold (`parquet_relpath`, `row_count`, `schema_columns`, `status`).
- Ngoài ra, mỗi dòng trong cả Silver và Gold đều mang trực tiếp cột `bronze_batch_id` (và `silver_run_id` ở Gold) cùng `data_classification` để truy vấn trực tiếp qua SQL.
