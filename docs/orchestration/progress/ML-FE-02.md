# Tiến Độ Thực Hiện Task ML-FE-02

- **Task ID:** `ML-FE-02` (ML-01 → FE-02, một agent thực hiện)
- **Ngày khởi tạo:** 2026-11-22 (Asia/Saigon)
- **Branch / HEAD:** `main`, HEAD `UNBORN` (toàn bộ mã nguồn chưa tracked)
- **Baseline đối chiếu:** `docs/orchestration/evidence/BE_FE_01_SOURCE_SNAPSHOT.json`

---

## Kế hoạch phương pháp & thay đổi Contract (chốt tại M0)

### 1. Phương pháp chia tách chuỗi thời gian (Target-Aware Split & Embargo)

- **Chân trời dự báo:** `H = 7` ngày (`t+1 .. t+7`).
- **Warm-up lịch sử:** `min_history_required = 14` ngày (origin đầu tiên tại chỉ số `t = 13`, đủ `lag_1..lag_7`, `lag_14`, `rolling_mean_7`, `rolling_std_7`).
- **Thứ tự tập:** `Train → Validation → Calibration → Holdout Test` (không random split).
- **Quy ước boundary bảo thủ theo ngày nhãn:**
  Tại mọi ranh giới `(tập trước, tập sau)`:
  `max(target_dates của tập trước) < min(origin_dates của tập sau)`.
  Với chuỗi ngày liên tục và `H = 7`, nếu origin cuối tập trước là `T_last` thì `max(target_date) = T_last + 7 ngày`, do đó `min(origin_date tập sau) >= T_last + 8 ngày`, tức **loại `embargo_origins = H = 7` origins** tại mỗi ranh giới (`Train|Val`, `Val|Cal`, `Cal|Test` → tổng `21` origins bị loại ở mặc định).
- **Cấu hình mặc định & ngưỡng Readiness:**
  - `horizon = 7`, `warmup_days = 14`
  - `min_train_origins = 10`, `val_origins = 14`, `cal_origins = 14`, `test_origins = 14`
  - Số origins tối thiểu: `10 + 14 + 14 + 14 + 3 * 7 = 73` origins.
  - Số ngày liên tục tối thiểu: `(14 - 1) + 7 + 73 = 93` ngày (thay cho ngưỡng 30 ngày sai trước đây).
  - Trên benchmark 120 ngày (`2026-08-01` → `2026-11-28`): tổng `100` origins → `Train: 37`, `Val: 14`, `Cal: 14`, `Test: 14`, bị loại ở 3 ranh giới: `21` origins.
- **Diễn giải đúng:** Đánh giá theo rolling-origin trên từng tập; các target trong cùng một tập có chồng lấp theo chân trời `H=7`, không gọi các origin liên tiếp là quan sát độc lập hoàn toàn.

### 2. Bảng thay đổi Contract Before / After (Mục H)

| Thành phần / Schema | Before (BE-01/FE-01) | After (ML-FE-02) | Consumer chịu ảnh hưởng |
|---|---|---|---|
| `StepMetric.wape` | `float` (`>= 0`) | `float \| None` (`null` khi `sum(y_true) == 0`) | `EvaluationDetailResponse`, `cli.py`, `forecasting.ts`, `forecasting-view.tsx` |
| `EvaluationMetrics.wape` | `float` (`>= 0`) | `float \| None` (`null` khi `sum(y_true) == 0`) | `ModelMetadata`, `ForecastStatusResponse`, `ForecastResponse.metrics_summary` |
| `BaselineComparison.wape` | `float` (`>= 0`) | `float \| None` (`null` khi `sum(y_true) == 0`) | `/api/v1/forecast/models`, `EvaluationDetailResponse.comparison_table`, `cli.py`, `forecasting-view.tsx` |
| `BaselineComparison` vai trò | Chỉ có `is_champion` | Giữ `is_champion` (theo validation/selection), bổ sung `model_family: str = "unknown"` và `selection_role: str \| None = None` | `evaluation.py`, `training.py`, `forecasting.ts`, `forecasting-view.tsx` |
| `ForecastPoint.lower_bound`, `upper_bound`, `confidence_level` | `int`, `int`, `float = 0.80` (luôn bắt buộc) | `int \| None`, `int \| None`, `float \| None`; phải cùng có hoặc cùng `null`; khi có thì `0 <= lower <= pred <= upper` và `0 < conf < 1` | `forecast.py`, `repository.py`, `cli.py`, `forecasting.ts`, `forecasting-view.tsx` |
| `ForecastResponse` interval metadata | Không có | Thêm `interval_status: "CALIBRATED" \| "UNAVAILABLE" \| "LEGACY_UNVERIFIED"` (default `"LEGACY_UNVERIFIED"` khi đọc cache cũ) và `interval_method: str \| None = None` | `forecast.py`, `repository.py`, `forecasting.ts`, `forecasting-view.tsx` |
| Protocol marker `target-aware-h7-v1` | Không có | Thêm `ModelMetadata.protocol_version: str \| None = None`, `ForecastStatusResponse.protocol_version: str \| None = None`, `ForecastResponse.metrics_summary["protocol_version"]`, `EvaluationDetailResponse.evaluation_window["protocol_version"]` | `training.py`, `forecast.py`, `repository.py`, `forecasting.ts`, `forecasting-view.tsx` |
| `EvaluationDetailResponse.interval_calibration` | Không có | Thêm `interval_calibration: IntervalCalibrationReport \| None = None` (status, method, nominal_level, calibration_sample_count, test_sample_count, empirical_coverage, step_coverage[], notes) | `training.py`, `forecasting.ts`, `forecasting-view.tsx` |
| `EvaluationDetailResponse.residual_analysis` | `mean_residual` gán nhầm bằng `mae` | `mean_residual = mean(actual - prediction)` (có dấu), giữ `method`, `leakage_guard`, thêm metadata selection/calibration | `training.py`, `forecasting.ts`, `forecasting-view.tsx` |
| Legacy cache handling | Đọc thô bounds 80% chưa kiểm định | Đọc nguyên file (không sửa disk), nhưng ép `interval_status = "LEGACY_UNVERIFIED"`, `interval_method = None`, bounds trả `null`; UI cảnh báo legacy chưa tái kiểm định | `repository.py`, `forecasting-view.tsx` |

---

## Nhật ký Checkpoints

### M0 — TESTED (Baseline xác nhận + viết regression tái hiện lỗi phương pháp)

- **Thời điểm:** 2026-11-22T02:27+07:00 (Asia/Saigon)
- **Đã làm:**
  - Kiểm tra `git status` (`main`, HEAD `UNBORN`, toàn bộ untracked), tiến trình đang chạy (không có python/uvicorn), đối chiếu 100/100 file trong `BE_FE_01_SOURCE_SNAPSHOT.json` (0 mismatch), ghi SHA-256 26 file trong `data/` vào `tmp/ml-fe-02-before/data_hashes.json`, sao lưu toàn bộ file sắp sửa vào `tmp/ml-fe-02-before/`.
  - Đọc toàn bộ rules, orchestration docs, skills liên quan, Next.js docs trong `apps/web/node_modules/next/dist/docs/`, source `services/api/app/ml/`, `data_pipeline/validation/rules.py`, `apps/web/src/components/forecasting/`.
  - Chạy baseline backend & frontend checks.
  - Chốt bảng thay đổi Contract phần H và thiết kế split/readiness/calibration ở trên.
- **File thay đổi / tạo:**
  - `docs/orchestration/progress/ML-FE-02.md` (tạo mới)
  - `services/api/tests/test_ml_methodology.py` (tạo mới — regression tái hiện lỗi phương pháp)
  - `tmp/ml-fe-02-before/*` (backup & `data_hashes.json`, nằm trong `tmp/` được ignore)
- **Bằng chứng:**
  - `services/api`: `.\.venv\Scripts\python.exe -m pytest -v` (trước khi thêm test tái hiện) → exit `0`; `51 passed, 0 failed, 0 skipped, 2 warnings`.
  - `services/api`: `.\.venv\Scripts\python.exe -m pytest -v tests/test_ml_methodology.py` → exit `1`; `7 failed, 1 passed` (tái hiện đủ các lỗi phương pháp: Seasonal Naive nội suy, thiếu target-aware split/embargo, readiness 30 ngày READY, WAPE=0 khi denominator=0, validation champion bị ghi đè bởi test, CSV bỏ qua GBP/missing days, thiếu protocol marker/calibration/signed residual).
  - `apps/web`: `npm.cmd run lint` → exit `0`; `npm.cmd run typecheck` → exit `0`; `npm.cmd run build` → exit `0` (11 static pages); `node --test tests/retail-formatters.test.mjs` → exit `0` (`3 passed, 0 failed`).
- **Giới hạn hoặc blocker:** Không có blocker.
- **Tiếp theo:** M1 — Nguồn dữ liệu, lịch, quy tắc Silver, tiền tệ và readiness đồng bộ với split.

### M1 — TESTED (Nguồn dữ liệu, lịch, quy tắc Silver, tiền tệ và readiness)

- **Thời điểm:** 2026-11-22T02:38+07:00 (Asia/Saigon)
- **Đã làm:**
  - Cập nhật `ForecastingDatasetBuilder` (`services/api/app/ml/dataset.py`): ưu tiên Gold `daily_revenue.parquet` qua `load_configured_source`, từ chối nhầm lẫn `forecasting_dataset.parquet` (cấp SKU), kiểm tra trùng lặp ngày ở Parquet.
  - Tái sử dụng `validate_and_clean_bronze_csv` từ Silver cho CSV benchmark: kiểm tra thiếu cột, ngày/số hợp lệ, đơn hủy (`CANCELLED_TRANSACTION`), trùng `(order_id, product_id)`, số lượng âm/0, giữ giá 0 khuyến mãi kèm cảnh báo, từ chối trộn tiền tệ và ngoại tệ chưa hỗ trợ (`!= VND`).
  - Mặc định `missing_day_policy="reject"` (không tự fill 0 ngày thiếu quan sát khi chưa xác nhận zero-sales; chế độ `explicit_zero_fill` phải truyền tường minh).
  - Đồng bộ `evaluate_readiness` với `DEFAULT_SPLIT_CONFIG` (`SplitConfig` trong `split.py`): yêu cầu tối thiểu 93 ngày (73 origins) cho H=7, warm-up 14, Train>=10, Val=14, Cal=14, Test=14 và 3 khoảng embargo 7 ngày.
- **File thay đổi / tạo:** `services/api/app/ml/dataset.py`, `services/api/tests/conftest.py`, `services/api/tests/test_phase04_forecasting.py`, `services/api/tests/test_ml_methodology.py`
- **Bằng chứng:** `services/api`: `.\.venv\Scripts\python.exe -m pytest -v` → exit `0`; `65 passed, 0 failed, 0 skipped` (gồm test 14/30/45/92 ngày `INSUFFICIENT_DATA`, 93 ngày `READY`, GBP/mixed currency/missing day/Silver quarantine/Parquet schema guard).
- **Giới hạn hoặc blocker:** Không.
- **Tiếp theo:** M2 — Feature, baseline và target-aware split.

### M2 — TESTED (Feature, baseline và target-aware split)

- **Thời điểm:** 2026-11-22T02:38+07:00 (Asia/Saigon)
- **Đã làm:**
  - Bổ sung đủ `lag_1..lag_7`, `lag_14` trong `FeatureEngineer` (`features.py`) dùng dữ liệu `<= cutoff_idx` (từ chối `cutoff_idx < 13`).
  - Sửa `SeasonalNaiveForecaster` (`baselines.py`): trả đúng `[y(T-6), ..., y(T)]` (`[lag_7, ..., lag_1]`) không nội suy; giữ `Naive` (`y(T)`) và `MovingAverage` (trung bình 7 ngày).
  - Sửa `TimeSeriesDataSplitter` (`split.py`): chia 4 tập `Train → Val → Cal → Test` kiểm tra bất biến `max(target_dates trước) < min(origin_dates sau)` tại mọi ranh giới, ghi rõ `dropped_boundary_origins = 21` cho H=7 mặc định.
- **File thay đổi / tạo:** `services/api/app/ml/features.py`, `services/api/app/ml/baselines.py`, `services/api/app/ml/split.py`, `services/api/tests/test_ml_methodology.py`
- **Bằng chứng:** `test_seasonal_naive_exact_7_step_nonlinear_series`, `test_features_invariant_to_future_mutations_and_rejects_short_cutoff`, `test_target_aware_split_enforces_embargo_on_target_dates` trong `65 passed` (`pytest -v`, exit `0`).
- **Giới hạn hoặc blocker:** Không.
- **Tiếp theo:** M3 — Chỉ số, chọn model theo validation và calibration riêng.

### M3 — TESTED (Chỉ số, chọn model theo validation và calibration riêng)

- **Thời điểm:** 2026-11-22T02:38+07:00 (Asia/Saigon)
- **Đã làm:**
  - `evaluation.py`: validate shape/NaN/inf/rỗng; WAPE trả `None` khi `sum(y_true) == 0` (kể cả all-zero); MAPE chỉ tính trên `actual > 0` kèm `mape_valid_count` và `mape_skipped_count`.
  - Chọn model trên tập Validation (`val_champion_id`), giữ nguyên `is_champion` theo kết quả validation khi lập bảng Holdout Test, phân biệt `model_family` (`baseline` | `ml`) và `selection_role` (`validation_champion` | `preferred_override` | `candidate` | `baseline`).
  - Hiệu chuẩn khoảng dự báo trên tập Calibration riêng (`calibrate_prediction_intervals`, `split_conformal_abs_residual_per_step`, nominal 80%, tối thiểu 5 origins) cho model được chọn (kể cả baseline); đo `empirical_coverage` tổng và từng bước trên Holdout Test (`evaluate_interval_coverage`). Nếu thiếu calibration thì đặt `interval_status = UNAVAILABLE` và bounds `None`.
  - Sửa `mean_residual = mean(actual - prediction)` có dấu trong `training.py`.
- **File thay đổi / tạo:** `services/api/app/ml/evaluation.py`, `services/api/app/ml/forecast.py`, `services/api/app/ml/training.py`, `services/api/app/ml/schemas.py`
- **Bằng chứng:** `test_metrics_validation_wape_zero_and_hand_calculated_values`, `test_validation_champion_preserved_on_test_table`, `test_calibration_and_coverage_hand_calculated`, `test_training_pipeline_selects_baseline_when_better_on_validation`, `test_training_pipeline_signed_mean_residual_and_calibration` trong `65 passed` (`pytest -v`, exit `0`).
- **Giới hạn hoặc blocker:** Không.
- **Tiếp theo:** M4 — Artifact/API, legacy handling, CLI `--models-dir` và OpenAPI snapshot.

### M4 — TESTED (Artifact/API, legacy handling, CLI và OpenAPI snapshot)

- **Thời điểm:** 2026-11-22T02:39+07:00 (Asia/Saigon)
- **Đã làm:**
  - Cập nhật `schemas.py` đồng bộ toàn bộ mục H (WAPE nullable, bounds/confidence nullable đồng bộ, `interval_status` `CALIBRATED|UNAVAILABLE|LEGACY_UNVERIFIED`, `interval_method`, `protocol_version = "target-aware-h7-v1"`, `IntervalCalibrationReport` có types cụ thể).
  - Cập nhật `artifacts.py` (`publish_run_outputs`): validate toàn bộ payload/metadata/forecast/evaluation trước khi ghi staged files và cập nhật `active_model.json` sau cùng với rollback nếu lỗi.
  - Cập nhật `repository.py`: giữ nguyên file legacy trên disk nhưng ép `interval_status = LEGACY_UNVERIFIED`, `interval_method = None`, bounds `None` khi thiếu `protocol_version`; kiểm tra nhất quán trạng thái `CALIBRATED`/`UNAVAILABLE`.
  - Cập nhật `cli.py`: thêm `--models-dir`, `--missing-day-policy`, `--seed`, `moving_average` vào `--model` và xử lý hiển thị `WAPE = None` / `UNAVAILABLE` an toàn.
  - Chạy thực nghiệm offline vào `tmp/ml-fe-02/models/` (`benchmark_retail_120d.csv`, seed 42); không chạm `data/models/` gốc.
- **File thay đổi / tạo:**
  - `services/api/app/ml/schemas.py`, `artifacts.py`, `repository.py`, `training.py`, `cli.py`
  - `services/api/tests/test_forecast_repository.py`, `test_phase04_forecasting.py`, `test_ml_methodology.py`
  - `docs/orchestration/evidence/ML_FE_02_OPENAPI_SNAPSHOT.json`, `ML_FE_02_EXPERIMENT_EVALUATION.json`, `ML_FE_02_EXPERIMENT_FORECAST.json`
- **Bằng chứng:**
  - `services/api`: `.\.venv\Scripts\python.exe -m pytest -v` → exit `0`; `65 passed, 0 failed, 0 skipped`.
  - `services/api`: `.\.venv\Scripts\python.exe -m app.ml.cli train --source data/sources/benchmark_retail_120d.csv --models-dir tmp/ml-fe-02/models --model auto --seed 42` → exit `0`. Validation champion: `hist_gradient_boosting` (MAE `722,301.40 đ`); Holdout test: `seasonal_naive` MAE `777,479.59 đ` (WAPE `21.55%`), `moving_average` `976,397.96 đ`, `ridge` `1,007,345.65 đ`, `hist_gradient_boosting` `1,013,460.54 đ` (WAPE `28.09%`, `[CHAMPION]` theo validation), `naive` `1,351,265.31 đ`; coverage thực nghiệm 80% trên 98 ô test: `88.78%` (từ 14 calibration origins); `mean_residual = -5,819.97 đ`.
- **Giới hạn hoặc blocker:** Không; 26 hash dữ liệu/model gốc giữ nguyên.
- **Tiếp theo:** M5 — Đồng bộ TypeScript & hoàn thiện UI `/forecasting` trung thực.

### M5 — TESTED (Đồng bộ TypeScript & hoàn thiện giao diện `/forecasting` trung thực)

- **Thời điểm:** 2026-11-22T02:48+07:00 (Asia/Saigon)
- **Đã làm:**
  - Cập nhật `apps/web/src/types/forecasting.ts` khớp toàn bộ thay đổi contract phần H (WAPE nullable, bounds/confidence nullable, `interval_status`, `interval_method`, `protocol_version`, `IntervalCalibrationReport`).
  - Tạo helper `apps/web/src/components/forecasting/forecast-helpers.ts` (không sửa formatter Dashboard FE-01).
  - Sửa `apps/web/src/components/forecasting/forecasting-view.tsx`: tải `/status` trước rồi mới dùng `Promise.allSettled` cho `/latest` và `/evaluation`; phân biệt rõ `NOT_TRAINED` (kèm `data_readiness` của nguồn cấu hình), `LEGACY_UNVERIFIED` (ẩn bounds cũ), `UNAVAILABLE` (không vẽ bounds giả), `503` (artifact/cache hỏng), mất kết nối Backend, thiếu `/evaluation` (404), WAPE `null` (`Không xác định`) / `0` (`0,0%`), improvement `0` và âm; gắn nhãn `Lịch sử (Giả lập)`, phân biệt `Baseline` với `Ứng viên ML`, bỏ `"zero data leakage"` và LaTeX thô, thêm `isAnimationActive={false}` trên Recharts `<Line>`.
- **File thay đổi / tạo:**
  - `apps/web/src/types/forecasting.ts`
  - `apps/web/src/components/forecasting/forecast-helpers.ts` (tạo mới)
  - `apps/web/src/components/forecasting/forecasting-view.tsx`
  - `apps/web/tests/forecast-helpers.test.mjs` (tạo mới)
  - `apps/web/tests/forecasting-ui.playwright.txt` (tạo mới)
- **Bằng chứng:**
  - `apps/web`: `npm.cmd run lint` → exit `0`; `npm.cmd run typecheck` → exit `0`; `npm.cmd run build` → exit `0` (11 static pages); `node --test tests/retail-formatters.test.mjs` → `3 passed`; `node --test tests/forecast-helpers.test.mjs` → `5 passed`.
  - `playwright-cli` với server local trỏ `tmp/ml-fe-02/models`: `forecasting-ui.playwright.txt` → exit `0` (`26` check pass ở 1440/768/375, keyboard focus, NOT_TRAINED, LEGACY_UNVERIFIED, UNAVAILABLE, WAPE null/0, missing eval 404, 503, outage/retry, loading; 0 unexpected page errors); `dashboard-currency.playwright.txt` → exit `0` (`15` check pass FE-01); kiểm tra API thật `/forecasting`, `/dashboard`, `/analytics`, `/data-quality` 0 console error; server và browser đã dừng.
- **Giới hạn hoặc blocker:** Không.
- **Tiếp theo:** M6 — Kiểm chứng cuối, cập nhật tài liệu, khóa handover `READY_FOR_REVIEW`.

### M6 — READY_FOR_REVIEW (Kiểm chứng cuối, tài liệu và bàn giao)

- **Thời điểm:** 2026-11-22T02:50+07:00 (Asia/Saigon)
- **Đã làm:**
  - Cập nhật 6 tài liệu ML (`ML_ARCHITECTURE.md`, `FORECASTING_METHODOLOGY.md`, `FEATURE_ENGINEERING.md`, `MODEL_EVALUATION.md`, `ML_EXPERIMENTS.md`, `PHASE04_RESULTS.md`), 4 workflows (`.ai/workflows/ml-experiment.md`, `model-training.md`, `model-evaluation.md`, `model-release-check.md`), 3 skills ML (`.agents/skills/retail-ml-engineering`, `retail-forecast-validation`, `retail-ml-evaluation`), và trạng thái tại `PROJECT_STATUS.md`, `TASK_BOARD.md`, `SKILLS_REGISTRY.md`.
  - Chạy lại toàn bộ kiểm thử Backend, Frontend static + unit tests và Playwright sau lần sửa code cuối cùng; đối chiếu SHA-256 26 file `data/` & `data/models/` giữ nguyên 100%; xuất snapshot & handover.
- **File thay đổi / tạo:**
  - `docs/orchestration/evidence/ML_FE_02_SOURCE_SNAPSHOT.json`, `ML_FE_02_RESULTS.json`, `ML_FE_02_OPENAPI_SNAPSHOT.json`, `ML_FE_02_EXPERIMENT_EVALUATION.json`, `ML_FE_02_EXPERIMENT_FORECAST.json`
  - `docs/orchestration/handovers/ML-FE-02.md`
  - Các file tài liệu/workflow/skill/status liệt kê ở trên.
- **Bằng chứng:**
  - `services/api`: `.\.venv\Scripts\python.exe -m pytest -v` → exit `0` (`65 passed, 0 failed, 0 skipped, 2 warnings`).
  - `apps/web`: `lint` exit `0`, `typecheck` exit `0`, `build` exit `0`, `retail-formatters.test.mjs` `3 passed`, `forecast-helpers.test.mjs` `5 passed`.
  - `playwright-cli`: `forecasting-ui.playwright.txt` (`26` check) + `dashboard-currency.playwright.txt` (`15` check) + smoke real API 4 route đều exit `0`; mọi server tạm đã dừng.
  - Hash check `data/`: `26/26` khớp `tmp/ml-fe-02-before/data_hashes.json` (`0` mismatch).
- **Giới hạn hoặc blocker:** HEAD vẫn `UNBORN` (chưa có commit); `data/models/` gốc giữ nguyên trạng thái legacy theo yêu cầu không tự phát hành model mới; benchmark 120 ngày là `DEMO_SYNTHETIC_DATA`. Trạng thái cuối: **`READY_FOR_REVIEW`**.
