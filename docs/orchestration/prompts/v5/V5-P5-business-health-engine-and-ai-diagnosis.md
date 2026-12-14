# V5-P5 — Hệ Thống AI Phân Tích Sức Khỏe Doanh Nghiệp (Business Health Engine)

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Trực tiếp triển khai trọn gói **Giai đoạn 5** của [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md): xây dựng hệ thống **Phân tích Sức khỏe Doanh nghiệp & Chi nhánh 2 tầng** — Tầng 1 chấm điểm định lượng minh bạch `0–100` theo **6 trụ cột bán lẻ** (`0` LLM call, < `300ms`) kèm lưu lịch sử snapshot (`Migration 20261216_0047`), và Tầng 2 **AI Chẩn đoán Sức khỏe Doanh nghiệp** có dẫn chứng (`VERIFIED_GROUNDED`), cùng 2 AI Tools mới cho `/assistant` và giao diện Radar + Branch Health Scorecard.

---

## 1. Mục tiêu & Ngữ cảnh

- **Workspace:** `D:\luufilecode\DoAnTotNghiep`.
- **Đầu vào bắt buộc:** Đọc `docs/orchestration/handovers/V5-P4.md` (xác nhận `V5-P1..P4` đã `PASS`).
- **Yêu cầu cốt lõi của người dùng:**
  - *“Thêm phần AI có thể phân tích được sức khỏe của doanh nghiệp.”*
- **Thành quả cuối GĐ 5:**
  1. Migration `20261216_0047_business_health_snapshots` tạo bảng `business_health_snapshots` và mở rộng `ai_request_traces.surface` (`REPORT_TREND_AI`, `BUSINESS_HEALTH_AI`, `CONTEXTUAL_PAGE_AI`).
  2. Module Backend mới `services/api/app/modules/health/` với 2 endpoint:
     - `GET /api/v1/health-analytics/overview` (0 LLM call): Điểm sức khỏe tổng thể `0–100`, xếp hạng (`Rất khỏe / Ổn định / Cần chú ý / Cảnh báo rủi ro`), 6 trụ cột chi tiết công thức & chỉ số gốc, **Bảng chấm điểm sức khỏe các chi nhánh (Branch Health Scorecard)**, danh sách `red_flags[]` và `strengths[]`.
     - `POST /api/v1/health-analytics/ai-diagnosis` (On-demand, grounded `EvidenceLedger`): Báo cáo chẩn đoán sức khỏe có cấu trúc (Chẩn đoán tổng thể, 3 nguyên nhân gốc rễ, So sánh sức khỏe chi nhánh, Kế hoạch hành động 7 ngày & 30 ngày).
  3. Đăng ký 2 AI Tools mới trong `services/api/app/ai/tools.py`: `query_profitability_overview` và `analyze_business_health` để `/assistant` trả lời mượt mà mọi câu hỏi về lợi nhuận và sức khỏe doanh nghiệp.
  4. Giao diện **Sức khỏe Doanh nghiệp** gồm thẻ tóm tắt dùng lại trên Dashboard (`BusinessHealthSummaryCard`) và không gian phân tích sâu (`BusinessHealthWorkspace` — Biểu đồ Radar 6 trụ cột Recharts, Branch Health Scorecard, Khung AI Bác sĩ Doanh nghiệp) tích hợp thành tab nổi bật trên `/analytics?tab=health`.

---

## 2. Ràng buộc bất biến

1. Đọc `AGENTS.md` và `DESIGN.md`. **TUYỆT ĐỐI KHÔNG tắt/restart `9router :20128`.**
2. **Minh bạch tuyệt đối — KHÔNG làm "AI hộp đen" giả:** Tầng 1 chấm điểm `0–100` phải 100% tất định, có công thức tường minh (`formula_version = "health-v1.0"`), có tái chuẩn hóa trọng số minh bạch khi một thành phần con thiếu dữ liệu (ví dụ chưa đặt `business_targets` hoặc chưa có đơn trả hàng — không phạt điểm oan và không chia cho 0!).
3. **0 lượt gọi LLM thụ động:** Mở màn hình Sức khỏe Doanh nghiệp chỉ gọi `GET /api/v1/health-analytics/overview` (`0` LLM); chỉ gọi Gemini khi người dùng bấm nút **"Chẩn đoán sức khỏe bằng AI"**.
4. **Cô lập chi nhánh & Quyền xem giá vốn:** `branch_manager` chỉ xem sức khỏe của chi nhánh mình (`branch_scorecard` chỉ chứa đúng chi nhánh đó; truyền `location_id` khác → `403`); nếu user thiếu `finance:view_cost` thì ẩn chi tiết tiền giá vốn/lợi nhuận gộp.

---

## 3. Tài liệu & Mã nguồn cần đọc trước khi sửa

- `AGENTS.md`, `DESIGN.md`, `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md` (GĐ 5), `docs/orchestration/handovers/V5-P4.md`.
- `services/api/app/modules/analytics/{repository.py, deep_service.py}`
- `services/api/app/modules/products/service.py`, `services/api/app/modules/inventory/service.py`, `services/api/app/modules/finance/service.py`
- `services/api/app/modules/alerts/service.py`, `services/api/app/modules/anomalies/service.py`, `services/api/app/modules/quality/service.py`
- `services/api/app/ml/repository.py`, `services/api/app/ml/scoped.py`
- `services/api/app/ai/{tools.py, verifier.py, llmops_models.py, llmops_service.py, conversational_service.py}`
- `apps/web/src/components/analytics/`, `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/api/client.ts`

Áp dụng skills: `retail-analytics-engineering`, `retail-api-development`, `retail-frontend-design`, `retail-quality-assurance`, `ponytail`.

---

## 4. Đặc tả Triển khai Chi tiết

### Bước 4.1 — Migration `20261216_0047` & Model `BusinessHealthSnapshot`
1. Tạo `services/api/migrations/versions/20261216_0047_business_health_snapshots.py` (kế thừa từ `20261215_0046`):
   - Tạo bảng `business_health_snapshots`:
     - `id`, `public_id` (unique), `source_namespace`, `location_id` (FK `org_locations.id`, `NULL` nghĩa là Toàn chuỗi), `scope_key` (`'CHAIN'` hoặc `loc.public_id`), `as_of_date` (DATE), `window_days` (INT: `7`, `30`, `90`), `formula_version` (VARCHAR 32), `overall_score` (`NUMERIC(5,2)` `CHECK 0..100`), `health_grade` (`EXCELLENT`, `GOOD`, `WATCH`, `CRITICAL`), `pillars_json` (TEXT), `red_flags_count` (INT), `snapshot_id` (VARCHAR 128), `computed_at` (TIMESTAMPTZ).
     - `UniqueConstraint("source_namespace", "scope_key", "as_of_date", "window_days")`.
   - Kiểm tra `ai_request_traces` constraint cho cột `surface` và mở rộng hợp lệ thêm `'REPORT_TREND_AI'`, `'BUSINESS_HEALTH_AI'`, `'CONTEXTUAL_PAGE_AI'` (nếu bảng có `CheckConstraint`).
   - Hỗ trợ `downgrade()` sạch sẽ và nâng `EXPECTED_ALEMBIC_HEAD = "20261216_0047"`.

### Bước 4.2 — Động cơ Chấm Điểm 6 Trụ Cột (`services/api/app/modules/health/`)
Tạo module hoàn chỉnh:
1. `scoring.py` — Thuật toán chấm điểm thuần túy, kiểm thử đơn vị 100%, chuẩn `formula_version = "health-v1.0"`:
   - **Trụ cột 1 — Doanh thu & Đà tăng trưởng (`revenue_growth`, trọng số `20%`):**
     - Chỉ số con: tăng trưởng doanh thu kỳ hiện tại vs kỳ trước (`growth_pct`), độ ổn định doanh thu ngày (`daily_cv`), tiến độ đạt mục tiêu (`target_progress_pct`, tùy chọn — tái chuẩn hóa nếu chưa đặt mục tiêu).
   - **Trụ cột 2 — Lợi nhuận & Biên lãi gộp (`profitability_margin`, trọng số `25%`):**
     - Chỉ số con: biên lợi nhuận gộp (`gross_margin_pct`), biến động biên lãi so kỳ trước (`margin_delta_pp`), tỷ lệ sản phẩm bán lỗ (`loss_sku_ratio`) & biên mỏng (`low_margin_sku_ratio`), độ phủ giá gốc (`cost_coverage_pct`).
   - **Trụ cột 3 — Tồn kho & Cung ứng (`inventory_supply`, trọng số `20%`):**
     - Chỉ số con: tỷ lệ hết hàng (`out_of_stock_ratio`), tỷ lệ tồn dưới ngưỡng (`low_stock_ratio`), tỷ lệ hàng bán chậm tồn cao (`slow_moving_ratio`).
   - **Trụ cột 4 — Cân bằng Cơ cấu & Rủi ro Tập trung (`portfolio_balance`, trọng số `15%`):**
     - Chỉ số con: tỷ trọng Top 3 sản phẩm, tỷ trọng Top 1 danh mục, và (nếu là Toàn chuỗi có >= 2 chi nhánh) tỷ trọng chi nhánh lớn nhất / HHI.
   - **Trụ cột 5 — Ổn định Vận hành & Trả hàng (`operational_stability`, trọng số `10%`):**
     - Chỉ số con: số cảnh báo mức cao/khẩn cấp mở, số bất thường giảm mạnh 14 ngày gần nhất, tỷ lệ trả hàng (`return_rate_pct`), tỷ lệ chốt sổ chi nhánh đúng hạn.
   - **Trụ cột 6 — Tin cậy Dữ liệu & Triển vọng Dự báo (`data_and_forecast`, trọng số `10%`):**
     - Chỉ số con: điểm chất lượng dữ liệu 4 tiêu chí, chiều hướng dự báo ML 7 ngày tới so trung bình 7 ngày gần nhất, sai số dự báo WAPE.
   - Trả rõ từng trụ cột: `pillar_key`, `label_vi`, `weight_pct`, `score` (`0–100`), `status` (`EXCELLENT/GOOD/WATCH/CRITICAL`), `summary_vi`, `metrics[]` (tên, giá trị thực, ngưỡng chuẩn), `formula_note_vi`, `data_availability` (`FULL/PARTIAL/LIMITED`).
   - Tự động sinh danh sách `red_flags[]` (có `severity`, `pillar_key`, `title_vi`, `evidence_vi`, `action_href`) và `strengths[]`.
2. `service.py`:
   - `get_business_health_overview(session, settings, current_user, *, window_days=30, start_date=None, end_date=None, location_id=None)`:
     - Ép `UserLocationScope` + `assert_location_id_permitted`.
     - Khi `ALL_LOCATIONS` và `location_id is None`: tính điểm Toàn chuỗi **VÀ** tính `branch_scorecard[]` (điểm tổng + 6 điểm trụ cột + điểm yếu nhất của từng chi nhánh đang hoạt động) để Admin nhìn rõ chi nhánh nào khỏe/yếu ở trụ cột nào!
     - Lưu/cập nhật idempotent vào `business_health_snapshots` theo ngày hiện hành và trả kèm chuỗi lịch sử điểm sức khỏe gần nhất.
   - `generate_business_health_ai_diagnosis(...)`:
     - Chạy `get_business_health_overview` → nạp toàn bộ điểm tổng, 6 trụ cột, `branch_scorecard`, `red_flags`, `strengths`, top mặt hàng biên mỏng/bán lỗ vào `EvidenceLedger` → kiểm tra SHA-256 cache + LLMOps quota → gọi Gemini qua `9router :20128` → hậu kiểm qua `verifier.py(has_profit_evidence=True)` → ghi trace `surface="BUSINESS_HEALTH_AI"`.
     - Trả `BusinessHealthAiDiagnosisResponse`: `executive_diagnosis_vi`, `root_causes[]`, `branch_comparison_notes[]`, `action_plan_7d[]`, `action_plan_30d[]`, `verification_status`, `citations[]`, `disclaimer`, `cached`, `generated_at`.
3. `router.py`:
   - Đăng ký `health_router` (`/api/v1/health-analytics/overview`, `/api/v1/health-analytics/ai-diagnosis`) trong `main.py` và mở allowlist trong `apps/web/src/lib/auth/bff.ts`.

### Bước 4.3 — Mở rộng AI Tools cho Trợ lý Hội thoại (`/assistant`)
- Cập nhật `services/api/app/ai/tools.py` & `conversational_schemas.py`:
  1. Thêm tool **`query_profitability_overview`** (yêu cầu `analytics:view` + `finance:view_cost`, tôn trọng `UserLocationScope`): trả doanh thu, giá vốn, lợi nhuận gộp, biên lãi %, top SKU lãi cao & biên mỏng/bán lỗ.
  2. Thêm tool **`analyze_business_health`** (yêu cầu `analytics:view`, tôn trọng `UserLocationScope`): trả điểm sức khỏe 0–100, 6 trụ cột, `branch_scorecard` và `red_flags`.
- Cập nhật `conversational_service.py`: khi turn gọi một trong 2 tool trên, bật `has_profit_evidence=True` cho `verifier.py` để `/assistant` trả lời mượt các câu hỏi như *"Sức khỏe doanh nghiệp tháng này thế nào?"*, *"Chi nhánh nào có biên lợi nhuận tốt nhất?"*.

### Bước 4.4 — Giao diện Sức Khỏe Doanh Nghiệp (Next.js + Recharts)
1. Tạo `apps/web/src/types/health.ts` + client API trong `apps/web/src/lib/api/client.ts`.
2. Tạo `apps/web/src/components/health/business-health-summary-card.tsx`:
   - Thẻ tóm tắt tinh gọn (sẽ đặt nổi bật trên `/dashboard` ở GĐ 7): vòng tròn/badge điểm `0–100`, xếp hạng màu semantic, 6 thanh điểm trụ cột, số Red Flags, 2 nút `Xem 6 trụ cột` (`/analytics?tab=health`) và `AI chẩn đoán sức khỏe`.
3. Tạo `apps/web/src/components/health/business-health-workspace.tsx` và tích hợp làm tab nổi bật **`Sức khỏe doanh nghiệp`** trên `/analytics?tab=health`:
   - Thanh chọn phạm vi (`Toàn chuỗi` ↔ `Từng chi nhánh` theo quyền) + chọn cửa sổ phân tích (`7 ngày`, `30 ngày`, `90 ngày`).
   - Vùng trên (2 cột):
     - Trái: Thẻ điểm tổng thể `0–100` + **Biểu đồ Radar 6 trụ cột (`Recharts RadarChart`)** có tooltip rõ ràng & bảng số liệu thay thế trợ năng.
     - Phải: **Danh sách Rủi ro ưu tiên (`Red Flags`) & Điểm mạnh (`Strengths`)** có nút hành động trực tiếp đi tới trang xử lý.
   - Vùng giữa: **Lưới 6 Thẻ Trụ Cột Chi Tiết** (hiển thị trọng số %, các chỉ số gốc, thanh trạng thái và `<details>` công thức tính minh bạch).
   - Vùng **Bảng Chấm điểm Sức khỏe Các Chi nhánh (Branch Health Scorecard)** (chỉ hiển thị khi xem Toàn chuỗi): bảng so sánh điểm tổng và 6 trụ cột của từng chi nhánh, bấm vào chi nhánh để lọc ngay!
   - Vùng dưới: **Khung AI Chẩn đoán Sức khỏe Doanh nghiệp** — nút `Chạy chẩn đoán bằng AI` (chỉ hiển thị khi có quyền `assistant:use`), kết quả có cấu trúc (Chẩn đoán tổng thể · 3 nguyên nhân gốc · So sánh chi nhánh · Kế hoạch 7 ngày & 30 ngày) kèm badge `VERIFIED_GROUNDED` và trích dẫn `[C1]`.

---

## 5. Cổng Kiểm Chứng Bắt Buộc (Gate 5)

1. Viết và chạy `services/api/tests/test_business_health_engine_v5.py`:
   - Kiểm migration `0047` `upgrade -> downgrade -> upgrade`.
   - Unit test `scoring.py` trên dữ liệu khỏe (`>= 85`), dữ liệu trung bình, dữ liệu suy giảm nặng/bán lỗ (`< 50`), và dữ liệu thiếu mục tiêu/thiếu giá vốn (không chia cho 0, tái chuẩn hóa trọng số chuẩn).
   - Integration test `GET /api/v1/health-analytics/overview` cho `admin` (có `branch_scorecard` đủ chi nhánh) và `branch_manager` (chỉ có chi nhánh mình, `403` chi nhánh khác).
   - Test `POST /api/v1/health-analytics/ai-diagnosis` & AI tools `analyze_business_health`, `query_profitability_overview` đạt `VERIFIED_GROUNDED`, `0` LLM thụ động khi chỉ gọi `GET /overview`.
2. Chạy `alembic upgrade head` trên canonical DB; chạy trọn bộ Backend `pytest` (`0` fail, `0` skip).
3. Chạy `apps/web`: `npm.cmd run test:unit`, `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build`.
4. Kiểm thử live `POST /api/v1/health-analytics/ai-diagnosis` qua `9router :20128` xác nhận `VERIFIED_GROUNDED` và bảo toàn nguyên trạng PID `9router`.
5. Ghi handover tại `docs/orchestration/handovers/V5-P5.md`.

---

## 6. Định dạng Báo cáo Kết thúc

Báo cáo đủ 6 mục chuẩn `AGENTS.md` §10, kèm ảnh/số liệu điểm sức khỏe 6 trụ cột thực tế của chuỗi và từng chi nhánh trên dữ liệu hiện hành.
