# Tiến độ thực thi — ASSISTANT-35: Gemini hội thoại, truy vấn và dẫn chứng

- **Mã tác vụ:** `ASSISTANT-35` (Thứ tự `20/45` — mở đầu Đợt E: Conversational AI, RAG & Agents)
- **Phụ thuộc:** `03 METRIC-41` (Tầng chỉ số dùng chung), `12 ANALYTICS-32` (Phân tích chuyên sâu và drill-down)
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0`–`M6` hoàn tất; chưa `USER_APPROVED`, chưa `git commit` / `git push`)

---

## M0 — Khảo sát baseline, kiểm chứng phụ thuộc & ranh giới bảo vệ (Hoàn tất)

### 1. Kiểm chứng phụ thuộc bắt buộc & nguồn dữ liệu liên quan
- **`03 METRIC-41`:** Đã kiểm chứng `services/api/app/modules/metrics/{registry,schemas,service,router}.py` (`registry_version = "1.0.0"`, `execute_metric_query`, `MetricReference`, thực thi `ORG-45` `UserLocationScope`).
- **`12 ANALYTICS-32`:** Đã kiểm chứng `services/api/app/modules/analytics/{deep_schemas,deep_service,reports_schemas,reports_service,router}.py` (`query_deep_analytics`, Pareto `abc-xyz-v1.0`, cầu nối số học Giá–Lượng, `build_report_preview` 8 loại báo cáo có `snapshot_token` và phân quyền báo cáo).
- **Nguồn bổ trợ đã sẵn sàng:** `FORECAST-33A/33B` + `MODEL-48` (`ScopedForecastRepository`), `QUALITY-42` (`get_quality_overview`), `ORG-45` (`UserLocationScope`, ánh xạ kênh–cửa hàng).
- **Trạng thái AI hiện hành:**
  - `GET /api/v1/ai/status` và `POST /api/v1/ai/insights` đang hoạt động (giữ nguyên tương thích ngược 100% cho `reports-view.tsx`, `decisions-view.tsx` và `tests/ai/test_ai_insights.py`).
  - Local OpenAI-compatible gateway (`GEMINI_BASE_URL` trong `.env.auth.local`) đang sẵn sàng (`READY_WITH_API_KEY`, `can_generate = true`).

### 2. Ranh giới bảo vệ dữ liệu chuẩn
- Bảo toàn tuyệt đối CSDL chuẩn `retail_decision_ai` (`student_retail_v2_1` `41.136` đơn, tài khoản `admin`), con trỏ `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.
- Kiểm thử PostgreSQL dùng schema tạm `test_*` trên `retail_decision_ai_test` và xóa sạch khi kết thúc.

---

## M1 — Thiết kế miền nghiệp vụ, lược đồ `20261125_0020`, công cụ đọc & bộ hậu kiểm số học (Hoàn tất)

### 1. Lược đồ PostgreSQL (`20261125_0020_create_assistant_conversation_tables.py`, `down_revision = "20261125_0019"`)
1. `ai_retention_policies`: Cấu hình thời hạn lưu trữ hội thoại theo `source_namespace` (`retention_days` `1..365` mặc định `90`, `max_messages_per_conversation` `10..200` mặc định `60`, `auto_purge_expired`).
2. `ai_conversations`: Lưu cuộc trò chuyện theo chủ sở hữu nghiêm ngặt (`owner_user_id` — cô lập từng cá nhân, không người dùng nào đọc chéo hội thoại của người khác), `origin_surface` (`assistant | dashboard | analytics | reports | forecasting | quality`), `origin_widget_id`, `scope_json`, `scope_summary_text` (tóm tắt phạm vi lũy kế cho câu hỏi nối tiếp), `pinned_snapshot_id`, `expires_at`, `message_count`, `last_message_at`.
3. `ai_conversation_messages`: Lưu từng lượt hỏi–đáp (`user | assistant`) kèm `outcome_status` (`ANSWERED | ABSTAINED`), `verification_status` (`VERIFIED_GROUNDED | PARTIAL_UNVERIFIED | NUMERIC_MISMATCH_BLOCKED | ABSTAINED_INSUFFICIENT_EVIDENCE`), `tool_calls_json`, `citations_json`, `numeric_verification_json`, `chart_draft_json`, `report_draft_json`, `follow_up_suggestions_json`.

### 2. Danh mục 5 công cụ đọc được phép (`Allowlisted Read Tools` — không SQL thô / không thực thi mã)
- Mỗi công cụ có Pydantic input model `extra="forbid"` + JSON Schema công khai (`GET /api/v1/ai/tools`), kiểm tra quyền RBAC và phạm vi chi nhánh `ORG-45` ở **từng lần gọi**, và giới hạn ngân sách `MAX_TOOL_CALLS_PER_TURN = 3`, `MAX_LLM_ROUNDS_PER_TURN = 2`:
  1. `query_semantic_metrics` (`analytics:view` + `ORG-45` scope): Truy vấn chỉ số chuẩn `METRIC-41` theo mức gộp ngày/tuần/tháng/năm và so kỳ.
  2. `query_deep_analytics_breakdown` (`analytics:view` + `ORG-45` scope): Top sản phẩm, tỷ trọng danh mục, hiệu suất chi nhánh (`org:view`), cầu nối biến động Giá–Lượng (`ARITHMETIC_ACCOUNTING_BRIDGE`).
  3. `preview_business_report` (kiểm tra `ensure_user_can_access_report` + `ORG-45` scope + chuẩn hóa tập bộ lọc hợp lệ từng loại báo cáo): Xem trước 8 loại báo cáo chuẩn và sinh `AssistantReportDraft` có kiểm soát.
  4. `query_scoped_forecast` (`forecasting:view` + `ORG-45` scope): Tra cứu dự báo `7/14/30` ngày và sai số `WAPE` (chặn `SOURCE_MISMATCH`, không dùng `100 - WAPE`).
  5. `query_data_quality_and_source_trust` (`data_quality:view` + `ALL_LOCATIONS`, kèm độ tin cậy ánh xạ kênh–cửa hàng `F8-10`): Điểm chất lượng 4 chiều, độ mới dữ liệu, hợp đồng dữ liệu và tỷ lệ ánh xạ nguồn.

### 3. Bộ hậu kiểm số học, dẫn chứng & từ chối kết luận (`Numeric & Evidence Verifier`)
- Không coi `validate_provider_answer` (kiểm tra chuỗi không rỗng/độ dài) là xác minh đầy đủ.
- Xây dựng `EvidenceLedger` từ đầu ra công cụ Python: đối chiếu mọi số tiền, phần trăm và số lượng trích xuất từ câu trả lời của mô hình với sổ dẫn chứng; nếu xuất hiện con số lệch nguồn -> chặn ngay với `NUMERIC_MISMATCH_BLOCKED` (không phát tán số bịa, vẫn đính kèm bảng dẫn chứng chuẩn từ hệ thống).
- Khi câu hỏi yêu cầu thực thi SQL/mã lệnh, trích xuất giao dịch thô/thông tin cá nhân/khóa bí mật, vượt quyền chi nhánh/vai trò hoặc hỏi miền dữ liệu chưa có (`giá vốn`, `lợi nhuận ròng`, `thời gian giao hàng nhà cung cấp`, `thông tin cá nhân khách hàng`), hệ thống chủ động từ chối kết luận (`ABSTAINED_INSUFFICIENT_EVIDENCE`) mà không gọi LLM.
- Khi mạng/nhà cung cấp lỗi hoặc quá hạn chờ -> trả lỗi trung thực (`502` / `504` / `503` / `429`), tuyệt đối không tự bịa câu trả lời thay thế.

---

## M2 — Triển khai Backend PostgreSQL `20261125_0020`, công cụ đọc chỉ định & bộ hậu kiểm số học (Hoàn tất)

- Đã triển khai `20261125_0020_create_assistant_conversation_tables.py`, `app/ai/{models,conversational_schemas,verifier,tools,conversational_service,router}.py`, quyền `assistant:manage`, tích hợp `assistant_workspace` (`D19`) trong `dashboard_service.py` (13 khối thật, không lưu token/secret vào snapshot), và bộ kiểm thử `tests/ai/test_assistant_35_conversational_bi.py`.

---

## M3 & M4 — Giao diện `/assistant` đa lượt, bản nháp biểu đồ/báo cáo kiểm soát & tích hợp Tổng quan `D19` (Hoàn tất)

- Đã nâng cấp `/assistant` (`assistant-view.tsx`, `assistant-draft-cards.tsx`, `assistant-helpers.ts`) thành không gian hội thoại đa lượt cô lập theo chủ sở hữu, có hộp thoại danh mục 5 công cụ đọc & chính sách lưu trữ (`Escape` trả tiêu điểm), hiển thị dẫn chứng `[C1]..[Cn]`, trình kiểm tra nguồn/bộ lọc/kết quả hậu kiểm số học, bản nháp biểu đồ Recharts và bản nháp báo cáo lưu 1 chạm thành mẫu báo cáo (`POST /api/v1/reports/templates`).
- Đã tích hợp khối `D19` (`AssistantOverviewCard`) và nút **Hỏi trợ lý** trên `/dashboard` cùng liên kết **Hỏi nối tiếp & tạo bản nháp** trên `/reports` giữ nguyên bộ lọc và `snapshot_id` (không tự động gọi LLM khi tải/làm mới trang).

---

## M5 — Kiểm thử toàn diện & Kiểm tra trực quan trên trình duyệt thật (Hoàn tất)

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`) sau lần sửa mã cuối cùng:** **PASS (`exit 0`)**
  - Backend `pytest`: **`292/292` PASSED** (`0` failed, `0` skipped)
  - Web unit (`node --test`): **`76/76` PASSED** (`0` failed, `0` skipped)
  - ESLint: **`0` errors, `0` warnings**
  - TypeScript (`tsc --noEmit`): **`0` errors**
  - Next.js 16.4.6 production build: **`24/24` routes**
- **Real-Browser Chrome Playwright E2E + Live Gemini Gateway QA (`docs/orchestration/evidence/assistant_35/browser_qa_summary.json`):** **`13/13` checks PASSED** (`3` lượt gọi Gemini live thật qua gateway cục bộ, `11` ảnh chụp màn hình đã kiểm tra trực quan: `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `720×450` zoom 200%, `0px` tràn ngang, `0` thuật ngữ cấm, `0` lỗi console/page/HTTP 5xx ngoài kịch bản kiểm thử âm).

---

## M6 — Nâng cấp CSDL chuẩn, Khởi chạy Canonical Runtime & Bàn giao (Hoàn tất)

- Đã nâng cấp `retail_decision_ai` lên `20261125_0020`, xác nhận `41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, `0` schema tạm `test_*` còn sót, `168` paths / `190` operations trên OpenAPI, giữ nguyên `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.
- Khởi chạy lại canonical Web `http://127.0.0.1:3000` và FastAPI `http://127.0.0.1:8000` (`200 OK`) và hoàn thiện hồ sơ bàn giao `READY_FOR_REVIEW`.
