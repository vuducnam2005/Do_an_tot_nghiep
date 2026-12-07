# Progress — QUALITY-42 (Chất lượng, profiling, freshness và hợp đồng dữ liệu)

> **Task:** `QUALITY-42` (Prompt 11/45, Đợt B — v4) | **Trạng thái:** **`READY_FOR_REVIEW`** | **Ngày:** `2026-11-25` (Asia/Saigon)

## Nhật ký M0–M6

- **M0 — Khảo sát & Xác minh điều kiện tiên quyết:**
  - Xác nhận đủ 3 phụ thuộc bắt buộc trong source, CSDL và evidence:
    1. `03 METRIC-41` (`services/api/app/modules/metrics/`, `registry_version = "1.0.0"`, `evidence/METRIC-41_RESULTS.json`).
    2. `09 JOBS-58` (`services/api/app/modules/jobs/`, migration `20261124_0011`, `evidence/JOBS-58_RESULTS.json`).
    3. `10 LAKE-59` (`services/api/app/modules/lakehouse/`, migration `20261124_0012`, `252 pytest` pass, `evidence/LAKE-59_RESULTS.json`).
  - Đối chiếu `data_pipeline/validation/rules.py`, `data_pipeline/schemas.py`, `modules/lakehouse/{dictionary,service}.py`, `components/quality/data-quality-view.tsx` và các khối `D03`/`D11`/`D17` trên `/dashboard`.
- **M1 — Thiết kế Quyền, Mô hình Hợp đồng Dữ liệu / SLA / Gợi ý Nháp & Migration `20261125_0013`:**
  - Bổ sung quyền `data_quality:manage` cho `admin` và `manager` (`analyst` giữ `data_quality:view` chỉ đọc, `viewer` không có quyền chất lượng dữ liệu).
  - Bổ sung mã lỗi chuẩn hóa `QualityValidationError`, `QualityContractNotFoundError`, `QualityContractConflictError`, `QualitySuggestionNotFoundError` trong `services/api/app/core/errors.py` và đồng bộ 3 cột nguồn gốc trên `silver_valid_sales` trong `lakehouse/dictionary.py`.
  - Tạo `services/api/app/modules/quality/models.py` (`DataContractVersion` kèm partial unique index `uq_data_contract_single_active`, `QualityFreshnessPolicy`, `QualitySuggestionDraft` kèm CHECK `requires_human_approval IS TRUE`) và migration `20261125_0013_create_quality_contracts_sla_and_suggestions.py`; nâng cấp `retail_decision_ai` lên `20261125_0013 (head)`.
- **M2 — Triển khai Backend Profiling, Hợp đồng Dữ liệu, Độ mới SLA, Công thức Điểm 4 Chiều & Cổng Chặn Pipeline:**
  - Triển khai `services/api/app/modules/quality/{schemas,service,router}.py` (7 REST endpoints dưới `/api/v1/quality/*`, `GET` hoàn toàn không ghi DB, thực thi `ORG-45` `UserLocationScope` yêu cầu `ALL_LOCATIONS` cho thao tác quản trị).
  - Xử lý DuckDB `hive_partitioning=false` cho đường dẫn `silver/sales/batch=<id>/valid_sales.parquet`; bảo toàn điểm ngoại lai (`outliers_preserved = True`, không tự xóa dòng); tính điểm 4 chiều (`0,35 × Hợp lệ + 0,25 × Đầy đủ + 0,20 × Không trùng khóa + 0,20 × Hợp đồng`) trên đúng cùng một phiên chụp/cùng đợt xử lý và tách riêng `halted_batch_alert` khi có đợt sau bị chặn.
  - Tích hợp cổng kiểm tra hợp đồng `enforce_active_contract_on_silver` vào cả `run_medallion_pipeline` (`pipeline.py`) và `SalesImportWorker._run_checkpoint_publish` (`sales/worker.py`) để giữ nguyên Gold đang hoạt động khi phát hiện lệch hợp đồng hoặc vượt ngưỡng lỗi/rỗng.
- **M3 — Giao diện `/data-quality` 5 Tab Tiếng Việt Đời Thường, BFF Allowlist & Tích hợp `/dashboard` (`D03`, `D11`, `D17`):**
  - Mở allowlist BFF cho 7 route `/api/v1/quality/*`, thêm typed client & strict TypeScript interfaces (`apps/web/src/types/quality.ts`), nâng cấp `/data-quality` thành 5 tab tiếng Việt đời thường không chứa thuật ngữ kỹ thuật cấm.
  - Nối `fetchQualityOverview` vào `/dashboard`: huy hiệu `Độ mới` trên `D03`, điểm chất lượng 4 tiêu chí cùng phiên + mẫu số cùng đợt + cảnh báo đợt chặn trên `D11` (`DataQualitySummaryCard`, không sao chép `99,6%`), và dải `Kiểm định xuất bản` trên `D17` (`SourceSyncCard`).
- **M4 — Cổng Kiểm Tra Toàn Phần `check.ps1`:**
  - Chạy `.\scripts\check.ps1 -EnvFile .env.auth.local` đạt `exit_code = 0`: **255 pytest PASS** (`0` fail, `0` skip), **57 Web unit tests PASS**, **ESLint 0 lỗi/0 cảnh báo**, **TypeScript 0 lỗi**, **`next build` 22/22 routes**.
- **M5 — Kiểm Thử Trình Duyệt Playwright Cô Lập:**
  - Chạy `run_quality_42_qa.py` + `run_quality_42_browser.mjs` trên schema PostgreSQL và thư mục kho dữ liệu/mô hình tạm với tập 96 ngày có điểm ngoại lai (`quantity = 400`) + đợt nhập thứ hai bị chặn (`9/10` dòng âm): đạt **16/16 checks PASS**, `7` ảnh chụp màn hình tại `docs/orchestration/evidence/quality_42/`, `0px` tràn ngang qua `1920/1440/1280/768/375/720`, `0` thuật ngữ cấm, `0` lỗi console/page/HTTP 5xx.
- **M6 — Khởi Động Cổng Chuẩn, Đối Chiếu Bất Biến & Bàn Giao:**
  - Khởi động lại `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local`, xác minh `:8000/health`, `:3000/login`, `:3000/data-quality` đều trả `HTTP 200`, CSDL `retail_decision_ai` ở `20261125_0013` sạch `0` bản ghi thử nghiệm / `0` schema tạm còn sót, nguyên vẹn `4/4` SHA-256 baseline và hoàn tất hồ sơ bàn giao.
