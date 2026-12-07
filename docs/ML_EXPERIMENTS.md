# Nhật Ký Thực Nghiệm Machine Learning (`ML_EXPERIMENTS.md`)

- **Ngày thực nghiệm:** 2026-11-22
- **Tập dữ liệu:** `data/sources/benchmark_retail_120d.csv` (120 ngày liên tục từ `2026-08-01` đến `2026-11-28`, 733 đơn hàng, 1211 dòng chi tiết, tổng doanh thu 416.767.000 VND).
- **Phân loại nguồn:** `DEMO_SYNTHETIC_DATA`
- **Mục tiêu thực nghiệm:** Kiểm chứng pipeline Direct Multi-step Forecasting và so sánh công bằng giữa Linear Regularization (Ridge) với Gradient Boosted Trees (HistGradientBoosting).

---

## 1. Thiết Lập Thực Nghiệm

1. **Feature Set (9 đặc trưng):**
   `day_of_week`, `day_of_month`, `month`, `is_weekend`, `lag_1`, `lag_7`, `lag_14`, `rolling_mean_7`, `rolling_std_7`.
2. **Chiến lược chia chuỗi thời gian:**
   - Tổng số điểm cutoff: 99 điểm (sau 14 ngày làm ấm lag và 7 ngày chân trời).
   - Train cutoffs: 71 điểm.
   - Validation cutoffs: 14 điểm.
   - Holdout Test cutoffs: 14 điểm.
3. **Các cấu hình mô hình:**
   - `Ridge`: $\alpha = 1.0$, `StandardScaler` fit strictly trên Train.
   - `HistGradientBoosting`: `max_iter = 100`, `min_samples_leaf = 5`, `random_state = 42 + h`.
   - `Naive`: $y_T$.
   - `Seasonal Naive`: $y_{T+h-7}$.
   - `Moving Average`: $\text{mean}(y_{T-6 \dots T})$.

---

## 2. Kết Quả Vòng 1 — Chọn Champion Trên Tập Validation

| Mô hình | MAE Validation | Ghi chú vòng chọn |
|---|---|---|
| **Ridge Regression** | **877.824 đ** | **Thắng vòng Validation (Champion)** |
| HistGradientBoosting | 879.150 đ | Bám sát |
| Moving Average (MA-7) | 962.110 đ | Baseline |
| Seasonal Naive | 1.154.200 đ | Baseline |
| Naive | 1.320.500 đ | Baseline |

---

## 3. Kết Quả Vòng 2 — Kiểm Định Khách Quan Trên Holdout Test

| Thứ hạng | Mô hình | MAE Test | RMSE Test | WAPE Test | Cải thiện vs Naive |
|---|---|---|---|---|---|
| **1** | **Ridge Regression** | **891.229 đ** | **1.119.333 đ** | **24,70%** | **+34,04%** |
| 2 | HistGradientBoosting | 891.294 đ | 1.111.482 đ | 24,70% | +34,04% |
| 3 | Moving Average | 976.398 đ | 1.179.629 đ | 27,06% | +27,74% |
| 4 | Seasonal Naive | 1.190.728 đ | 1.443.782 đ | 33,00% | +11,88% |
| 5 | Naive | 1.351.265 đ | 1.641.121 đ | 37,45% | 0,00% |

---

## 4. Model Artifact Đã Xuất Bản

- **Model ID:** `model_ridge_20261121_183627`
- **File nhị phân:** `data/models/model_ridge_20261121_183627.joblib`
- **File metadata:** `data/models/model_ridge_20261121_183627_metadata.json`
- **Mã băm SHA-256:** Được đối soát tự động khi nạp vào bộ nhớ.
- **Trạng thái:** `RELEASED` (phục vụ endpoint `/api/v1/forecast/latest`).
- **Lưu ý lịch sử:** Bảng mục 1–3 phía trên phản ánh lần chạy cũ trước khi sửa target-aware embargo và Seasonal Naive (xem chi tiết sai lệch tại `docs/orchestration/SOURCE_OF_TRUTH.md` C07/C08).

---

## 5. Thực Nghiệm Tái Lập Theo Protocol `target-aware-h7-v1` (ML-FE-02, 2026-11-22)

- **Lệnh chạy (output riêng, không ghi đè `data/models`):**
  `.\.venv\Scripts\python.exe -m app.ml.cli train --source data/sources/benchmark_retail_120d.csv --models-dir tmp/ml-fe-02/models --model auto --seed 42`
- **Nguồn & Checksum:** `data/sources/benchmark_retail_120d.csv` (`DEMO_SYNTHETIC_DATA`, SHA-256 `18db065a67b5b7783cde137ee02a3e71cb5baf32c925a1fb77848d7c565366b1`, 120 ngày, 0 dòng lỗi Silver, 0 ngày thiếu).
- **Split (`H=7`, warm-up `14`, embargo `7`):** `100` origins → Train `37` (`2026-08-14..2026-09-19`, targets `..2026-09-26`), Val `14` (`2026-09-27..2026-10-10`, targets `..2026-10-17`), Cal `14` (`2026-10-18..2026-10-31`, targets `..2026-11-07`), Test `14` (`2026-11-08..2026-11-21`, targets `2026-11-09..2026-11-28`, `98` ô), loại `21` boundary origins.
- **Kết quả Validation (`14` origins):** `HistGradientBoosting` (`722.301 đ`), `Ridge` (`784.341 đ`), `Moving Average` (`824.287 đ`), `Naive` (`1.059.235 đ`), `Seasonal Naive` (`1.145.806 đ`).
- **Kết quả Holdout Test (`14` origins / `98` ô):** `Seasonal Naive` (`777.480 đ`, WAPE `21,55%`), `Moving Average` (`976.398 đ`, `27,06%`), `Ridge` (`1.007.346 đ`, `27,92%`), `HistGradientBoosting` (`1.013.461 đ`, `28,09%`, `[Validation Champion]`), `Naive` (`1.351.265 đ`, `37,45%`).
- **Calibration & Coverage (`80%` nominal):** `empirical_coverage = 88,78%` trên 98 ô test; `mean_residual = -5.819,97 đ`; artifact thử nghiệm `model_hist_gradient_boosting_20261121_193911` (bản lưu JSON kiểm chứng tại `docs/orchestration/evidence/ML_FE_02_EXPERIMENT_*.json`).

---

## 6. Thực Nghiệm Tái Lập Sau Sửa R1–R3 (`ML-QA-03`, 2026-11-22)

- **Lệnh chạy (output riêng tại `tmp/ml-qa-03/models/`, không ghi đè `data/models`):**
  `.\.venv\Scripts\python.exe -m app.ml.cli train --source data/sources/benchmark_retail_120d.csv --models-dir tmp/ml-qa-03/models --classification DEMO_SYNTHETIC_DATA --model auto --seed 42`
- **Artifact & Bảo toàn dữ liệu:** Sinh `model_hist_gradient_boosting_20261122_065058`; 26 file gốc trong `data/` và `data/models/` giữ nguyên SHA-256. Bằng chứng JSON đầy đủ tại `docs/orchestration/evidence/ML_QA_03_EXPERIMENT_EVALUATION.json` và `ML_QA_03_EXPERIMENT_FORECAST.json`.
- **Thay đổi sau sửa R1 (phân vị bậc mẫu hữu hạn chính xác `k = ceil((n_cal + 1) * 0.80) = 12` trên `n_cal = 14`):**
  - Validation/Holdout point metrics giữ nguyên so với mục 5 (`HistGradientBoosting`: MAE val `722.301 đ`, MAE test `1.013.460,54 đ`, RMSE `1.219.388,06 đ`, WAPE `28,09%`; `Seasonal Naive`: MAE test `777.479,59 đ`, WAPE `21,55%`). Tổng dự báo 7 ngày = `25.486.858 đ`.
  - `empirical_coverage` hiệu chuẩn 80% trên 98 ô test chuyển từ `88,78%` (bị lệch rộng do R1) xuống **`83,67%`**; coverage theo bước `+1..+7`: `92,86%`, `64,29%`, `64,29%`, `78,57%`, `100,0%`, `100,0%`, `85,71%` (`half_width` lần lượt `1.670.749,51`, `1.494.078,62`, `1.109.690,86`, `1.589.421,30`, `1.781.296,69`, `2.061.351,35`, `1.929.376,25` đ).


## 7. FORECAST-19 — Snapshot Sales hiện hành (2026-11-23)

Các mục benchmark phía trên là lịch sử. Run source-aligned hiện hành: `model_moving_average_20261123_144931_910677_b2fe70`, snapshot `snap_22a77a49e9631574ab88`; tổng 691 ngày từ 628 ngày có đơn và 63 ngày 0 đã chứng minh. Classification DEMO_SYNTHETIC_DATA, VND, seed42; protocol target-aware-h7-v1.

Moving Average thắng Validation MAE413.110,79; Test MAE575.084,55/RMSE684.175,64/WAPE63,96%/MAPE108,97% (91 ô hợp lệ, 7 bỏ qua). Ridge có Test MAE550.985,49 nhưng không đổi champion theo Test. Tổng 7 ngày23–29/11 là5.757.997VND. Coverage80% thực nghiệm79,59% trên98 ô; không khẳng định độ chính xác cao. Chi tiết số liệu từng ứng viên/horizon và split tại [evaluation_report.md](orchestration/evidence/forecast_19/evaluation_report.md); metadata/evaluation/forecast JSON gốc cùng thư mục.
