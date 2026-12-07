---
name: retail-ml-engineering
description: >
  Xây dựng, bảo trì và mở rộng pipeline Machine Learning dự báo bán lẻ (dataset builder,
  feature engineering shifted không rò rỉ dữ liệu, direct multi-step forecasting,
  Scikit-learn Ridge & HistGradientBoosting, lưu trữ artifact kèm SHA-256).
---

# Retail ML Engineering

## 1. Khi nào được kích hoạt

Kích hoạt skill này khi:
- Triển khai, chỉnh sửa hoặc tối ưu hóa pipeline huấn luyện Machine Learning dự báo bán lẻ trong `services/api/app/ml/`.
- Xây dựng đặc trưng thời gian (calendar, lags, rolling statistics) tuân thủ nghiêm ngặt nguyên tắc không data leakage.
- Cấu hình mô hình Scikit-learn (Ridge Regression, HistGradientBoostingRegressor) theo chiến lược Direct Multi-step Forecasting ($H=7$).
- Quản lý model artifact (`joblib`), sinh metadata JSON và kiểm tra tính toàn vẹn (checksum).

## 2. Input cần thiết

- Tệp dữ liệu chuỗi thời gian hoặc Gold dataset (`daily_revenue.parquet` hoặc benchmark CSV).
- Chân trời dự báo (`horizon = 7` ngày) và danh sách đặc trưng cần tính toán.
- Ràng buộc kỹ thuật: không tách microservice, tích hợp trong FastAPI Modular Monolith.

## 3. Các bước xử lý

1. **Chuẩn bị dữ liệu (Dataset Builder):**
   - Ưu tiên đọc Gold `daily_revenue.parquet` (không nhầm với `forecasting_dataset.parquet` cấp ngày/SKU) hoặc benchmark CSV có áp dụng đầy đủ quy tắc kiểm tra Silver (cách ly đơn hủy, trùng `(order_id, product_id)`, số lượng âm/0, giữ khuyến mãi giá 0, từ chối trộn/ngoại tệ chưa hỗ trợ ngoài VND và mặc định không tự fill 0 ngày thiếu quan sát).
   - Kiểm tra ngưỡng tối thiểu đồng bộ với `SplitConfig` (`DEFAULT_SPLIT_CONFIG`): với cấu hình mặc định `H=7`, warm-up `14`, `Train>=10`, `Validation=14`, `Calibration=14`, `Test=14` và embargo `7` ngày tại 3 ranh giới, cần tối thiểu **93 ngày liên tục** (73 origins); nếu thiếu, dừng lại và thông báo `INSUFFICIENT_DATA`.
2. **Khai phá đặc trưng (Feature Engineering):**
   - Calendar features: `day_of_week`, `day_of_month`, `month`, `is_weekend`.
   - Lag features: `lag_1` ($y_T$), `lag_2` ($y_{T-1}$), `lag_3` ($y_{T-2}$), `lag_4` ($y_{T-3}$), `lag_5` ($y_{T-4}$), `lag_6` ($y_{T-5}$), `lag_7` ($y_{T-6}$), `lag_14` ($y_{T-13}$).
   - Rolling statistics: `rolling_mean_7`, `rolling_std_7` tính trên cửa sổ $[T-6 \dots T]$.
   - Mọi đặc trưng tại mốc dự báo $T$ chỉ dùng dữ liệu $\le T$.
3. **Phân tách thời gian theo ngày nhãn (Target-aware Split):**
   - Chia tập theo thứ tự thời gian nghiêm ngặt: Train $\to$ Validation $\to$ Calibration $\to$ Holdout Test, bảo đảm `max(target_dates tập trước) < min(origin_dates tập sau)` tại mọi ranh giới (embargo `H=7` origins).
   - Tuyệt đối không dùng `train_test_split` xáo trộn ngẫu nhiên.
4. **Huấn luyện mô hình Direct Multi-step & Calibration:**
   - Huấn luyện 7 mô hình riêng biệt cho từng bước $h \in [1..7]$ trên Train; chọn mô hình trên Validation; hiệu chuẩn khoảng tin cậy riêng trên tập Calibration cho mô hình được chọn.
5. **Đóng gói Artifact & Metadata:**
   - Lưu model binary bằng `joblib.dump` vào thư mục chỉ định (`--models-dir`, mặc định `data/models/`).
   - Tính toán SHA-256 checksum của file binary và ghi vào `metadata.json` kèm `protocol_version: "target-aware-h7-v1"`.
   - Chỉ cập nhật `active_model.json` sau khi artifact, metadata, forecast và evaluation đã tạo và kiểm tra hợp lệ.

## 4. Checklist kiểm tra (DoD)

- [ ] Không có đặc trưng nào đọc dữ liệu sau thời điểm cutoff $T$.
- [ ] Mọi scaler/imputer chỉ được `fit` trên tập Train.
- [ ] File artifact có metadata đầy đủ và checksum khớp 100%.
- [ ] Chạy pass toàn bộ test case liên quan trong `services/api/tests/ml/test_phase04_forecasting.py`.
