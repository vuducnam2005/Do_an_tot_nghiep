# Bàn giao `FORECAST-33B` — Dự báo sản phẩm/cửa hàng và 30 ngày

- **Mã tác vụ:** `FORECAST-33B` (Bước `16/45` kế hoạch v4 — Đợt D: Predictive AI)
- **Ngày hoàn thành:** `2026-11-25`
- **Trạng thái:** `READY_FOR_REVIEW` (chưa tự gán `USER_APPROVED`, chưa `git commit` / `git push`)
- **Phạm vi backlog đáp ứng:** `F5-10`, `F6-07`, `F17-02`, `F17-07` + mở rộng tích hợp `D05`, `D06`, `D12` trên `/dashboard`
- **Phụ thuộc đã kiểm chứng:** `05 ORG-45` (`READY_FOR_REVIEW`), `15 FORECAST-33A` (`READY_FOR_REVIEW`)

---

## 1. Kết quả triển khai kỹ thuật & phương pháp nghiên cứu ML

### 1.1. Dự báo độc lập đa phạm vi (`overall | category | product | location`), chỉ tiêu số đơn (`F5-10`) & kỳ hạn 30 ngày (`F17-02`, `F17-07`, `F6-07`)
- Mở rộng toàn bộ đường ống dự báo phân đoạn trong [scoped_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/scoped_schemas.py) và [scoped.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/scoped.py) lên **4 phạm vi × 3 chỉ tiêu × 3 kỳ hạn**:
  - **Phạm vi (`scope_type`):** `overall` (toàn hệ thống), `category` (danh mục ngành hàng), `product` (từng mặt hàng `SKU`), `location` (từng chi nhánh/cửa hàng đã xác minh ánh xạ `ORG-45`).
  - **Chỉ tiêu (`target_metric`):** `revenue` (`VND`), `quantity` (`UNITS`), và **`order_count` (`ORDERS` — `COUNT(DISTINCT order_id)` theo từng ngày, đối soát khớp 100% giữa `daily_revenue.parquet` và `silver_valid_sales.parquet` = `41.136` đơn trên `student_retail_v2_1`)**.
  - **Không dùng phép chia tỷ lệ cơ học:** Mọi tổ hợp `(scope_type, segment_key, target_metric, horizon)` đều được tạo đặc trưng, kiểm chứng lùi đa cửa sổ (`expanding` + `rolling`), hiệu chuẩn khoảng `SPLIT_CONFORMAL` và lưu mô hình độc lập; tuyệt đối không chia `revenue / price` thành `quantity` hay chia tổng doanh thu theo thị phần mặt hàng/chi nhánh.
- **Giao thức riêng cho kỳ hạn `H=30` (`target-aware-h30-multifold-v2`):**
  - Bổ sung bộ đặc trưng nhân quả riêng `FEATURE_SPECS_H30` (`21` đặc trưng có `max_offset_from_cutoff <= 0`, bổ sung `lag_21`, `lag_28`, `rolling_mean_14`, `rolling_mean_28`, `rolling_std_28`, `zero_ratio_28`, `croston_sba_28`, yêu cầu `warmup = 28` ngày) và `FEATURE_SPECS_INTERMITTENT_H14` (`16` đặc trưng, `warmup = 14` ngày) trong [features.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/features.py).
  - Quy hoạch ngưỡng lịch sử tối thiểu riêng cho từng kỳ hạn với vùng cách ly `embargo = H` nghiêm ngặt: **`93` ngày** cho `H=7`, **`125` ngày** cho `H=14`, và **`231` ngày** cho `H=30` (`warmup=28`, `min_train_origins=30`, `val_origins=14`, `cal_origins=20`, `test_origins=20`, `embargo = 30 × 3 = 90` ngày).
  - Công bố tường minh `covariate_availability` theo từng kỳ hạn: lịch thứ/ngày/tháng/cuối tuần xác định tất định cho toàn bộ bước `+1..+H`, chuỗi trễ cầu tự thân khóa cứng tại ngày chốt `<= T`, và đóng dấu trung thực `unavailable_future_input` cho lịch khuyến mãi/giá tương lai/tồn kho đứt hàng chưa tích hợp (không rò rỉ giá trị tương lai).

### 1.2. Chính sách chuỗi cầu ngắt quãng (`Croston-SBA`), mặt hàng mới & lịch nghỉ chi nhánh
- Bổ sung `CrostonSBAForecaster` (`ModelType.CROSTON_SBA`) trong [baselines.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/baselines.py) và `compute_causal_croston_sba` trong [features.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/features.py) (hiệu chỉnh độ chệch Syntetos–Boylan `(1 - alpha / 2)` thuần nhân quả `<= T`).
- Phân loại chế độ nhu cầu chuỗi thời gian theo chỉ số `ADI`, `CV²` và mật độ ngày có đơn trong vòng đời (`nonzero_ratio`):
  - **`cold_start` (`< minimum_days_for_horizon`) & `ultra_sparse` (`< 15` ngày có đơn hoặc `< 8%` mật độ):** Trả `INSUFFICIENT_DATA` (`policy_mode = abstain_cold_start | abstain_ultra_sparse`), tách riêng `pre_introduction_days` và tuyệt đối không điền số `0` giả trước ngày mở bán.
  - **`low_count_sparse` (`8% <= nonzero_ratio < 25%`):** Áp dụng `policy_mode = baseline_only_sparse` trong [backtest.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/backtest.py) — chủ động khóa các ứng viên học máy phức tạp để chống quá khớp nhiễu số đếm thấp, chỉ cạnh tranh công bằng giữa nhóm đối chứng (`croston_sba`, `moving_average`, `seasonal_naive`, `naive`).
  - **`intermittent` / `lumpy` (`25% <= nonzero_ratio <= 75,76%`, `ADI >= 1,32`) & `smooth` / `erratic`:** Cạnh tranh công bằng giữa nhóm đối chứng cơ sở (có `croston_sba`) và học máy (`FastDirectRidgeForecaster`, `StepConditionedHistGradientBoostingForecaster` trong [models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/models.py) tăng tốc ~40 lần cho `H=30` mà vẫn giữ nguyên lớp Phase 04).
- **Quy tắc ngày thiếu & ánh xạ chi nhánh (`location`):**
  - Chỉ huấn luyện dự báo cấp chi nhánh khi đơn vị có `OrgChannelLocationMapping.mapping_status == "VERIFIED"` (kèm lưu `mapping_signature` để báo `SOURCE_MISMATCH` ngay khi quản trị viên đổi ánh xạ kênh); đơn vị chưa xác minh trả trung thực `abstain_unmapped` kèm liên kết sang `/organization`.
  - Không mặc định coi ngày thiếu giao dịch của cửa hàng là `0` nếu không có bằng chứng nghỉ/đóng cửa `CLOSED`/`HOLIDAY` trong `OrgBusinessCalendarDay` (`calendar_closed_zero_days` tách bạch rõ với `missing_unexplained_days`).

### 1.3. Bộ dự báo chuẩn trên `student_retail_v2_1` (`suite_20261125_015345_081834_325dda`)
- Trên phiên chụp chuẩn `snap_ace19adddebb442dca41` (`730` ngày `2024-11-24 .. 2026-11-23`), đã sinh trọn bộ **`1.206` slot** bất biến kèm kiểm tra SHA-256 dưới `data/models/student_retail_v2_1/scoped/` (giữ nguyên 100% `active_model.json` gốc):
  - **`1.062` slot `READY`** (`396` `full_competition`, `585` `intermittent_and_ml_competition`, `81` `baseline_only_sparse`):
    - Phân bố quán quân công bằng qua CV đa cửa sổ: `croston_sba` thắng **`493`** slot (chủ yếu ở các mặt hàng cầu ngắt quãng), `ridge` thắng **`266`** slot, `hist_gradient_boosting` thắng **`180`** slot, `moving_average` thắng **`75`** slot, `naive` thắng **`26`** slot, `seasonal_naive` thắng **`22`** slot (`446` slot ML vs `616` slot đối chứng cơ sở).
  - **`144` slot `INSUFFICIENT_DATA`** (`117` `abstain_cold_start` từ danh mục `Đồ gia dụng nhỏ` và `12` mặt hàng mới `DA22-P-0109..0120` mở bán `7..88` ngày; `27` `abstain_unmapped` từ `3` đơn vị chưa xác minh ánh xạ kênh trong `student_retail_v2_1`).
  - Kết quả tiêu biểu ở các năng lực mới của `FORECAST-33B`:
    - `overall · revenue · H=30`: `hist_gradient_boosting` (`champion_is_ml = true`), tổng dự kiến `193.513.346 VND`, CV WAPE `14,95%`, Holdout WAPE `12,97%`, độ phủ thực nghiệm **`81,33%`** (mục tiêu `80,0%` trên `600` ô kiểm tra độc lập).
    - `overall · quantity · H=30`: `hist_gradient_boosting` (`champion_is_ml = true`), tổng dự kiến `7.477 đơn vị`, CV WAPE `14,14%`, Holdout WAPE `13,34%`, độ phủ **`80,67%`**.
    - `overall · order_count · H=7 / H=14 / H=30`:
      - `H=7`: `ridge` (`417 đơn hàng`, Holdout WAPE `9,10%`, độ phủ `90,82%`).
      - `H=14`: `moving_average` (`champion_is_ml = false`, `910 đơn hàng`, Holdout WAPE `9,40%`, độ phủ `99,49%`).
      - `H=30`: `hist_gradient_boosting` (`1.776 đơn hàng`, Holdout WAPE `11,90%`, độ phủ `85,83%`).
    - `product · DA22-P-0001 (Nước tinh khiết 500ml) · revenue · H=30`: `ridge` (`1.209.241 VND`, Holdout WAPE `36,00%`, độ phủ `92,33%`).
    - `product · DA22-P-0059 (Đậu đỏ túi 500g) · quantity · H=30`: `low_count_sparse` -> `baseline_only_sparse` (`naive`, `30 đơn vị`, độ phủ `95,17%`).

### 1.4. Phân quyền chi nhánh `ORG-45`, Không gian `/forecasting` & Tổng quan `/dashboard`
- Trong [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/router.py), [worker.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/jobs/worker.py) và [dashboard_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/dashboard_service.py):
  - Tài khoản giới hạn theo chi nhánh (`SCOPED`) được đọc `/api/v1/forecast/capabilities` (thu gọn còn `supported_scopes = ["location"]` và đúng các `location_id` được gán, ẩn số ngày toàn hệ thống) cũng như xem/đặt lịch cập nhật dự báo cho đúng chi nhánh được cấp quyền, đồng thời vẫn bị chặn cứng `403 LOCATION_ACCESS_DENIED` trên `overall`, `category`, `product` và các chi nhánh không được gán.
- Trên giao diện Web tiếng Việt đời thường ([forecasting-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/forecasting/forecasting-view.tsx), [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx), [revenue-trend-chart.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/revenue-trend-chart.tsx), [dashboard-side-widgets.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-side-widgets.tsx)):
  - `/forecasting`: Hỗ trợ chọn 4 phạm vi (có ô tìm kiếm/lọc mặt hàng theo danh mục & chế độ nhu cầu, bộ chọn chi nhánh kèm liên kết `/organization`), 3 chỉ tiêu (`Doanh thu`, `Sản lượng bán`, `Số đơn hàng`), 3 kỳ hạn (`7`, `14`, `30` ngày), bảng tính sẵn có của biến đầu vào theo kỳ hạn và tự động thích ứng cho tài khoản `SCOPED`.
  - `/dashboard` (`D05`, `D06`, `D12`): Ghép dự báo cho một phạm vi đơn lẻ (`toàn hệ thống`, `danh mục`, `mặt hàng` hoặc `chi nhánh`), phủ đường dự báo lên cả 3 tab xu hướng `Doanh thu` / `Đơn hàng` / `Sản lượng` của `D06`, và mở bộ chuyển kỳ hạn `7N` / `14N` / `30N` cùng liên kết ngữ cảnh sang `/forecasting` trên `D12`.

---

## 2. Danh sách tệp tạo mới / chỉnh sửa

### Backend & Kiểm thử Python
- [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/schemas.py)
- [features.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/features.py)
- [baselines.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/baselines.py)
- [models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/models.py)
- [evaluation.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/evaluation.py)
- [scoped_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/scoped_schemas.py)
- [backtest.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/backtest.py)
- [scoped.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/scoped.py)
- [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ml/router.py)
- [worker.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/jobs/worker.py)
- [dashboard_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/dashboard_service.py)
- [test_forecast_33a.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/ml/test_forecast_33a.py)
- [test_forecast_33b.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/ml/test_forecast_33b.py) *(mới)*

### Frontend & Kiểm thử Web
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
- [forecast-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/forecast-helpers.test.mjs)
- [dashboard-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/dashboard-helpers.test.mjs)

### Artifacts dự báo bất biến mới (không chạm `active_model.json` gốc)
- `data/models/student_retail_v2_1/scoped/active_scoped_suite.json` (`rollback_scoped_suite.json` lưu bản `FORECAST-33A`)
- `data/models/student_retail_v2_1/scoped/runs/suite_20261125_015345_081834_325dda/` (`suite_manifest.json` + `1.062` thư mục slot `READY` kèm SHA-256)

---

## 3. Kết quả kiểm thử thực tế sau lần sửa cuối cùng

1. **Full Gate `.\scripts\check.ps1 -EnvFile .env.auth.local` (`PASS`):**
   - `[1/5]` Backend `pytest` (bao gồm PostgreSQL integration gate): **`280 passed`, `0 failed`, `0 skipped` (`312,19s`)**.
   - `[2/5]` Frontend unit tests (`node --test`): **`65 pass`, `0 fail`, `0 skipped`**.
   - `[3/5]` ESLint: **`0` lỗi, `0` cảnh báo**.
   - `[4/5]` TypeScript (`tsc --noEmit`): **`0` lỗi**.
   - `[5/5]` Production build (`next build`): **`22/22` routes thành công**.
2. **Playwright Real-Browser E2E QA cô lập (`PASS` — [browser_qa_report.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/forecast_33b/browser_qa_report.json)):**
   - **`16/16` checks đạt**, `0` lỗi console/page/HTTP 5xx ngoài ý muốn, `0px` tràn ngang trên `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812` và `720×450` (zoom 200%), `0` thuật ngữ kỹ thuật/demo bị cấm, `10` ảnh chụp màn hình đã kiểm tra trực quan tại `docs/orchestration/evidence/forecast_33b/`.
3. **Bảo toàn hiện trạng & máy chủ chuẩn (`PASS`):**
   - `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:8000/openapi.json` (`134` paths / `151` operations), `http://127.0.0.1:3000/login` (`200`).
   - DB `retail_decision_ai` ở Alembic `20261125_0016`, `41.136` đơn `student_retail_v2_1`, tài khoản `admin` nguyên vẹn, `0` schema kiểm thử còn sót.
   - Cả `4/4` mã băm SHA-256 baseline (`published_gold_manifest.json` và `active_model.json` gốc + `student_retail_v2_1`) trùng khớp 100%.

---

## 4. Giới hạn còn lại & Bước tiếp theo

- **Ngoài phạm vi ticket này (`NOT_IMPLEMENTED` trong `FORECAST-33B`):**
  - Sổ đăng ký phiên bản mô hình cấp quản trị, thao tác promote/rollback từ giao diện quản trị và giám sát sai số thực tế phát sinh sau dự báo (`actual vs forecast drift monitoring`) thuộc **Prompt 17 (`MODEL-48`)**.
  - Các biến ngoại sinh tương lai như lịch khuyến mãi xác nhận trước, bảng giá hiệu lực tương lai và tồn kho đứt hàng theo ngày hiện mới công bố trạng thái trung thực `unavailable_future_input` (sẽ tích hợp sâu ở `30 REPLENISH-34`, `32 MARKETING-62`, `35 FORECAST-65`).
  - Trong nguồn chuẩn `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA`), 3 đơn vị hoạt động hiện chưa có ánh xạ kênh `VERIFIED` nên hệ thống báo trung thực `abstain_unmapped` (đã kiểm chứng đầy đủ luồng chi nhánh `VERIFIED` + lịch nghỉ `HOLIDAY` trong cả `pytest` PostgreSQL integration và Playwright E2E). Chưa có dữ liệu doanh nghiệp thật (`DATA-20: PENDING_USER_ACTION`) và chưa kiểm chứng CI live từ xa (`CI_REMOTE_LIVE: NOT_RUN`).
- **Bước tiếp theo đề xuất:** Chuyển sang **Prompt 17 — `MODEL-48`: Quản lý mô hình, promote/rollback và theo dõi sai số** (`docs/orchestration/prompts/v4/17-MODEL-48-registry-monitoring.md`, đủ điều kiện phụ thuộc `09 JOBS-58` + `15 FORECAST-33A` / `16 FORECAST-33B`).
