# Tiến độ triển khai `FORECAST-33A` — Backtest nhiều cửa sổ và dự báo danh mục

- **Prompt:** `docs/orchestration/prompts/v4/15-FORECAST-33A-backtest-and-category.md` (Bước 15/45 — mở đầu Đợt D)
- **Phạm vi:** `F17-01`, `F17-03`, `F17-04`, `F17-05`, `F17-08`, `F17-10` (`overall` + `category` × `revenue` / `quantity` × `H=7` / `H=14`, multi-window expanding & rolling backtest, không giả tạo `H=30` / SKU / chi nhánh vốn thuộc `FORECAST-33B`).
- **Trạng thái cuối:** `READY_FOR_REVIEW` (`2026-11-25`)

## M0 — Khảo sát baseline, phụ thuộc & bảo vệ hiện trạng (`DONE`)
- Xác minh phụ thuộc thực tế: `03 METRIC-41`, `11 QUALITY-42`, `12 ANALYTICS-32` đều đạt `READY_FOR_REVIEW`.
- Đối chiếu 4 mã băm SHA-256 baseline cần bảo vệ tuyệt đối (`published_gold_manifest.json` & `active_model.json` gốc + `student_retail_v2_1`).
- Khảo sát chuỗi ngày `student_retail_v2_1` (`2024-11-24 .. 2026-11-23`, `730` ngày liên tục): `overall` và `9/10` danh mục đủ `730` ngày (`READY` cho cả `H=7` và `H=14`); danh mục thứ 10 (`Đồ gia dụng nhỏ`) phát sinh đơn từ `2026-08-28` (`88` ngày quan sát, `642` ngày trước mở bán) được phân loại trung thực `INSUFFICIENT_DATA` (`88 < 93` cho `H=7`, `88 < 125` cho `H=14`), tuyệt đối không chèn số 0 giả trước thời điểm mở bán.

## M1 — Thiết kế giao thức ML, Backtest nhiều cửa sổ & lưu trữ bất biến (`DONE`)
- Chuẩn hóa `SplitConfig` riêng cho `H=7` (`minimum_required_days = 93`) và `H=14` (`minimum_required_days = 125`), giao thức `target-aware-h7-multifold-v2` và `target-aware-h14-multifold-v2`.
- Thiết kế danh mục đặc trưng nhân quả có kiểm soát `FEATURE_SPECS` (`max_offset_from_cutoff <= 0`).

## M2 — Triển khai Backend ML Pipeline, API & Worker (`DONE`)
- Files tạo/sửa:
  - `services/api/app/ml/baselines.py`
  - `services/api/app/ml/features.py`
  - `services/api/app/ml/scoped_schemas.py`
  - `services/api/app/ml/backtest.py`
  - `services/api/app/ml/scoped.py`
  - `services/api/app/ml/router.py`
  - `services/api/app/modules/jobs/worker.py`
  - `services/api/app/modules/analytics/dashboard_service.py`
- Đã huấn luyện bộ dự báo bất biến trên `student_retail_v2_1` (`suite_20261124_233409_938036_e35a21`: `40` slot `READY`, `4` slot `INSUFFICIENT_DATA`, giữ nguyên 100% SHA-256 của 4 tệp baseline; ghi nhận trung thực `moving_average` thắng `overall quantity H=14` với `ml_beats_best_baseline_cv = false`).

## M3–M4 — Triển khai Frontend `/forecasting` & tích hợp `/dashboard` (`DONE`)
- Files tạo/sửa:
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/types/forecasting.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/forecasting/forecast-helpers.ts`
  - `apps/web/src/components/forecasting/forecasting-view.tsx`
  - `apps/web/src/app/forecasting/page.tsx`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/components/dashboard/dashboard-helpers.ts`
  - `apps/web/src/components/dashboard/revenue-trend-chart.tsx`
  - `apps/web/src/components/dashboard/dashboard-side-widgets.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`

## M5 — Kiểm thử tự động toàn diện & Playwright Browser QA (`DONE`)
- Lệnh `.\scripts\check.ps1 -EnvFile .env.auth.local`: **`276` pytest (`0` fail/skip), `63` Web unit (`0` fail/skip), ESLint `0`, TypeScript `0`, `next build` `22/22` routes**.
- Lệnh Playwright E2E cô lập (`run_forecast_33a_qa.py`): **`13/13` checks PASS**, `8` ảnh chụp màn hình tại `docs/orchestration/evidence/forecast_33a/` (`1440×900`, `768×1024`, `375×812`, `720×450 @ 200% zoom`, `0px` tràn ngang, `0` thuật ngữ cấm, `0` lỗi console/page/HTTP 5xx).

## M6 — Khôi phục máy chủ chuẩn & Bàn giao (`DONE`)
- Máy chủ `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local` đang chạy ổn định tại `http://127.0.0.1:8000` (`134` paths / `151` operations) và `http://127.0.0.1:3000`.
- DB `retail_decision_ai` ở `20261125_0016`, `41.136` đơn `student_retail_v2_1`, `0` schema tạm còn sót, `4/4` baseline SHA-256 trùng khớp 100%.
- Đã cập nhật `handovers/FORECAST-33A.md`, `evidence/FORECAST-33A_RESULTS.json`, `ADR-025` trong `docs/DECISIONS.md` và toàn bộ bảng trạng thái v4.
