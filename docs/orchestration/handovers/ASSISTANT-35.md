# Bàn giao `ASSISTANT-35` — Gemini hội thoại, truy vấn và dẫn chứng

- **Bước kế hoạch v4:** `20/45` (`Đợt E — Conversational AI, RAG & Agents` — mở đầu Đợt E)
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit` / `git push`)*
- **Ngày hoàn tất:** `2026-11-25`
- **Phụ thuộc đã kiểm chứng:** `03 METRIC-41` (Tầng chỉ số dùng chung và so kỳ có định nghĩa), `12 ANALYTICS-32` (Phân tích chuyên sâu và drill-down)
- **Danh mục tính năng đáp ứng (`PROMPT_BACKLOG_V4.json`):** `F8-10`, `F21-01`, `F21-02`, `F21-03`, `F21-04`, `F21-05`, `F21-06`, `F21-07`, `F27-07` + tích hợp khối `D19` (`Trợ lý phân tích & dẫn chứng`) trên `/dashboard` và liên kết chuyển ngữ cảnh từ `/dashboard`, `/reports`

---

## 1. Tóm tắt kiến trúc & kết quả thực tế

1. **Lưu trữ hội thoại & tin nhắn cô lập nghiêm ngặt theo chủ sở hữu + Quản trị thời hạn lưu trữ (`F21-01`, `F21-02`, `F21-06`):**
   - Triển khai migration PostgreSQL `20261125_0020` (`down_revision = "20261125_0019"`) tạo 3 bảng `ai_retention_policies`, `ai_conversations` (`aconv_...`) và `ai_conversation_messages` (`amsg_...`) đồng bộ khởi tạo chính sách bằng `pg_advisory_xact_lock`.
   - Mọi thao tác liệt kê, đọc chi tiết, gửi câu hỏi nối tiếp và xóa hội thoại đều lọc bắt buộc theo `owner_user_id == current_user.id` và `source_namespace`: không người dùng nào (kể cả quản trị viên trên giao diện hội thoại) đọc chéo lịch sử hỏi–đáp riêng của tài khoản khác.
   - Chính sách lưu trữ (`GET|PUT /api/v1/ai/retention-policy`, quyền `assistant:manage` yêu cầu `admin`/`manager` phạm vi `ALL_LOCATIONS`) quản lý `retention_days` (`1..365`, mặc định `90`), `max_messages_per_conversation` (`10..200`, mặc định `60`, chặn `409 AI_CONVERSATION_LIMIT_REACHED` khi vượt trần) và tự động dọn sạch các cuộc trò chuyện quá hạn (`expires_at <= now`).
   - Mỗi cuộc trò chuyện duy trì trạng thái phạm vi lũy kế (`scope_json`), tóm tắt ngữ cảnh tiếng Việt (`scope_summary_text`), bề mặt xuất phát (`origin_surface`, `origin_widget_id`) và mã phiên dữ liệu ghim (`pinned_snapshot_id`) để câu hỏi nối tiếp tự động kế thừa hoặc điều chỉnh tự nhiên (`theo tuần/tháng/năm`, `so với kỳ liền trước/cùng kỳ năm trước`, `7/14/30 ngày`).

2. **5 công cụ đọc được phép có JSON Schema chặt chẽ, Kiểm quyền RBAC/`ORG-45` từng bước & Ngân sách gọi công cụ (`F8-10`, `F21-03`, `F21-07`):**
   - Mở `GET /api/v1/ai/tools` công bố danh mục 5 công cụ chỉ đọc có lược đồ Pydantic `ConfigDict(extra="forbid")` (`additionalProperties: false`), khẳng định tường minh `raw_sql_execution_allowed = false` và `code_execution_allowed = false`:
     1. `query_semantic_metrics` (`analytics:view` + `ORG-45`): Tra cứu `gross_revenue`, `distinct_orders`, `units_sold`, `average_order_value` theo mức gộp và đối chiếu kỳ từ `METRIC-41`.
     2. `query_deep_analytics_breakdown` (`analytics:view` + `ORG-45`): Phân tích Pareto `abc-xyz-v1.0`, tỷ trọng ngành hàng, hiệu suất cửa hàng (`org:view`) và cầu nối số học Giá – Lượng (`ANALYTICS-32`).
     3. `preview_business_report` (`ensure_user_can_access_report` + `ORG-45`): Xem trước 8 loại báo cáo kinh doanh chuẩn hóa tập bộ lọc hợp lệ theo từng mẫu báo cáo (`REPORT-46`).
     4. `query_scoped_forecast` (`forecasting:view` + `ORG-45`): Đọc dự báo `7/14/30` ngày và tỷ lệ sai số thực nghiệm `WAPE` (chặn `SOURCE_MISMATCH`, tuyệt đối không lấy `100 - WAPE` làm độ chính xác).
     5. `query_data_quality_and_source_trust` (`data_quality:view` + `ALL_LOCATIONS`): Đọc điểm chất lượng 4 tiêu chí, SLA độ mới, hợp đồng dữ liệu (`QUALITY-42`) cùng tỷ lệ kênh bán đã xác minh ánh xạ chi nhánh & số mẫu ghép cột đã duyệt (`F8-10`).
   - `AllowlistedToolExecutor` thực thi kiểm tra quyền vai trò và phạm vi chi nhánh `ORG-45` ở **mọi lượt và mọi lần gọi công cụ**, áp trần ngân sách cứng `MAX_TOOL_CALLS_PER_TURN = 3` (`MAX_LLM_ROUNDS_PER_TURN = 2`), ghi kiểm toán từng bước (`SUCCEEDED | ACCESS_DENIED | VALIDATION_FAILED | TOOL_NOT_ALLOWLISTED | BUDGET_EXCEEDED | SOURCE_MISMATCH | EMPTY_DATA`), và không bao giờ gửi mã đơn thô (`order_id`), thông tin cá nhân (PII), đường dẫn tệp nội bộ hay khóa bí mật sang nhà cung cấp mô hình.

3. **Bộ hậu kiểm số học & dẫn chứng độc lập + Từ chối kết luận có căn cứ & Fail-Closed khi lỗi mạng (`F21-04`, `F27-07`):**
   - Tách bạch rõ `validate_provider_answer` (chỉ kiểm độ dài chuỗi không rỗng `<= 6.000` ký tự) với bộ hậu kiểm số học sau sinh văn bản `verify_grounded_assistant_output` (`services/api/app/ai/verifier.py`): trích xuất toàn bộ con số tiền tệ, tỷ lệ phần trăm và số lượng đếm từ câu trả lời của mô hình để đối chiếu trực tiếp với `EvidenceLedger` do Python tính toán.
   - Phân loại minh bạch 4 trạng thái xác minh:
     - `VERIFIED_GROUNDED` (*Số liệu khớp nguồn đối chiếu*): Mọi con số định lượng trong câu trả lời khớp trong dung sai làm tròn với sổ dẫn chứng hệ thống và có trích dẫn `[C1]..[Cn]`.
     - `PARTIAL_UNVERIFIED` (*Nhận định văn bản tham khảo*): Câu trả lời định tính không phát biểu số liệu sai lệch nhưng không chứa phép đối chiếu số lượng trực tiếp.
     - `NUMERIC_MISMATCH_BLOCKED` (*Đã chặn con số lệch nguồn*): Khi mô hình tự bịa hoặc tính nhầm con số ngoài sổ dẫn chứng, hệ thống chặn ngay văn bản sai lệch và chỉ hiển thị bảng dẫn chứng chuẩn từ công cụ đọc.
     - `ABSTAINED_INSUFFICIENT_EVIDENCE` (*Từ chối kết luận · Thiếu dữ liệu hoặc ngoài quyền*): Rào chắn tiền kiểm `evaluate_pre_generation_abstain` chặn ngay yêu cầu chạy SQL/mã lệnh, trích xuất giao dịch thô/PII/secret hoặc hỏi các miền chưa tích hợp (`giá vốn COGS`, `biên lợi nhuận ròng`, `thời gian giao hàng nhà cung cấp`, `RFM/khách hàng cá nhân`) mà không gọi tốn token mô hình.
   - Khi dịch vụ mô hình tắt, quá tải hoặc đứt kết nối (`503` / `429` / `502` / `504`), Backend giữ nguyên tắc **fail-closed**, tuyệt đối không tự sinh câu trả lời giả lập thay thế. Giữ tương thích ngược 100% cho `GET /api/v1/ai/status` và `POST /api/v1/ai/insights`.

4. **Không gian `/assistant` đa lượt, Bản nháp biểu đồ/báo cáo kiểm soát & Khối Tổng quan `D19` (`F21-05`):**
   - Nâng cấp `/assistant` tiếng Việt đời thường: danh sách hội thoại cá nhân + tạo mới/xóa, hộp thoại xem 5 công cụ đọc & chỉnh chính sách lưu trữ (`Escape` trả tiêu điểm chuẩn A11y), bộ lọc phạm vi đầy đủ (`Từ ngày`, `Đến ngày`, `Đơn vị/Chi nhánh`, `Danh mục`, `Mức gộp`, `So sánh kỳ`), danh sách thẻ dẫn chứng `[C1]..[Cn]` nối sâu về màn hình gốc, khung kiểm tra nguồn tra cứu & kết quả hậu kiểm số học, **`AssistantChartDraftCard`** (Recharts từ schema điểm kiểm soát) và **`AssistantReportDraftCard`** (xem trước bảng + nút **Lưu thành mẫu báo cáo** gọi `POST /api/v1/reports/templates`).
   - Tích hợp khối **`D19` (`assistant_workspace` — `AssistantOverviewCard`)** và nút **Hỏi trợ lý** trên thanh công cụ `/dashboard`, cùng nút **Hỏi nối tiếp & tạo bản nháp** trên `/reports`: truyền nguyên vẹn bộ lọc đang chọn và `snapshot_id`, chỉ gọi mô hình khi người dùng chủ động bấm gửi (không bao giờ tự gọi AI tốn chi phí mỗi lần mở/làm mới trang), và cắt bỏ khối `assistant_workspace` khỏi bản chụp chia sẻ khi người nhận là `viewer`.

---

## 2. Danh sách tệp đã tạo mới / chỉnh sửa

- **Backend & Database (`services/api`):**
  - `services/api/migrations/versions/20261125_0020_create_assistant_conversation_tables.py` *(mới)*
  - `services/api/migrations/env.py`
  - `services/api/app/ai/models.py` *(mới)*
  - `services/api/app/ai/conversational_schemas.py` *(mới)*
  - `services/api/app/ai/verifier.py` *(mới)*
  - `services/api/app/ai/tools.py` *(mới)*
  - `services/api/app/ai/conversational_service.py` *(mới)*
  - `services/api/app/ai/router.py`
  - `services/api/app/ai/providers/gemini.py`
  - `services/api/app/modules/auth/schemas.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/modules/analytics/dashboard_schemas.py`
  - `services/api/app/modules/analytics/dashboard_service.py`
  - `services/api/tests/ai/test_assistant_35_conversational_bi.py` *(mới)*
  - `services/api/tests/analytics/test_dash_47_unit.py`
  - `services/api/tests/analytics/test_dash_47_postgres.py`
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
- **Frontend Web App (`apps/web`):**
  - `apps/web/src/components/assistant/assistant-draft-cards.tsx` *(mới)*
  - `apps/web/src/components/dashboard/assistant-overview-card.tsx` *(mới)*
  - `apps/web/src/types/ai.ts`
  - `apps/web/src/types/dashboard-builder.ts`
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/assistant/assistant-helpers.ts`
  - `apps/web/src/components/assistant/assistant-view.tsx`
  - `apps/web/src/app/assistant/page.tsx`
  - `apps/web/src/components/dashboard/dashboard-helpers.ts`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx`
  - `apps/web/src/app/dashboard/page.tsx`
  - `apps/web/src/components/reports/reports-view.tsx`
  - `apps/web/tests/unit/assistant-helpers.test.mjs`
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/dashboard-helpers.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`
- **Hồ sơ kiến trúc, tiến độ & bằng chứng:**
  - `docs/AI_ASSISTANT.md`
  - `docs/DECISIONS.md` (`ADR-030`)
  - `docs/orchestration/progress/ASSISTANT-35.md`
  - `docs/orchestration/handovers/ASSISTANT-35.md`
  - `docs/orchestration/evidence/ASSISTANT-35_RESULTS.json`
  - `docs/orchestration/evidence/assistant_35/` (`11` ảnh chụp màn hình + `browser_qa_summary.json`)
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kết quả kiểm chứng sau lần sửa cuối cùng

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **PASS (`exit 0`)**
  - Backend `pytest`: **`292/292` PASSED** (`0` failed, `0` skipped)
  - Web unit (`node --test`): **`76/76` PASSED** (`0` failed, `0` skipped)
  - ESLint: **`0` errors, `0` warnings**
  - TypeScript (`tsc --noEmit`): **`0` errors**
  - Next.js 16.4.6 production build: **`24/24` routes**
- **Real-Browser Chrome Playwright E2E + Live Gemini Gateway QA (`docs/orchestration/evidence/assistant_35/browser_qa_summary.json`):** **`13/13` checks PASSED** (`3` lượt Gemini live `200 OK`)
  - Xác minh gửi câu hỏi trực tiếp từ khối `D19` trên `/dashboard` nhận câu trả lời khớp nguồn `VERIFIED_GROUNDED` kèm `[C1]..[C4]`, chuyển sang `/assistant` giữ nguyên cuộc trò chuyện & `snapshot_id`, mở hộp thoại 5 công cụ đọc & chính sách lưu trữ (`Escape` trả tiêu điểm `focusReturned=true`), hỏi nối tiếp sinh đồng thời biểu đồ Recharts kiểm soát + bản nháp báo cáo hiệu quả sản phẩm và lưu thành mẫu báo cáo (`Đã lưu mẫu báo cáo`), từ chối kết luận an toàn khi yêu cầu chạy `SELECT * FROM sales_orders` & `COGS`, chuyển ngữ cảnh từ `/reports` -> `/assistant`, cô lập chủ sở hữu + chi nhánh `ORG-45` của `qa_q1_analyst` (`adminConvsLeaked=0`, chéo chi nhánh trả `403`, câu trả lời live đúng doanh thu Quận 1 `346.110.000 ₫`), ẩn `D19` & chặn `403` với `viewer`, `0px` tràn ngang qua `1920/1440/1280/768/375/720(200%)`, `0` lỗi console/page/HTTP 5xx ngoài kịch bản kiểm thử âm.
- **Canonical Runtime & Bảo toàn dữ liệu gốc:**
  - PostgreSQL `retail_decision_ai` nâng cấp sạch lên `20261125_0020`; giữ nguyên `41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, `0` cuộc trò chuyện rác trên CSDL chuẩn, `0` schema `test_*` còn sót trên `retail_decision_ai_test`, nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.
  - Canonical FastAPI `http://127.0.0.1:8000/health` (`200 OK`, OpenAPI `168` paths / `190` operations) và Web `http://127.0.0.1:3000/login` (`200 OK`) đang chạy ổn định.

---

## 4. Giới hạn hiện tại & Bước tiếp theo được mở khóa

- **Giới hạn hiện tại (chưa triển khai trong `ASSISTANT-35`, thuộc các bước sau của Đợt E):**
  - Quản lý phiên bản prompt có đối chứng, bộ dữ liệu đánh giá (eval dataset) định kỳ, theo dõi token/chi phí thực tế theo nhà cung cấp và chính sách quota/cache thuộc **`21 LLMOPS-60`**.
  - Truy xuất tài liệu tri thức nội bộ có phân quyền & trích dẫn đoạn văn (`RAG`) thuộc **`22 KNOWLEDGE-51`**.
  - Tác nhân sản phẩm (`Product Agent`) đề xuất quy trình hành động nhiều bước có phê duyệt & hủy thuộc **`23 AGENT-61`**.
- **Bước tiếp theo được đề xuất:** Thực thi **Prompt 21 — `LLMOPS-60`: Đánh giá AI, prompt versions và chi phí** (`docs/orchestration/prompts/v4/21-LLMOPS-60-ai-evaluation-usage.md`).
