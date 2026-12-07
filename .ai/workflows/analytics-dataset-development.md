# Workflow: Analytics Dataset Development (Xây Dựng Gold Datasets Cho KPI & AI)

> Tài liệu quy trình định nghĩa, kiểm chứng và công bố các bảng dữ liệu phân tích tầng **Gold** phục vụ Dashboard API, phân tích kinh doanh và chuẩn bị dữ liệu AI.

## Trigger
Khi cần thêm bảng tổng hợp mới ở tầng Gold (hoặc mở rộng cột/KPI trên `daily_revenue`, `product_performance`, `sales_summary`, `forecasting_dataset`) và cung cấp qua FastAPI.

## Preconditions
- Nguồn dữ liệu Silver đã sạch và có `valid_sales.parquet` vượt qua quality gate.
- Đã đối chiếu các giả định nghiệp vụ trong [docs/UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md) và từ điển dữ liệu [docs/DATA_DICTIONARY.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DATA_DICTIONARY.md).

## Steps
1. **Kiểm tra tính khả dụng dữ liệu nguồn:** Xác nhận mọi trường của dataset mới đều tính được trực tiếp từ Silver; tuyệt đối không tự tạo dữ liệu tồn kho, giá vốn, lợi nhuận hay khách hàng nếu nguồn không có.
2. **Áp dụng ngưỡng tối thiểu (với Forecasting Dataset):** Chỉ tạo `forecasting_dataset.parquet` khi độ dài chuỗi thời gian đạt tối thiểu (mặc định `>= 30` ngày); nếu thiếu dữ liệu, ghi nhận `SKIPPED_INSUFFICIENT_HISTORY`.
3. **Viết truy vấn DuckDB → Parquet:** Viết câu lệnh SQL tổng hợp trong `services/api/app/data_pipeline/aggregation/gold.py`, ghi ra `_staging/` với các cột lineage (`data_classification`, `silver_run_id`, `bronze_batch_id`).
4. **Kiểm tra chéo Gold Quality Check:** Đối chiếu tổng doanh thu, tổng số lượng bán và tổng đơn hàng giữa các bảng Gold trước khi promote.
5. **Tích hợp Analytics Data Access (`repository.py`):** Mở rộng `AnalyticsDataRepository` và endpoint `/api/v1/...` (read-only) nếu cần, giữ nguyên API contract cũ của Web App và Mobile tương lai.
6. **Cập nhật tài liệu:** Cập nhật schema, công thức KPI và giả định vào `docs/DATA_DICTIONARY.md`.

## Testing
- Kiểm tra schema Parquet thực tế (tên cột, kiểu dữ liệu, số dòng) qua DuckDB `DESCRIBE`.
- Viết test `pytest` đối chiếu số liệu Gold với tập kiểm thử đã tính tay và test điều kiện ngưỡng `forecasting_dataset`.

## Deliverables
- File Parquet ở `data/lake/gold/` (tạo bởi pipeline) và cập nhật `published_gold_manifest.json`.
- Interface/endpoint đọc dữ liệu từ Gold ở FastAPI cùng test `pytest`.
- Bảng mô tả dataset trong `docs/DATA_DICTIONARY.md`.

## Completion Criteria
- [ ] Truy vấn được Gold Parquet bằng DuckDB SQL và qua FastAPI `/api/v1/...`.
- [ ] Các chỉ số tổng hợp khớp chéo 100% với Silver hợp lệ.
- [ ] Không tự bịa cột nghiệp vụ hoặc tạo dữ liệu dự báo khi chưa đủ dữ liệu lịch sử.
