# Kiến Trúc Hệ Thống Machine Learning (`ML_ARCHITECTURE.md`)

> Tài liệu mô tả kiến trúc tầng Machine Learning (Predictive AI) trong dự án **Retail Decision AI**, tổ chức theo chuẩn **Modular Monolith** tích hợp trong tiến trình Python FastAPI (`services/api/app/ml/`).

---

## 1. Vị Trí Trong Sơ Đồ Kiến Trúc Hệ Thống

```
               ┌───────────────────────────┐
               │    WEB APP (Next.js)      │
               │ /dashboard, /forecasting  │
               └─────────────┬─────────────┘
                             │ HTTP JSON (/api/v1/forecast/*)
               ┌─────────────▼─────────────┐
               │          FASTAPI          │
               │   Backend Modular Monolith│
               └─────────────┬─────────────┘
        ┌────────────────────┼────────────────────┐
        │                    │                    │
┌───────▼────────┐   ┌───────▼────────┐   ┌───────▼────────┐
│   LAKEHOUSE    │   │   PYTHON ML    │   │   GEMINI API   │
│Bronze/Silver/  │   │  Dự báo (7d)   │   │  Giải thích    │
│     Gold       │──>│  Đánh giá      │──>│     Gợi ý      │
│(DuckDB+Parquet)│   │(Scikit-learn)  │   │ (Phase 05)     │
└────────────────┘   └────────────────┘   └────────────────┘
```

---

## 2. Cấu Trúc Mã Nguồn Module Machine Learning (`services/api/app/ml/`)

```text
services/api/app/ml/
├── __init__.py               # Khởi tạo package ML
├── schemas.py                # Schema Pydantic: ForecastResponse, ModelMetadata, EvaluationMetrics, Status
├── dataset.py                # ForecastingDatasetBuilder: nạp dữ liệu, tạo calendar spine, kiểm tra readiness
├── features.py               # FeatureEngineer: calendar, lag, rolling window strictly shifted (zero leakage)
├── split.py                  # TimeSeriesDataSplitter: chia train/val/test theo thời gian
├── baselines.py              # Baseline models: Naive, Seasonal Naive, Moving Average
├── models.py                 # Scikit-learn forecasters: DirectRidgeForecaster, DirectHistGradientBoosting
├── evaluation.py             # Tính toán MAE, RMSE, WAPE, zero-safe MAPE và so sánh đa mô hình
├── artifacts.py              # ModelArtifactManager: lưu/đọc model.joblib kèm metadata SHA-256
├── forecast.py               # ForecastGenerator: sinh dự báo 7 ngày kèm khoảng tin cậy 80% (prediction intervals)
├── repository.py             # ForecastRepository: truy cập read-only, cache kết quả, kiểm tra trạng thái
├── router.py                 # FastAPI endpoints: /status, /latest, /models, /evaluation
├── cli.py                    # Giao diện dòng lệnh: train, evaluate, forecast, status
└── benchmark_generator.py    # Bộ sinh dữ liệu thử nghiệm bán lẻ chuẩn hóa 120 ngày (DEMO_SYNTHETIC_DATA)
```

---

## 3. Các Nguyên Tắc MLOps Cốt Lõi Áp Dụng Trong Phase 04

1. **Không chạy training trong HTTP request:**
   - Việc huấn luyện mô hình và backtesting tiêu tốn tài nguyên CPU được thực thi độc lập qua CLI `python -m app.ml.cli train` hoặc scheduled batch job.
   - Các HTTP endpoint `/api/v1/forecast/*` hoàn toàn read-only, phục vụ dự báo từ artifact đã được kiểm định và cache an toàn.
2. **Chiến lược Direct Multi-step Forecasting ($H=7$):**
   - Huấn luyện 7 mô hình con độc lập $M_1, M_2, \dots, M_7$ tương ứng với 7 ngày tiếp theo.
   - Tại thời điểm cắt $T$, đặc trưng $X_T$ chỉ dùng dữ liệu $\le T$.
   - Loại bỏ lỗi tích lũy (error compounding) của Recursive Forecasting và kiểm soát rò rỉ dữ liệu qua target-aware embargo (`target-aware-h7-v1`, tách riêng `Train → Validation → Calibration → Holdout Test`).
3. **Quản lý Artifact, Protocol Marker & Kiểm tra Checksum (SHA-256):**
   - Mỗi mô hình sau khi huấn luyện được lưu dưới dạng file binary `.joblib` và một file `_metadata.json` chứa mã băm SHA-256 cùng `protocol_version: "target-aware-h7-v1"`.
   - Các run thử nghiệm ghi vào thư mục riêng (`--models-dir tmp/...`); chỉ cập nhật pointer và cache sau khi kiểm tra hợp lệ toàn bộ run outputs, kèm rollback nếu ghi lỗi (trên local FS, chưa phải transaction phân tán).
   - Artifact/cache legacy thiếu `protocol_version` vẫn đọc được ở chế độ `LEGACY_UNVERIFIED` (ẩn bounds chưa hiệu chuẩn) mà không ghi đè file gốc.
4. **Phân định rạch ròi dữ liệu:**
   - Mọi dự báo và mô hình sinh ra từ tập dữ liệu thử nghiệm đều gắn cờ `data_classification: "DEMO_SYNTHETIC_DATA"` và `is_demo: true`, kèm thông điệp từ chối trách nhiệm (`disclaimer`) minh bạch.
   - Nguồn dữ liệu ưu tiên Gold `daily_revenue.parquet` hoặc CSV đạt quy tắc Silver (tiền tệ `VND`, cách ly đơn hủy/trùng, không tự điền 0 ngày thiếu quan sát mặc định).


## FORECAST-19 — Run bất biến và kích hoạt local

`ml/source.py` pin snapshot v2/checksum và tạo calendar evidence có scope. `ml/cli.py train --active-snapshot --models-dir ... [--calendar-pack ...]` tái dùng dataset/features/split/training/evaluation hiện có; không train trong HTTP. CLI không còn mặc định chọn benchmark.

`data/models/_staging/<run>/` được kiểm schema, protocol, source và mọi outputs trước chuyển sang `data/models/runs/<model_id>/`. Chỉ `active_model.json` ở root được thay atomic; pointer chứa `run_dir` + SHA-256 của binary, metadata, forecast, evaluation, training_daily.csv, snapshot_manifest, calendar evidence và rollback pointer. Artifact/cache cũ ở root không bị ghi đè. Mỗi request resolve pointer mới và kiểm checksum; source đổi trong lúc train/kích hoạt thì không release hoặc rollback. Sau đó source đổi vẫn bị `SOURCE_MISMATCH` khi đọc.

`ModelMetadata.dataset_checksum` luôn là checksum của tệp Parquet/CSV thực, `artifact_checksum` là SHA-256 binary. `source_identity.data_fingerprint` là fingerprint nghiệp vụ riêng; snapshot identity bao gồm namespace/version/currency/classification/dataset hash. Gold analytics thêm `source_fingerprint` để consumer phát hiện snapshot đổi giữa các truy vấn. Assistant thêm tóm tắt forecast tổng thể có scope, không gửi giao dịch thô/paths/proof cho Gemini.

Biến `FORECAST_MODELS_DIR` tùy chọn phục vụ repository cô lập; mặc định vẫn `data/models`. Runtime model release local một máy, không phải distributed transaction/catalog. Không có service, queue hay dependency mới.
