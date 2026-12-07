# Tiến độ triển khai `MODEL-48` — Quản lý mô hình, promote/rollback và theo dõi sai số

- **Bước kế hoạch v4:** `17/45` (`Đợt D — Predictive AI & MLOps`)
- **Phụ thuộc:** `09 JOBS-58` (`READY_FOR_REVIEW`), `15 FORECAST-33A` (`READY_FOR_REVIEW`), `16 FORECAST-33B` (`READY_FOR_REVIEW`)
- **Phạm vi backlog đáp ứng:** `F10-09`, `F17-06`, `F17-09`, `F17-13`, `F27-01`, `F27-02`, `F27-03`, `F27-04` + nối `D05`, `D12`, `D17` trên `/dashboard`
- **Trạng thái cuối cùng:** `READY_FOR_REVIEW` (Hoàn tất `M0`–`M6`, chưa `USER_APPROVED`/commit/push)

---

## M0 — Khảo sát hiện trạng, phụ thuộc và ranh giới bảo vệ (`DONE`)

- Xác minh trực tiếp `JOBS-58`, `FORECAST-33A`, `FORECAST-33B` và các phiên bất biến thật trên `student_retail_v2_1` (`suite_20261125_015345_081834_325dda` `1.062` slot `READY` đang hoạt động và `suite_20261124_233409_938036_e35a21` `40` slot `READY` lịch sử).
- Khóa ranh giới bảo vệ 4/4 SHA-256 baseline (`published_gold_manifest.json` và `active_model.json`) cùng con trỏ `active_scoped_suite.json`.

## M1 — Đặc tả miền, CSDL sổ đăng ký, đối chiếu công bằng & giám sát sai số (`DONE`)

- Thiết kế migration `20261125_0017` (`ml_suite_runs`, `ml_historical_forecasts`, `ml_registry_events`, `ml_monitoring_policies`), quyền `forecasting:manage` (`admin|manager`), khóa chống tự động kích hoạt ứng viên/lịch tự động, cổng chặn nhìn tập kiểm tra (`FAIR_PROTOCOL_CV_REGRESSION`), kiểm tra khớp nguồn (`SOURCE_MISMATCH`) & mã băm sâu (`ARTIFACT_CHECKSUM_MISMATCH`), phân tách 4 trạng thái giám sát sau ngày chốt và độ nhạy chất lượng dữ liệu `F10-09`.

## M2 — Triển khai Backend FastAPI & Tích hợp PostgreSQL (`DONE`)

- Tạo mới `services/api/migrations/versions/20261125_0017_create_ml_registry_and_monitoring.py`, `services/api/app/ml/registry_models.py`, `services/api/app/ml/registry_schemas.py`, `services/api/app/ml/registry_service.py`; mở rộng `scoped.py` (`activate_immediately`), `scoped_schemas.py` (`stage_as_candidate`), `jobs/worker.py`, `ml/router.py` (9 endpoint `/api/v1/forecast/*`), `auth/schemas.py` và `core/errors.py`.
- Bổ sung `services/api/tests/ml/test_model_48_registry_monitoring.py` và cập nhật `test_auth_contract_and_guards.py` -> đạt 100%.

## M3 — Mở rộng Same-Origin BFF & Không gian 4 phân mục `/forecasting` (`DONE`)

- Mở allowlist 9 route trong `apps/web/src/lib/auth/bff.ts`, bổ sung client & kiểu TypeScript nghiêm ngặt, tạo `apps/web/src/components/forecasting/forecast-governance-panels.tsx` và nâng cấp `forecasting-view.tsx` thành 4 tab đồng bộ URL (`?view=forecast | registry | monitoring | schedules`) bằng tiếng Việt đời thường, ẩn các tab cấp chuỗi đối với tài khoản `SCOPED`.

## M4 — Tích hợp `/dashboard` (`D05`, `D12`, `D17`) & Kiểm thử đơn vị (`DONE`)

- Nối `fetchForecastMonitoring(..., includeDqSensitivity: false)` vào `dashboard-view.tsx`; hiển thị tỷ lệ sai lệch thực tế sau ngày chốt (khi đủ cửa sổ mẫu) + nhãn trạng thái giám sát trên `D05`, mốc ngày chốt + trạng thái sức khỏe + liên kết `Giám sát & phiên bản` trên `D12`, và số lịch cập nhật dự báo chờ duyệt trên `D17` (`SourceSyncCard`).

## M5 — Cổng kiểm chứng tự động `check.ps1` & Playwright E2E trên trình duyệt thật (`DONE`)

- Sau lần chỉnh sửa cuối cùng: `.\scripts\check.ps1 -EnvFile .env.auth.local` đạt **`282` pytest (`0` fail/skip), `67` Web unit (`0` fail), ESLint `0`, TypeScript `0`, `next build` `22/22` route**.
- Kịch bản Playwright cô lập (`run_model_48_qa.py` + `run_model_48_browser.mjs`) đạt **`15/15` checks**, `0px` tràn ngang trên cả 6 khung hình (`1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `720×450` zoom 200%), `0` từ cấm, `0` lỗi console/page/HTTP 5xx, đã kiểm tra trực quan toàn bộ `11/11` ảnh tại `docs/orchestration/evidence/model_48/`.

## M6 — Khôi phục runtime chuẩn `:8000/:3000`, Kiểm tra bảo toàn & Bàn giao (`DONE`)

- Khởi chạy lại `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local` trên `:8000` và `:3000`; xác minh canonical DB ở `20261125_0017`, `41.136` đơn `student_retail_v2_1`, `0` schema tạm còn sót, nguyên vẹn 4/4 SHA-256 baseline và con trỏ `suite_20261125_015345_081834_325dda`.
- Ghi nhận `ADR-027` tại `docs/DECISIONS.md`, bàn giao `docs/orchestration/handovers/MODEL-48.md`, `docs/orchestration/evidence/MODEL-48_RESULTS.json` và cập nhật đồng bộ bảng điều phối dự án.
