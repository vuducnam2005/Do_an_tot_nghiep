---
name: retail-ai-research
description: >
  Thiết kế phương pháp nghiên cứu và đánh giá mô hình AI/ML (dự báo nhu cầu,
  doanh thu bán lẻ bằng Python + Pandas + Scikit-learn) có baseline đối chứng,
  kiểm soát data leakage và chỉ số sai số chuẩn MAE, RMSE, MAPE.
---

# Retail AI Research

## 1. Khi nào được kích hoạt

Kích hoạt skill này khi:
- Lập kế hoạch hoặc thiết kế pipeline nghiên cứu mô hình dự báo (Forecasting) hoặc gợi ý quyết định (Decision Support).
- Đánh giá chất lượng dữ liệu lịch sử (`data/*.csv` hoặc bảng giao dịch từ PostgreSQL ở phase sau).
- Lựa chọn baseline đối chứng, chiến lược chia tập huấn luyện theo thời gian (time-based split), và bộ chỉ số đánh giá (MAE, RMSE, MAPE).
- Kiểm tra xem một tính năng mới có nguy cơ bị data leakage hoặc ngộ nhận thống kê đơn giản là AI hay không.

### Ví dụ kích hoạt
- *"Lập tài liệu phương pháp đánh giá bài toán dự báo doanh thu theo ngày cho Phase sau."*
- *"Kiểm tra tập dữ liệu hiện tại có đủ độ dài chuỗi thời gian để train mô hình ML chưa."*
- *"Đề xuất baseline và metric đánh giá cho bài toán dự báo nhu cầu theo SKU."*

## 2. Input cần thiết

- Mục tiêu bài toán kinh doanh (dự báo gì, chân trời dự báo bao lâu, đơn vị phân tích nào).
- Đặc tả dữ liệu hiện có (số dòng, khoảng thời gian, tần suất, missing values, outliers).
- `AGENTS.md` và `docs/UNCONFIRMED_REQUIREMENTS.md`.

## 3. Các bước xử lý

1. **Xác định rõ bài toán dự báo / ra quyết định:**
   - Làm rõ target variable (ví dụ: doanh thu ngày hoặc số lượng bán theo SKU/ngày), horizon (`h = 7`, `14`, `30` ngày) và quyết định nghiệp vụ đi kèm (nhập hàng, cảnh báo tồn kho).
2. **Kiểm toán chất lượng dữ liệu trước mô hình hóa:**
   - Kiểm tra độ dài chuỗi thời gian, ngày bị khuyết (zero-sales vs missing records), tính mùa vụ, khuyến mãi và outliers.
   - Kết luận trung thực nếu dữ liệu mẫu (`DEMO_SYNTHETIC_DATA`) chưa đủ cho mô hình học máy có ý nghĩa thống kê.
3. **Thiết lập Baseline bắt buộc:**
   - Định nghĩa tối thiểu 2 baseline đơn giản để làm mốc so sánh: Naive (ngày/tuần liền trước) và Moving Average (`MA-7`, `MA-28`) hoặc Seasonal Naive.
4. **Phòng ngừa Data Leakage:**
   - Bắt buộc chia train/validation/test theo trục thời gian (`TimeSeriesSplit` hoặc rolling-origin evaluation), tuyệt đối không `train_test_split(..., shuffle=True)` cho chuỗi thời gian.
   - Mọi đặc trưng lag/rolling chỉ tính từ quá khứ (`t - 1` trở về trước); scaler/imputer chỉ fit trên tập train.
5. **Định nghĩa Metric đánh giá phù hợp:**
   - **MAE** (Mean Absolute Error — cùng đơn vị VND hoặc số lượng, dễ diễn giải).
   - **RMSE** (Root Mean Squared Error — nhạy hơn với sai số lớn).
   - **MAPE** (Mean Absolute Percentage Error — lưu ý xử lý cẩn thận khi giá trị thực tế `y_t = 0`, cân nhắc sMAPE hoặc WAPE khi cần).
6. **Gắn nhãn kết quả trung thực:** Mọi output từ mô hình ở các phase sau phải gắn nhãn rõ là **Kết quả dự báo AI** (kèm khoảng tin cậy/sai số lịch sử), tách biệt hoàn toàn với số liệu thực tế và số liệu giả lập.

## 4. Quy tắc bắt buộc

- **Phase 01 chỉ dừng ở phương pháp nghiên cứu và chuẩn bị kiến trúc Python; chưa huấn luyện mô hình giả.**
- Không gọi các phép cộng, trung bình, xếp hạng top sản phẩm là AI.
- Không công bố độ chính xác giả mạo hoặc chỉ báo cáo kết quả trên tập train.
- Tuân thủ kiến trúc Python (Pandas + Scikit-learn) tích hợp trong `services/api/` ở phase phù hợp.

## 5. Output mong đợi

- Tài liệu thiết kế bài toán và phương pháp đánh giá (hoặc thiết kế module `forecasting/` cho phase sau).
- Kết luận đánh giá khả năng sử dụng dữ liệu hiện có (đủ/thiếu điều kiện train).
- Bảng đối chiếu Baseline vs. Mô hình mục tiêu và quy tắc chống leakage.

## 6. Checklist nghiệm thu

- [ ] Đã xác định rõ target, horizon và đơn vị dự báo.
- [ ] Đã kiểm tra tính khả dụng/giới hạn của dữ liệu mẫu hiện tại.
- [ ] Có kế hoạch baseline đối chứng và chiến lược chia dữ liệu theo thời gian.
- [ ] Đã phân tích rủi ro `y_t = 0` khi dùng MAPE và các nguồn gây data leakage.
- [ ] Không tuyên bố đã huấn luyện hoặc triển khai mô hình AI trong Phase 01.

## 7. Những hành động không được thực hiện

- Không bịa chỉ số MAE/RMSE/MAPE hoặc độ chính xác mô hình (ví dụ "95% accuracy") khi chưa chạy thực nghiệm thật.
- Không dùng dữ liệu tương lai (ví dụ tổng doanh thu cả tháng hoặc thông số ngày `t+1`) làm feature dự báo ngày `t`.
- Không khởi tạo model service tách rời sớm khi Modular Monolith Python vẫn đáp ứng tốt.
