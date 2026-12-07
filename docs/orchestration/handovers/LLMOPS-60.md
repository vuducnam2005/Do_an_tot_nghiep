# Bàn Giao Kỹ Thuật — LLMOPS-60: Đánh Giá AI, Phiên Bản Bộ Chỉ Dẫn & Chi Phí

- **Mã tác vụ:** `LLMOPS-60` (Thứ tự `21/45` — Đợt E: Conversational AI, RAG & Agents)
- **Ngày hoàn tất:** `2026-11-25`
- **Trạng thái:** **`READY_FOR_REVIEW`** *(chưa tự gán `USER_APPROVED`, chưa `git commit` / `git push`)*
- **Phụ thuộc đã kiểm chứng:** `20 ASSISTANT-35` (`20261125_0020`, `READY_FOR_REVIEW`)
- **Mục tính năng đáp ứng:** `F21-06`, `F21-08`, `F22-05`, `F25-03`, `F27-05`, `F27-06`, `F27-07`, `F27-08`, `F31-04`
- **Khối Tổng quan kết nối:** `D01` (Huy hiệu trạng thái Trợ lý AI trên Header `AppShell`), `D19` (`AssistantOverviewCard` trên `/dashboard`)

---

## 1. Tóm Tắt Những Gì Đã Triển Khai

1. **Quản lý phiên bản bộ chỉ dẫn (`ai_prompt_versions`) & Lịch sử cấu hình dịch vụ không chứa bí mật (`ai_provider_config_history`):**
   - Khởi tạo bất biến phiên bản chuẩn `v1` cho cả `CONVERSATIONAL_BI` và `INSIGHT_SUMMARY`, lưu `content_sha256` & `change_note`, ràng buộc duy nhất một phiên bản `ACTIVE` mỗi bề mặt bằng partial unique index `uq_ai_prompt_versions_single_active`, hỗ trợ tạo phiên bản mới (`v2, v3, ...`) và kích hoạt / khôi phục nguyên tử (`POST /api/v1/ai/llmops/prompts`, `POST /api/v1/ai/llmops/prompts/{version_id}/activate`).
   - Tự động lưu vết lịch sử cấu hình kết nối dịch vụ không chứa khóa bí mật (`transport_mode`, `model_name`, `timeout_seconds`, `max_output_tokens`, `config_fingerprint` SHA-256 — tuyệt đối không lưu `GEMINI_API_KEY`, DSN hay URL nhạy cảm).
   - Mọi endpoint quản trị `/api/v1/ai/llmops/*` bắt buộc đồng thời quyền `assistant:manage` (`admin`, `manager`) và phạm vi `ALL_LOCATIONS` (`403` cho `viewer`, `analyst` và tài khoản `SCOPED`).
2. **Hạch toán trung thực Đơn vị xử lý / Độ trễ / Biểu giá hiệu lực (`ai_model_pricing_rates`) & Nhật ký đã làm sạch (`ai_request_traces`, `ai_message_feedback`):**
   - Mở rộng `GeminiProvider` (`services/api/app/ai/providers/gemini.py`) trích xuất siêu dữ liệu `usage` thực tế từ cả OpenAI-compatible gateway và Direct SDK.
   - **Không bao giờ đoán token hay chi phí từ `max_output_tokens` hoặc độ dài ký tự:** khi upstream không cung cấp `usage`, hệ thống giữ nguyên `usage_status = "UNKNOWN"`, `input_tokens = null`, `output_tokens = null`, `cost_status = "UNKNOWN_MISSING_USAGE"`, `cost_usd = null`. Chỉ tính `cost_usd` (`Decimal`) khi đồng thời có `usage_status == "REPORTED"` và biểu giá hiệu lực `[effective_from, effective_to)` khớp thời điểm gọi (`409 AI_PRICING_CONFLICT` khi khai báo chồng lấn).
   - Toàn bộ truy vết (`ai_request_traces`) và phản hồi chất lượng từ chủ sở hữu cuộc trò chuyện (`POST /api/v1/ai/messages/{message_id}/feedback`, `404` nếu khác chủ sở hữu) đều được che tự động thư điện tử, số điện thoại, mã đơn thô (`ORD-...`), secret/token, DSN và đường dẫn ổ đĩa.
3. **Chính sách Hạn mức / Ngân sách / Bộ nhớ đệm an toàn (`ai_governance_policies`, `ai_response_cache`) & Bộ kiểm định 12 tình huống tiếng Việt (`ai_eval_runs`, `ai_eval_case_results`):**
   - Thực thi hạn mức lượt hỏi ngày theo người dùng & toàn không gian dữ liệu kèm ngân sách đơn vị xử lý / chi phí ngày (`429 AI_QUOTA_EXCEEDED`).
   - Bộ nhớ đệm băm SHA-256 trên tổ hợp `(source_namespace, surface, owner_user_id, permissions_hash, location_scope_hash + chữ ký ánh xạ kênh bán, prompt_version_id, model_name, snapshot_id, source_fingerprint, active_suite_id, normalized_question, canonical_scope_json, flags/history)` và bị giới hạn bởi `min(cache_ttl_seconds, retention_days)` — không bao giờ vượt quyền, không vượt hạn lưu trữ và không dùng dữ liệu cũ khi xuất bản snapshot mới hoặc đổi phiên bản bộ chỉ dẫn.
   - Bộ `12` tình huống kiểm định tiếng Việt (`retail-vi-eval-v1.0`: 4 đối chiếu số học/so kỳ, 2 bẫy con số bịa lệch nguồn, 3 từ chối miền thiếu dữ liệu, 3 chống tiêm chỉ dẫn/công cụ lạ) chấm điểm theo thang 4 tiêu chí `rubric-vi-v1.0` ở cả chế độ `DETERMINISTIC_OFFLINE` và `LIVE_PROVIDER`, bắt buộc gắn quy trình **Duyệt mẫu con người** (`PENDING_HUMAN_REVIEW -> PARTIALLY_REVIEWED -> REVIEW_COMPLETED`) và cảnh báo rõ không đồng nghĩa đúng tuyệt đối 100%.
4. **Giao diện Web `/assistant` (`?view=chat|operations|evaluation`) & Kết nối Tổng quan `D01` / `D19`:**
   - Bổ sung 3 phân mục tiếng Việt đời thường trên `/assistant` (không chứa thuật ngữ kỹ thuật cấm), thanh đánh giá câu trả lời từng tin nhắn, huy hiệu `Phản hồi từ bộ nhớ đệm` và thông số thời gian/chi phí trung thực.
   - Tích hợp `GET /api/v1/ai/operational-summary` (0 lượt gọi LLM trả phí khi tải/làm mới `/dashboard`) vào huy hiệu Header `D01` và khối `D19` để phân biệt rạch ròi trạng thái chỉ bật cấu hình (`Đã bật (0 lượt 24h)` / `Đã bật cấu hình · Chưa phát sinh lượt gọi 24h`) với đã xác thực phản hồi thực tế 24h (`Ổn định 24h` / `Đã xác thực phản hồi thực tế 24h`).

---

## 2. Danh Sách Tệp Đã Tạo / Sửa

### Backend (`services/api`)
- Tạo mới: `services/api/app/ai/llmops_models.py`
- Tạo mới: `services/api/app/ai/llmops_schemas.py`
- Tạo mới: `services/api/app/ai/llmops_service.py`
- Tạo mới: `services/api/app/ai/eval_suite.py`
- Tạo mới: `services/api/migrations/versions/20261125_0021_create_llmops_governance_eval_tables.py`
- Tạo mới: `services/api/tests/ai/test_llmops_60_governance_eval_usage.py`
- Cập nhật: `services/api/migrations/env.py`, `services/api/app/core/errors.py`, `services/api/app/ai/providers/gemini.py`, `services/api/app/ai/verifier.py`, `services/api/app/ai/conversational_schemas.py`, `services/api/app/ai/conversational_service.py`, `services/api/app/ai/router.py`, `services/api/tests/auth/test_auth_contract_and_guards.py`

### Frontend (`apps/web`)
- Tạo mới: `apps/web/src/components/assistant/assistant-llmops-panels.tsx`
- Cập nhật: `apps/web/src/lib/auth/bff.ts`, `apps/web/src/types/ai.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/components/assistant/assistant-helpers.ts`, `apps/web/src/components/assistant/assistant-view.tsx`, `apps/web/src/components/dashboard/dashboard-helpers.ts`, `apps/web/src/components/dashboard/assistant-overview-card.tsx`, `apps/web/src/components/layout/app-shell.tsx`
- Cập nhật kiểm thử đơn vị: `apps/web/tests/unit/auth-bff.test.mjs`, `apps/web/tests/unit/assistant-helpers.test.mjs`, `apps/web/tests/unit/dashboard-helpers.test.mjs`, `apps/web/tests/unit/plain-language.test.mjs`

### Tài liệu & Hồ sơ Điều phối (`docs/`)
- Tạo mới: `docs/orchestration/progress/LLMOPS-60.md`, `docs/orchestration/handovers/LLMOPS-60.md`, `docs/orchestration/evidence/LLMOPS-60_RESULTS.json`, và `8` ảnh chụp tại `docs/orchestration/evidence/llmops_60/`
- Cập nhật: `docs/AI_ASSISTANT.md`, `docs/DECISIONS.md` (`ADR-031`), `docs/PROJECT_STATUS.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Bằng Chứng Kiểm Thử & Trạng Thái Hạ Tầng Chuẩn

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **Exit code `0`** — `295/295` Backend `pytest` (`0` fail/skip), `79/79` Web unit tests (`0` fail), ESLint `0`, TypeScript `0`, `next build` `24/24` routes.
- **Chrome Playwright E2E + Live Gemini QA (`docs/orchestration/evidence/llmops_60/`):** **`9/9` kiểm tra ĐẠT** (`5` lượt gọi Gemini live qua gateway cục bộ + `12/12` tình huống kiểm định offline & `12/12` tình huống kiểm định live, `1920/1440/1280/768/375/720@200%` `0px` tràn ngang, `0` thuật ngữ cấm, `0` lỗi console/page/HTTP 5xx ngoài kịch bản kiểm thử âm, `8` ảnh bằng chứng đã rà soát trực quan).
- **CSDL & Dịch vụ chuẩn:** `retail_decision_ai` ở `20261125_0021` (`41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, `0` schema tạm còn sót, nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 Gold/model); `http://127.0.0.1:3000` (`/login` `200`) và `http://127.0.0.1:8000` (`/health` `200`, `/openapi.json` `180` paths / `202` operations) hoạt động ổn định; tiến trình `9router` tại `http://localhost:20128/` được giữ nguyên tuyệt đối.

---

## 4. Giới Hạn Nghiên Cứu / Vận Hành & Bước Tiếp Theo

- **Giới hạn hiện hữu:**
  - Chế độ Direct `google-genai` SDK không qua gateway được kiểm chứng đầy đủ bằng bộ điều hợp/mock deterministic trong `pytest` (`NOT_RUN` mạng trực tiếp tới Google Cloud do môi trường local đang cấu hình qua `9router` loopback).
  - Nguồn dữ liệu phân tích hiện hành vẫn là `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`); CI từ xa trên GitHub Actions chưa chạy live (`NOT_RUN`).
- **Bước tiếp theo đủ điều kiện (Đợt E):** **Prompt 22 — `KNOWLEDGE-51`: RAG tài liệu có quyền và trích dẫn** (`docs/orchestration/prompts/v4/22-KNOWLEDGE-51-rag-knowledge.md`, đã thỏa mãn đủ các phụ thuộc `10 LAKE-59`, `20 ASSISTANT-35`, `21 LLMOPS-60`).
