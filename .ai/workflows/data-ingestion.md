# Workflow: Data Ingestion (Tiếp Nhận Dữ Liệu Nguồn Vào Tầng Bronze)

> Tài liệu quy trình tiếp nhận dữ liệu đầu vào vào tầng **Bronze** của Lightweight Lakehouse. Yêu cầu agent thực hiện bằng ngôn ngữ tự nhiên (ví dụ: *"Áp dụng quy trình `.ai/workflows/data-ingestion.md` để nhập nguồn dữ liệu bán hàng mới"*). Không giả định file này tự động là slash command.

## Trigger
Khi có tệp dữ liệu nguồn mới (CSV/Excel hoặc trích xuất từ PostgreSQL) cần đưa vào vùng lưu trữ gốc `data/lake/bronze/` để phục vụ làm sạch và phân tích.

## Preconditions
- Xác định rõ đường dẫn tệp nguồn tương đối so với project root (ví dụ `data/demo_sales.csv` hoặc tệp trong `data/sources/`).
- Xác định rõ phân loại dữ liệu: `REAL_DATA`, `DEMO_SYNTHETIC_DATA`, hoặc `EXTERNAL_RESEARCH_DATA`.
- Môi trường Python `services/api/.venv` đã cài đặt đầy đủ dependencies.

## Steps
1. **Kiểm tra nguồn dữ liệu:** Xác nhận tệp tồn tại, đúng định dạng mong muốn và không chứa thông tin nhạy cảm/PII ngoài phạm vi phân tích.
2. **Tính checksum & đếm dòng:** Tính `SHA-256` của tệp nguồn và đếm số dòng dữ liệu (`input_row_count`).
3. **Kiểm tra trùng lặp batch:** Đối chiếu `(source_name, source_checksum_sha256, data_classification)` trong `data/metadata/bronze_index.json` để tránh tạo bản sao dư thừa khi chưa bật `--force-new-batch`.
4. **Lưu trữ bất biến vào Bronze:** Sao chép nguyên trạng (byte-for-byte) tệp nguồn vào `data/lake/bronze/sales/batch=<batch_id>/raw.csv`; tuyệt đối không sửa tệp gốc và không ghi đè batch cũ.
5. **Ghi metadata & index:** Tạo `bronze_metadata.json` trong thư mục batch và cập nhật `data/metadata/bronze_index.json`.

## Testing
- Kiểm tra tệp `raw.csv` trong Bronze có `SHA-256` trùng khớp 100% với tệp gốc.
- Chạy `pytest` kiểm tra case nhập mới và case chạy lại không ghi đè batch trước đó (`REUSED_EXISTING_BATCH`).

## Deliverables
- Thư mục batch bất biến `data/lake/bronze/sales/batch=<batch_id>/` gồm `raw.csv` và `bronze_metadata.json`.
- Bản ghi cập nhật trong `data/metadata/bronze_index.json`.

## Completion Criteria
- [ ] Tệp gốc không bị chỉnh sửa; dữ liệu Bronze khớp hoàn toàn checksum nguồn.
- [ ] Metadata ghi đủ `batch_id`, `source_name`, `data_classification`, `source_checksum_sha256`, `input_row_count`, `ingested_at`, `status`.
- [ ] Các lần import trước vẫn được giữ nguyên vẹn.
