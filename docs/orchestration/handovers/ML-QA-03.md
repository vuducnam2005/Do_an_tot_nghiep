# Bàn Giao Task ML-QA-03 (`READY_FOR_REVIEW`)

- **Task ID:** `ML-QA-03`
- **Ngày hoàn thành bàn giao:** 2026-11-22 (Asia/Saigon)
- **Branch / HEAD:** `main`, HEAD `UNBORN`
- **Baseline đối chiếu:** `docs/orchestration/evidence/ML_QA_03_BASELINE.json`
- **Trạng thái cuối:** **`READY_FOR_REVIEW`** (chưa `USER_APPROVED`, chưa `CLOSED`, chưa thay đổi `data/models/`)

---

## 1. Tóm Tắt Các Thay Đổi Đã Thực Hiện

### 1.1. Sửa dứt điểm R1–R3 (Fail-Closed + Regression Tests)
1. **R1 — Finite-sample Conformal Order Statistic (`services/api/app/ml/evaluation.py`):**
   - Bỏ cách gọi `np.quantile(abs_residuals[:, h], q=k/n, method="higher")` vốn chọn lệch lên bậc `k+1` (ví dụ `n=14, p=0.80` trả phần tử thứ `13` thay vì thứ `12`) và che mất điều kiện biên `rank_k > n`.
   - Tính `rank_k = ceil((n + 1) * nominal_level)` bằng `Decimal` + `ROUND_CEILING`, kiểm tra `0 < nominal_level < 1`, trả `UNAVAILABLE` (`half_widths=None`, không fallback `inf` hay clamp về `max`) khi `n < 5` hoặc `rank_k < 1` hoặc `rank_k > n`, và chọn đúng `float(np.sort(abs_residuals[:, h])[rank_k - 1])`.
2. **R2 — Fail-closed Provenance cho Parquet & CSV (`dataset.py`, `training.py`, `cli.py`, `repository.py`):**
   - `load_from_parquet_with_report`: đọc trực tiếp cột `currency` và `data_classification` ở cấp dòng nếu tồn tại, đọc `published_gold_manifest.json` và `sales_summary.parquet` không nuốt lỗi JSON/DuckDB, phát hiện xung đột provenance giữa dòng/manifest/tham số, từ chối thiếu `currency`/`data_classification` và từ chối ngoại tệ `!= VND` (vẫn giữ tương thích hợp lệ với Gold demo 14 ngày có manifest chuẩn).
   - `load_from_csv_with_report`: thu hẹp mặc định `DEMO_SYNTHETIC_DATA` / `VND` về đúng hai tệp demo chuẩn (`data/demo_sales.csv`, `data/sources/benchmark_retail_120d.csv`); mọi CSV ngoài hai đường dẫn này thiếu cột `currency` hoặc thiếu `data_classification` bị từ chối rõ ràng (`CLI` mặc định `--classification None`, trả exit code `1`).
3. **R3 — Validate Runtime `missing_day_policy` (`dataset.py`, `training.py`):**
   - Thêm `validate_missing_day_policy` (`"reject"` | `"explicit_zero_fill"`) và gọi ngay ở các entrypoint công khai (`load_from_parquet_with_report`, `load_from_csv_with_report`, `run_training_pipeline`), kể cả khi chuỗi ngày liên tục hoặc rỗng.

### 1.2. Chuẩn Hóa Cấu Trúc Repository, Tổ Chức Tests & Tooling
- **Tài liệu ranh giới chuẩn:** Tạo [docs/REPOSITORY_STRUCTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/REPOSITORY_STRUCTURE.md) giải thích rõ nơi đặt Frontend (`apps/web/`), Backend (`services/api/`), dữ liệu (`data/`), tests, docs, scripts, quy tắc không tạo bản sao `frontend/`/`backend/` hay module rỗng, và mapping di chuyển.
- **Mapping di chuyển file test:**

| Đường dẫn cũ | Đường dẫn mới | Cập nhật đi kèm |
|---|---|---|
| `apps/web/tests/retail-formatters.test.mjs` | `apps/web/tests/unit/retail-formatters.test.mjs` | Import `../../src/...`, `apps/web/package.json` (`test:unit`), `scripts/check.ps1`, `.github/workflows/ci.yml` |
| `apps/web/tests/forecast-helpers.test.mjs` | `apps/web/tests/unit/forecast-helpers.test.mjs` | Import `../../src/...`, `apps/web/package.json` (`test:unit`), `scripts/check.ps1`, `.github/workflows/ci.yml` |
| `apps/web/tests/dashboard-currency.playwright.txt` | `apps/web/tests/e2e/dashboard-currency.playwright.txt` | Header comment `--filename=apps/web/tests/e2e/...` |
| `apps/web/tests/forecasting-ui.playwright.txt` | `apps/web/tests/e2e/forecasting-ui.playwright.txt` | Header comment + kiểm tra động `empirical_coverage` theo API (`83,7%`) |
| `services/api/tests/test_phase04_forecasting.py` | `services/api/tests/ml/test_phase04_forecasting.py` | `.agents/skills/retail-ml-engineering/SKILL.md` |
| `services/api/tests/test_forecast_repository.py` | `services/api/tests/ml/test_forecast_repository.py` | Giữ `services/api/tests/conftest.py` tại root `tests/` |
| `services/api/tests/test_ml_methodology.py` | `services/api/tests/ml/test_ml_methodology.py` | Bổ sung `test_r1_*`, `test_r2_*`, `test_r3_*`, `test_r2_r3_exhaustive_*` |

- **Tooling & Docs:** Cập nhật `.gitignore` (thêm `data/models/`), `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (`ADR-007`), `docs/FORECASTING_METHODOLOGY.md`, `docs/MODEL_EVALUATION.md`, `docs/ML_EXPERIMENTS.md`, `docs/PHASE04_RESULTS.md`, `docs/PROJECT_STATUS.md`.

---

## 2. Kết Quả Thực Nghiệm Offline & Kiểm Chứng Toàn Hệ Thống

### 2.1. Thực Nghiệm Cô Lập (`tmp/ml-qa-03/models/`, `seed=42`, `benchmark_retail_120d.csv`)
- **Artifact:** `model_hist_gradient_boosting_20261122_065058` (bản lưu JSON tại `docs/orchestration/evidence/ML_QA_03_EXPERIMENT_EVALUATION.json` và `ML_QA_03_EXPERIMENT_FORECAST.json`).
- **So sánh trước/sau sửa R1 (`n_cal=14, p=0.80`):**
  - Toàn bộ điểm dự báo, Validation Champion (`HistGradientBoosting`, MAE val `722.301,40 đ`), Holdout Test MAE/RMSE/WAPE (`HistGradientBoosting`: `1.013.460,54 đ` / `28,09%`; `Seasonal Naive`: `777.479,59 đ` / `21,55%`) và tổng dự báo 7 ngày (`25.486.858 đ`) giữ nguyên.
  - `empirical_coverage` 80% trên 98 ô test chuyển từ **`0.8878` (`88,78%`)** (do R1 lấy bậc `13`) về **`0.8367` (`83,67%`)** (đúng bậc `k = ceil(15 * 0.80) = 12`), coverage theo bước `+1..+7`: `92,9%`, `64,3%`, `64,3%`, `78,6%`, `100%`, `100%`, `85,7%`.

### 2.2. Bằng Chứng Kiểm Thử Sau Lần Sửa Cuối Cùng
- **`.\scripts\check.ps1` (5/5 bước đạt, exit `0`):**
  - `[1/5] pytest`: **`69 passed, 0 failed, 0 skipped, 2 warnings`** (bao gồm R1–R3 regression tests).
  - `[2/5] npm.cmd run test:unit`: **`8 passed, 0 failed`** (`retail-formatters.test.mjs` + `forecast-helpers.test.mjs`).
  - `[3/5] npm.cmd run lint`: exit `0`.
  - `[4/5] npm.cmd run typecheck`: exit `0`.
  - `[5/5] npm.cmd run build`: exit `0` (`11` static routes).
- **CLI Negative Probes:** `--missing-day-policy TYPO` → exit `2`; CSV ngoài demo thiếu `data_classification` → exit `1`.
- **Browser (`playwright-cli` với server tạm phục vụ `tmp/ml-qa-03/models`):**
  - `apps/web/tests/e2e/forecasting-ui.playwright.txt`: **`26 passed`**, `0 pageErrors` (kiểm chứng động `83,7%`, responsive 1440/768/375, keyboard focus, NOT_TRAINED, LEGACY_UNVERIFIED, UNAVAILABLE, WAPE null/0, missing eval 404, 503, outage/retry, skeleton loading).
  - `apps/web/tests/e2e/dashboard-currency.playwright.txt`: **`15 passed`**, `0 pageErrors`.
  - Live unmocked smoke 4 route (`/forecasting`, `/dashboard`, `/analytics`, `/data-quality`): `0 pageErrors, 0 httpErrors`.
- **Default `data/models/` API Check (`TestClient`):** `/health` `200`, `/api/v1/forecast/status` `RELEASED`, `/api/v1/forecast/latest` `LEGACY_UNVERIFIED`, `/api/v1/forecast/evaluation` `200`.
- **Bảo toàn dữ liệu:** `26/26` file trong `data/` và `data/models/` khớp SHA-256 100% so với baseline (`tmp/ml-qa-03-before/data_hashes.json`).

---

## 3. Vấn Đề Mở & Bước Tiếp Theo Đề Xuất

- **Git & Phê duyệt:** Workspace vẫn ở trạng thái `HEAD UNBORN` (chưa commit/push); model active mặc định trong `data/models/` vẫn giữ bản `legacy` gốc theo đúng phạm vi không ghi đè active model.
- **Bước tiếp theo cho Reviewer / Người dùng:**
  1. Codex rà soát `docs/orchestration/evidence/ML_QA_03_RESULTS.json` và `ML_QA_03_SOURCE_SNAPSHOT.json` để xác nhận R1–R3 và cấu trúc repository mới.
  2. Người dùng phê duyệt nếu muốn thay thế model `legacy` trong `data/models/` hoặc khởi tạo commit đầu tiên cho nhánh `main`.
