# Tiến Độ Thực Hiện Task ML-QA-03

- **Task ID:** `ML-QA-03`
- **Ngày khởi tạo:** 2026-11-22 (Asia/Saigon)
- **Branch / HEAD:** `main`, HEAD `UNBORN`
- **Baseline đối chiếu:** `docs/orchestration/evidence/ML_QA_03_BASELINE.json`

---

## Kế hoạch cấu trúc & mapping di chuyển (chốt tại M0)

### 1. Sơ đồ hiện trạng trước di chuyển
- `apps/web/tests/`: chứa lẫn 2 file unit test (`retail-formatters.test.mjs`, `forecast-helpers.test.mjs`) và 2 file kịch bản Playwright CLI (`dashboard-currency.playwright.txt`, `forecasting-ui.playwright.txt`).
- `services/api/tests/`: chứa phẳng 7 file test + `conftest.py` (trong đó 3 file thuộc ML: `test_phase04_forecasting.py`, `test_forecast_repository.py`, `test_ml_methodology.py`).
- `.gitignore`: đã ignore `data/lake/`, `data/metadata/`, `data/quality/`, `data/sources/*.csv|parquet|xlsx`, nhưng chưa ignore `data/models/`.
- `scripts/check.ps1` và `.github/workflows/ci.yml`: chưa chạy `node --test` cho unit test phía Web (`apps/web/tests/unit/*.test.mjs`).

### 2. Bảng mapping di chuyển (`cũ → mới`) và caller chịu ảnh hưởng

| Đường dẫn cũ | Đường dẫn mới | Lý do | Caller / tham chiếu cần cập nhật |
|---|---|---|---|
| `apps/web/tests/retail-formatters.test.mjs` | `apps/web/tests/unit/retail-formatters.test.mjs` | Tách unit tests Node khỏi kịch bản E2E browser | Import `../src/...` → `../../src/...`; `apps/web/package.json` (`test:unit`), `scripts/check.ps1`, `.github/workflows/ci.yml`, `README.md`, `docs/REPOSITORY_STRUCTURE.md` |
| `apps/web/tests/forecast-helpers.test.mjs` | `apps/web/tests/unit/forecast-helpers.test.mjs` | Tách unit tests Node khỏi kịch bản E2E browser | Import `../src/...` → `../../src/...`; `apps/web/package.json` (`test:unit`), `scripts/check.ps1`, `.github/workflows/ci.yml`, `README.md`, `docs/REPOSITORY_STRUCTURE.md` |
| `apps/web/tests/dashboard-currency.playwright.txt` | `apps/web/tests/e2e/dashboard-currency.playwright.txt` | Gom kịch bản Playwright CLI vào `tests/e2e/` | Header comment `--filename=apps/web/tests/e2e/...`, `docs/REPOSITORY_STRUCTURE.md` |
| `apps/web/tests/forecasting-ui.playwright.txt` | `apps/web/tests/e2e/forecasting-ui.playwright.txt` | Gom kịch bản Playwright CLI vào `tests/e2e/` | Header comment `--filename=apps/web/tests/e2e/...`, `docs/REPOSITORY_STRUCTURE.md` |
| `services/api/tests/test_phase04_forecasting.py` | `services/api/tests/ml/test_phase04_forecasting.py` | Nhóm test ML vào `services/api/tests/ml/` (giữ `conftest.py` ở `tests/`) | `.agents/skills/retail-ml-engineering/SKILL.md`, `docs/REPOSITORY_STRUCTURE.md` |
| `services/api/tests/test_forecast_repository.py` | `services/api/tests/ml/test_forecast_repository.py` | Nhóm test ML vào `services/api/tests/ml/` | `docs/REPOSITORY_STRUCTURE.md` |
| `services/api/tests/test_ml_methodology.py` | `services/api/tests/ml/test_ml_methodology.py` | Nhóm test ML vào `services/api/tests/ml/` | `docs/REPOSITORY_STRUCTURE.md` |

*(Ghi chú: Giữ nguyên toàn bộ handover/evidence/snapshot lịch sử BE-01, FE-01, ML-FE-02; chỉ cập nhật tài liệu hướng dẫn hiện hành.)*

### 3. Danh sách file dự kiến sửa/tạo
- **Sửa code ML (M2–M3):** `services/api/app/ml/evaluation.py`, `services/api/app/ml/dataset.py`, `services/api/app/ml/training.py`, `services/api/app/ml/cli.py`, `services/api/app/ml/repository.py`, `services/api/tests/conftest.py`.
- **Tests:** `services/api/tests/ml/test_*.py`, `apps/web/tests/unit/*.test.mjs`, `apps/web/tests/e2e/*.playwright.txt`.
- **Cấu trúc & Tooling (M1/M4):** `docs/REPOSITORY_STRUCTURE.md` (mới), `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `apps/web/package.json`, `scripts/check.ps1`, `.github/workflows/ci.yml`, `.gitignore`, `.agents/skills/retail-ml-engineering/SKILL.md`, docs ML bị ảnh hưởng.
- **Điều phối & Bằng chứng:** `docs/orchestration/progress/ML-QA-03.md`, `docs/orchestration/handovers/ML-QA-03.md`, `docs/orchestration/evidence/ML_QA_03_*.json`, `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`.

---

## Nhật ký Checkpoints

### M0 — TESTED (Baseline xác nhận + viết regression tái hiện R1–R3)

- **Thời điểm:** 2026-11-22T13:45+07:00 (Asia/Saigon)
- **Đã làm:**
  - Đối chiếu 106/106 file nguồn/cấu hình và 26/26 file dữ liệu/model trong `docs/orchestration/evidence/ML_QA_03_BASELINE.json` (`0` mismatch).
  - Sao lưu bản trước sửa vào `tmp/ml-qa-03-before/` và lưu `data_hashes.json`.
  - Chạy lại toàn bộ baseline checks và đọc `ML_QA_03_REVIEW.md`, `ML_QA_03_REVIEW_PROBES.json`, các caller trong `services/api/app/ml/` và cấu hình tooling (`pytest.ini`, `package.json`, `ci.yml`, `scripts/`).
  - Lập sơ đồ di chuyển và danh sách caller chịu ảnh hưởng ở trên.
  - Bổ sung 3 regression tests `test_r1_finite_sample_quantile_exact_order_statistic_and_k_gt_n`, `test_r2_parquet_row_provenance_conflict_and_missing_metadata`, `test_r3_unknown_missing_day_policy_rejected_at_runtime` vào `services/api/tests/test_ml_methodology.py` và chạy tái hiện lỗi trên baseline gốc.
- **Bằng chứng:**
  - `services/api`: `.\.venv\Scripts\python.exe -m pytest -v` (trước khi thêm test tái hiện) → exit `0`; `65 passed, 0 failed, 0 skipped, 2 warnings`.
  - `services/api`: `.\.venv\Scripts\python.exe -m pytest -v -k "test_r1_ or test_r2_ or test_r3_"` → exit `1`; **`3 failed`** (`R1`: trả `[13.0, 14.0]` thay vì `[12.0, 12.0]`; `R2`: không từ chối Parquet `GBP`; `R3`: không từ chối `missing_day_policy="TYPO"` / `None`).
  - `apps/web`: `npm.cmd run lint` → exit `0`; `npm.cmd run typecheck` → exit `0`; `npm.cmd run build` → exit `0` (11 static pages); `node --test tests/retail-formatters.test.mjs tests/forecast-helpers.test.mjs` → exit `0` (`8 passed, 0 failed`).
- **Tiếp theo:** M1 — Tổ chức thư mục tests (`apps/web/tests/{unit,e2e}`, `services/api/tests/ml`), cập nhật imports/scripts/CI/ignore và tạo `docs/REPOSITORY_STRUCTURE.md`.

### M1 — TESTED (Chuẩn hóa cấu trúc thư mục, tooling & `docs/REPOSITORY_STRUCTURE.md`)

- **Thời điểm:** 2026-11-22T13:47+07:00 (Asia/Saigon)
- **Đã làm:**
  - Di chuyển unit tests Web vào `apps/web/tests/unit/`, E2E scripts vào `apps/web/tests/e2e/`, và tests ML vào `services/api/tests/ml/` (giữ `tests/conftest.py` ở root `tests/`).
  - Cập nhật relative imports trong `retail-formatters.test.mjs`, `forecast-helpers.test.mjs`, header `--filename` trong `*.playwright.txt`, `apps/web/package.json` (`test:unit`), `scripts/check.ps1` (`[1/5]..[5/5]`), `.github/workflows/ci.yml`, `.gitignore` (`data/models/`), `.agents/skills/retail-ml-engineering/SKILL.md`.
  - Tạo `docs/REPOSITORY_STRUCTURE.md` với cây thư mục thực tế, trách nhiệm, quy tắc đặt file, hướng phụ thuộc, cwd chạy lệnh và bảng mapping đường dẫn cũ → mới.
- **Bằng chứng:**
  - `services/api`: `.\.venv\Scripts\python.exe -m pytest -v -k "not (test_r1_ or test_r2_ or test_r3_)"` → exit `0`; `65 passed, 3 deselected`.
  - `apps/web`: `npm.cmd run test:unit` → exit `0` (`8 passed`); `npm.cmd run lint` → exit `0`; `npm.cmd run typecheck` → exit `0`.
- **Tiếp theo:** M2 — Sửa R1 (finite-sample quantile order statistic) trong `evaluation.py` và chạy regression kiểm chứng.

### M2 — TESTED (Sửa R1: finite-sample quantile exact order statistic)

- **Thời điểm:** 2026-11-22T13:48+07:00 (Asia/Saigon)
- **Đã làm:**
  - Sửa `calibrate_prediction_intervals` trong `services/api/app/ml/evaluation.py`: tính `rank_k = ceil((n + 1) * nominal_level)` bằng `Decimal` + `ROUND_CEILING` để tránh sai số dấu phẩy động; trả `UNAVAILABLE` (`half_widths=None`, không clamp max residual hay trả `inf`) nếu `n < 5` hoặc `rank_k > n` hoặc `rank_k < 1`; khi hợp lệ lấy đúng phần tử thứ `rank_k` (`np.sort(abs_residuals[:, h])[rank_k - 1]`).
  - Bổ sung kiểm thử `n=14` residuals xáo trộn + trùng lặp (`expected=12.0`), `n=5, p=0.80` (`50.0`), `n=5, p=0.90` (`k=6>5 -> UNAVAILABLE`), `p` biên (`0.0, 1.0, -0.1 -> ValueError`).
- **Bằng chứng:**
  - `services/api`: `.\.venv\Scripts\python.exe -m pytest -v tests/ml/test_ml_methodology.py -k "test_r1_ or test_calibration_and_coverage_hand_calculated"` → exit `0`; `2 passed, 12 deselected`.
- **Tiếp theo:** M3 — Sửa R2/R3 (provenance Parquet/CSV và runtime validation `missing_day_policy` fail-closed).

### M3 — TESTED (Sửa R2/R3: provenance & runtime policy fail-closed)

- **Thời điểm:** 2026-11-22T13:50+07:00 (Asia/Saigon)
- **Đã làm:**
  - `dataset.py`: thêm `validate_missing_day_policy` (chỉ chấp nhận `reject` | `explicit_zero_fill`, kiểm tra tại mọi entrypoint kể cả dữ liệu liên tục/rỗng) và `validate_data_classification`.
  - `load_from_parquet_with_report`: đọc `currency` và `data_classification` cấp dòng nếu có, kiểm tra manifest/sibling `sales_summary.parquet` không nuốt lỗi JSON/DuckDB, từ chối xung đột provenance, thiếu provenance (không fallback `VND`/`DEMO` tùy tiện) hoặc ngoại tệ `!= VND`; giữ nguyên khả năng đọc Gold demo 14 ngày có manifest hợp lệ.
  - `load_from_csv_with_report`: mặc định demo chỉ áp dụng cho hai tệp demo chỉ định (`data/demo_sales.csv`, `data/sources/benchmark_retail_120d.csv`), các CSV ngoài demo thiếu cột `currency` hoặc thiếu `data_classification` bị từ chối fail-closed.
  - Cập nhật `training.py`, `cli.py` (`--classification default=None`, `--currency`, bắt lỗi trả exit code `1` sạch), `repository.py` và `conftest.py`.
- **Bằng chứng:**
  - `services/api`: `.\.venv\Scripts\python.exe -m pytest -v` → exit `0`; `69 passed, 0 failed, 0 skipped` (bao gồm `test_r1_*`, `test_r2_*`, `test_r3_*`, `test_r2_r3_exhaustive_*`).
- **Tiếp theo:** M4 — Chạy thực nghiệm lại vào `tmp/ml-qa-03/models/`, so sánh trước/sau phân vị, kiểm tra API/Web (`playwright-cli`), `scripts/check.ps1` và cập nhật tài liệu bị ảnh hưởng.

### M4 — TESTED (Thực nghiệm lại `tmp/ml-qa-03/models/`, CLI negative checks, Playwright & `scripts/check.ps1`)

- **Thời điểm:** 2026-11-22T13:56+07:00 (Asia/Saigon)
- **Đã làm:**
  - Chạy `train` / `evaluate` / `forecast` vào `tmp/ml-qa-03/models/` (`benchmark_retail_120d.csv`, `--classification DEMO_SYNTHETIC_DATA`, `seed=42`) → sinh `model_hist_gradient_boosting_20261122_065058`; lưu bằng chứng `ML_QA_03_EXPERIMENT_EVALUATION.json` và `ML_QA_03_EXPERIMENT_FORECAST.json`.
  - So sánh trước/sau sửa R1 (`n_cal=14, p=0.80`, `rank_k = ceil(15*0.80) = 12`): điểm dự báo và MAE/RMSE/WAPE giữ nguyên (`HistGradientBoosting` val champion `722.301,4 đ`, test MAE `1.013.460,54 đ`; `Seasonal Naive` test MAE `777.479,59 đ`), nhưng `empirical_coverage` 80% trên 98 ô test điều chỉnh từ `88,78%` (bị rộng giả tạo do lấy bậc `13`) về **`83,67%`**.
  - Cập nhật `apps/web/tests/e2e/forecasting-ui.playwright.txt` dòng 117 để kiểm tra động `empirical_coverage` từ API thay vì hardcode `"88,8%"`.
  - Chạy kiểm tra CLI fail-closed (`--missing-day-policy TYPO` → exit `2`, CSV ngoài demo thiếu `data_classification` → exit `1`), chạy server tạm `tmp/ml-qa-03/serve_test_api.py` + `next start` kiểm tra `26` checks `forecasting-ui.playwright.txt`, `15` checks `dashboard-currency.playwright.txt`, smoke 4 route live (`/forecasting`, `/dashboard`, `/analytics`, `/data-quality`) và `TestClient` trên `data/models` legacy; tắt sạch browser và background server.
  - Cập nhật tài liệu bị ảnh hưởng: `docs/MODEL_EVALUATION.md`, `docs/ML_EXPERIMENTS.md`, `docs/FORECASTING_METHODOLOGY.md`, `docs/PHASE04_RESULTS.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (`ADR-007`), `docs/PROJECT_STATUS.md`.
- **Bằng chứng:**
  - `.\scripts\check.ps1` → exit `0` sau tất cả sửa đổi: `pytest` **`69 passed, 2 warnings`**, `test:unit` **`8 passed`**, `lint` exit `0`, `typecheck` exit `0`, `build` exit `0` (`11` static routes).
  - Playwright `forecasting-ui.playwright.txt` → **`26 passed`**, `0 pageErrors`; `dashboard-currency.playwright.txt` → **`15 passed`**, `0 pageErrors`; live smoke 4 routes → `0 pageErrors, 0 httpErrors`.
  - Đối chiếu SHA-256 `26/26` file dữ liệu/model trong `data/` khớp hoàn toàn baseline (`BAD=[]`).
- **Tiếp theo:** M5 — Chốt snapshot, evidence JSON và tài liệu bàn giao `docs/orchestration/handovers/ML-QA-03.md`.

### M5 — READY_FOR_REVIEW (Hoàn tất bàn giao ML-QA-03)

- **Thời điểm:** 2026-11-22T13:57+07:00 (Asia/Saigon)
- **Đã làm:**
  - Ghi `docs/orchestration/evidence/ML_QA_03_RESULTS.json`, `ML_QA_03_SOURCE_SNAPSHOT.json` và báo cáo bàn giao [docs/orchestration/handovers/ML-QA-03.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/handovers/ML-QA-03.md).
  - Rà soát không còn background task hoặc tiến trình thử nghiệm nào đang chạy; giữ nguyên `data/` và `data/models/`, không commit/push tự động.
- **Trạng thái cuối:** **`READY_FOR_REVIEW`** (chờ Codex review và người dùng nghiệm thu).
