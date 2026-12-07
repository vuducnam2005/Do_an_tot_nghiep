# Tiến độ triển khai `FORECAST-33B` — Dự báo sản phẩm/cửa hàng và 30 ngày

- **Bước kế hoạch v4:** `16/45` (`Đợt D — Predictive AI`)
- **Phụ thuộc:** `05 ORG-45` (`READY_FOR_REVIEW`), `15 FORECAST-33A` (`READY_FOR_REVIEW`)
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (Đã hoàn tất `M0`–`M6`)

---

## M0 — Khảo sát hiện trạng, phụ thuộc và ranh giới bảo vệ (`DONE`)

- **Xác minh phụ thuộc thực tế trong mã nguồn:**
  - `ORG-45` (`services/api/app/modules/organization/{models,access,service}.py`): Đã có `OrgLocation`, `OrgChannelLocationMapping` (`VERIFIED` | `UNMAPPED` | `CONFLICT`), `OrgBusinessCalendarDay` (`OPEN` | `CLOSED` | `HOLIDAY` | `HALF_DAY`), `UserLocationMembership` và `UserLocationScope` (`ALL_LOCATIONS` | `SCOPED`).
  - `FORECAST-33A` (`services/api/app/ml/{features,baselines,backtest,scoped_schemas,scoped,router}.py`): Đã có kiểm chứng lùi nhiều cửa sổ (`expanding` & `rolling`) với embargo ngày mục tiêu, hiệu chuẩn `SPLIT_CONFORMAL` và kho lưu bất biến `<models_dir>/scoped/runs/<suite_run_id>/`.
- **Đối soát dữ liệu chuẩn `student_retail_v2_1` (`snap_ace19adddebb442dca41`, `730` ngày `2024-11-24 .. 2026-11-23`):**
  - `daily_revenue.parquet` có cột `order_count` (`SUM = 41.136`), khớp 100% với tổng `COUNT(DISTINCT order_id)` theo từng ngày từ `valid_sales.parquet`.
  - Có `120` mặt hàng phát sinh giao dịch (`114 ACTIVE`, `6 INACTIVE` trong bảng `products`):
    - `12` mặt hàng mới mở bán (`DA22-P-0109..0120`, `7..88` ngày quan sát `< 93` ngày) thuộc diện `cold_start` cần từ chối dự báo trung thực (`INSUFFICIENT_DATA`), tuyệt đối không điền `0` cho giai đoạn trước mở bán.
    - `9` mặt hàng có `>= 231` ngày quan sát nhưng mật độ ngày phát sinh thấp (`8% <= nonzero_ratio < 25%`, ví dụ `DA22-P-0059` `108/716` ngày) thuộc diện `low_count_sparse`.
    - `65` mặt hàng nhu cầu ngắt quãng (`25% <= nonzero_ratio <= 75,76%`, `ADI >= 1,32`) và `34` mặt hàng nhu cầu đều (`nonzero_ratio > 75,76%`).
  - Trong `student_retail_v2_1`, 3 kênh bán (`Tại cửa hàng`, `Trực tuyến`, `Giao hàng`) đang ở trạng thái `UNMAPPED` về đơn vị `UNKNOWN` đúng quy tắc bảo thủ của `ORG-45`.
- **Xác minh 4 mã băm SHA-256 cần bảo vệ tuyệt đối (`4/4` nguyên vẹn):**
  - `data/metadata/published_gold_manifest.json`: `671f2687d8f0df2937aba413c609af96d673132cff598913a05050a78a8a49e0`
  - `data/metadata/student_retail_v2_1/published_gold_manifest.json`: `5065d5d68732695ff38ae885aeed8d42853247598413bb2367bd26a2a59b632e`
  - `data/models/active_model.json`: `bc315e740ecf3594d8a8eb4f630b084f11820c979d41f3111fe8782bcf68b0af`
  - `data/models/student_retail_v2_1/active_model.json`: `6ccea152fd17233c029a784b55aca2ddbdbed9a2f7bba40a02bc55fb12a284af`

---

## M1 — Đặc tả miền, giao thức kỳ hạn 30 ngày, chính sách chuỗi thưa và phân quyền (`DONE`)

1. **Mở rộng phạm vi, chỉ tiêu và kỳ hạn (`F5-10`, `F6-07`, `F17-02`, `F17-07`):**
   - `ForecastScopeType = "overall" | "category" | "product" | "location"`.
   - `ForecastTargetMetric = "revenue" | "quantity" | "order_count"` (`unit_code = "VND" | "UNITS" | "ORDERS"`).
   - `ForecastHorizon = 7 | 14 | 30`:
     - `H=7` (`target-aware-h7-multifold-v2`, `warmup=14`, `min_train=10`, `val=14`, `cal=14`, `test=14`, `embargo=7×3` -> tối thiểu **`93` ngày**).
     - `H=14` (`target-aware-h14-multifold-v2`, `warmup=14`, `min_train=14`, `val=14`, `cal=14`, `test=14`, `embargo=14×3` -> tối thiểu **`125` ngày**).
     - `H=30` (`target-aware-h30-multifold-v2`, `warmup=28`, `min_train=30`, `val=14`, `cal=20`, `test=20`, `embargo=30×3` -> tối thiểu **`231` ngày**), đi kèm bộ đặc trưng nhân quả riêng `FEATURE_SPECS_H30` (`lag_21`, `lag_28`, `rolling_mean_14`, `rolling_mean_28`, `rolling_std_28`, `zero_ratio_28`, `croston_sba_28`) và bảng công bố tính sẵn có của biến ngoại sinh theo kỳ hạn (`covariate_availability`).
2. **Chính sách chuỗi mới / thưa giao dịch & ngày thiếu (`Cold / Low-Count & Missing-Day Policy`):**
   - Không mặc định điền `0` cho ngày thiếu của cửa hàng nếu không có bằng chứng `CLOSED`/`HOLIDAY` trong `OrgBusinessCalendarDay`; không điền `0` cho `pre_introduction_days` trước ngày phát sinh đầu tiên của danh mục/mặt hàng/chi nhánh.
   - Bổ sung phương pháp đối chứng nhu cầu ngắt quãng **`Croston-SBA` (`ModelType.CROSTON_SBA`)** tính thuần túy trên cửa sổ nhân quả `<= T`.
   - Phân tầng chính sách rõ ràng theo mật độ giao dịch (`ADI`, `CV²`, `nonzero_ratio`):
     - `abstain_cold_start` / `abstain_unmapped` / `abstain_ultra_sparse`: khi chưa đủ ngày tối thiểu theo kỳ hạn, chưa có ánh xạ chi nhánh `VERIFIED`, hoặc `< 15` ngày phát sinh / `< 8%` mật độ -> trả `INSUFFICIENT_DATA` / `NOT_READY`, `predictions = []`.
     - `baseline_only_sparse` (`8% <= nonzero_ratio < 25%`): chỉ cho phép cạnh tranh giữa nhóm đối chứng thích ứng chuỗi thưa (`Croston-SBA`, `Moving Average`, `Seasonal Naive`, `Naive`), chủ động không khớp học máy phức tạp để tránh quá khớp nhiễu.
     - `intermittent_and_ml_competition` (`25% <= nonzero_ratio <= 75,76%`, `ADI >= 1,32`) và `full_competition` (`ADI < 1,32`): đối chứng đầy đủ giữa nhóm cơ sở (gồm `Croston-SBA`) và học máy (`Ridge` đa đầu ra vector hóa + `StepConditionedHistGradientBoostingForecaster`).
3. **Phân quyền dữ liệu chi nhánh (`ORG-45` Isolation):**
   - Tài khoản `ALL_LOCATIONS`: truy cập đầy đủ `overall`, `category`, `product`, `location`.
   - Tài khoản `SCOPED`:
     - Tiếp tục bị chặn `403 LOCATION_ACCESS_DENIED` trên `overall`, `category` toàn chuỗi, `product` toàn chuỗi, các endpoint legacy `/status|/latest|/models|/evaluation`, và mọi `location_id` ngoài `scope.allowed_location_public_ids`.
     - Được mở quyền đọc `GET /api/v1/forecast/capabilities` (chỉ hiển thị `supported_scopes=["location"]` và danh sách đơn vị thuộc `allowed_location_public_ids`, ẩn số liệu toàn hệ thống) cũng như `GET /api/v1/forecast/scoped/{latest,evaluation}?scope_type=location&location_id=<allowed>` và thẻ dự báo trên `/dashboard` khi lọc đúng chi nhánh được phân quyền.
4. **Tích hợp `/forecasting` và `/dashboard` (`D05`, `D06`, `D12`):**
   - `/forecasting`: chọn 4 phạm vi (`Toàn hệ thống`, `Theo danh mục`, `Theo mặt hàng` có tìm kiếm & nhãn chế độ nhu cầu, `Theo chi nhánh`), 3 chỉ tiêu (`Doanh thu`, `Sản lượng bán`, `Số đơn hàng`) và 3 kỳ hạn (`7`, `14`, `30` ngày) hoàn toàn bằng tiếng Việt đời thường.
   - `/dashboard`: hỗ trợ ghép dự báo khi lọc `category`, `productId`, hoặc `locationId` (theo ngày, chưa lọc khoảng ngày lịch sử tùy ý hoặc kênh lẻ), hỗ trợ dự báo cho cả 3 tab xu hướng `Doanh thu` / `Đơn hàng` / `Sản lượng` trên `D06` và chọn kỳ hạn `7N` / `14N` / `30N` trên `D12`.

---

## M2 — Triển khai Backend & kiểm thử `pytest` (`DONE`)

- **Các tệp Backend đã tạo / nâng cấp:**
  - `services/api/app/ml/schemas.py`: Bổ sung `ModelType.CROSTON_SBA`, nâng giới hạn `step <= 30`.
  - `services/api/app/ml/features.py`: Bổ sung `FEATURE_SPECS_INTERMITTENT_H14` (`warmup=14`), `FEATURE_SPECS_H30` (`warmup=28`), hàm `compute_causal_croston_sba` và vector hóa `build_direct_forecasting_dataset` khớp tuyệt đối từng dòng với `extract_features_at_cutoff`.
  - `services/api/app/ml/baselines.py`: Bổ sung `CrostonSBAForecaster` cho chuỗi cầu ngắt quãng.
  - `services/api/app/ml/models.py`: Bổ sung `FastDirectRidgeForecaster` và `StepConditionedHistGradientBoostingForecaster` (nhân quả chặt `<= T`, tăng tốc `~40x` cho kỳ hạn `H=30` và quy mô 120 mặt hàng mà không sửa artifact Phase 04).
  - `services/api/app/ml/evaluation.py`, `scoped_schemas.py`, `backtest.py`, `scoped.py`: Hỗ trợ đầy đủ 4 phạm vi (`overall`, `category`, `product`, `location`), 3 chỉ tiêu (`revenue`, `quantity`, `order_count`), 3 kỳ hạn (`7`, `14`, `30` ngày), phân loại `ADI`/`CV²`, chính sách `baseline_only_sparse` / `abstain_*`, kiểm tra bằng chứng lịch nghỉ `OrgBusinessCalendarDay`, phát hiện trôi ánh xạ kênh chi nhánh và công bố `covariate_availability`.
  - `services/api/app/ml/router.py`, `app/modules/jobs/worker.py`, `app/modules/analytics/dashboard_service.py`: Thực thi phân quyền chi nhánh `ORG-45` (cho phép tài khoản `SCOPED` truy cập dự báo đúng đơn vị được gán, tiếp tục chặn `403 LOCATION_ACCESS_DENIED` với đơn vị khác và số liệu toàn hệ thống).
- **Kiểm thử `pytest` đã chạy và đạt:**
  - `pytest tests/ml` (gồm cả PostgreSQL integration gate trên `retail_decision_ai_test`): **`84 passed` (`test_forecast_33b.py`: `4/4 passed`)**.

---

## M3 — Nâng cấp giao diện `/forecasting` & bộ chọn đa phạm vi (`DONE`)

- Đã nâng cấp `apps/web/src/types/forecasting.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/components/forecasting/forecast-helpers.ts`, `apps/web/src/components/forecasting/forecasting-view.tsx` và `apps/web/src/app/forecasting/page.tsx`:
  - Mở bộ chọn 4 phạm vi (`Toàn hệ thống`, `Theo danh mục`, `Theo mặt hàng` có tìm kiếm/lọc danh mục/lọc trạng thái & hiển thị chẩn đoán chế độ nhu cầu + chính sách chuỗi thưa, `Theo chi nhánh` kèm liên kết `/organization` khi chưa xác minh ánh xạ kênh), 3 chỉ tiêu (`Doanh thu`, `Sản lượng bán`, `Số đơn hàng`), 3 kỳ hạn (`7`, `14`, `30` ngày) và đồng bộ URL.
  - Tự động thích ứng cho tài khoản `SCOPED` theo chi nhánh (chỉ hiển thị các đơn vị được gán, không gây lỗi `403`).
  - Hiển thị bảng công bố tính sẵn có của nhóm biến đầu vào theo từng kỳ hạn (`covariate_availability`) bằng tiếng Việt đời thường.

---

## M4 — Tích hợp bộ lọc và thẻ dự báo trên Tổng quan `/dashboard` (`DONE`)

- Đã nâng cấp `apps/web/src/components/dashboard/{dashboard-helpers.ts,revenue-trend-chart.tsx,dashboard-side-widgets.tsx,dashboard-view.tsx}`:
  - Hỗ trợ ghép dự báo trên `D05` (Sai số dự báo), `D06` (Biểu đồ xu hướng cho cả **Doanh thu**, **Đơn hàng** và **Sản lượng**) và `D12` (Thẻ dự báo tóm tắt có chọn kỳ hạn **`7N` / `14N` / `30N`** và deep-link sang `/forecasting`) khi lọc theo một danh mục, một mặt hàng hoặc một chi nhánh được cấp quyền.
  - Giữ trạng thái từ chối trung thực khi ghép chéo đồng thời nhiều bộ lọc con hoặc lọc khoảng ngày lịch sử / kênh chưa xác minh.
- Đã bổ sung unit tests cho `FORECAST-33B` trong `apps/web/tests/unit/{forecast-helpers,dashboard-helpers}.test.mjs`.

---

## M5 — Kiểm thử tự động toàn diện & trình duyệt thật (`DONE`)

- **Cổng kiểm tra tổng hợp `.\scripts\check.ps1 -EnvFile .env.auth.local` (`PASS` sau chỉnh sửa cuối cùng):**
  - `[1/5]` Backend `pytest` (gồm PostgreSQL integration gate): **`280 passed`, `0 failed`, `0 skipped` (`312,19s`)**.
  - `[2/5]` Frontend unit tests (`node --test`): **`65 pass`, `0 fail`, `0 skipped`**.
  - `[3/5]` ESLint: **`0` lỗi, `0` cảnh báo**.
  - `[4/5]` TypeScript (`tsc --noEmit`): **`0` lỗi**.
  - `[5/5]` Production build (`next build`): **`22/22` routes**.
- **Playwright Real-Browser E2E QA cô lập (`PASS` — `docs/orchestration/evidence/forecast_33b/browser_qa_report.json`):**
  - **`16/16` checks đạt**, `0` lỗi console/page/HTTP 5xx ngoài ý muốn, `0px` tràn ngang trên đủ 6 mức khung hình (`1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `720×450` zoom 200%), `0` thuật ngữ kỹ thuật/demo bị cấm, `10` ảnh chụp màn hình đã kiểm tra trực quan tại `docs/orchestration/evidence/forecast_33b/`.

---

## M6 — Khôi phục máy chủ chuẩn, sinh bộ dự báo chuẩn & bàn giao (`DONE`)

- Đã sinh đầy đủ bộ dự báo chuẩn cho `student_retail_v2_1` (`suite_20261125_015345_081834_325dda` dưới `data/models/student_retail_v2_1/scoped/`): **`1.062` chuỗi `READY`** (`396` `full_competition`, `585` `intermittent_and_ml_competition`, `81` `baseline_only_sparse`) và **`144` chuỗi `INSUFFICIENT_DATA`** (`117` `abstain_cold_start`, `27` `abstain_unmapped`), bảo toàn 100% `active_model.json` gốc.
- Đã khởi chạy lại máy chủ chuẩn tại `http://127.0.0.1:8000` (`/health` `200`, `/openapi.json` `134` paths / `151` operations) và `http://127.0.0.1:3000` (`/login` `200`).
- Đã kiểm chứng `0` schema kiểm thử còn sót trên `retail_decision_ai` & `retail_decision_ai_test`, bảo toàn `41.136` đơn `student_retail_v2_1`, tài khoản `admin` và `4/4` mã băm SHA-256 baseline.
- Đã cập nhật `ADR-026` trong `docs/DECISIONS.md`, tạo `docs/orchestration/handovers/FORECAST-33B.md`, `docs/orchestration/evidence/FORECAST-33B_RESULTS.json` và đồng bộ trạng thái điều phối v4 sang `READY_FOR_REVIEW`.

