# Bàn giao thực thi — Prompt 35 (`FORECAST-65`: Dự báo đa cấp và phương pháp nâng cao)

- **Mã công việc:** `FORECAST-65` (Bước `35/45` lộ trình v4 — **Đợt H**: Khách hàng, chiến dịch, gợi ý và phương pháp nghiên cứu)
- **Ngày hoàn tất:** `2026-11-26`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa chạy `git commit` hoặc `git push`)*
- **Mục ánh xạ backlog:** `F17-10`, `F17-11`, `F17-12`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000` (`/forecasting?view=research`, `/dashboard` khối `D05`, `D06`, `D12`, liên kết kiểm chứng sang `/experiments`), FastAPI `http://127.0.0.1:8000` (`317` đường dẫn / `357` thao tác OpenAPI), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL chuẩn hóa 3NF & Bảo toàn tài sản vận hành (`20261126_0035`)
- Bổ sung `8` bảng chuẩn hóa 3NF trong PostgreSQL (`148 -> 156` bảng `public`, giữ nguyên 100% cấu trúc cột của mọi bảng lịch sử để tương thích toàn bộ kiểm thử hạ cấp Alembic `0006`..`0034`):
  1. `ml_hierarchy_reconciliation_runs` & `ml_hierarchy_reconciliation_nodes`: lưu kết quả đối chiếu dự báo đa cấp kèm `CheckConstraint` cứng **`ck_ml_hrec_coherent_gap` (`post_reconciliation_max_gap <= 0.001`)**.
  2. `ml_advanced_experiment_runs` & `ml_advanced_experiment_candidates`: lưu 4 nhánh thực nghiệm dự báo nâng cao tách biệt kèm `CheckConstraint` cứng **`ck_ml_adv_cand_no_crossing` (`quantile_crossing_after_count = 0`)**.
  3. `ml_feature_attribution_runs` & `ml_feature_attribution_items`: lưu đóng góp yếu tố lịch sử ngoài mẫu kèm `CheckConstraint` cứng **`ck_ml_fattr_non_causal` (`is_causal_claim IS FALSE`)**.
  4. `ml_segment_bias_runs` & `ml_segment_bias_rows`: lưu bảng giám sát sai số và độ lệch có dấu trên 5 chiều phân khúc.
- Tuyệt đối không tự động ghi đè `data/models/**/active_model.json` hay `data/models/**/scoped/active_scoped_suite.json`.

### 1.2. Đối chiếu đa cấp khớp tổng, 4 thực nghiệm tách biệt & Giải thích phi nhân quả (`services/api/app/ml/research_*.py`)
- **Đối chiếu dự báo đa cấp khớp tổng tuyệt đối (`F17-10`):**
  - Thiết lập cây 4 tầng `TOTAL -> CATEGORY -> STORE (+ UNMAPPED_CHANNELS khi có kênh bán chưa gán chi nhánh) -> PRODUCT / STORE_PRODUCT` cho `revenue` (`VND`) và `quantity` (`UNITS`).
  - Đối sánh 4 phương pháp: `UNRECONCILED_BASE` (dự báo độc lập từng cấp), `BOTTOM_UP`, `TOP_DOWN_PROPORTIONS` (tỷ trọng lịch sử tính hoàn toàn trước hoặc tại ngày chốt `<= cutoff_date`) và `MINT_WLS_VARIANCE` ($(S^\top W^{-1} S)^{-1} S^\top W^{-1} \hat{y}$ trọng số phương sai sai số ngoài mẫu, chiếu không âm $\ge 0$ và làm tròn nguyên phần dư lớn nhất Hamilton tại nút lá), đảm bảo `post_reconciliation_max_gap == 0.0` và `non_negative_verified == True`.
  - Xử lý trung thực tính phi cộng gộp của `order_count` (`COUNT(DISTINCT order_id)` -> `NON_ADDITIVE_DISTINCT_ORDERS`) khi một đơn hàng chứa nhiều mặt hàng/danh mục khác nhau.
- **Bốn thực nghiệm dự báo nâng cao tách biệt và chọn ứng viên trung thực (`F17-11`):**
  1. `QUANTILE_PROBABILISTIC`: dự báo trực tiếp phân vị $q_{10}, q_{50}, q_{90}$ theo từng bước chân trời (`StepConditionedQuantileHGBRForecaster`) kết hợp sắp xếp đơn điệu Chernozhukov (`0 <= q10 <= q50 <= q90`, `quantile_crossing_after_count = 0`) đối sánh với `split_conformal_80` và phân vị thực nghiệm mùa vụ theo hàm mất mát `Mean Pinball Loss`, độ phủ thực nghiệm và độ rộng dải dự báo.
  2. `INTERMITTENT_SPARSE`: đối sánh `CrostonClassic`, `CrostonSBA` và `TSBDecay` (giảm dần xác suất phát sinh cầu khi mặt hàng ngưng bán) với `Naive`, `SeasonalNaive`, `MovingAverage` trên nhóm mặt hàng cầu thưa theo sai số tổng cầu tích lũy chu kỳ và `RMSE`.
  3. `COLD_START_SHORT_HISTORY`: mọi chuỗi hiện hành có lịch sử ngắn hơn ngưỡng tối thiểu của kỳ hạn (`93 / 125 / 231` ngày) đều được gắn trạng thái trung thực `NOT_VALIDATED` (không bao giờ khai khống đã kiểm chứng toàn diện); thực nghiệm ẩn thử 14 ngày đầu mở bán của mặt hàng trưởng thành với ước lượng co rút Empirical Bayes theo tốc độ bán ngành hàng chỉ chạy khi có tối thiểu `5` mặt hàng trưởng thành cùng ngành.
  4. `VALIDATION_WEIGHTED_ENSEMBLE`: tối ưu trọng số lồi trên đơn hình (`SLSQP`, $\sum_k w_k = 1, w_k \ge 0$) hoàn toàn trên dự báo tập `Validation`, và giữ nguyên mô hình đơn lẻ/cơ sở làm phương án dẫn đầu bất cứ khi nào tổ hợp không cải thiện thực sự `Validation MAE`.
- **Đóng góp yếu tố lịch sử phi nhân quả & Giám sát độ lệch 5 chiều (`F17-12`):**
  - Tính tầm quan trọng hoán vị ngoài mẫu (`permutation_importance`) kết hợp hệ số chuẩn hóa tuyến tính chính xác (`Standardized Ridge`), khai báo trung thực `shap_toolchain_status = "NOT_INSTALLED_USING_EXACT_LINEAR_AND_PERMUTATION"`, khóa cứng `is_causal_claim = False`.
  - Giám sát `MAE`, `RMSE`, `WAPE`, `signed_bias_pct` ($\hat{y} - y$), `overforecast_ratio` và độ phủ khoảng dự báo trên 5 chiều: `category`, `location`, `demand_regime`, `day_type` (ngày thường vs cuối tuần) và `horizon_step`.

### 1.3. Giao diện `/forecasting?view=research` & Tích hợp `D05` / `D06` / `D12` trên `/dashboard`
- Nâng cấp `/forecasting` lên 5 phân mục tiếng Việt đời thường với bảng `ForecastResearchPanel` hiển thị: thẻ trạng thái khớp tổng đa cấp & biểu đồ Recharts so sánh từng bước ngày, 4 thẻ chuyển thực nghiệm kèm biểu đồ dải phân vị `10%–50%–90%`, biểu đồ ngang đóng góp yếu tố lịch sử phi nhân quả kèm liên kết sang `/experiments`, bảng lọc giám sát độ lệch 5 chiều và nút `Lưu hồ sơ kiểm chứng` (`forecasting:manage`).
- Làm giàu các khối `D05` (`Sai số dự báo`), `D06` (`RevenueTrendChart` — dải `dashboard-d06-forecast-capability-strip`) và `D12` (`ForecastSummaryCard` — hộp `dashboard-d12-capability-box` + liên kết mở thẳng `/forecasting?view=research`) bằng năng lực dự báo thật theo phân khúc/kỳ hạn và ranh giới giải thích phi nhân quả (`0` lượt gọi AI trả phí thụ động).

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`340 passed` (`0` failed, `0` skipped, `673,30s`)**.
   - Frontend unit tests (`npm run test:unit`): **`121/121 passed`**.
   - ESLint (`npm run lint`): **`0` lỗi, `0` cảnh báo**.
   - TypeScript (`npm run typecheck`): **`0` lỗi**.
   - Production build (`npm run build`): **`34/34` routes thành công**.
2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_forecast65_qa.py`):**
   - **`17/17 checks PASSED`**, **`13` ảnh chụp nghiệm thu** lưu tại `docs/orchestration/evidence/forecast_65/`:
     - Khối `D05`, `D06`, `D12` trên `/dashboard` hiển thị đúng trạng thái đối chiếu đa cấp, phân vị không cắt chéo và yếu tố đóng góp phi nhân quả với `passive_paid_ai_calls = 0`.
     - Chuyển đổi giữa 4 thực nghiệm chuyên biệt, lọc bảng nút đa cấp và bảng độ lệch 5 chiều, chuyển sang `H=30` hiển thị trung thực trạng thái `Chưa đủ lịch sử kiểm chứng` (`NOT_VALIDATED`), chuyển sang `order_count` hiển thị trung thực tính phi cộng gộp của số đơn duy nhất, và lưu hồ sơ kiểm chứng `201 CREATED`.
     - `0px` tràn ngang qua cả 7 khung hình (`1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `390x844`, `360x800`) và `1280x800` thu phóng `200%`.
     - Cô lập chi nhánh `ORG-45` (`mgr_q1_qa` nhận `403` trên chi nhánh Quận 3) và phân quyền RBAC (`viewer_qa` bị chặn `403` trên `POST /api/v1/forecast/research/run`).
     - `0` lỗi console, `0` lỗi trang, `0` phản hồi HTTP `5xx`.
3. **Đối soát CSDL chính & tài sản nền:**
   - `retail_decision_ai`: `alembic_version = 20261126_0035`, `156` bảng `public`, `1` `admin` hoạt động, `0` schema tạm còn sót trên cả `DATABASE_URL` và `TEST_DATABASE_URL`.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039` `inventory_items`, `0` bản ghi nghiên cứu giả lập xâm nhập.
   - `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`, `0` bản ghi nghiên cứu giả lập xâm nhập.
   - Bảo toàn `4/4` mã băm SHA-256 của Gold manifests & active forecast models cùng `active_suite_run_id = suite_20261125_015345_081834_325dda`.

---

## 3. Rủi ro còn mở & Đề xuất bước tiếp theo

- **Giới hạn hiện tại (`UNCONFIRMED_REQUIREMENTS.md` §3.17):** Trên không gian chuẩn `student_retail_v2_1` (`183` ngày lịch sử), kỳ hạn `H=30` yêu cầu tối thiểu `231` ngày để kiểm chứng lùi đa cửa sổ nên được công bố trung thực là `NOT_VALIDATED`; ngoài ra thư viện `shap` không cài đặt để giữ gọn môi trường Python nên hệ thống công bố tường minh việc dùng hoán vị ngoài mẫu kết hợp hệ số chuẩn hóa tuyến tính chính xác và không khẳng định quan hệ nhân quả.
- **Bước tiếp theo đề xuất:** Chuyển sang **Prompt 36 — `SIMULATION-66`: Monte Carlo, ngân sách và tối ưu phương án** (`docs/orchestration/prompts/v4/36-SIMULATION-66-optimization-and-risk.md`) để khép lại trọn vẹn **Đợt H**.
