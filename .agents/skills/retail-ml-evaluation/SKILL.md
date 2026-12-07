---
name: retail-ml-evaluation
description: >
  Đánh giá hiệu năng mô hình Machine Learning dự báo bán lẻ: tính toán MAE, RMSE, WAPE,
  so sánh đối chứng bắt buộc với các Baseline (Naive, Seasonal Naive, Moving Average),
  phân tích sai số theo từng bước horizon và xác định mô hình Champion.
---

# Retail ML Evaluation

## 1. Khi nào được kích hoạt

Kích hoạt skill này khi:
- Đánh giá hiệu quả mô hình dự báo doanh thu trên tập kiểm thử độc lập (Holdout Test Set).
- Đối chiếu mô hình Machine Learning phức tạp với các phương pháp Baseline đơn giản.
- Phân tích sai số dự báo theo từng ngày trong tương lai ($h = 1 \dots 7$).
- Lập báo cáo khoa học phục vụ tài liệu đồ án tốt nghiệp và giao diện người dùng.

## 2. Input cần thiết

- Ma trận giá trị thực tế $Y_{true}$ và giá trị dự báo $Y_{pred}$ trên cùng một tập kiểm thử.
- Danh sách các mô hình và baseline tham gia đánh giá.
- Khoảng thời gian kiểm định (`eval_period_start`, `eval_period_end`).

## 3. Các bước xử lý

1. **Tính toán bộ chỉ số chuẩn:**
   - **MAE (Mean Absolute Error):** Trung bình sai số tuyệt đối tính bằng VND.
   - **RMSE (Root Mean Squared Error):** Căn bậc hai trung bình bình phương sai số, phản ánh mức độ phạt các sai số đột biến.
   - **WAPE (Weighted Absolute Percentage Error):** Tỷ lệ $\frac{\sum |y - \hat{y}|}{\sum y}$; trả `null` (không xác định) khi $\sum y \le 0$, tuyệt đối không ép thành `0`.
   - **Zero-safe MAPE:** Chỉ tính trên các ô có doanh thu $> 0$ và ghi rõ `mape_valid_count` / `mape_skipped_count`.
2. **So sánh đối chứng với Baseline:**
   - Bắt buộc so sánh trên cùng tập kiểm thử với:
     - `Naive (t)`: Dự báo bằng quan sát gần nhất `y(T)`.
     - `Seasonal Naive (t+h-7)`: Dự báo bằng đúng 7 ngày tuần trước `[y(T-6) .. y(T)]`, không nội suy giữa hai đầu.
     - `Moving Average (MA-7)`: Dự báo bằng trung bình 7 ngày quá khứ.
   - Tính toán tỷ lệ cải thiện (%) của mô hình so với Naive baseline: $\frac{\text{MAE}_{naive} - \text{MAE}_{model}}{\text{MAE}_{naive}} \times 100\%$.
3. **Phân tích theo từng bước dự báo & Độ phủ khoảng dự báo:**
   - Đo lường MAE, RMSE, WAPE và độ phủ thực nghiệm (empirical coverage) cho từng bước $h \in [1..7]$ trên Holdout Test; báo cáo phần dư trung bình có dấu (`mean(actual - prediction)`).
4. **Xác định mô hình Champion trên Validation:**
   - Chọn mô hình (kể cả baseline nếu tốt hơn) theo MAE thấp nhất trên tập **Validation**; giữ nguyên `is_champion` trên bảng Holdout Test, không đổi theo kết quả tình cờ trên Test.

## 4. Checklist kiểm tra (DoD)

- [ ] Bảng so sánh có đủ kết quả của ít nhất 2 baseline và mô hình ML.
- [ ] Không tự tuyên bố accuracy cao khi chưa có kiểm định trên holdout test.
- [ ] Báo cáo trung thực nếu mô hình ML không vượt qua baseline.
