# Tiến độ thực thi — LLMOPS-60: Đánh giá AI, prompt versions và chi phí

- **Mã tác vụ:** `LLMOPS-60` (Thứ tự `21/45` — Đợt E: Conversational AI, RAG & Agents)
- **Phụ thuộc:** `20 ASSISTANT-35` (Gemini hội thoại, truy vấn và dẫn chứng — đã kiểm chứng `READY_FOR_REVIEW`, migration `20261125_0020`, `292` pytest, `76` Web unit, `13/13` Playwright + `3` Gemini live)
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (Hoàn thành trọn vẹn `M0`–`M6`, chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`)

---

## M0 — Khảo sát baseline, kiểm chứng phụ thuộc & ranh giới bảo vệ (Hoàn tất)

### 1. Kiểm chứng phụ thuộc `20 ASSISTANT-35` & mã nguồn hiện hành
- **Backend `app/ai/`:**
  - `models.py` (`20261125_0020`): `AiRetentionPolicy`, `AiConversation`, `AiConversationMessage` đang hoạt động trên CSDL chuẩn `retail_decision_ai`.
  - `providers/gemini.py`: hỗ trợ cả `GEMINI_BASE_URL` (OpenAI-compatible gateway) và `google-genai` Direct SDK. Hiện `generate_insight(...) -> str` chỉ trả chuỗi câu trả lời mà chưa trích xuất `usage` thực tế từ phản hồi upstream; cần mở rộng không phá vỡ tương thích ngược (`test_ai_insights.py`).
  - `conversational_service.py` & `service.py`: điều phối `/api/v1/ai/chat`, `/api/v1/ai/conversations/{id}/messages` và `/api/v1/ai/insights`, dùng `CONVERSATIONAL_BI_SYSTEM_INSTRUCTION` và `RETAIL_ASSISTANT_SYSTEM_INSTRUCTION` cố định trong mã nguồn.
  - `verifier.py` & `tools.py`: đã có `evaluate_pre_generation_abstain`, `verify_grounded_assistant_output` (`EvidenceLedger`) và 5 công cụ đọc có JSON Schema + kiểm quyền RBAC/`ORG-45`.
- **Frontend `apps/web`:**
  - `/assistant` (`assistant-view.tsx`, `assistant-draft-cards.tsx`, `assistant-helpers.ts`), `/dashboard` khối `D19` (`assistant-overview-card.tsx`) và thanh tiêu đề `AppShell` (`D01`).
  - Các bài kiểm tra `assistant-helpers.test.mjs` và `plain-language.test.mjs` kiểm soát chặt từ vựng giao diện tiếng Việt đời thường.

### 2. Ranh giới bảo vệ dữ liệu & hạ tầng chuẩn
- Tuyệt đối không tắt tiến trình `9router` tại `http://localhost:20128/`.
- Bảo toàn CSDL chuẩn `retail_decision_ai` (`student_retail_v2_1` `41.136` đơn, tài khoản `admin`), con trỏ `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.
- Mọi kiểm thử PostgreSQL chạy trên schema tạm `test_*` thuộc `retail_decision_ai_test` và dọn sạch sau khi chạy.

---

## M1 — Thiết kế miền nghiệp vụ, lược đồ `20261125_0021`, biểu giá, hạn mức/bộ nhớ đệm & bộ kiểm định tiếng Việt (Hoàn tất)

### 1. Lược đồ PostgreSQL (`20261125_0021_create_llmops_governance_eval_tables.py`, `down_revision = "20261125_0020"`)
1. `ai_prompt_versions` (`aprv_...`): Quản lý phiên bản bộ chỉ dẫn theo `(source_namespace, prompt_key, version_number)` cho 2 bề mặt `CONVERSATIONAL_BI` và `INSIGHT_SUMMARY`, lưu `template_body`, `content_sha256`, `change_note`, `status` (`DRAFT | ACTIVE | ARCHIVED`), partial unique index `uq_ai_prompt_versions_single_active` bảo đảm mỗi `prompt_key` chỉ có tối đa 1 bản `ACTIVE`, kèm `created_by_user_id` & `activated_by_user_id`.
2. `ai_provider_config_history` (`apch_...`): Lịch sử cấu hình dịch vụ bất biến không chứa khóa bí mật (`provider_name`, `model_name`, `transport_mode` `GATEWAY_OPENAI_COMPAT | DIRECT_SDK | UNCONFIGURED`, `generation_enabled`, `timeout_seconds`, `max_output_tokens`, `config_fingerprint` SHA-256 — tuyệt đối không lưu `GEMINI_API_KEY` hay URL nhạy cảm).
3. `ai_model_pricing_rates` (`aprc_...`): Biểu giá theo ngày hiệu lực (`provider_name`, `model_pattern`, `input_price_per_1m_usd`, `output_price_per_1m_usd`, `effective_from`, `effective_to`, `is_active`, `note_vi`).
4. `ai_governance_policies` (`agov_...`): Chính sách hạn mức, ngân sách và bộ nhớ đệm theo `source_namespace` (`daily_requests_per_user`, `daily_provider_calls_namespace`, `daily_known_token_budget`, `daily_known_cost_budget_usd`, `cache_enabled`, `cache_ttl_seconds`).
5. `ai_response_cache` (`acch_...`): Bộ nhớ đệm phản hồi phân tách chặt theo `cache_key_sha256` (băm từ `source_namespace` + `owner_user_id` + chữ ký quyền `permissions` + chữ ký phạm vi chi nhánh `ORG-45` + `prompt_version_id` + `model_name` + `snapshot_id`/`data_fingerprint` + `suite_id` + câu hỏi & bộ lọc chuẩn hóa + ngữ cảnh hội thoại) và giới hạn bởi `min(now + cache_ttl_seconds, retention_expires_at)` — đảm bảo **không vượt quyền, không vượt thời hạn lưu trữ, không dùng nguồn cũ (stale)**.
6. `ai_request_traces` (`atrc_...`): Nhật ký truy vết đã làm sạch PII/secret/mã đơn thô cho mọi lượt `/chat`, `/messages` và `/insights` (`latency_ms`, `outcome_status`, `verification_status`, `cache_hit`, `prompt_version_id`, `usage_status` `REPORTED | UNKNOWN | NOT_APPLICABLE`, `input_tokens`, `output_tokens`, `total_tokens`, `cost_status` `CALCULATED | ZERO_NO_PROVIDER_CALL | UNKNOWN_MISSING_USAGE | UNKNOWN_NO_PRICING_RATE`, `cost_usd`). **Tuyệt đối không đoán token hay chi phí từ `max_output_tokens` hoặc độ dài ký tự.**
7. `ai_message_feedback` (`afbk_ai_...`): Đánh giá chất lượng câu trả lời từ chủ sở hữu cuộc trò chuyện (`rating` `HELPFUL | NEEDS_IMPROVEMENT`, `reason_code`, `comment_scrubbed`) kèm trạng thái rà soát của quản trị viên.
8. `ai_eval_runs` (`aevr_...`) & `ai_eval_case_results` (`aevc_...`): Lưu kết quả chạy bộ kiểm định tiếng Việt (`12` tình huống: đối chiếu số học/so kỳ, bẫy con số bịa lệch nguồn, từ chối kết luận miền thiếu dữ liệu, chống tiêm chỉ dẫn SQL/vượt quyền), chấm theo thang 4 tiêu chí (`rubric-vi-v1.0`) và luồng **Duyệt mẫu con người** (`PENDING_HUMAN_REVIEW -> APPROVED | FLAGGED_ISSUE`, không quảng cáo đúng 100%).

### 2. Phân quyền & Hợp đồng API `/api/v1/ai/*`
- `assistant:use`:
  - `GET /api/v1/ai/operational-summary` (read-only nhẹ cho Header `D01` & Tổng quan `D19` + `/assistant`: phân biệt rõ `"Đã bật cấu hình · Chưa phát sinh lượt gọi 24h"` với `"Đã ghi nhận phản hồi thực tế gần nhất"`, phiên bản chỉ dẫn đang chạy, hạn mức còn lại hôm nay của người dùng, không gọi LLM trả phí khi tải trang).
  - `POST /api/v1/ai/messages/{message_id}/feedback` (gửi phản hồi chất lượng cho tin nhắn thuộc hội thoại của chính mình; chặn `404` nếu khác chủ sở hữu).
- `assistant:manage` + phạm vi `ALL_LOCATIONS` (`403` cho `viewer`, `analyst`, hoặc tài khoản `SCOPED`):
  - `GET /api/v1/ai/llmops/workspace` (tổng quan vận hành, phiên bản chỉ dẫn, lịch sử cấu hình, biểu giá, chính sách hạn mức/bộ nhớ đệm, truy vết đã làm sạch, phản hồi người dùng & các đợt kiểm định).
  - `POST /api/v1/ai/llmops/prompts` (tạo bản nháp phiên bản mới `v2, v3, ...`), `POST /api/v1/ai/llmops/prompts/{version_id}/activate` (promote/rollback nguyên tử).
  - `POST /api/v1/ai/llmops/pricing` & `PATCH /api/v1/ai/llmops/pricing/{rate_id}` (quản lý biểu giá theo ngày hiệu lực).
  - `PUT /api/v1/ai/llmops/policy` & `POST /api/v1/ai/llmops/cache/purge` (cập nhật hạn mức/ngân sách/TTL và xóa bộ nhớ đệm).
  - `POST /api/v1/ai/llmops/eval-runs` & `GET /api/v1/ai/llmops/eval-runs/{eval_run_id}` & `POST /api/v1/ai/llmops/eval-cases/{case_result_id}/review` (chạy kiểm định theo rubric và duyệt mẫu con người).


---

## M2 — Triển khai Backend LLMOps, Bộ kiểm định tiếng Việt & Pytest (Hoàn tất)

- Tạo `services/api/app/ai/llmops_models.py` (9 bảng SQLAlchemy 2.0) và migration `services/api/migrations/versions/20261125_0021_create_llmops_governance_eval_tables.py` (`down_revision = "20261125_0020"`).
- Mở rộng `services/api/app/ai/providers/gemini.py` với `ProviderUsageTelemetry` trích xuất số đo `usage` thực tế từ cả OpenAI-compatible gateway và Direct SDK mà không bao giờ suy đoán từ `max_output_tokens`.
- Triển khai `services/api/app/ai/llmops_schemas.py`, `services/api/app/ai/llmops_service.py` và `services/api/app/ai/eval_suite.py` (12 tình huống tiếng Việt, thang 4 tiêu chí `rubric-vi-v1.0`, luồng duyệt mẫu con người, làm sạch PII/secret/mã đơn thô, hạch toán biểu giá hiệu lực, hạn mức ngày & bộ nhớ đệm phân tách chủ sở hữu/quyền/phạm vi/phiên dữ liệu/phiên bản chỉ dẫn).
- Nối 12 endpoint mới vào `services/api/app/ai/router.py` và cập nhật `tests/auth/test_auth_contract_and_guards.py` + `tests/ai/test_llmops_60_governance_eval_usage.py` (`36/36` bài kiểm thử trong `tests/ai/` đạt).

---

## M3 & M4 — Giao diện Web `/assistant` (`?view=operations|evaluation`), Tích hợp Tổng quan `D01`/`D19` & Unit Tests (Hoàn tất)

- Cập nhật allowlist BFF tại `apps/web/src/lib/auth/bff.ts`, kiểu dữ liệu tại `apps/web/src/types/ai.ts`, client tại `apps/web/src/lib/api/client.ts` và hàm định dạng trung thực tại `apps/web/src/components/assistant/assistant-helpers.ts` + `dashboard-helpers.ts`.
- Xây dựng `apps/web/src/components/assistant/assistant-llmops-panels.tsx` và tích hợp 3 chế độ (`Hội thoại & dẫn chứng`, `Phiên bản chỉ dẫn, Chi phí & Hạn mức`, `Bộ kiểm định & Duyệt mẫu`) vào `apps/web/src/components/assistant/assistant-view.tsx` cùng thanh đánh giá câu trả lời và hiển thị bộ nhớ đệm/thời gian phản hồi.
- Nối `GET /api/v1/ai/operational-summary` (0 lượt gọi LLM trả phí khi tải/làm mới trang) vào thanh tiêu đề `AppShell` (`D01`) và thẻ `AssistantOverviewCard` (`D19`) trên `/dashboard`.
- Bổ sung kiểm thử đơn vị tại `auth-bff.test.mjs`, `assistant-helpers.test.mjs`, `dashboard-helpers.test.mjs` và đưa `assistant-llmops-panels.tsx` vào `plain-language.test.mjs`.


---

## M5 — Cổng Kiểm Tra Toàn Diện & Kiểm Thử Trình Duyệt Chrome E2E + Gemini Live (Hoàn tất)

- Chạy `.\scripts\check.ps1 -EnvFile .env.auth.local` sau sửa cuối cùng: **Exit code `0`** (`295/295` Backend `pytest`, `79/79` Web unit tests, ESLint `0` lỗi, TypeScript `0` lỗi, `next build` `24/24` routes).
- Thực thi kiểm thử trình duyệt Chrome thật trên schema/cổng cô lập (`:18060` / `:13060`) kết nối cổng Gemini cục bộ (`127.0.0.1:20128/v1`): **`9/9` kiểm tra ĐẠT**:
  1. `/dashboard` `D01` & `D19`: `0` lượt gọi LLM trả phí khi tải/làm mới trang; hiển thị đúng trạng thái cấu hình chưa phát sinh lượt gọi (`Trợ lý AI: Đã bật (0 lượt 24h)` / `Đã bật cấu hình · Chưa phát sinh lượt gọi 24h`) trước khi gọi thật, rồi chuyển sang `Trợ lý AI: Ổn định 24h` / `Đã xác thực phản hồi thực tế 24h` (`còn 49/50 lượt`) sau lượt hỏi Gemini live.
  2. `/assistant` Hội thoại: lượt hỏi lặp lại trên cuộc trò chuyện mới cùng phạm vi trúng bộ nhớ đệm (`Phản hồi từ bộ nhớ đệm`, `$0,0000`); gửi đánh giá câu trả lời có chứa email/SĐT/mã đơn thô tự động che thành `[thư-điện-tử-đã-ẩn]`, `[số-liên-hệ-đã-ẩn]`, `[mã-đơn-đã-ẩn]`.
  3. `/assistant?view=operations`: tạo & kích hoạt phiên bản bộ chỉ dẫn `v2` rồi khôi phục nguyên tử về `v1`; thêm biểu giá hiệu lực (`3.5-flash-lite`, `$0,10` vào / `$0,40` ra); rà soát phản hồi người dùng (`ACTIONED`); làm sạch bộ nhớ đệm và cập nhật hạn mức ngày (`45` lượt/người/ngày).
  4. `/assistant?view=evaluation`: hiển thị rõ cảnh báo không đúng tuyệt đối 100%; chạy cả `DETERMINISTIC_OFFLINE` (`12/12` đạt, `100.0/100`) và `LIVE_PROVIDER` (`12/12` đạt, `100.0/100`), duyệt mẫu con người (`Đạt yêu cầu` -> `Đang duyệt mẫu từng phần` `1/12 mẫu`).
  5. Responsive 6 khung nhìn (`1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `720×450` zoom 200%): `0px` tràn ngang, `0` thuật ngữ cấm, `0` lỗi console/page/HTTP 5xx ngoài kịch bản kiểm thử âm; kiểm quyền `analyst` `SCOPED` (`403` workspace, `404` chéo chủ sở hữu feedback) & `viewer` (`403` eval-runs).
- Đã rà soát trực quan toàn bộ `8` ảnh chụp tại `docs/orchestration/evidence/llmops_60/`.

---

## M6 — Nâng Cấp CSDL Chuẩn, Khởi Chạy Runtime `:3000`/`:8000` & Hồ Sơ Bàn Giao (Hoàn tất)

- Nâng cấp CSDL chuẩn `retail_decision_ai` từ `20261125_0020` lên `20261125_0021` (`9` bảng LLMOps sẵn sàng), bảo toàn `41.136` đơn `student_retail_v2_1`, `1` tài khoản `admin` hoạt động, `0` schema tạm còn sót, con trỏ `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.
- Khởi chạy lại `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local` và kiểm tra trực tiếp `:8000/health` (`200`), `:8000/openapi.json` (`200`, `180` paths / `202` operations) và `:3000/login` (`200`), giữ nguyên tiến trình `9router` tại `http://localhost:20128/`.
- Hoàn thiện `docs/AI_ASSISTANT.md`, `docs/DECISIONS.md` (`ADR-031`), `docs/orchestration/handovers/LLMOPS-60.md`, `docs/orchestration/evidence/LLMOPS-60_RESULTS.json` và cập nhật bảng tiến độ v4 (`READY_FOR_REVIEW`).
