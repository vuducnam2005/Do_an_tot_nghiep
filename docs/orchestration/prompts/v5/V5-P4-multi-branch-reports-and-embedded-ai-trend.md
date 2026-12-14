# V5-P4 — Báo Cáo Tổng Hợp Đa Chi Nhánh & Nhúng AI Phân Tích Xu Hướng Trực Tiếp

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Trực tiếp triển khai trọn gói **Giai đoạn 4** của [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md): bổ sung bộ báo cáo **Tổng hợp Đa Chi nhánh (`multi_branch_consolidated`)** và **Lợi nhuận Sản phẩm theo Chi nhánh (`branch_profitability`)**, nâng cấp xuất Excel `.xlsx` đa sheet, **mở khóa có kiểm chứng từ khóa giá vốn/lợi nhuận gộp trong `verifier.py`**, và **nhúng trực tiếp Bảng AI Phân tích Xu hướng (`EmbeddedReportAiPanel`) ngay trong `/reports`** kèm tùy chọn đính kèm vào bản in PDF.

---

## 1. Mục tiêu & Ngữ cảnh

- **Workspace:** `D:\luufilecode\DoAnTotNghiep`.
- **Đầu vào bắt buộc:** Đọc `docs/orchestration/handovers/V5-P3.md` (xác nhận `V5-P1..P3` đã `PASS`).
- **Yêu cầu cốt lõi của người dùng:**
  - *“Sẽ có phần tổng hợp báo cáo từ các chi nhánh cửa hàng và nhúng AI trực tiếp vào đây để phân tích xu hướng.”*
- **Thành quả cuối GĐ 4:**
  1. Hai báo cáo chuẩn mới trên `/api/v1/reports/*`: `multi_branch_consolidated` (tổng hợp mọi chi nhánh gồm Doanh thu, Giá vốn, Lợi nhuận gộp, Biên lãi %, Đơn hàng, AOV, Tỷ trọng %, Tăng trưởng so kỳ trước, Trạng thái chốt sổ, Xếp hạng) và `branch_profitability` (giá gốc, giá bán, lãi gộp, biên lãi, nhóm biên theo sản phẩm & chi nhánh).
  2. Xuất Excel `.xlsx` nhiều sheet (`Tong_Hop_Chuoi`, `Chi_Tiet_Chi_Nhanh`, `Xu_Huong_Theo_Ky`) và CSV an toàn công thức.
  3. Endpoint `POST /api/v1/ai/report-trend-analysis` grounded đầy đủ vào `EvidenceLedger` (toàn bộ bảng chi nhánh + chuỗi thời gian xu hướng tối đa 30 mốc + biến động kỳ trước + biên lợi nhuận) và đi qua hậu kiểm `verifier.py` đạt `VERIFIED_GROUNDED`.
  4. Khối **`EmbeddedReportAiPanel`** nhúng trực tiếp ngay trong `/reports` với 4 nút phân tích xu hướng 1 chạm, hỏi nối tiếp, tự động đánh dấu cũ khi đổi bộ lọc, và tích chọn đính kèm nhận định AI vào bản in / lưu PDF A4 landscape.

---

## 2. Ràng buộc bất biến

1. Đọc `AGENTS.md` và `DESIGN.md`. **TUYỆT ĐỐI KHÔNG tắt/restart `9router :20128`.**
2. **0 lượt gọi LLM thụ động:** Mở `/reports` hoặc đổi bộ lọc KHÔNG tự động gọi Gemini; AI chỉ chạy khi người dùng chủ động bấm 1 trong 4 chế độ phân tích hoặc gửi câu hỏi.
3. **Cô lập chi nhánh tuyệt đối:** `branch_manager` xem/xuất/nhúng AI trên `/reports` chỉ đọc dữ liệu của đúng chi nhánh mình (`403` khi cố truyền `location_id` chi nhánh khác); `branch_staff` không được truy cập báo cáo lợi nhuận/xuất hàng loạt/AI.
4. **Hậu kiểm số học trung thực:** Khi mở khóa từ khóa `giá vốn` / `biên lợi nhuận` / `lợi nhuận gộp` trong `services/api/app/ai/verifier.py`, **CHỈ mở khóa khi turn hiện tại có chứng cứ lợi nhuận thực sự đăng ký trong `EvidenceLedger`**; tiếp tục giữ rào cản cấm bịa *lợi nhuận ròng sau thuế* hoặc *chi phí vận hành ngoài sổ*!
5. Bảo toàn nguyên vẹn snapshot pinning (`409 REPORT_SNAPSHOT_CHANGED`) và chống CSV Formula Injection (`sanitize_csv_cell`).

---

## 3. Tài liệu & Mã nguồn cần đọc trước khi sửa

- `AGENTS.md`, `DESIGN.md`, `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md` (GĐ 4), `docs/orchestration/handovers/V5-P3.md`.
- `services/api/app/modules/analytics/{reports_schemas.py, reports_service.py, reports_router.py, xlsx_writer.py}`
- `services/api/app/ai/{router.py, service.py, schemas.py, context_builder.py, verifier.py, llmops_service.py}`
- `apps/web/src/components/reports/{reports-view.tsx, report-preview-panels.tsx, report-helpers.ts}`
- `apps/web/src/types/reports.ts`, `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/api/client.ts`

Áp dụng skills: `retail-analytics-engineering`, `retail-api-development`, `retail-frontend-design`, `retail-quality-assurance`, `ponytail`.

---

## 4. Đặc tả Triển khai Chi tiết

### Bước 4.1 — Mở rộng Báo cáo Đa Chi nhánh & Excel Nhiều Sheet (Backend)
1. `reports_schemas.py`:
   - Mở rộng `ReportType` bổ sung `"multi_branch_consolidated"` và `"branch_profitability"`.
   - Thêm schema dòng `ReportMultiBranchRow` (`location_id`, `location_code`, `location_name`, `location_type`, `orders_count`, `units_sold`, `revenue`, `cogs`, `gross_profit`, `gross_margin_pct`, `cost_coverage_pct`, `aov`, `revenue_share_pct`, `profit_share_pct`, `revenue_growth_pct`, `profit_growth_pct`, `latest_closing_status`, `rank`) và `ReportBranchProfitabilityRow` (`location_name`, `product_id`, `product_name`, `category`, `avg_cost_price`, `avg_selling_price`, `quantity_sold`, `revenue`, `cogs`, `gross_profit`, `gross_margin_pct`, `margin_band`, `cost_basis_source`).
   - Hỗ trợ bộ lọc `margin_band` cho `branch_profitability`.
2. `reports_service.py`:
   - Quyền RBAC: `multi_branch_consolidated` yêu cầu `analytics:view` + `org:view` (ẩn cột `cogs`/`gross_profit`/`gross_margin_pct` nếu user thiếu `finance:view_cost`); `branch_profitability` yêu cầu `analytics:view` + `finance:view_cost`.
   - Khi `ALL_LOCATIONS` (Admin): tính bảng tổng hợp đầy đủ mọi chi nhánh từ Gold `branch_summary.parquet` / Silver kèm đối chiếu kỳ trước (`previous_period` / `same_period_last_year`) và đọc trạng thái chốt sổ gần nhất từ `branch_daily_closings`. Kiểm tra bất biến `SUM(branches) == summary.total_revenue` (`delta == 0 ₫`).
   - Khi `SCOPED` (`branch_manager`): tự động gom theo chi nhánh duy nhất được phép (kèm bảng phân rã theo tuần/tháng hoặc danh mục để vẫn đầy đủ chiều sâu phân tích mà không lộ chi nhánh khác).
3. `xlsx_writer.py`:
   - Bổ sung hàm `build_multi_sheet_workbook_bytes(sheets: list[WorkbookSheetSpec]) -> bytes` dùng chuẩn OpenXML nhẹ (không cần cài thêm thư viện nặng nếu không cần thiết).
   - Khi xuất Excel cho `multi_branch_consolidated`: xuất đủ 3 sheet: `Tong_Hop_Chuoi`, `Chi_Tiet_Chi_Nhanh`, `Xu_Huong_Theo_Ky`.

### Bước 4.2 — Nâng cấp `verifier.py` & Endpoint `POST /api/v1/ai/report-trend-analysis`
1. `services/api/app/ai/verifier.py`:
   - Tách riêng mẫu `_UNAVAILABLE_DOMAIN_PATTERNS` thành:
     - Nhóm **Luôn chặn nếu hỏi chi phí ngoài sổ**: *lợi nhuận ròng, lãi ròng, chi phí vận hành, chi phí mặt bằng, lương nhân viên, ROAS quảng cáo*.
     - Nhóm **Mở khóa động khi có công cụ/chứng cứ lợi nhuận gộp (`has_profit_evidence=True`)**: *giá vốn, cogs, biên lợi nhuận, tỷ suất lợi nhuận, lợi nhuận gộp*.
   - Bảo đảm toàn bộ các bài `pytest` hiện có kiểm tra hành vi chặn khi không có chứng cứ lợi nhuận vẫn `PASS` 100%!
2. `services/api/app/ai/report_trend_service.py` & `services/api/app/ai/router.py`:
   - Tạo endpoint **`POST /api/v1/ai/report-trend-analysis`** (yêu cầu `assistant:use` + quyền của `report_type` + `UserLocationScope`).
   - Input (`ReportTrendAiRequest`, `extra="forbid"`): `report_type`, `start_date`, `end_date`, `location_id`, `category`, `channel`, `grain`, `compare_mode`, `margin_band`, `analysis_mode: Literal["trend_overview", "branch_comparison", "margin_drivers", "executive_pdf_brief", "custom"]`, `custom_question: str | None`.
   - **Grounding Server-Side đầy đủ:**
     - Truy vấn bảng tổng hợp báo cáo hiện tại (toàn bộ chi nhánh trong phạm vi, tối đa 25 dòng) + chuỗi thời gian xu hướng (tối đa 30 điểm ngày/tuần/tháng) + kỳ so sánh + top 5 mặt hàng đóng góp lợi nhuận cao nhất & top 5 biên mỏng nhất.
     - Nếu không có dữ liệu (`total_rows == 0`) → trả `{ status: "NO_DATA", ... }` ngay lập tức (**0 LLM call**).
     - Nạp toàn bộ số liệu vào `EvidenceLedger` (`[C1]..[Cn]`), kiểm tra SHA-256 response cache (`ai_response_cache`), kiểm LLMOps quota/budget, gọi Gemini qua `9router :20128`, hậu kiểm qua `verifier.py(has_profit_evidence=True)`, ghi trace `surface="REPORT_TREND_AI"`.
   - Output (`ReportTrendAiResponse`): `status`, `headline_vi`, `key_trends: list[str]`, `branch_highlights: list[str]`, `margin_and_risk_notes: list[str]`, `recommended_actions: list[str]`, `verification_status`, `citations`, `disclaimer`, `snapshot_id`, `cached: bool`, `generated_at`.
3. Đăng ký `POST /api/v1/ai/report-trend-analysis` trong `apps/web/src/lib/auth/bff.ts` và thêm client helper trong `apps/web/src/lib/api/client.ts`.

### Bước 4.3 — Nâng cấp Giao diện `/reports` & Nhúng AI Phân Tích Xu Hướng Trực Tiếp
1. Cập nhật `apps/web/src/components/reports/report-helpers.ts`, `report-preview-panels.tsx`, `reports-view.tsx`:
   - Đặt **`Tổng hợp đa chi nhánh`** (`multi_branch_consolidated`) và **`Lợi nhuận theo sản phẩm & chi nhánh`** (`branch_profitability`) ở vị trí ưu tiên trên thanh chọn loại báo cáo (cải thiện bố cục danh sách loại báo cáo dạng wrap/dropdown gọn để sửa luôn lỗi cuộn ngang nhẹ ở `1440px`).
   - Trong preview của `multi_branch_consolidated`: hiển thị **Biểu đồ cột đôi Recharts** so sánh `Doanh thu` (`#2457D6`) và `Lợi nhuận gộp` (`#0F766E`) giữa các chi nhánh ngay phía trên bảng số liệu.
2. Tạo **`apps/web/src/components/reports/embedded-report-ai-panel.tsx`** nhúng trực tiếp ngay trong vùng báo cáo (chỉ hiển thị khi user có `assistant:use`):
   - Thanh tiêu đề hiển thị rõ ngữ cảnh báo cáo đang phân tích (*Loại báo cáo · Chi nhánh/Toàn chuỗi · Khoảng ngày · Số dòng*).
   - **4 nút phân tích xu hướng 1 chạm:**
     1. `Phân tích xu hướng tăng/giảm`
     2. `So sánh hiệu suất chi nhánh` *(tự đổi nhãn thành "Điểm mạnh & điểm yếu chi nhánh" khi user `SCOPED`)*
     3. `Động lực biên lợi nhuận & rủi ro`
     4. `Tạo tóm tắt điều hành cho bản in PDF`
   - Ô đặt câu hỏi tùy chỉnh về báo cáo đang xem.
   - Khi người dùng đổi bộ lọc báo cáo mà chưa phân tích lại → hiện cảnh báo màu vàng nhẹ *"Bộ lọc báo cáo đã thay đổi — bấm phân tích lại để khớp số liệu mới"*.
   - Hiển thị kết quả phân tích chia khối rõ ràng (`Kết luận chính`, `Xu hướng nổi bật`, `Điểm sáng/cảnh báo chi nhánh`, `Biên lợi nhuận & rủi ro`, `Hành động đề xuất`) kèm badge `✓ Số liệu khớp nguồn đối chiếu` (`VERIFIED_GROUNDED`) và trích dẫn `[C1]`.
   - Checkbox **"Đính kèm nhận định xu hướng AI vào bản in / lưu PDF"** → render gọn đẹp vào `PrintableReportDocument` (`@media print` A4 landscape) kèm dấu thời gian, phạm vi lọc và chú thích hỗ trợ quyết định.

---

## 5. Cổng Kiểm Chứng Bắt Buộc (Gate 4)

1. Viết và chạy `services/api/tests/test_multi_branch_reports_and_ai_trend_v5.py`:
   - Đối soát `multi_branch_consolidated` & `branch_profitability` khớp `0 ₫` với Gold/PostgreSQL.
   - Kiểm cô lập chi nhánh cho `branch_manager` (`403` khi truy vấn chi nhánh khác) và ẩn giá vốn/chặn báo cáo lợi nhuận cho `branch_staff`/`viewer`.
   - Kiểm xuất `.xlsx` đa sheet (`zipfile` kiểm tồn tại `xl/worksheets/sheet1.xml`, `sheet2.xml`, `sheet3.xml`) và `.csv` chống công thức `=CMD`.
   - Kiểm `POST /api/v1/ai/report-trend-analysis` (mock provider + offline verifier) đạt `VERIFIED_GROUNDED` cho câu hỏi có chứa giá vốn & biên lợi nhuận, vẫn chặn câu hỏi bịa lợi nhuận ròng, `0` LLM call khi bảng rỗng, và cache hit lần 2.
2. Chạy toàn bộ Backend `pytest` (`0` fail, `0` skip).
3. Chạy `apps/web`: `npm.cmd run test:unit`, `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build`.
4. Kiểm thử AI Live 1 lượt trên `/reports` qua `9router :20128` (bảo toàn nguyên trạng PID `9router`) xác nhận trả lời `VERIFIED_GROUNDED`.
5. Ghi handover tại `docs/orchestration/handovers/V5-P4.md`.

---

## 6. Định dạng Báo cáo Kết thúc

Báo cáo đủ 6 mục chuẩn `AGENTS.md` §10, kèm kết quả kiểm tra xuất `.xlsx` đa sheet và kết quả AI phân tích xu hướng báo cáo.
