# FORECAST-19 — Đánh giá thực tế

- Run: `model_moving_average_20261123_144931_910677_b2fe70`; snapshot `snap_22a77a49e9631574ab88`.
- Nguồn: 691 ngày, gồm 628 ngày có đơn + 63 ngày không có đơn đã kiểm chứng; VND, DEMO_SYNTHETIC_DATA.
- Tổng dự báo 2026-11-23..2026-11-29: **5,757,997 VND**. Target: tổng doanh thu, không suy ra nhu cầu/nhập hàng từng sản phẩm.

## So sánh ứng viên

| Ứng viên | MAE Validation (VND) | MAE Test (VND) | RMSE Test (VND) | WAPE Test | MAPE (%) | Mẫu MAPE hợp lệ/bỏ qua |
|---|---:|---:|---:|---:|---:|---:|
| naive | 520,908.16 | 850,387.76 | 1,034,710.36 | 0.9458 | 140.36 | 91/7 |
| seasonal_naive | 456,734.69 | 772,551.02 | 901,087.63 | 0.8592 | 138.94 | 91/7 |
| moving_average (champion Validation) | 413,110.79 | 575,084.55 | 684,175.64 | 0.6396 | 108.97 | 91/7 |
| ridge | 435,613.10 | 550,985.49 | 658,978.43 | 0.6128 | 93.07 | 91/7 |
| hist_gradient_boosting | 495,064.89 | 595,249.95 | 705,380.76 | 0.662 | 111.17 | 91/7 |

Moving Average thắng Validation; Ridge tốt hơn trên Test nhưng không chọn lại. WAPE 63,96% còn cao; không coi dự báo là cam kết kinh doanh.

## Sai số theo bước của champion

| h | MAE | RMSE | WAPE | MAPE (%) | Mẫu hợp lệ/bỏ qua |
|---|---:|---:|---:|---:|---:|
| 1 | 632,551.02 | 753,281.05 | 0.6218 | 120.21 | 13/1 |
| 2 | 672,785.71 | 790,766.93 | 0.6812 | 139.54 | 13/1 |
| 3 | 565,698.98 | 663,636.82 | 0.6503 | 130.81 | 13/1 |
| 4 | 525,102.04 | 619,361.35 | 0.6308 | 123.82 | 13/1 |
| 5 | 505,520.41 | 600,790.47 | 0.5979 | 79.79 | 13/1 |
| 6 | 526,943.88 | 627,979.14 | 0.6229 | 81.54 | 13/1 |
| 7 | 596,989.80 | 710,352.15 | 0.6671 | 87.11 | 13/1 |

Khoảng danh nghĩa 80%, hiệu chuẩn trên 14 mốc dự báo trong tập riêng biệt. Độ phủ thực nghiệm Test 79.59% trên 98 ô. Không bảo đảm độ phủ cho tương lai; cửa sổ Test nhỏ và có tự tương quan.

## Ranh giới phân tách

```json
{
  "protocol_version": "target-aware-h7-v1",
  "seed": 42,
  "horizon": 7,
  "warmup_days": 14,
  "embargo_days": 7,
  "dropped_boundary_origins": 21,
  "train_origins": 608,
  "val_origins": 14,
  "cal_origins": 14,
  "test_origins": 14,
  "test_target_cells": 98,
  "train_origin_start": "2025-01-14",
  "train_origin_end": "2026-09-13",
  "train_target_start": "2025-01-15",
  "train_target_end": "2026-09-20",
  "val_origin_start": "2026-09-21",
  "val_origin_end": "2026-10-04",
  "val_target_start": "2026-09-22",
  "val_target_end": "2026-10-11",
  "cal_origin_start": "2026-10-12",
  "cal_origin_end": "2026-10-25",
  "cal_target_start": "2026-10-13",
  "cal_target_end": "2026-11-01",
  "test_origin_start": "2026-11-02",
  "test_origin_end": "2026-11-15",
  "test_target_start": "2026-11-03",
  "test_target_end": "2026-11-22"
}
```

Checksum và nguồn gốc đầy đủ trong active_metadata.json, active_pointer.json và calendar_verification.json. Tệp binary/Gold dùng SHA-256 thực; fingerprint nghiệp vụ là trường riêng.
