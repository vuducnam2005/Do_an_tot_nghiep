# Báo Cáo Đánh Giá Mức Độ Sẵn Sàng Dữ Liệu Cho AI (`AI_DATA_READINESS.md`)

- **Ngày đánh giá:** 2026-11-17
- **Nguồn dữ liệu kiểm toán:** `data/demo_sales.csv` (`DEMO_SYNTHETIC_DATA`) sau khi xử lý qua Bronze → Silver → Gold (`batch_20261117T092220765007Z_962e45b6`)
- **Kết luận tổng thể:** **`NOT_READY`** cho huấn luyện mô hình AI dự báo bán lẻ thực tế *(chỉ đạt mức kiểm chứng luồng pipeline kỹ thuật)*.

---

## 1. Bảng Chỉ Số Kiểm Toán Dữ Liệu Thực Tế

| Tiêu chí đánh giá | Kết quả đo thực tế trên `demo_sales.csv` | Đạt chuẩn huấn luyện AI? |
|---|---|---|
| **Khoảng thời gian lịch sử** | `2026-11-01` → `2026-11-14` (**14 ngày**) | Không (quá ngắn) |
| **Số ngày có giao dịch** | `14 / 14` ngày | Không đủ chuỗi thời gian |
| **Khoảng ngày bị thiếu** | `0` ngày bị khuyết trong cửa sổ 14 ngày | Đạt về độ liên tục ngắn hạn |
| **Tính liên tục & Ngày doanh thu bằng 0** | Tất cả 14 ngày đều có `1–2` đơn hàng; chưa có chiến lược điền ngày 0-sale trên khung ngày dài có ngày nghỉ | Cần bổ sung calendar spine (reindexing ngày thiếu = `0`) ở dữ liệu thật |
| **Số sản phẩm có đủ lịch sử** | `10` SKU tổng cộng; SKU xuất hiện nhiều nhất (`SKU-001`, `SKU-002`) chỉ có mặt **6/14 ngày**, `SKU-009` & `SKU-010` chỉ có **2/14 ngày** | Không (`0/10` SKU đủ lịch sử cho dự báo cấp SKU) |
| **Phân bố doanh thu theo ngày** | Min: `610.000` VND (`2026-11-04`), Max: `2.047.000` VND (`2026-11-13`), Mean: `1.366.142,86` VND, Median: `1.378.500` VND, StdDev: `457.406,88` VND | Chỉ phản ánh phân bố giả lập nhỏ (`38` dòng) |
| **Xu hướng & Tính mùa vụ (Trend / Seasonality)** | Chỉ có `2` tuần dương lịch nên không tách được chu kỳ tháng, ngày lễ, hay xu hướng dài hạn | Không |
| **Trường dữ liệu hỗ trợ dự báo** | Hiện có: `order_date`, `product_id`, `category`, `channel`, `quantity`, `unit_price`, `line_revenue`. **Chưa có:** tồn kho, khuyến mãi, giá vốn, thời tiết, ngày nghỉ | Hạn chế (chỉ đủ cho chuỗi thời gian đơn biến / lag cơ bản khi dữ liệu dài hơn) |
| **Trạng thái Gold `forecasting_dataset.parquet`** | `SKIPPED_INSUFFICIENT_HISTORY` (`14 < 30` ngày tối thiểu) | Nhất quán với cổng kiểm soát |

---

## 2. Phân Tích Rủi Ro Data Leakage Cần Phòng Ngừa Ở Phase 04

1. **Rò rỉ chia ngẫu nhiên (`train_test_split(..., shuffle=True)`):** Tuyệt đối cấm với chuỗi thời gian; phải dùng chia cắt theo mốc thời gian (`rolling-origin` / `TimeSeriesSplit`).
2. **Đặc trưng tương lai trong lag/rolling/scaling:** Các biến `lag_1`, `lag_7`, `rolling_mean_7` cho ngày `t` chỉ được tính từ dữ liệu `<= t - 1`; mọi chuẩn hóa (`StandardScaler`, `TargetEncoder`) chỉ được fit trên tập train quá khứ.
3. **Tổng hợp toàn cục lộ thông tin tương lai:** Không dùng thống kê toàn bộ tập (như tổng doanh thu cả tháng hoặc `product_performance` toàn kỳ) làm feature huấn luyện.
4. **Trùng lặp dòng & Đơn hủy:** Phải luôn huấn luyện từ tầng **Silver** / **Gold** đã loại bỏ `CANCELLED_TRANSACTION` và `DUPLICATE_LINE_ITEM`, không đọc trực tiếp dữ liệu thô chưa làm sạch.

---

## 3. Đề Xuất Bài Toán Dự Báo Đầu Tiên Cho Phase 04

- **Bài toán đề xuất (hướng nghiên cứu chưa phải yêu cầu đã chốt):** **Dự báo doanh thu bán lẻ theo ngày cho 7 ngày tiếp theo (`horizon = 7`)** ở cấp độ toàn cửa hàng (trên chuỗi `daily_revenue`), kèm đối chứng bắt buộc với các baseline `Naive (t-1)`, `Seasonal Naive (t-7)` và `Moving Average (MA-7)` bằng chỉ số `MAE`, `RMSE`, `MAPE` (hoặc `sMAPE` nếu có ngày 0 doanh thu).
- **Lý do chưa chọn dự báo từng SKU làm bài toán đầu tiên:** Trong dữ liệu bán lẻ thực tế (và ngay trên `demo_sales.csv`), nhu cầu cấp SKU thường thưa thớt (`sparse / intermittent demand` — chỉ xuất hiện `2–6` ngày trong `14` ngày), nên tổng doanh thu theo ngày có độ ổn định cao hơn để kiểm chứng pipeline ML trước.
- **Điều kiện tối thiểu để gỡ nhãn `NOT_READY` sang `READY`:**
  1. Có bộ dữ liệu `REAL_DATA` hoặc `EXTERNAL_RESEARCH_DATA` có nguồn gốc minh bạch.
  2. Chiều dài lịch sử đạt tối thiểu **`>= 60–90` ngày liên tục** (tối thiểu cứng `>= 30` ngày để sinh `forecasting_dataset.parquet`, khuyến nghị `>= 90` ngày để đánh giá 2+ chu kỳ tháng và `TimeSeriesSplit`).
  3. Hoàn chỉnh calendar spine (xử lý rõ ràng ngày đóng cửa vs ngày 0 đơn hàng).
