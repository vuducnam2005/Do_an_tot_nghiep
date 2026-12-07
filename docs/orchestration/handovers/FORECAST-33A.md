# Bàn giao `FORECAST-33A` — Backtest nhiều cửa sổ và dự báo danh mục

- **Mã tác vụ:** `FORECAST-33A` (Bước `15/45` kế hoạch v4 — mở đầu Đợt D)
- **Ngày hoàn thành:** `2026-11-25`
- **Trạng thái:** `READY_FOR_REVIEW` (chưa tự gán `USER_APPROVED`, chưa `git commit` / `git push`)
- **Phạm vi backlog đáp ứng:** `F17-01`, `F17-03`, `F17-04`, `F17-05`, `F17-08`, `F17-10` + tích hợp `D05`, `D06`, `D12` trên `/dashboard`
- **Ranh giới giữ nghiêm ngặt cho bước sau (`16 FORECAST-33B`):** Chưa mở kỳ hạn `H=30` (`unsupported_horizons = [30]`) và chưa mở dự báo cấp mặt hàng (`sku_scope_supported = false`) hoặc cấp chi nhánh/cửa hàng (`location_scope_supported = false`).

---

## 1. Kết quả triển khai kỹ thuật & phương pháp nghiên cứu ML

### 1.1. Danh mục đặc trưng nhân quả có kiểm soát & chống rò rỉ tương lai (`F17-08`)
- Khai báo tường minh `FEATURE_SPECS: tuple[CausalFeatureSpec, ...]` trong [features.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/features.py) cho đủ 14 đặc trưng chuẩn (`day_of_week`, `day_of_month`, `month`, `is_weekend`, `lag_1..lag_7`, `lag_14`, `rolling_mean_7`, `rolling_std_7`), kèm hàm kiểm định `FeatureEngineer.verify_causal_feature_specs()` khóa cứng `max_offset_from_cutoff <= 0`.
- Tổng quát hóa `build_direct_forecasting_dataset(..., target_col="revenue" | "quantity")` cho cả doanh thu (`VND`) và sản lượng bán (`UNITS`) mà vẫn tương thích ngược 100% với giao thức Phase 04.
- Sửa [baselines.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/baselines.py) để `NaiveForecaster`, `SeasonalNaiveForecaster` và `MovingAverageForecaster` nhận tham số `horizon` ngay khi khởi tạo, hoạt động đồng nhất cho cả `H=7` và `H=14`.

### 1.2. Kiểm chứng lùi nhiều cửa sổ thời gian (`Expanding` & `Rolling`) với Embargo ngày mục tiêu (`F17-05`, `F17-10`)
- Xây dựng [backtest.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/backtest.py) (`MultiWindowBacktester`, `plan_chronological_folds`):
  - Tách biệt hoàn toàn tập phát triển (`X_dev, Y_dev` nằm trước vùng cách ly của `Calibration` và `Holdout Test`); tuyệt đối không dùng `Holdout Test` để chọn siêu tham số hay chọn phương án chính thức.
  - Hỗ trợ đồng thời 2 chiến lược cửa sổ thời gian độc lập: **`expanding`** (tích lũy mở rộng dần lịch sử) và **`rolling`** (cửa sổ trượt độ rộng cố định), tối đa `4` kỳ đánh giá phân bố theo thời gian.
  - Mọi ranh giới giữa tập huấn luyện và tập đánh giá của từng cửa sổ đều cưỡng bức bất biến cách ly ngày mục tiêu: `max(train_target_dates) < min(eval_origin_dates)` (`embargo_days = horizon`).
  - Khớp lại hoàn toàn từ đầu (`StandardScaler` + `DirectRidgeForecaster` + `DirectHistGradientBoostingForecaster`) trong từng cửa sổ, không mang trạng thái chéo giữa các kỳ.
  - Kế toán tường minh số điểm gốc (`origin_count`), tổng số ô mục tiêu (`evaluated_cells = origin_count × H`), số ngày mục tiêu phân biệt (`distinct_target_dates`) và số ô mục tiêu giao nhau cùng ngày (`overlapping_target_cells`: `78` ô trên `98` ô với `14` gốc × `H=7`; `169` ô trên `196` ô với `14` gốc × `H=14`).
  - **Chọn quán quân trung thực (`F17-03`, `F17-10`):** Khi phương pháp học máy không vượt được đối chứng cơ sở trên chuỗi kiểm chứng lùi mở rộng (`ml_beats_best_baseline == False`), hệ thống giữ đúng phương pháp đối chứng cơ sở làm phương án chính thức (`champion_is_ml = False`) và công bố nhận định trung thực.

### 1.3. Chuỗi dự báo theo danh mục ngành hàng, chỉ tiêu kép & lưu trữ bất biến (`F17-01`, `F17-04`)
- Xây dựng [scoped.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/scoped.py) và [scoped_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/scoped_schemas.py):
  - Trích xuất và đối soát khớp tổng 100% giữa `daily_revenue.parquet` và `silver_valid_sales.parquet` từ phiên chụp Gold đã xác thực mã băm SHA-256.
  - Mỗi tổ hợp `(scope_type, segment_key, target_metric, horizon)` được huấn luyện độc lập (không bao giờ chia nhỏ cơ học tổng doanh thu theo tỷ trọng danh mục).
  - **Quy tắc lịch sử danh mục mới / thưa giao dịch:** Tách bạch rõ `pre_introduction_days` (các ngày trước khi danh mục phát sinh đơn đầu tiên — tuyệt đối không điền số `0` giả) với `in_life_zero_days` (các ngày `0` đơn trong giai đoạn cửa hàng vẫn mở bán sau khi danh mục đã ra mắt). Kiểm tra ngưỡng tối thiểu riêng cho từng kỳ hạn: `93` ngày cho `H=7` (`target-aware-h7-multifold-v2`) và `125` ngày cho `H=14` (`target-aware-h14-multifold-v2`), kèm điều kiện mật độ ngày có đơn `>= 25%` và `>= 20` ngày.
  - **Lưu trữ bất biến & cô lập lỗi:** Lưu dưới `<models_dir>/scoped/runs/<suite_run_id>/...` kèm mã băm SHA-256 cho từng tệp (`model.joblib`, `forecast.json`, `evaluation.json`, `suite_manifest.json`) và hoán đổi con trỏ nguyên tử `active_scoped_suite.json` (+ `rollback_scoped_suite.json`). Không chạm vào `active_model.json` gốc; một lần huấn luyện lỗi ở kỳ hạn thử nghiệm không bao giờ ghi đè dự báo `H=7` đang hoạt động.
- Trên dữ liệu chuẩn `student_retail_v2_1` (`snap_ace19adddebb442dca41`, `730` ngày liên tục `2024-11-24 .. 2026-11-23`):
  - Đã sinh phiên chuẩn `suite_20261124_233409_938036_e35a21`: **`40` chuỗi `READY`** (`overall` + `9` danh mục đủ `730` ngày × `revenue`/`quantity` × `H=7`/`H=14`) và **`4` chuỗi `INSUFFICIENT_DATA`** (`Đồ gia dụng nhỏ`: mở bán từ `2026-08-28`, `88` ngày quan sát, `78` ngày có đơn, `10` ngày 0 đơn, `642` ngày trước mở bán).
  - Kết quả tiêu biểu trên `overall`:
    - `overall · revenue · H=7`: `ridge` (`champion_is_ml = true`), tổng dự kiến `45.388.931 VND`, CV WAPE `14,31%`, Test WAPE `11,83%`, độ phủ thực nghiệm `85,71%` (`4` kỳ mở rộng + `4` kỳ trượt).
    - `overall · quantity · H=7`: `ridge` (`champion_is_ml = true`), tổng dự kiến `1.816 đơn vị`, CV WAPE `12,84%`, Test WAPE `10,01%`, độ phủ `88,78%`.
    - `overall · revenue · H=14`: `ridge` (`champion_is_ml = true`), tổng dự kiến `91.419.130 VND`, CV WAPE `14,22%`, Test WAPE `11,29%`, độ phủ `68,37%`.
    - `overall · quantity · H=14`: **`moving_average` (`champion_is_ml = false`)** thắng công bằng trên CV (`12,85%`) và đạt Test WAPE `9,65%`, độ phủ `97,45%` — minh chứng thực tế việc báo cáo và lựa chọn trung thực khi đối chứng cơ sở vượt học máy.

### 1.4. REST API `/api/v1/forecast/*`, Phân quyền chi nhánh `ORG-45` & Giao diện Web
- Mở rộng [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/router.py) thêm 4 endpoint mới (`GET /capabilities`, `GET /scoped/latest`, `GET /scoped/evaluation`, `POST /scoped/train` `202 Accepted` nối [worker.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/jobs/worker.py) `ML_FORECAST_RETRAIN` `mode="scoped"`), nâng tổng OpenAPI lên **`134` paths / `151` operations**.
- Thực thi cô lập phạm vi chi nhánh `ORG-45`: tài khoản bị giới hạn theo chi nhánh (`SCOPED`) bị chặn `403 LOCATION_ACCESS_DENIED` trên các bề mặt dự báo tổng toàn hệ thống/danh mục chung (bao gồm cả bản chụp chia sẻ trong [dashboard_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/dashboard_service.py)) cho tới khi `FORECAST-33B` mở dự báo theo từng đơn vị.
- Nâng cấp [forecasting-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/forecasting/forecasting-view.tsx) hoàn toàn bằng tiếng Việt đời thường (có khóa tuần tự `requestSeqRef` + `isSelectionAligned` chống lệch trạng thái khi chuyển bộ lọc nhanh) và kết nối dự báo theo danh mục & kỳ hạn `7N`/`14N` (cả doanh thu và sản lượng) lên `/dashboard` (`D05` Sai số dự báo, `D06` Biểu đồ xu hướng, `D12` Dự báo ngắn hạn).

---

## 2. Danh sách tệp tạo mới / chỉnh sửa

### Backend & Kiểm thử Python
- [baselines.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/baselines.py)
- [features.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/features.py)
- [scoped_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/scoped_schemas.py) *(mới)*
- [backtest.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/backtest.py) *(mới)*
- [scoped.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/scoped.py) *(mới)*
- [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/router.py)
- [worker.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/jobs/worker.py)
- [dashboard_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/dashboard_service.py)
- [test_forecast_33a.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/ml/test_forecast_33a.py) *(mới)*
- [test_auth_contract_and_guards.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/auth/test_auth_contract_and_guards.py)

### Frontend & Kiểm thử Web
- [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts)
- [forecasting.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/forecasting.ts)
- [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts)
- [forecast-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/forecasting/forecast-helpers.ts)
- [forecasting-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/forecasting/forecasting-view.tsx)
- [page.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/forecasting/page.tsx)
- [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts)
- [dashboard-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-helpers.ts)
- [revenue-trend-chart.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/revenue-trend-chart.tsx)
- [dashboard-side-widgets.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-side-widgets.tsx)
- [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx)
- [auth-bff.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/auth-bff.test.mjs)
- [dashboard-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/dashboard-helpers.test.mjs)
- [plain-language.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/plain-language.test.mjs)

### Artifacts dự báo bất biến mới (không chạm `active_model.json` gốc)
- `data/models/student_retail_v2_1/scoped/active_scoped_suite.json`
- `data/models/student_retail_v2_1/scoped/runs/suite_20261124_233409_938036_e35a21/` (`suite_manifest.json` + `40` thư mục slot bất biến kèm SHA-256)

---

## 3. Kết quả kiểm thử thực tế sau lần sửa cuối cùng

1. **Full Gate `.\scripts\check.ps1 -EnvFile .env.auth.local` (`PASS`):**
   - `[1/5]` Backend `pytest` (bao gồm PostgreSQL integration gate): **`276 passed`, `0 failed`, `0 skipped`**.
   - `[2/5]` Frontend unit tests (`node --test`): **`63 pass`, `0 fail`, `0 skipped`**.
   - `[3/5]` ESLint: **`0` lỗi**.
   - `[4/5]` TypeScript (`tsc --noEmit`): **`0` lỗi**.
   - `[5/5]` Production build (`next build`): **`22/22` routes thành công**.
2. **Playwright Real-Browser E2E QA cô lập (`PASS` — [browser_qa_report.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/forecast_33a/browser_qa_report.json)):**
   - **`13/13` checks đạt**, `0` lỗi console/page/HTTP 5xx bất thường, `0px` tràn ngang trên `1440×900`, `768×1024`, `375×812` và `720×450` (zoom 200%), `0` thuật ngữ kỹ thuật/demo bị cấm, `8` ảnh chụp màn hình đã kiểm tra trực quan tại `docs/orchestration/evidence/forecast_33a/`.
3. **Bảo toàn hiện trạng & máy chủ chuẩn (`PASS`):**
   - `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:8000/openapi.json` (`134` paths / `151` operations), `http://127.0.0.1:3000/login` (`200`).
   - DB `retail_decision_ai` ở Alembic `20261125_0016`, `41.136` đơn `student_retail_v2_1`, tài khoản `admin` nguyên vẹn, `0` schema kiểm thử còn sót.
   - Cả `4/4` mã băm SHA-256 baseline (`published_gold_manifest.json` và `active_model.json` gốc + `student_retail_v2_1`) trùng khớp 100%.

---

## 4. Giới hạn còn lại & Bước tiếp theo

- **Chưa chạy / Ngoài phạm vi ticket này (`NOT_IMPLEMENTED` trong `FORECAST-33A`):**
  - Dự báo kỳ hạn `H=30`, dự báo theo từng mã sản phẩm (`SKU`/nhóm hàng gián đoạn) và theo từng chi nhánh/cửa hàng (`store_id` / `location_id`) thuộc **Prompt 16 (`FORECAST-33B`)**.
  - Sổ đăng ký phiên bản mô hình cấp quản trị, promote/rollback qua UI và cảnh báo trôi sai số (`drift`) thuộc **Prompt 17 (`MODEL-48`)**.
  - Dữ liệu hiện hành tiếp tục là `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`); chưa có nguồn `REAL_DATA` doanh nghiệp xác nhận (`DATA-20: PENDING_USER_ACTION`) và chưa kiểm chứng CI live từ xa (`CI_REMOTE_LIVE: NOT_RUN`).
- **Bước tiếp theo đề xuất:** Chuyển sang **Prompt 16 — `FORECAST-33B`: Dự báo sản phẩm/cửa hàng và 30 ngày** (`docs/orchestration/prompts/v4/16-FORECAST-33B-sku-store-horizons.md`, đủ điều kiện phụ thuộc `05 ORG-45` + `15 FORECAST-33A`).
