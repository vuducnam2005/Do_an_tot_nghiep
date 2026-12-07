# Bàn giao thực thi — Prompt 34 (`CAUSAL-64`: Thử nghiệm và đánh giá tác động)

- **Mã công việc:** `CAUSAL-64` (Bước `34/45` lộ trình v4 — **Đợt H**: Khách hàng, chiến dịch, gợi ý và phương pháp nghiên cứu)
- **Ngày hoàn tất:** `2026-11-26`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa chạy `git commit` hoặc `git push`)*
- **Mục ánh xạ backlog:** `F7-04`, `F19-04`, `F19-06`, `F24-01`, `F24-02`, `F24-03`, `F24-04`, `F31-04`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000` (`/experiments`, `/dashboard` khối `D20`, `/decisions?tab=outcomes`, `/marketing`), FastAPI `http://127.0.0.1:8000` (`314` đường dẫn / `354` thao tác OpenAPI), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL chuẩn hóa 3NF & Quản trị phiên bản giao thức (`20261126_0034`)
- Bổ sung `5` bảng chuẩn hóa 3NF trong PostgreSQL (`143 -> 148` bảng `public`, giữ nguyên 100% cấu trúc cột của mọi bảng lịch sử để tương thích toàn bộ kiểm thử hạ cấp Alembic `0006`..`0033`):
  1. `causal_experiments`: sổ đăng ký nghiên cứu, câu hỏi giả thuyết, phương pháp thiết kế (`RANDOMIZED_AB | DIFFERENCE_IN_DIFFERENCES | PROPENSITY_DOUBLY_ROBUST | PRICE_ELASTICITY_PANEL`), đơn vị phân bổ (`CUSTOMER | STORE_DAY | ORDER_SESSION | PRODUCT_DAY`), nguồn bằng chứng phân bổ (`EXPLICIT_RANDOMIZED_ASSIGNMENT | QUASI_EXPERIMENTAL_OBSERVED | SYNTHETIC_SEEDED_RESEARCH`), phạm vi `ORG-45`, liên kết `MarketingCampaign` & `DecisionProposal`, và `pinned_snapshot_id`.
  2. `causal_analysis_protocols`: giao thức phân tích bất biến trước khi đo (`v1, v2, ...`), lưu đại lượng mục tiêu (`ITT | ATE | ATT | PRICE_ELASTICITY_LOG_LOG`), chỉ tiêu chính/phụ, quy tắc đa kiểm định (`HOLM_BONFERRONI | BONFERRONI | NONE_SINGLE_OUTCOME`), cửa sổ thời gian không chồng lấn `pre_period_end < post_period_start`, và khóa cứng `409 PROTOCOL_LOCKED` ngay khi nghiên cứu chuyển sang `COMPLETED | ARCHIVED | CANCELLED`.
  3. `causal_experiment_units`: sổ đơn vị đối chiếu lưu nhánh `CONTROL | TREATMENT`, xác suất phân bổ, cờ tiếp xúc thực tế (`exposed`), hiệp biến kỳ nền, kết quả kỳ sau, hoàn trả `FINANCE-31`, chi phí chiến dịch `MARKETING-62` và đơn giá mặt hàng (`0` thông tin nhận diện cá nhân).
  4. `causal_analysis_runs`: lịch sử chạy bộ ước lượng, kiểm định giả định, hiệu ứng phụ, hiệu ứng phân nhóm, đánh giá chính sách và độ nhạy nhiễu ẩn — có `CheckConstraint` cứng ở cấp CSDL **`ck_causal_runs_never_forecast_band` (`uses_forecast_band_as_effect_ci IS FALSE`)**.
  5. `causal_experiment_events`: nhật ký kiểm toán bất biến cho toàn bộ vòng đời nghiên cứu.
- Bảo vệ cả `CausalExperiment.pinned_snapshot_id` lẫn `CausalAnalysisRun.evaluated_snapshot_id` trong `_collect_db_references` của `services/api/app/modules/lakehouse/service.py`.

### 1.2. Bốn bộ ước lượng tách biệt theo giả định dữ liệu & Công cụ tính cỡ mẫu (`app/modules/experiments/`)
- **Tính cỡ mẫu tối thiểu & lực thống kê (`POST /api/v1/experiments/power-check`):** hỗ trợ chỉ số liên tục và tỷ lệ chuyển đổi hai mẫu với tỷ lệ phân bổ tùy chỉnh `[5%..95%]` và hiệu chỉnh ngưỡng ý nghĩa $\alpha_{\text{eff}} = \alpha / m$ khi kiểm định đồng thời nhiều giả thuyết.
- **Chặn giả mạo phân bổ ngẫu nhiên & Bảo vệ nguồn chuẩn:**
  - Chọn `RANDOMIZED_AB` trên nguồn `QUASI_EXPERIMENTAL_OBSERVED` bị chặn cứng `409 RANDOMIZATION_EVIDENCE_MISSING`.
  - Mọi thao tác nạp phân bổ giả lập hoặc tự gán khách hàng thử nghiệm vào `student_retail_v2_1` hay `default_retail` bị chặn cứng `409 LEGACY_NAMESPACE_BACKFILL_FORBIDDEN`.
  - Bộ phân bổ băm tất định SHA-256 (`POST /assign-customers`) chỉ chọn khách hàng `ACTIVE` và `consent_status != 'OPTED_OUT'`, không bao giờ nối sang `CustomerPiiIdentity` (`0` PII).
- **Bốn bộ ước lượng tác động kèm kiểm định giả định chuyên biệt:**
  1. `AB_WELCH_CUPED`: kiểm định hai mẫu phương sai khác biệt Welch–Satterthwaite kết hợp giảm phương sai theo hiệp biến kỳ nền (`CUPED`), kiểm định lệch tỷ lệ mẫu $\chi^2$ (`SRM`), độ lệch chuẩn hóa kỳ trước (`SMD <= 0,20`) và ước lượng Wald trên nhóm thực nhận ưu đãi.
  2. `DID_PANEL_CLUSTER`: hồi quy chênh lệch kép theo điểm bán – ngày kèm kiểm định bắt buộc độ dốc song song kỳ nền (`parallel_trends_p_value`).
  3. `AIPW_DOUBLY_ROBUST`: kết hợp `LogisticRegression` chuẩn hóa cho xác suất tiếp cận (kiểm tra vùng giao thoa `[5%..95%]` và cỡ mẫu hiệu dụng Kish `ESS`) với hai mô hình đầu ra `Ridge`, kiểm tra giảm `weighted SMD` sau trọng số.
  4. `LOG_LOG_FE_ELASTICITY`: hồi quy `log(Q) ~ log(P)` khử cố định mặt hàng & ngày cuối tuần với sai số chuẩn vững `HC1` và cổng kiểm tra tối thiểu 2 mức đơn giá thực tế.
- **Đa kiểm định, Phân nhóm, Độ nhạy & Chính sách quyết định:**
  - Hiệu chỉnh bậc thang `Holm-Bonferroni` cho họ chỉ tiêu chính + phụ và phân rã tác động theo phân nhóm (`CHAMPIONS_LOYAL`, `REGULAR_ACTIVE`, `AT_RISK_HIBERNATING`).
  - Tính ngưỡng chịu nhiễu ẩn `E-value` (VanderWeele & Ding) và so sánh lợi ích ròng của 3 chính sách (`CONTROL_NONE`, `BLANKET_ALL`, `TARGETED_POSITIVE_SEGMENTS`) sau khi trừ chi phí chiến dịch và giá trị khách trả hàng (`auto_execution_enabled = False`), đồng bộ kiểm toán `CAUSAL_IMPACT_REVIEWED` sang `DecisionProposal`.
- **Gói dữ liệu nghiên cứu tái lập:** `scripts/datasets/generate_causal_research_pack.py` (`--seed 42`, `DEMO_SYNTHETIC_DATA`, từ chối ghi đè thư mục khác rỗng và từ chối tên nguồn chuẩn).

### 1.3. Giao diện `/experiments`, Khối `D20` trên `/dashboard` & Công cụ đọc AI thứ `11`
- Trang `/experiments` gồm 4 phân mục tiếng Việt đời thường (`Sổ đăng ký & Kết quả đo lường`, `Thiết kế giao thức & Tính cỡ mẫu`, `Đối chiếu nhóm & Chính sách quyết định`, `Nguyên tắc kiểm định & Giới hạn`) và ngăn kéo `ExperimentDetailDrawer` hiển thị biểu đồ Recharts phân rã tác động theo nhóm, bảng kiểm định giả định, bảng so sánh chính sách và thông điệp tách biệt tường minh với dải dự báo chuỗi thời gian.
- Khối **`D20` (`TargetProgressCard`)** trên `/dashboard` được bổ sung vùng `dashboard-d20-causal-linkage` hiển thị trực tiếp kết quả đo lường có đối chứng và khoảng ước lượng đúng phương pháp (`0` lượt gọi AI trả phí thụ động, giữ nguyên `VALID_DASHBOARD_WIDGET_IDS = 17`, không bịa `% thành công`).
- Liên kết hai chiều từ `/decisions?tab=outcomes` và `/marketing` sang `/experiments`; đăng ký công cụ đọc thứ `11` không chứa PII `query_causal_impact_overview` trong `app/ai/`.

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`337 passed` (`0` failed, `0` skipped, `525,29s`)**.
   - Frontend unit tests (`npm run test:unit`): **`119/119 passed`**.
   - ESLint (`npm run lint`): **`0` lỗi, `0` cảnh báo**.
   - TypeScript (`npm run typecheck`): **`0` lỗi**.
   - Production build (`npm run build`): **`34/34` routes thành công**.
2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_causal64_qa.py`):**
   - **`18/18 checks PASSED`**, **`13` ảnh chụp nghiệm thu** lưu tại `docs/orchestration/evidence/causal_64/`:
     - Khối `D20` trên `/dashboard` hiển thị kết quả đo lường + khoảng ước lượng `95%` với `passive_paid_ai_calls = 0`.
     - Chặn giả mạo phân bổ ngẫu nhiên `409` hiển thị thông báo tiếng Việt rõ ràng.
     - Phân bổ băm `12` khách hàng đồng thuận, loại trừ `2` khách từ chối, `0` PII lộ ra mạng/giao diện.
     - `0px` tràn ngang qua cả 7 khung hình (`1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `390x844`, `360x800`) và `1280x800` thu phóng `200%`.
     - Cô lập chi nhánh `ORG-45` (`mgr_q1_qa` nhận `403` trên chi nhánh/nghiên cứu Quận 7) và phân quyền RBAC (`analyst` chỉ đọc, `viewer` hiển thị thẻ từ chối quyền).
     - `0` lỗi console, `0` lỗi trang, `0` phản hồi HTTP `5xx`, `runs_using_forecast_band_count = 0`.
3. **Đối soát CSDL chính & tài sản nền:**
   - `retail_decision_ai`: `alembic_version = 20261126_0034`, `148` bảng `public`, `1` `admin` hoạt động, `0` schema tạm còn sót trên `TEST_DATABASE_URL`.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039` `inventory_items`, `0` nghiên cứu giả lập xâm nhập.
   - `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`, `0` nghiên cứu giả lập xâm nhập.
   - Bảo toàn `4/4` mã băm SHA-256 của Gold manifests & active forecast models cùng `active_suite_run_id = suite_20261125_015345_081834_325dda`.

---

## 3. Rủi ro còn mở & Đề xuất bước tiếp theo

- **Giới hạn hiện tại (`UNCONFIRMED_REQUIREMENTS.md` §3.16):** Nguồn dữ liệu hiện hành là `DEMO_SYNTHETIC_DATA` chưa có nhật ký thử nghiệm ngẫu nhiên thực địa từ doanh nghiệp bán lẻ thật (`REAL_DATA`); vì vậy trên không gian chuẩn gốc hệ thống chỉ cho phép đăng ký nghiên cứu đối chiếu quan sát trung thực và không tuyên bố hiệu quả nhân quả thực địa của doanh nghiệp.
- **Bước tiếp theo đề xuất:** Chuyển sang **Prompt 35 — `FORECAST-65`: Dự báo đa cấp và phương pháp nâng cao** (`docs/orchestration/prompts/v4/35-FORECAST-65-advanced-forecast-research.md`).
