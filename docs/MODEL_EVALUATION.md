# Đánh Giá Hiệu Năng & Đối Chứng Mô Hình (`MODEL_EVALUATION.md`)

> Báo cáo phương pháp đánh giá sai số, so sánh đối chứng mô hình Machine Learning với các Baseline trên tập Holdout Test Set.

---

## 1. Các Chỉ Số Đo Lường Sai Số (Metrics Definition)

1. **Mean Absolute Error (MAE):**
   $$\text{MAE} = \frac{1}{N \times H} \sum_{i=1}^N \sum_{h=1}^H |y_{i,h} - \hat{y}_{i,h}|$$
   *Đơn vị:* VND. Cho biết độ lệch trung bình giữa doanh thu dự báo và thực tế.

2. **Root Mean Squared Error (RMSE):**
   $$\text{RMSE} = \sqrt{\frac{1}{N \times H} \sum_{i=1}^N \sum_{h=1}^H (y_{i,h} - \hat{y}_{i,h})^2}$$
   *Đơn vị:* VND. Phạt nặng hơn các sai số dự báo lệch lớn bất thường.

3. **Weighted Absolute Percentage Error (WAPE):**
   $$\text{WAPE} = \frac{\sum_{i=1}^N \sum_{h=1}^H |y_{i,h} - \hat{y}_{i,h}|}{\sum_{i=1}^N \sum_{h=1}^H y_{i,h}}$$
   *Đơn vị:* Phần trăm (%). Khắc phục triệt để lỗi chia cho 0 hoặc biến động cực đoan của MAPE trong ngành bán lẻ.

4. **Tỷ Lệ Cải Thiện So Với Naive (% Improvement):**
   $$\text{Improvement} = \frac{\text{MAE}_{\text{Naive}} - \text{MAE}_{\text{Model}}}{\text{MAE}_{\text{Naive}}} \times 100\%$$

---

## 2. Bảng Đối Chứng Kết Quả Thực Nghiệm Trên Tập Holdout Test

- **Tập kiểm thử độc lập:** 14 ngày cuối cùng của tập dữ liệu benchmark 120 ngày (`2026-11-15` đến `2026-11-28`).
- **Chân trời dự báo:** $H = 7$ ngày.

| Mô hình kiểm nghiệm | Loại thuật toán | MAE (VND) | RMSE (VND) | WAPE (%) | Cải thiện vs Naive | Trạng thái |
|---|---|---|---|---|---|---|
| **Ridge Regression** | Machine Learning (Direct) | **891.229 đ** | **1.119.333 đ** | **24,70%** | **+34,04%** | **CHAMPION** (Được chọn) |
| **HistGradientBoosting** | Machine Learning (Direct Tree) | 891.294 đ | 1.111.482 đ | 24,70% | +34,04% | Ứng viên so kè |
| **Moving Average (MA-7)** | Baseline C | 976.398 đ | 1.179.629 đ | 27,06% | +27,74% | Baseline chuẩn |
| **Seasonal Naive (t-7)** | Baseline B | 1.190.728 đ | 1.443.782 đ | 33,00% | +11,88% | Baseline chuẩn |
| **Naive (t-1)** | Baseline A | 1.351.265 đ | 1.641.121 đ | 37,45% | Mốc đối chiếu (0%) | Baseline đối chứng |

---

## 3. Phân Tích Sai Số Theo Từng Ngày Trong Chân Trời Dự Báo ($h = 1 \dots 7$)

Bảng bóc tách sai số của mô hình Champion (`Ridge Regression`) theo từng bước tương lai:

| Bước dự báo | MAE (VND) | RMSE (VND) | WAPE (%) | Nhận xét vận hành |
|---|---|---|---|---|
| **Ngày +1 (Hôm sau)** | 904.302 đ | 1.169.829 đ | 24,85% | Phụ thuộc mạnh vào doanh thu ngày liền trước (`lag_1`) |
| **Ngày +2** | 822.469 đ | 1.064.873 đ | 22,73% | Sai số thấp nhất nhờ cân bằng giữa xu hướng và chu kỳ tuần |
| **Ngày +3** | 942.692 đ | 1.133.668 đ | 25,12% | Bắt đầu phản ánh độ trễ giữa tuần |
| **Ngày +4** | 936.582 đ | 1.155.990 đ | 25,39% | Sai số ổn định |
| **Ngày +5** | 939.600 đ | 1.199.941 đ | 25,95% | Điểm chuyển tiếp sang ngày cuối tuần |
| **Ngày +6** | 846.109 đ | 1.032.297 đ | 24,30% | Hiệu ứng tăng tốc mua sắm cuối tuần được mô hình bắt tốt |
| **Ngày +7 (Tròn 1 tuần)** | 846.848 đ | 1.068.118 đ | 24,50% | Hiệu ứng chu kỳ tuần lặp lại chuẩn xác nhờ đặc trưng `lag_7` |

---

## 4. Kết Luận Khoa Học (Lịch Sử Trước Sửa)

- Các số liệu mục 2–3 phía trên thuộc lần chạy trước sửa (khi chưa có embargo ngày nhãn và `Seasonal Naive` nội suy giữa hai đầu).
- Xem bảng kết quả đối chứng chuẩn hóa mới nhất theo protocol `target-aware-h7-v1` tại mục 5 bên dưới và `docs/ML_EXPERIMENTS.md`.

---

## 5. Kết Quả Đánh Giá Tái Lập Theo Protocol `target-aware-h7-v1` (ML-FE-02, 2026-11-22)

- **Nguồn dữ liệu:** `data/sources/benchmark_retail_120d.csv` (`DEMO_SYNTHETIC_DATA`, `seed=42`, thư mục xuất thử nghiệm `tmp/ml-fe-02/models/`).
- **Phân tách:** Train `37` origins (`2026-08-14` → `2026-09-19`), Validation `14` origins (`2026-09-27` → `2026-10-10`), Calibration `14` origins (`2026-10-18` → `2026-10-31`), Holdout Test `14` origins (`2026-11-08` → `2026-11-21`, targets `2026-11-09` → `2026-11-28`, `98` ô), loại `21` boundary origins.
- **Lựa chọn trên Validation:** `HistGradientBoosting` thắng Validation (`MAE = 722.301 đ`, `+31,81%` vs Naive) nên giữ vai trò `Validation Champion`.
- **Kết quả trung thực trên Holdout Test:**

| Mô hình | Vai trò | MAE Test (VND) | RMSE Test (VND) | WAPE Test | Cải thiện vs Naive |
|---|---|---|---|---|---|
| **Seasonal Naive** | Baseline | **777.480 đ** | **940.687 đ** | **21,55%** | **+42,46%** |
| Moving Average (MA-7) | Baseline | 976.398 đ | 1.179.629 đ | 27,06% | +27,74% |
| Ridge Regression | Ứng viên ML | 1.007.346 đ | 1.205.363 đ | 27,92% | +25,45% |
| **HistGradientBoosting** | **Champion (Validation)** | 1.013.461 đ | 1.219.388 đ | 28,09% | +25,00% |
| Naive | Mốc đối chiếu | 1.351.265 đ | 1.641.121 đ | 37,45% | Mốc đối chiếu |

- **Hiệu chuẩn & Độ phủ thực nghiệm (`HistGradientBoosting`):** Mean residual có dấu = `-5.819,97 đ`; khoảng danh nghĩa `80%` (`split_conformal_abs_residual_per_step`, 14 calibration origins) đạt độ phủ thực nghiệm **88,78%** trên 98 ô test (theo bước `+1..+7`: `92,9%`, `64,3%`, `85,7%`, `85,7%`, `100%`, `100%`, `92,9%`).
- **Kết luận trung thực:** Trên tập benchmark tổng hợp 120 ngày với chia tách không rò rỉ nhãn và baseline Seasonal Naive đúng công thức, `Seasonal Naive` đạt MAE thấp nhất trên Holdout Test (`777.480 đ`), vượt qua cả hai mô hình ML. Kết quả này minh họa tầm quan trọng của baseline đối chứng trung thực và không chứng minh hiệu quả trên dữ liệu doanh nghiệp thực tế.

---

## 6. Hiệu Chính Phân Vị Hữu Hạn R1 (`ML-QA-03`, 2026-11-22)

- **Lý do cập nhật:** Ở đợt rà soát `ML-QA-03`, phương thức hiệu chuẩn cũ dùng `np.quantile(..., q=k/n, method="higher")` làm lệch lên phần tử thứ `k+1` (ví dụ `k=12` trên `n_cal=14` lấy phần tử thứ `13` thay vì thứ `12`), khiến khoảng tin cậy rộng giả tạo và che khuất điều kiện biên `k > n_cal`.
- **Công thức đã sửa (`services/api/app/ml/evaluation.py`):** Dùng số học thập phân chính xác `rank_k = ceil((n_cal + 1) * 0.80)`, trả `UNAVAILABLE` nếu `n_cal < 5` hoặc `rank_k > n_cal`, và chọn đúng giá trị thứ `rank_k` (`sorted_abs[rank_k - 1]`).
- **Kết quả đo lại trên `tmp/ml-qa-03/models/` (`seed=42`, `target-aware-h7-v1`):**
  - Toàn bộ điểm dự báo, Validation Champion (`HistGradientBoosting`, MAE val `722.301 đ`), MAE/RMSE/WAPE trên Holdout Test và `mean_residual = -5.819,97 đ` giữ nguyên như Bảng Mục 5 (`Seasonal Naive` vẫn dẫn đầu Holdout Test với `777.480 đ`).
  - Độ phủ thực nghiệm 80% trên 98 ô test sau khi chọn đúng bậc thứ `k=12`: **83,67%** (thay vì `88,78%` do lỗi R1); chi tiết từng bước `+1..+7`: `92,9%`, `64,3%`, `64,3%`, `78,6%`, `100%`, `100%`, `85,7%`.
