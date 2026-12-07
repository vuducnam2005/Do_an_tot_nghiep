# ML-FE-02 — Bàn Giao Sửa Dự Báo ML & Giao Diện `/forecasting`

- **Ngày:** 2026-11-22 (Asia/Saigon)
- **Task ID:** `ML-FE-02` (ML-01 → FE-02)
- **Trạng thái cuối:** **`READY_FOR_REVIEW`** (chưa `USER_APPROVED`, chưa tích hợp/thay model production tại `data/models/`, chưa commit Git)

---

## 1. Tóm Tắt & Trạng Thái Từng Mốc

| Mốc | Trạng thái | Tóm tắt kết quả |
|---|---|---|
| M0 | `TESTED` | Xác nhận baseline (`51 passed`, FE checks pass, 100/100 file khớp snapshot), lưu backup/hashes tại `tmp/ml-fe-02-before/`, viết regression tái hiện 7 lỗi phương pháp. |
| M1 | `TESTED` | Ưu tiên Gold `daily_revenue.parquet` (chặn nhầm `forecasting_dataset.parquet`), tái sử dụng quy tắc Silver cho CSV, từ chối ngoại tệ ngoài `VND` và ngày thiếu quan sát mặc định (`missing_day_policy="reject"`), đồng bộ readiness 93 ngày (73 origins) với `SplitConfig`. |
| M2 | `TESTED` | Bổ sung đủ `lag_1..lag_7`, `lag_14`; sửa `SeasonalNaiveForecaster` trả `[y(T-6)..y(T)]` không nội suy; sửa `TimeSeriesDataSplitter` chia `Train → Val → Cal → Test` với embargo `H=7` bảo đảm `max(target_dates trước) < min(origin_dates sau)`. |
| M3 | `TESTED` | WAPE trả `null` khi tổng actual bằng 0; chọn Champion bằng Validation và giữ `is_champion` trên bảng Test; hiệu chuẩn khoảng tin cậy riêng trên tập Calibration (`split_conformal_abs_residual_per_step`) và đo `empirical_coverage` trên Test; sửa `mean_residual` có dấu (`actual - prediction`). |
| M4 | `TESTED` | Đồng bộ schema phần H + marker `target-aware-h7-v1`; `publish_run_outputs` validate và rollback khi lỗi; đọc cache legacy ở chế độ `LEGACY_UNVERIFIED` không sửa file gốc; bổ sung `--models-dir` vào CLI và chạy thực nghiệm tại `tmp/ml-fe-02/models/`. |
| M5 | `TESTED` | Cập nhật `forecasting.ts` & `forecasting-view.tsx`: tải `/status` trước, tách rõ `NOT_TRAINED`, `INSUFFICIENT_DATA`, `LEGACY_UNVERIFIED`, `UNAVAILABLE`, `503`, mất kết nối, thiếu `/evaluation`; hiển thị `Không xác định` khi `WAPE = null`, `Lịch sử (Giả lập)`, độ phủ thực nghiệm, bỏ `"zero data leakage"` và LaTeX thô. |
| M6 | `READY_FOR_REVIEW` | Chạy lại toàn bộ checks sau sửa cuối, đối chiếu hash 26 file `data/` giữ nguyên, cập nhật docs/workflows/skills/progress/evidence/handover. |

**Blocker:** Không có blocker kỹ thuật. Lưu ý chưa thay đổi `data/models/` gốc và repo vẫn ở `HEAD UNBORN` (chờ người dùng review và quyết định commit/release).

---

## 2. Baseline, Snapshot & Danh Sách File Thay Đổi / Tạo Mới

- **Baseline:** `main`, HEAD `UNBORN`, đối chiếu [BE_FE_01_SOURCE_SNAPSHOT.json](../evidence/BE_FE_01_SOURCE_SNAPSHOT.json) (100/100 khớp tại M0). Không có commit hash được tạo.
- **Snapshot sau sửa:** [ML_FE_02_SOURCE_SNAPSHOT.json](../evidence/ML_FE_02_SOURCE_SNAPSHOT.json) (33 file code/test/doc/skill/workflow).
- **Backup trước sửa:** `tmp/ml-fe-02-before/` (nằm trong `tmp/` được `.gitignore`).

### File đã sửa
- Backend ML: `services/api/app/ml/schemas.py`, `dataset.py`, `features.py`, `split.py`, `baselines.py`, `evaluation.py`, `forecast.py`, `training.py`, `artifacts.py`, `repository.py`, `cli.py`
- Backend Tests: `services/api/tests/conftest.py`, `test_phase04_forecasting.py`, `test_forecast_repository.py`
- Frontend: `apps/web/src/types/forecasting.ts`, `apps/web/src/components/forecasting/forecasting-view.tsx`
- Docs ML & Status: `docs/ML_ARCHITECTURE.md`, `FORECASTING_METHODOLOGY.md`, `FEATURE_ENGINEERING.md`, `MODEL_EVALUATION.md`, `ML_EXPERIMENTS.md`, `PHASE04_RESULTS.md`, `docs/PROJECT_STATUS.md`, `docs/SKILLS_REGISTRY.md`, `docs/orchestration/TASK_BOARD.md`
- Workflows & Skills ML: `.ai/workflows/ml-experiment.md`, `model-training.md`, `model-evaluation.md`, `model-release-check.md`; `.agents/skills/retail-ml-engineering/SKILL.md`, `retail-forecast-validation/SKILL.md`, `retail-ml-evaluation/SKILL.md`

### File tạo mới
- Backend Tests: `services/api/tests/test_ml_methodology.py`
- Frontend Helper & Tests: `apps/web/src/components/forecasting/forecast-helpers.ts`, `apps/web/tests/forecast-helpers.test.mjs`, `apps/web/tests/forecasting-ui.playwright.txt`
- Orchestration / Evidence: `docs/orchestration/progress/ML-FE-02.md`, `docs/orchestration/handovers/ML-FE-02.md`, `docs/orchestration/evidence/ML_FE_02_RESULTS.json`, `ML_FE_02_SOURCE_SNAPSHOT.json`, `ML_FE_02_OPENAPI_SNAPSHOT.json`, `ML_FE_02_EXPERIMENT_EVALUATION.json`, `ML_FE_02_EXPERIMENT_FORECAST.json`

---

## 3. Quy Tắc Trước/Sau, Phân Tách & Nguồn Dữ Liệu

| Hạng mục | Trước (BE-01) | Sau (ML-FE-02) |
|---|---|---|
| Nguồn & tiền tệ CSV/Parquet | CSV query bỏ qua cột status/duplicate, tự fill missing=0, không chặn ngoại tệ | CSV qua `validate_and_clean_bronze_csv` (Silver), chặn trộn tiền tệ và ngoại tệ `!= VND`, mặc định `missing_day_policy="reject"`, chặn nhầm `forecasting_dataset.parquet` |
| Readiness | Hardcode `>= 30` ngày | Đồng bộ `SplitConfig` (`DEFAULT_SPLIT_CONFIG`): `>= 93` ngày (`>= 73` origins) |
| Split & Embargo | Chỉ kiểm tra cutoff `Train < Val < Test`, không có tập Calibration | `Train → Val → Cal → Test` với `max(target_dates trước) < min(origin_dates sau)` (`embargo = H = 7`, loại 21 boundary origins) |
| Seasonal Naive | Nội suy tuyến tính giữa `lag_7` và `lag_1` | Đúng `[y(T-6), ..., y(T)]` qua `lag_7..lag_1` |
| Chọn Champion | `is_champion` tính theo MAE trên Test | Chọn trên Validation; `is_champion` giữ nguyên trên Test; `preferred_model` ghi `selection_role="preferred_override"` |
| WAPE & Mean Residual | WAPE=0 khi sum(actual)=0; `mean_residual = MAE` | WAPE=`null` khi sum(actual)<=0; `mean_residual = mean(actual - prediction)` có dấu |
| Khoảng dự báo | Residual trên tập Train (`std=0` cho baseline), hardcode 80% | `split_conformal_abs_residual_per_step` trên tập Calibration riêng (`>= 5` origins), đo `empirical_coverage` trên Test; `UNAVAILABLE`/`LEGACY_UNVERIFIED` khi thiếu kiểm định |

- **Thực nghiệm tái lập (`tmp/ml-fe-02/models/`):**
  - Nguồn: `data/sources/benchmark_retail_120d.csv` (`DEMO_SYNTHETIC_DATA`, SHA-256 `18db065a67b5b7783cde137ee02a3e71cb5baf32c925a1fb77848d7c565366b1`)
  - Protocol: `target-aware-h7-v1`, `seed = 42`, `H = 7`, `warmup = 14`, `embargo = 7`
  - Phân tách 100 origins: Train `37` (`2026-08-14..2026-09-19`, targets `..2026-09-26`), Val `14` (`2026-09-27..2026-10-10`, targets `..2026-10-17`), Cal `14` (`2026-10-18..2026-10-31`, targets `..2026-11-07`), Test `14` (`2026-11-08..2026-11-21`, targets `2026-11-09..2026-11-28`, `98` ô), loại `21` boundary origins.

---

## 4. Kết Quả Thực Nghiệm (Validation, Holdout Test & Coverage)

| Mô hình | MAE Validation | MAE Test | RMSE Test | WAPE Test | Cải thiện vs Naive (Test) | Vai trò |
|---|---|---|---|---|---|---|
| `seasonal_naive` | 1.145.806 đ | **777.480 đ** | **940.687 đ** | **21,55%** | **+42,46%** | Baseline (MAE test thấp nhất) |
| `moving_average` | 824.287 đ | 976.398 đ | 1.179.629 đ | 27,06% | +27,74% | Baseline |
| `ridge` | 784.341 đ | 1.007.346 đ | 1.205.363 đ | 27,92% | +25,45% | Ứng viên ML |
| `hist_gradient_boosting` | **722.301 đ** | 1.013.461 đ | 1.219.388 đ | 28,09% | +25,00% | **Validation Champion (Được chọn)** |
| `naive` | 1.059.235 đ | 1.351.265 đ | 1.641.121 đ | 37,45% | Mốc đối chiếu | Baseline |

- **Độ phủ khoảng dự báo (`HistGradientBoosting`):** Nominal `80%`, hiệu chuẩn từ `14` calibration origins, độ phủ thực nghiệm trên Holdout Test = **`88,78%`** (`98` ô test; từng bước `+1..+7`: `92,9%`, `64,3%`, `85,7%`, `85,7%`, `100%`, `100%`, `92,9%`). `mean_residual = -5.819,97 đ`.
- **Giới hạn:** Cỡ mẫu nhỏ (14 origins/tập), target 7 ngày chồng lấp trong mỗi tập rolling-origin, chuỗi tự tương quan nên không bảo đảm độ phủ tương lai đạt đúng 80%; dữ liệu là `DEMO_SYNTHETIC_DATA`.

---

## 5. API Contract, Legacy Migration & OpenAPI

- Giữ nguyên 4 endpoint `/api/v1/forecast/{status,latest,models,evaluation}` và error envelope `{error_code, message, details}`.
- Đồng bộ contract phần H: `wape` nullable (`number | null`), `ForecastPoint` bounds/confidence nullable đồng bộ, `ForecastResponse.interval_status` (`CALIBRATED | UNAVAILABLE | LEGACY_UNVERIFIED`) + `interval_method`, `EvaluationDetailResponse.interval_calibration` có schema cụ thể, protocol marker `target-aware-h7-v1`.
- Cache legacy tại `data/models/` vẫn đọc được với status `LEGACY_UNVERIFIED` và ẩn bounds chưa hiệu chuẩn (không sửa file trên disk).
- **OpenAPI & Fixtures sau sửa:**
  - [ML_FE_02_OPENAPI_SNAPSHOT.json](../evidence/ML_FE_02_OPENAPI_SNAPSHOT.json)
  - [ML_FE_02_EXPERIMENT_EVALUATION.json](../evidence/ML_FE_02_EXPERIMENT_EVALUATION.json)
  - [ML_FE_02_EXPERIMENT_FORECAST.json](../evidence/ML_FE_02_EXPERIMENT_FORECAST.json)

---

## 6. Lệnh Kiểm Chứng Sau Sửa Cuối

| Lệnh | CWD | Exit | Kết quả thực tế |
|---|---|---|---|
| `.\.venv\Scripts\python.exe -m pytest -v` | `services/api` | `0` | `65 passed, 0 failed, 0 skipped, 2 warnings` (anyio deprecation, loky physical cores) |
| `npm.cmd run lint` | `apps/web` | `0` | Pass, 0 errors/warnings |
| `npm.cmd run typecheck` | `apps/web` | `0` | Pass (`tsc --noEmit`) |
| `npm.cmd run build` | `apps/web` | `0` | Pass, 11 static pages |
| `node --test tests/retail-formatters.test.mjs` | `apps/web` | `0` | `3 passed, 0 failed` (1 Node `MODULE_TYPELESS_PACKAGE_JSON` warning) |
| `node --test tests/forecast-helpers.test.mjs` | `apps/web` | `0` | `5 passed, 0 failed` (1 Node `MODULE_TYPELESS_PACKAGE_JSON` warning) |
| `playwright-cli` + `forecasting-ui.playwright.txt` (`MOCK_FOR_TEST_ONLY` có tháo route) | root | `0` | `26` checks pass (1440/768/375, keyboard focus, NOT_TRAINED, LEGACY_UNVERIFIED, UNAVAILABLE, WAPE null/0, eval 404, 503, outage/retry, delayed loading; `0` unexpected page errors) |
| `playwright-cli` + `dashboard-currency.playwright.txt` | root | `0` | `15` checks pass (FE-01 regression) |
| `playwright-cli` real API smoke (`/forecasting`, `/dashboard`, `/analytics`, `/data-quality`) | root | `0` | Render sạch với server tạm trỏ `tmp/ml-fe-02/models/`, `0` console error; server & browser đã dừng |

---

## 7. Hash Dữ Liệu Gốc, Output Thử Nghiệm & Đề Xuất Tiếp Theo

- **Dữ liệu & model gốc (`data/`):** `26/26` file khớp SHA-256 trước và sau task (`0` thay đổi).
- **Output thử nghiệm:** `tmp/ml-fe-02/models/` (bị `.gitignore`), kèm JSON kiểm chứng trong `docs/orchestration/evidence/ML_FE_02_EXPERIMENT_*.json`.
- **Breaking changes có chủ đích theo phần H:** `wape` và `lower_bound`/`upper_bound`/`confidence_level` chuyển thành nullable; legacy cache không còn trả bounds 80% giả định khi thiếu calibration/protocol marker.
- **Đề xuất tiếp theo:**
  1. Người dùng/Codex review kết quả `ML-FE-02` và quyết định có huấn luyện/phát hành lại model mới vào `data/models/` (hoặc chọn `Seasonal Naive` / `HistGradientBoosting`) hay giữ baseline hiện tại.
  2. Khởi tạo commit baseline Git đầu tiên khi người dùng sẵn sàng.
  3. Khi có dữ liệu doanh nghiệp thật (`REAL_DATA`), thu thập tối thiểu 93+ ngày liên tục và chạy lại kiểm định trước khi kích hoạt Gemini AI diễn giải (Phase 05).
