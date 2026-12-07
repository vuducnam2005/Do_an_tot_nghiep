# Báo Cáo Kết Quả Phase 04 (`PHASE04_RESULTS.md`)

- **Ngày hoàn tất:** 2026-11-22
- **Giai đoạn:** Phase 04 — Real AI Forecasting & Machine Learning
- **Đề tài tốt nghiệp:** Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo.

---

## 1. Tóm Tắt Các Kết Quả Kỹ Thuật Đã Đạt Được

### 1.1. Module Machine Learning Hoàn Chỉnh (`services/api/app/ml/`)
- Đã cài đặt và kiểm chứng các thư viện khoa học dữ liệu: `scikit-learn==1.5.2`, `pandas==2.2.3`, `numpy==2.1.3`, `joblib==1.4.2`.
- Triển khai đầy đủ 10 thành phần logic theo thiết kế Modular Monolith:
  1. `dataset.py`: `ForecastingDatasetBuilder` nạp dữ liệu từ CSV/Parquet, tạo calendar spine liên tục và đánh giá độ sẵn sàng dữ liệu (`READY` vs `INSUFFICIENT_DATA`).
  2. `features.py`: `FeatureEngineer` sinh 9 đặc trưng (Lịch, Lag 1/7/14, Rolling Mean 7, Rolling Std 7) được dịch chuyển nghiêm ngặt để triệt tiêu 100% rò rỉ dữ liệu tương lai.
  3. `split.py`: `TimeSeriesDataSplitter` phân tách theo trục thời gian không xáo trộn (Train $\to$ Validation $\to$ Test).
  4. `baselines.py`: Cài đặt 3 Baseline đối chứng bắt buộc: `NaiveForecaster` ($y_t$), `SeasonalNaiveForecaster` ($y_{t+h-7}$), `MovingAverageForecaster` ($\text{mean}(y_{t-6..t})$).
  5. `models.py`: Cài đặt 2 mô hình học máy: `DirectRidgeForecaster` (Ridge có `StandardScaler` fit strictly trên Train) và `DirectHistGradientBoostingForecaster` theo chiến lược Direct Multi-step ($H=7$).
  6. `evaluation.py`: Tính toán `MAE`, `RMSE`, `WAPE`, zero-safe `MAPE` và so sánh đa mô hình.
  7. `artifacts.py`: `ModelArtifactManager` lưu trữ `.joblib` và `_metadata.json`, kiểm tra mã băm SHA-256 chống can thiệp khi nạp mô hình.
  8. `forecast.py`: `ForecastGenerator` sinh dự báo 7 ngày kèm khoảng tin cậy 80% (Prediction Intervals) và bối cảnh lịch sử 14 ngày.
  9. `repository.py`: `ForecastRepository` quản lý truy cập read-only, xử lý an toàn trạng thái `NOT_TRAINED`, `INSUFFICIENT_DATA` và `READY`.
  10. `cli.py`: Công cụ dòng lệnh `python -m app.ml.cli train|evaluate|forecast|status` hỗ trợ huấn luyện và kiểm định offline.

### 1.2. Backend API Tích Hợp (`services/api/app/ml/router.py`)
Đã mở 4 endpoint chuẩn RESTful có version dưới `/api/v1/forecast/`:
- `GET /api/v1/forecast/status`: Trạng thái mô hình và dữ liệu (`status: "READY"`, `model_status: "RELEASED"`, `active_mae: 891228.85`, `active_wape: 0.247`).
- `GET /api/v1/forecast/latest`: Dữ liệu dự báo 7 ngày (tổng doanh thu dự kiến `25.576.393 VND`), chi tiết từng ngày kèm khoảng tin cậy và 14 ngày lịch sử.
- `GET /api/v1/forecast/models`: Bảng so sánh baseline và các mô hình ML.
- `GET /api/v1/forecast/evaluation`: Chi tiết kiểm định mô hình, sai số theo từng bước horizon và phân tích giới hạn.

### 1.3. Giao Diện Người Dùng Web App (`apps/web/`)
- Xây dựng hoàn chỉnh màn hình **Dự báo AI** tại `/forecasting` (`apps/web/src/components/forecasting/forecasting-view.tsx`):
  - Banner trạng thái mô hình: `MÔ HÌNH SẴN SÀNG (RELEASED)` và nhãn `Dữ liệu giả lập (DEMO_SYNTHETIC_DATA)`.
  - 4 thẻ KPI dự báo: Tổng doanh thu 7 ngày (`25.576.393 ₫`), Doanh thu trung bình/ngày (`3.653.770 ₫`), MAE thực nghiệm (`891.229 ₫`), WAPE (`24,7%` — Cải thiện `+34,0%` so với Naive).
  - Biểu đồ Recharts kết hợp mượt mà giữa đường nét liền xanh (Thực tế lịch sử) và đường nét đứt xanh lá (Dự báo AI tương lai) kèm Custom Tooltip hiển thị khoảng tin cậy.
  - Bảng chi tiết 7 ngày dự báo tương lai kèm min/max bound.
  - Bảng đối chứng khoa học với 3 baseline và mô hình Champion.
  - Khối ghi chú phương pháp luận khoa học và giới hạn thực nghiệm.
  - Xử lý đầy đủ Loading skeleton, Error alert có nút "Thử kết nối lại" và hỗ trợ responsive trên cả desktop, tablet, mobile.
- Cập nhật Sidebar Navigation: Đổi `/forecasting` sang `implemented: true`.

---

## 2. Bảng Đối Chứng Kết Quả Thực Nghiệm

| Hạng | Mô hình | MAE (VND) | RMSE (VND) | WAPE (%) | Cải thiện vs Naive | Đánh giá |
|---|---|---|---|---|---|---|
| **1** | **Ridge Regression** | **891.229 đ** | **1.119.333 đ** | **24,70%** | **+34,04%** | **Champion được kích hoạt** |
| 2 | HistGradientBoosting | 891.294 đ | 1.111.482 đ | 24,70% | +34,04% | Hiệu năng tương đương |
| 3 | Moving Average (7 ngày) | 976.398 đ | 1.179.629 đ | 27,06% | +27,74% | Baseline chuẩn |
| 4 | Seasonal Naive (7 ngày) | 1.190.728 đ | 1.443.782 đ | 33,00% | +11,88% | Baseline chuẩn |
| 5 | Naive (t-1) | 1.351.265 đ | 1.641.121 đ | 37,45% | 0,00% | Baseline mốc đối chiếu |

---

## 3. Kết Quả Kiểm Thử Toàn Diện

- **Backend Pytest:** **24/24 tests PASSED** (Bao gồm 7 tests Phase 01, 6 tests Phase 02, 3 tests Phase 03 MVP, và 8 tests Phase 04 ML Forecasting).
- **Frontend Lint:** **PASS** (0 errors, 0 warnings).
- **Frontend Typecheck:** **PASS** (`tsc --noEmit` thành công).
- **Frontend Next.js Build:** **PASS** (11/11 routes tĩnh thành công).

---

## 4. Cập Nhật Sửa Lỗi & Kiểm Chứng Bổ Sung (`ML-FE-02`, 2026-11-22)

> Các số liệu ở mục 1–3 phía trên được giữ làm lịch sử Phase 04 ban đầu (trước audit). Sau đợt sửa `ML-FE-02`, toàn bộ pipeline ML và giao diện `/forecasting` đã được chuẩn hóa theo protocol `target-aware-h7-v1`:

- **Sửa phương pháp ML (`services/api/app/ml/`):**
  - Target-aware chronological split 4 tập `Train → Validation → Calibration → Holdout Test` với embargo `H=7` (`max target trước < min origin sau`, ngưỡng tối thiểu đồng bộ 93 ngày / 73 origins).
  - Bổ sung đủ `lag_1..lag_7`, sửa `SeasonalNaiveForecaster` trả đúng `[y(T-6)..y(T)]`, WAPE trả `null` khi tổng actual bằng 0, giữ nguyên `is_champion` theo lựa chọn Validation, sửa `mean_residual` có dấu (`actual - prediction`), hiệu chuẩn khoảng dự báo trên tập Calibration riêng và đo `empirical_coverage` trên Holdout Test.
  - Áp dụng quy tắc Silver và từ chối ngoại tệ ngoài VND/ngày thiếu quan sát mặc định; hỗ trợ `--models-dir` cho thực nghiệm cô lập và nhận diện artifact legacy (`LEGACY_UNVERIFIED`).
- **Hoàn thiện giao diện `/forecasting` (`apps/web/src/components/forecasting/`):**
  - Tải `/status` trước để phân tách `NOT_TRAINED`, `INSUFFICIENT_DATA`, `LEGACY_UNVERIFIED`, `UNAVAILABLE`, `503`, mất kết nối Backend và thiếu evaluation report; hiển thị `Không xác định` khi `WAPE = null`, ghi rõ nhãn `Lịch sử (Giả lập)`, độ phủ thực nghiệm và loại bỏ khẳng định `zero data leakage` / LaTeX thô.
- **Chi tiết thực nghiệm & kiểm thử:** Xem `docs/ML_EXPERIMENTS.md` mục 5–6, `docs/orchestration/progress/ML-FE-02.md`, `docs/orchestration/handovers/ML-FE-02.md`, `docs/orchestration/progress/ML-QA-03.md` và `docs/orchestration/handovers/ML-QA-03.md`.
- **Bổ sung `ML-QA-03` (2026-11-22):** Sửa phân vị bậc mẫu hữu hạn R1 (`ceil((n+1)*0.80)`, đưa empirical coverage 80% trên `tmp/ml-qa-03/models/` về đúng `83,67%`), chặn fail-closed provenance CSV/Parquet R2 và validate runtime `missing_day_policy` R3; chuẩn hóa tổ chức thư mục/tests theo [docs/REPOSITORY_STRUCTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/REPOSITORY_STRUCTURE.md).
