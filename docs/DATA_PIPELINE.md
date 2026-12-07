# Tài Liệu Data Pipeline (Bronze → Silver → Gold)

> Mô tả kiến trúc kỹ thuật, hợp đồng dữ liệu vào/ra, cách thực thi qua CLI trên Windows PowerShell và cơ chế xử lý lỗi an toàn của pipeline Phase 02.

---

## 1. Kiến Trúc Module Trong `services/api/app/data_pipeline/`

| Thành phần | Đường dẫn | Nhiệm vụ |
|---|---|---|
| Cấu hình đường dẫn | `config.py` (`PipelinePaths`) | Định nghĩa thư mục Bronze, Silver, Gold, staging, metadata, lineage, quality theo đường dẫn tương đối |
| Data Contracts | `schemas.py` | Định nghĩa các Pydantic models: `BronzeBatchMetadata`, `RejectedRecord`, `DataQualityReport`, `SilverTransformResult`, `GoldDatasetArtifact`, `LineageRecord`, `PipelineRunResult` |
| Bronze Ingestion | `ingestion/bronze.py` | Tính SHA-256, đếm dòng, kiểm tra tái sử dụng batch cùng checksum hoặc tạo batch mới bất biến |
| Silver Validation | `validation/rules.py` | Chuẩn hóa kiểu, tách bản ghi hợp lệ và bản ghi lỗi (`rejected_records`), ghi nhận cảnh báo và giả định |
| Silver Transformation | `transformation/silver.py` | Ghi `valid_sales.parquet` và `rejected_records.parquet` theo Arrow schema cố định, đánh giá quality gate và xuất JSON report |
| Gold Aggregation | `aggregation/gold.py` | Dùng DuckDB đọc Silver Parquet, tổng hợp sang `_staging/`, kiểm tra đối chiếu chéo, publish atomic và ghi lineage |
| Orchestrator & CLI | `pipeline.py`, `cli.py` | Điều phối toàn bộ chu trình batch và cung cấp giao diện dòng lệnh chạy trên Windows/PowerShell |

---

## 2. Hợp Đồng Dữ Liệu Đầu Vào & Đầu Ra

### Đầu vào nguồn CSV (Bronze)
- Yêu cầu các cột bắt buộc: `order_id`, `order_date`, `product_id`, `product_name`, `category`, `quantity`, `unit_price`.
- Cột tùy chọn: `channel` (nếu thiếu hoặc trống sẽ chuẩn hóa thành `"Không xác định"` ở Silver).

### Đầu ra Silver (`data/lake/silver/sales/batch=<batch_id>/`)
- `valid_sales.parquet`: Đã chuẩn hóa `order_date` (`DATE32`), `quantity` (`INT64`), `unit_price` (`DECIMAL(18,2)`), `line_revenue` (`INT64`), kèm `bronze_batch_id`, `data_classification`, `source_row_number`.
- `rejected_records.parquet`: Chứa các dòng không hợp lệ với `row_number`, `error_code`, `error_reason`, `raw_order_id`, `raw_product_id`, `raw_payload_json`.

### Đầu ra Gold (`data/lake/gold/`)
- `daily_revenue.parquet`
- `product_performance.parquet`
- `sales_summary.parquet`
- `forecasting_dataset.parquet` (chỉ tạo khi số ngày lịch sử khác nhau `>= min_forecasting_days`, mặc định `30`)

---

## 3. Cách Chạy Pipeline Trên Windows PowerShell

Từ thư mục gốc `D:\luufilecode\DoAnTotNghiep`:

```powershell
# Chạy full pipeline Bronze -> Silver -> Gold cho dữ liệu mẫu
Push-Location services/api
.\.venv\Scripts\python.exe -m app.data_pipeline.cli run --source data/demo_sales.csv --classification DEMO_SYNTHETIC_DATA
Pop-Location
```

Các tùy chọn hỗ trợ:
- `--source <relative_or_abs_path>`: Đường dẫn tệp CSV đầu vào.
- `--classification <REAL_DATA|DEMO_SYNTHETIC_DATA|EXTERNAL_RESEARCH_DATA>`: Phân loại dữ liệu nguồn.
- `--force-new-batch`: Tạo `batch_id` Bronze mới ngay cả khi checksum trùng batch cũ.
- `--max-rejection-rate <float>`: Ngưỡng tỷ lệ lỗi tối đa (mặc định `0.5`).
- `--min-forecasting-days <int>`: Số ngày lịch sử tối thiểu để sinh `forecasting_dataset.parquet` (mặc định `30`).

Kiểm tra trạng thái manifest Gold & báo cáo chất lượng gần nhất:
```powershell
Push-Location services/api
.\.venv\Scripts\python.exe -m app.data_pipeline.cli status
Pop-Location
```

---

## 4. Xử Lý Lỗi, Idempotency & Nguyên Tắc An Toàn

1. **Không sửa hoặc ghi đè Bronze:** Tệp gốc không bao giờ bị sửa; mỗi batch lưu trong thư mục riêng `batch=<batch_id>/`. Khi chạy lại cùng tệp nguồn không đổi checksum (và không bật `--force-new-batch`), Bronze trả trạng thái `REUSED_EXISTING_BATCH`.
2. **Không nhân đôi kết quả Gold:** Tầng Gold luôn tính lại trọn vẹn từ batch Silver vừa xử lý chứ không append mù quáng vào file Parquet cũ.
3. **Chặn publish khi lỗi (Fail-closed):**
   - Nếu thiếu cột bắt buộc, file rỗng, không còn dòng hợp lệ nào hoặc `rejection_rate > max_rejection_rate`, pipeline trả `status="FAILED"` (exit code `1`) và **dừng trước bước Gold**.
   - Nếu kiểm tra bất biến ở vùng `_staging/` thất bại (`SUM(daily) != summary` hoặc `SUM(product) != summary`), vùng staging được dọn dẹp và dataset Gold đang hoạt động trước đó **không bị ghi đè**.
4. **Không chạy pipeline trong HTTP request:** FastAPI chỉ đọc dữ liệu Gold đã publish qua DuckDB.
