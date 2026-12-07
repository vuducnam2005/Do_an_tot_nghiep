---
name: retail-data-engineering
description: >
  Thiết kế, phát triển và kiểm thử pipeline xử lý dữ liệu bán lẻ theo batch
  (Bronze ingestion, Silver validation/cleaning, Gold publishing), xử lý bản ghi
  lỗi, chống trùng lặp khi chạy lại và kiểm soát chất lượng dữ liệu bằng Python,
  DuckDB và Apache Parquet.
---

# Retail Data Engineering

## 1. Trigger Conditions (Khi nào được kích hoạt)

Kích hoạt skill này khi:
- Xây dựng hoặc mở rộng batch pipeline nhập dữ liệu bán lẻ (CSV, dữ liệu xuất từ PostgreSQL hoặc nguồn nghiên cứu).
- Cài đặt quy tắc kiểm tra dữ liệu đầu vào, xử lý thiếu cột, sai kiểu dữ liệu, trùng lặp bản ghi hoặc tách `rejected_records`.
- Cải thiện tính idempotency khi chạy lại pipeline hoặc bổ sung test dữ liệu cho `services/api/app/data_pipeline/`.

### Ví dụ kích hoạt
- *"Thêm bước kiểm tra dữ liệu trùng lặp và tách bản ghi lỗi trong pipeline Silver."*
- *"Viết test đảm bảo chạy lại pipeline không nhân đôi doanh thu ở Gold."*
- *"Cấu hình CLI chạy pipeline Bronze → Silver → Gold với đường dẫn tương đối trên Windows."*

## 2. Required Inputs

- Tệp dữ liệu nguồn hoặc đặc tả schema đầu vào (`data/`, `docs/DATA_DICTIONARY.md`).
- Cấu hình đường dẫn Lakehouse trong `services/api/app/data_pipeline/config.py`.
- Quy ước chất lượng dữ liệu hiện tại trong `docs/DATA_QUALITY.md` và `docs/UNCONFIRMED_REQUIREMENTS.md`.

## 3. Workflow (Các bước xử lý)

1. **Extract & Bronze Ingestion:**
   - Tính checksum SHA-256 của tệp nguồn trước khi sao chép vào vùng `bronze/`.
   - Ghi nhận `batch_id`, `source_name`, `data_classification`, `input_row_count` và thời điểm nhập.
   - Không sửa file gốc và không ghi đè các batch Bronze đã tồn tại.
2. **Silver Validation & Cleaning:**
   - Kiểm tra sự có mặt của toàn bộ cột bắt buộc trước khi đọc từng dòng.
   - Chuẩn hóa khoảng trắng, ngày ISO (`YYYY-MM-DD`), số nguyên `quantity > 0`, số thập phân chính xác (`Decimal`) cho `unit_price >= 0`.
   - Tách bản ghi lỗi vào `rejected_records.parquet` kèm `error_code` và `error_reason`; **tuyệt đối không xóa âm thầm**.
   - Xuất `data_quality_report` và kiểm tra ngưỡng `quality_gate_passed`.
3. **Gold Aggregation & Atomic Publish:**
   - Chỉ tổng hợp và ghi vào thư mục tạm `_staging/<gold_run_id>/` khi Silver vượt qua quality gate.
   - Kiểm tra đối chiếu chéo các tổng (`daily_revenue` vs `sales_summary` vs `product_performance`).
   - Ghi đè atomic sang thư mục `gold/` đang hoạt động và lưu `lineage` / `published_gold_manifest.json`.
4. **Testing:** Viết và chạy `pytest` cho trường hợp hợp lệ, thiếu cột, sai kiểu, trùng lặp, dữ liệu rỗng, chạy lại nhiều lần và thất bại giữa chừng không ghi đè Gold cũ.

## 4. Expected Output

- Code pipeline module hóa rõ ràng trong `services/api/app/data_pipeline/`.
- Parquet artifacts tại `data/lake/{bronze,silver,gold}/` (bỏ qua khỏi Git theo `.gitignore`).
- Báo cáo chất lượng (`data/quality/`) và lineage metadata (`data/metadata/`).
- Bộ kiểm thử `pytest` pass 100%.

## 5. Validation Checklist

- [ ] Bronze giữ nguyên bản gốc và ghi đủ checksum, `batch_id`, `data_classification`.
- [ ] Bản ghi lỗi được cách ly vào `rejected_records.parquet` và thống kê trong quality report.
- [ ] Chạy lại pipeline trên cùng tệp nguồn không nhân đôi số liệu ở Silver hoặc Gold.
- [ ] Nếu Silver/Gold validation thất bại, dataset Gold đang hoạt động trước đó không bị ghi đè.
- [ ] Không hardcode đường dẫn máy cá nhân; chạy được qua CLI trên Windows PowerShell.

## 6. Safety Rules (Không được thực hiện)

- Không xóa âm thầm dữ liệu lỗi khi chưa lưu `rejected_records` và báo cáo.
- Không sửa trực tiếp file nguồn gốc hoặc ghi đè batch Bronze lịch sử.
- Không chạy toàn bộ batch pipeline nặng ngay trong HTTP request của FastAPI.
- Không cài hạ tầng nặng (Spark, Airflow, Kafka, MinIO) khi Lightweight Lakehouse vẫn đáp ứng tốt.
