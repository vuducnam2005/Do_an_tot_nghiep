# Đánh giá mô hình dự báo trên nguồn `student_retail_v2_1` — DATA-23

- **Ngày:** 2026-11-24 (Asia/Saigon)
- **Nguồn huấn luyện:** Gold snapshot `snap_ace19adddebb442dca41` (`gold_20261123T203819603477Z_43ea0e64`, `data_fingerprint = 2e9c05e9840295041c1868b92bebc8534c4729d6fbdcd7d4169f7d36ee0cd486`), namespace `student_retail_v2_1`, `DEMO_SYNTHETIC_DATA`, `VND`.
- **Chuỗi thời gian:** `730` ngày liên tục `2024-11-24..2026-11-23`, `0` ngày thiếu, `missing_day_policy = "reject"` (không dùng zero-fill).
- **Kho lưu trữ model riêng:** `data/models/student_retail_v2_1/` (giữ nguyên `data/models/` của nguồn cũ để rollback nếu cần).
- **Run kích hoạt:** `model_ridge_20261123_203921_168508_afaa92`
- **Protocol:** `target-aware-h7-v1` (Chronological Train → Validation → Calibration → Holdout Test với embargo `H=7`, features chỉ đọc quan sát `<= cutoff T`).

## 1. So sánh đối chứng trên Holdout Test

| Mô hình | Vai trò chọn trên Validation | MAE (VND) | RMSE (VND) | WAPE | Cải thiện vs Naive |
|---|---|---:|---:|---:|---:|
| Moving Average (7 ngày) | Baseline | 793.139,94 | 976.278,45 | 11,50% | +23,97% |
| **Ridge Regression** | **Validation Champion** (`MAE val = 1.150.357,62`) | **829.812,96** | **1.102.987,94** | **12,04%** | **+20,46%** |
| Seasonal Naive (tuần trước) | Baseline | 943.926,53 | 1.229.829,81 | 13,69% | +9,52% |
| HistGradientBoosting | Candidate ML | 960.781,77 | 1.216.062,62 | 13,94% | +7,90% |
| Naive (gần nhất) | Baseline chuẩn | 1.043.220,41 | 1.311.436,44 | 15,13% | — |

> Ghi chú trung thực theo chuẩn đánh giá: Champion (`Ridge Regression`) được chọn cố định trên tập Validation và giữ nguyên khi báo cáo trên Holdout Test (không chọn lại theo Test dù `Moving Average` đạt MAE thấp hơn nhẹ trên cửa sổ Test).

## 2. Dự báo 7 ngày tiếp theo (`2026-11-24..2026-11-30`)

- **Tổng doanh thu dự kiến 7 ngày:** `44.407.062 VND`
- **Trạng thái khoảng tin cậy:** `CALIBRATED` (Conformal prediction intervals 80%, độ phủ thực nghiệm trên Test `85,71%`).
- **Chi tiết từng ngày:**
  - `2026-11-24` (+1): `6.204.885 đ` (khoảng 80%: `4.629.190 – 7.780.580 đ`)
  - `2026-11-25` (+2): `6.357.195 đ` (khoảng 80%: `4.467.783 – 8.246.607 đ`)
  - `2026-11-26` (+3): `6.465.050 đ` (khoảng 80%: `4.418.739 – 8.511.361 đ`)
  - `2026-11-27` (+4): `6.429.542 đ` (khoảng 80%: `4.405.296 – 8.453.788 đ`)
  - `2026-11-28` (+5): `6.578.694 đ` (khoảng 80%: `4.566.961 – 8.590.427 đ`)
  - `2026-11-29` (+6): `6.334.224 đ` (khoảng 80%: `4.424.328 – 8.244.120 đ`)
  - `2026-11-30` (+7): `6.037.472 đ` (khoảng 80%: `4.334.281 – 7.740.663 đ`)

## 3. Giới hạn khoa học

- Dữ liệu là tổng hợp có cấu trúc (`DEMO_SYNTHETIC_DATA`); kết quả MAE/WAPE không chứng minh hiệu năng trên dữ liệu doanh nghiệp thật ngoài thị trường.
- Dự báo chỉ áp dụng cho **tổng doanh thu toàn cửa hàng**, không suy nhu cầu từng SKU hay thay thế quyết định nhập hàng khi chưa có tồn kho an toàn và thời gian giao hàng nhà cung cấp.
