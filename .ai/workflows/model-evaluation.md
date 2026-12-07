# Workflow: Model Evaluation (Kiểm Định & Đánh Giá Đối Chứng)

> Quy trình kiểm định chất lượng mô hình dự báo và so sánh đối chứng với các baseline chuẩn.

## 1. Mục tiêu & Phạm vi
- Đánh giá mô hình đang kích hoạt trên tập holdout độc lập.
- Xuất bảng so sánh đối chứng khoa học với các mô hình Baseline.
- Phân tích chi tiết sai số theo từng bước horizon ($h=1 \dots 7$).

## 2. Tiền điều kiện (Preconditions)
- Đã có mô hình được huấn luyện và lưu trong `data/models/active_model.json`.

## 3. Các bước thực hiện
1. **Chạy lệnh CLI Evaluate:**
   ```powershell
   Push-Location services/api
   .\.venv\Scripts\python.exe -m app.ml.cli evaluate
   Pop-Location
   ```
2. **Kiểm tra bảng kết quả:**
   - Quan sát MAE, RMSE, WAPE của mô hình được chọn so với Naive, Seasonal Naive và Moving Average.
   - Báo cáo trung thực % cải thiện (dương, 0 hoặc âm) và ghi nhận nếu một baseline đạt MAE thấp hơn trên Holdout Test; giữ `is_champion` theo lựa chọn Validation.
3. **Kiểm tra sai số theo bước & độ phủ khoảng dự báo:**
   - Xác nhận sai số từng bước từ Ngày +1 đến Ngày +7, `mean_residual` có dấu (`actual - prediction`) và `empirical_coverage` đo trên Holdout Test.
4. **Kiểm tra API Backend:**
   - Gửi yêu cầu `GET /api/v1/forecast/evaluation` và `GET /api/v1/forecast/models` để xác nhận dữ liệu trả về đúng định dạng JSON.

## 4. Checklist hoàn thành (Definition of Done)
- [ ] Bảng so sánh baseline thể hiện đầy đủ các chỉ số MAE, RMSE, WAPE.
- [ ] Endpoint `/api/v1/forecast/evaluation` trả về mã HTTP `200` và dữ liệu khớp với kết quả CLI.
