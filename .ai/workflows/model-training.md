# Workflow: Model Training (Huấn Luyện & Đóng Gói Mô Hình)

> Quy trình chuẩn hóa việc huấn luyện mô hình dự báo từ dòng lệnh và lưu trữ artifact.

## 1. Mục tiêu & Phạm vi
- Thực thi pipeline huấn luyện hoàn chỉnh thông qua CLI `python -m app.ml.cli train`.
- Đóng gói mô hình binary, tính toán mã băm SHA-256 và sinh metadata JSON tương ứng.
- Tuyệt đối không huấn luyện mô hình bên trong HTTP request thông thường.

## 2. Tiền điều kiện (Preconditions)
- Tệp dữ liệu nguồn (`.csv` hoặc `.parquet`) đã qua kiểm định chất lượng.
- Thư mục lưu trữ artifact `data/models/` có quyền ghi.

## 3. Các bước thực hiện
1. **Kích hoạt môi trường Python:** Mở terminal PowerShell, chuyển vào `services/api`.
2. **Chạy lệnh CLI Training (ghi vào thư mục thử nghiệm khi chưa duyệt phát hành):**
   ```powershell
   .\.venv\Scripts\python.exe -m app.ml.cli train --source data/sources/benchmark_retail_120d.csv --models-dir tmp/experiment_models --model auto --seed 42
   ```
3. **Theo dõi log huấn luyện:**
   - Kiểm tra log xác nhận số ngày dữ liệu (`total_days >= 93` mặc định) và phân loại nguồn.
   - Kiểm tra kết quả chọn Champion trên tập Validation (có thể là baseline).
   - Kiểm tra đường dẫn lưu trữ file artifact (`.joblib`), metadata (`_metadata.json` có `protocol_version: "target-aware-h7-v1"`), `latest_forecast.json` và `latest_evaluation.json`.
4. **Kiểm tra file phát sinh:**
   - Xác nhận file `.joblib` được tạo trong `data/models/`.
   - Xác nhận file `_metadata.json` chứa đúng SHA-256 của file `.joblib`.
   - Xác nhận file `active_model.json` trỏ đến mô hình mới.

## 4. Checklist hoàn thành (Definition of Done)
- [ ] Lệnh CLI chạy thành công với exit code `0`.
- [ ] Con trỏ `active_model.json` trỏ đến mô hình vừa huấn luyện.
- [ ] Pre-generate file `latest_forecast.json` và `latest_evaluation.json`.
