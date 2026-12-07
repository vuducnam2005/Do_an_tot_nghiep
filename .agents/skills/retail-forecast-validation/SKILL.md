---
name: retail-forecast-validation
description: >
  Kiểm định chất lượng dự báo bán lẻ và kiểm soát rủi ro data leakage: kiểm tra tính liên tục
  của chuỗi ngày, xác thực phân tách theo thời gian, kiểm tra khoảng tin cậy và phát hiện can thiệp artifact.
---

# Retail Forecast Validation

## 1. Khi nào được kích hoạt

Kích hoạt skill này khi:
- Thẩm định độ tin cậy của tập dữ liệu chuỗi thời gian trước khi cho phép mô hình huấn luyện.
- Kiểm tra mã nguồn pipeline để bảo đảm không xảy ra rò rỉ dữ liệu tương lai (future data leakage).
- Kiểm tra tính hợp lệ của khoảng dự báo (Prediction Intervals) và tính không âm của doanh thu.
- Xác thực tính toàn vẹn của model artifact trước khi tải vào bộ nhớ phục vụ suy luận.

## 2. Input cần thiết

- Dữ liệu chuỗi thời gian đầu vào hoặc tệp Gold Parquet.
- Mã nguồn trích xuất đặc trưng và chia tập dữ liệu.
- File model artifact (`.joblib`) và file `_metadata.json`.

## 3. Các bước xử lý

1. **Kiểm tra tính liên tục chuỗi thời gian:**
   - Rà soát các ngày giữa `min_date` và `max_date`; mặc định không tự điền 0 cho ngày thiếu quan sát khi chưa xác nhận zero-sales.
   - Xác nhận số ngày quan sát đạt ngưỡng đồng bộ với `SplitConfig` (mặc định tối thiểu **93 ngày liên tục** / 73 origins cho `H=7`, warm-up `14`, Train/Val/Cal/Test và embargo).
2. **Kiểm tra rò rỉ dữ liệu theo ngày nhãn (Target-aware Leakage Audit):**
   - Kiểm tra `TimeSeriesDataSplitter`: khẳng định `max(target_dates tập trước) < min(origin_dates tập sau)` tại mọi ranh giới Train|Val, Val|Cal, Cal|Test.
   - Kiểm tra các biến rolling/lag: thay đổi giá trị tương lai ($t > T$) không làm đổi bất kỳ đặc trưng nào tại mốc $T$.
3. **Kiểm tra tính toàn vẹn Artifact & Protocol Marker:**
   - Đọc SHA-256 từ `metadata.json` và so khớp với hash thực tế của file binary `.joblib`.
   - Kiểm tra `protocol_version == "target-aware-h7-v1"`; artifact legacy thiếu marker không được gán là đã kiểm định khoảng tin cậy.
4. **Kiểm tra tính hợp lý của kết quả dự báo & khoảng tin cậy:**
   - Doanh thu dự báo không được âm ($\ge 0$).
   - Khi `interval_status == "CALIBRATED"`, `0 <= lower_bound <= predicted_revenue <= upper_bound` và `0 < confidence_level < 1`; khi `UNAVAILABLE` hoặc `LEGACY_UNVERIFIED`, không vẽ bounds giả.

## 4. Checklist kiểm tra (DoD)

- [ ] Xác nhận không có hiện tượng data leakage trong pipeline.
- [ ] Xác nhận cơ chế phát hiện giả mạo/lỗi hash artifact hoạt động qua test tự động.
- [ ] Ghi nhận minh bạch trạng thái dữ liệu `READY` hoặc `INSUFFICIENT_DATA`.
