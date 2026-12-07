# Workflow: ML Experiment (Thực Nghiệm Machine Learning)

> Quy trình thiết kế, thử nghiệm và so sánh các thuật toán Machine Learning dự báo bán lẻ.

## 1. Mục tiêu & Phạm vi
- Thử nghiệm các giả thuyết mô hình hóa chuỗi thời gian bán lẻ (doanh thu ngày).
- Đánh giá khả năng dự báo của các mô hình tuyến tính (Ridge) và phi tuyến (HistGradientBoosting).
- Đảm bảo tính khoa học, khả năng tái lập và kiểm soát 100% data leakage.

## 2. Tiền điều kiện (Preconditions)
- Có tệp dữ liệu chuỗi thời gian đạt ngưỡng tối thiểu đồng bộ `SplitConfig` (mặc định $\ge 93$ ngày liên tục cho `H=7`, warm-up `14`, Train/Val/Cal/Test và embargo `7` ngày tại 3 ranh giới) trong `data/sources/` hoặc Gold `daily_revenue.parquet`.
- Môi trường ảo Python đã cài đặt đầy đủ `scikit-learn`, `pandas`, `numpy`, `joblib`.

## 3. Các bước thực hiện
1. **Kiểm tra dữ liệu đầu vào:** Kiểm tra cột, tiền tệ (VND), quy tắc Silver và ngày thiếu quan sát qua `ForecastingDatasetBuilder`.
2. **Trích xuất đặc trưng:** Sinh calendar features, đủ `lag_1..lag_7`, `lag_14` và rolling window bằng `FeatureEngineer` (`<= cutoff T`).
3. **Phân tách chuỗi thời gian có embargo:** Chia 4 tập `Train → Validation → Calibration → Holdout Test` bảo đảm `max(target_dates tập trước) < min(origin_dates tập sau)`.
4. **Chạy đối chứng Baseline:** Tính toán MAE/RMSE/WAPE cho `Naive`, `Seasonal Naive` (`[y(T-6)..y(T)]`) và `Moving Average`.
5. **Huấn luyện mô hình thực nghiệm:** Huấn luyện `DirectRidgeForecaster` và `DirectHistGradientBoostingForecaster` trên Train.
6. **Chọn mô hình trên Validation & Hiệu chuẩn trên Calibration:** Chọn mô hình tốt nhất (có thể là baseline) trên Validation; hiệu chuẩn khoảng dự báo trên tập Calibration riêng.
7. **Kiểm định cuối trên Holdout Test:** Báo cáo trung thực MAE, RMSE, WAPE, `mean_residual` có dấu và empirical coverage; ghi kết quả thử nghiệm vào thư mục output riêng (`--models-dir tmp/...`).

## 4. Checklist hoàn thành (Definition of Done)
- [ ] Quy trình chia tập dữ liệu đảm bảo không rò rỉ thông tin tương lai.
- [ ] Bảng kết quả thực nghiệm thể hiện rõ MAE, RMSE, WAPE và % cải thiện so với Baseline.
- [ ] Ghi lại kết quả vào `docs/ML_EXPERIMENTS.md`.
