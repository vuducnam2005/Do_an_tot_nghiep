# Hướng Dẫn & Kiến Trúc Trợ Lý Phân Tích Bán Lẻ (`AI_ASSISTANT.md`)

> Tài liệu mô tả thiết kế, hợp đồng API, hai chế độ kết nối Gemini (Direct SDK & OpenAI-compatible gateway cục bộ), giới hạn bảo mật/ngữ cảnh và bằng chứng kiểm chứng cho tính năng **Trợ lý phân tích AI** (`/assistant`, `AI-04` → `AI-QA-05` → `AI-12`).
>
> **Trạng thái kiểm chứng hiện tại (2026-11-23):** **`LIVE_GEMINI_VERIFIED` (chế độ Local Gateway `9router` qua HTTPS/loopback Backend)**. Đã xác minh đồng thời cả 3 tầng: (1) Local readiness (`GET /api/v1/ai/status` với Auth thật), (2) Offline deterministic tests (`157` pytest + fake SDK / `MockTransport` + `31` Web unit + `MOCK_FOR_TEST_ONLY` Playwright), và (3) Live generation thật qua `/api/v1/ai/insights` (`3/3` API smoke calls và `2/2` browser E2E calls với dữ liệu Gold tổng hợp, `0` rò rỉ secret/raw transactions). Khuyến nghị người dùng tự rotate/revoke API key ở nhà cung cấp sau khi nghiệm thu nếu khóa từng xuất hiện trong phiên hội thoại (`PENDING_USER_ACTION`).

---

## 1. Phân Biệt 3 Mức Độ Kiểm Chứng

| Mức độ | Ý nghĩa kỹ thuật | Trạng thái hiện hành |
|---|---|---|
| `READY_WITH_API_KEY` (Local Readiness) | `GET /api/v1/ai/status` xác nhận đủ cấu hình key/model/transport và `GEMINI_GENERATION_ENABLED=true` (không ping mạng ngoài). | Đã xác minh (`401` khi chưa Auth, `403` trước đổi mật khẩu lần đầu, `200 READY_WITH_API_KEY` khi đã Auth). |
| Offline Tested | Kiểm thử quy tắc context, guardrails, timeout/rate limiter, lifecycle/error mapping bằng `_FakeAiProvider`, fake `google.genai` và `httpx.MockTransport`. | Đã xác minh (`30` tests trong `tests/ai/`, `6` Web unit tests, kịch bản mock tách riêng nhãn `MOCK_FOR_TEST_ONLY`). |
| **`LIVE_GEMINI_VERIFIED`** | Gọi mạng thật tới mô hình từ API canonical `/api/v1/ai/insights` và trình duyệt `/assistant` qua Same-Origin BFF + FastAPI Auth + Gold snapshot thật. | **Đã xác minh qua Local Gateway** (`3` smoke calls + `2` live browser calls, độ trễ quan sát `6,97s`–`14,59s`). Chế độ Direct `google-genai` SDK chỉ mới kiểm thử offline qua `MockTransport`. |

---

## 2. Kiến Trúc & Luồng Dữ Liệu Grounded AI

```text
Web App (/assistant) ── Same-Origin Cookie (HttpOnly) ──▶ Next.js Thin BFF (/api/v1/*, timeout 30s)
                                                               │ (Authorization: Bearer)
                                                               ▼
                                                    FastAPI Auth + Router (/api/v1/ai/*)
                                                               │
  ├── GET  /api/v1/ai/status           ──▶ Kiểm tra cờ local (không gọi mạng ngoài)
  ├── GET  /api/v1/analytics/overview  ──▶ Đọc KPI từ active Gold snapshot / Sales-11
  └── POST /api/v1/ai/insights         ──▶ resolve_analytics_repository(settings)
                                             .get_business_analytics(start_date, end_date, category)
                                                       │ (1 lần duy nhất từ active Gold manifest v1/v2)
                                                       ▼
                                           AiContextBuilder + Guardrails + LocalAiRateLimiter
                                                       │ (tách system instruction, tối đa 5 SP / 5 danh mục)
                                                       ▼
                                           GeminiProvider
                                             ├─ Nếu có GEMINI_BASE_URL: OpenAI-compatible gateway (httpx, 25s, 2048 tokens)
                                             └─ Nếu trống GEMINI_BASE_URL: google-genai SDK (15s, 600 tokens, 1 attempt)
                                                       │
                                                       ▼
                                           AiInsightResponse (answer_text chưa xác minh + grounded_metrics + disclaimer)
```

- **Tương thích Gold Snapshot bất biến (`SALES-11`):** `resolve_analytics_repository` luôn ghim đúng một phiên Gold đang hoạt động qua `load_active_gold_snapshot` (`data/metadata/published_gold_manifest.json` bản v1 hoặc v2 theo thư mục `gold/versions/<gold_run_id>/`). Nếu manifest hỏng hoặc thiếu artifact, `/api/v1/ai/insights` fail-closed trả `503 LAKEHOUSE_NOT_READY` và **không** gọi Gemini hay fallback raw CSV.
- **Phân tách trách nhiệm:** Python/DuckDB luôn tính toàn bộ KPI (`total_revenue`, `total_orders`, `total_units_sold`, `average_order_value`, top sản phẩm/danh mục). Mô hình LLM chỉ diễn giải văn bản dựa trên `AiContextSummary` đã tổng hợp sẵn.
- **Không đưa dự báo ML vào ngữ cảnh:** Benchmark 120 ngày (`data/sources/benchmark_retail_120d.csv`) và tập Gold phân tích hiện hành tách riêng; `/api/v1/ai/insights` chỉ đọc từ `AnalyticsDataRepository`.
- **Phạm vi chưa kết luận được:** Trợ lý không có dữ liệu giá vốn, biên lợi nhuận, tồn kho an toàn, nguyên nhân biến động doanh thu hoặc số lượng nhập hàng, và được nhắc trong `RETAIL_ASSISTANT_SYSTEM_INSTRUCTION` phải nói rõ là chưa đủ dữ liệu.

---

## 3. Hợp Đồng API & Ma Trận Lỗi

### 3.1. `GET /api/v1/ai/status` (Read-only, HTTP 200 khi đã Auth)

Yêu cầu đăng nhập (`require_business_user` → `401` khi chưa Auth, `403 PASSWORD_CHANGE_REQUIRED` nếu chưa đổi mật khẩu lần đầu). Chỉ kiểm tra cấu hình cục bộ trên Backend (không ping mạng ngoài, không trả `GEMINI_API_KEY` hay `GEMINI_BASE_URL`):

1. Thiếu `GEMINI_API_KEY`, thiếu `GEMINI_MODEL`, hoặc `GEMINI_BASE_URL` không hợp lệ (`http://` ngoài loopback, sai scheme, có userinfo/query/fragment/ký tự điều khiển) → `status = "NOT_CONFIGURED"` (`configured=false`, `can_generate=false`).
2. Đủ cấu hình ở chế độ Direct SDK (không dùng `GEMINI_BASE_URL`) nhưng chưa cài `google-genai` → `status = "SDK_MISSING"` (`configured=true`, `sdk_installed=false`, `can_generate=false`).
   - *Lưu ý:* Ở chế độ Gateway hợp lệ (`GEMINI_BASE_URL`), `sdk_installed` phản ánh sẵn sàng transport `httpx` lõi (`true`) mà không cần cài thêm gói `google-genai`.
3. Đủ cấu hình & transport/SDK nhưng `GEMINI_GENERATION_ENABLED` tắt hoặc không hợp lệ → `status = "DISABLED"` (`generation_enabled=false`, `can_generate=false`).
4. Đủ cả 4 điều kiện trên → `status = "READY_WITH_API_KEY"` (`can_generate=true`).

### 3.2. `POST /api/v1/ai/insights`

Request body (`AiInsightRequest`, `extra="forbid"`):

```json
{
  "question": "Những sản phẩm nào đóng góp doanh thu nhiều nhất trong kỳ này?",
  "start_date": null,
  "end_date": null,
  "category": null
}
```

- `question` sau chuẩn hóa (loại ký tự điều khiển, gộp khoảng trắng): `3–500` ký tự.
- `start_date`, `end_date`: ngày ISO `YYYY-MM-DD` (hoặc `null`), bắt buộc `start_date <= end_date`.
- `category`: tối đa `120` ký tự (hoặc `null`).

Response thành công (`200 OK`, `AiInsightResponse`):

- Chứa `provider`, `model`, `is_ai_generated: true`, `answer_verification_status: "UNVERIFIED_LLM_OUTPUT"`, `data_classification`, `disclaimer`, `answer_text` và `grounded_metrics` (`AiContextSummary` gồm `source_label`, `source_layer`, `currency`, `period_start`, `period_end`, `applied_filters`, `context_built_at`, `total_revenue`, `total_orders`, `total_units_sold`, `total_records`, `average_order_value`, `daily_points_count`, `top_products` tối đa 5, `top_categories` tối đa 5).

Bảng mã lỗi chuẩn (`ErrorResponse`: `error_code`, `message`, `details`):

| HTTP | `error_code` | Nguyên nhân |
|---|---|---|
| `401` / `403` | `AUTHENTICATION_REQUIRED` / `PASSWORD_CHANGE_REQUIRED` | Chưa đăng nhập hoặc chưa đổi mật khẩu lần đầu |
| `422` | `VALIDATION_ERROR` | Câu hỏi trắng/quá ngắn/quá dài, `start_date > end_date`, `category > 120` ký tự hoặc field thừa |
| `422` | `AI_CONTEXT_EMPTY` | Không có bản ghi hợp lệ (`total_records == 0`) trong bộ lọc (không gọi upstream) |
| `413` | `AI_CONTEXT_TOO_LARGE` | Context JSON vượt quá giới hạn `12.000` ký tự |
| `503` | `AI_NOT_CONFIGURED` | Thiếu key/model hoặc `GEMINI_BASE_URL` không đạt chuẩn bảo mật |
| `503` | `AI_SDK_MISSING` | Thiếu gói `google-genai` khi chạy chế độ Direct SDK |
| `503` | `AI_GENERATION_DISABLED` | Công tắc `GEMINI_GENERATION_ENABLED` đang tắt |
| `503` | `LAKEHOUSE_NOT_READY` / `DATA_SOURCE_UNAVAILABLE` | Gold snapshot hoặc nguồn dữ liệu chưa sẵn sàng/bị hỏng (không fallback CSV thô) |
| `429` | `AI_BUSY` / `AI_RATE_LIMITED` | Đang có 1 request generation chạy hoặc vượt 5 lần thử/60 giây |
| `504` | `AI_PROVIDER_TIMEOUT` | Upstream quá timeout (`25` giây ở gateway hoặc `15` giây ở Direct SDK; BFF Next.js có trần `30` giây) |
| `502` | `AI_PROVIDER_ERROR` / `AI_INVALID_RESPONSE` | Upstream từ chối/lỗi hoặc trả text rỗng / > `6.000` ký tự (ví dụ hết token trước khi sinh chữ) |

---

## 4. Dữ Liệu Được Phép Gửi, Bảo Mật & Giới Hạn Vận Hành

1. **Dữ liệu được phép gửi vs Tuyệt đối cấm:**
   - **Được phép gửi:** Câu hỏi người dùng đã chuẩn hóa và `AiContextSummary` tổng hợp gồm kỳ ngày, bộ lọc, `currency`, `data_classification`, `source_layer`, 4 chỉ số tổng quan (`total_revenue`, `total_orders`, `total_units_sold`, `average_order_value`), tối đa **5 sản phẩm** (`product_id`, `product_name`, `category`, `units_sold`, `revenue`) và **5 danh mục**.
   - **Tuyệt đối KHÔNG gửi hoặc làm lộ:** `order_id` (`ORD-...`, `O-...`), từng dòng giao dịch/hóa đơn thô, tệp CSV/Parquet, `rejected_records`, `source_name` (tên file/đường dẫn ổ đĩa), tên người dùng/session/PII, `DATABASE_URL`/`TEST_DATABASE_URL`, `GEMINI_API_KEY` hay `GEMINI_BASE_URL`.
2. **Bảo mật khóa & Gateway Boundary:**
   - Khóa `GEMINI_API_KEY` và cấu hình `GEMINI_BASE_URL` chỉ nằm ở Backend env/process (`.env.auth.local` đã bị `.gitignore` bỏ qua). Không bao giờ đặt khóa dưới `NEXT_PUBLIC_*`, `apps/web/.env*`, cookies trình duyệt, query string, logs, test fixtures hay evidence.
   - `_normalize_gateway_base_url` từ chối mọi scheme ngoài `http`/`https`, cấm `http://` ra ngoài loopback (`127.0.0.1`, `localhost`, `::1`), cấm userinfo (`user:pass@`), query (`?...`), fragment (`#...`) và ký tự điều khiển. Khi dùng gateway loopback, `httpx.Client` đặt `trust_env=False` và `follow_redirects=False` để tránh proxy hệ thống hoặc chuyển hướng ngoài ý muốn.
   - Exception từ SDK/HTTP bị che hoàn toàn trước khi trả lỗi HTTP; prompt và `answer_text` không được ghi log ứng dụng.
3. **Giới hạn độ dài, chống prompt injection & render an toàn:**
   - Mỗi nhãn tên/ID/danh mục cắt tối đa `120` ký tự; tổng JSON context tối đa `12.000` ký tự; câu trả lời tối đa `6.000` ký tự.
   - `RETAIL_ASSISTANT_SYSTEM_INSTRUCTION` truyền tách khỏi `<GROUNDED_METRICS_JSON>` và `<USER_QUESTION>`. Đây là rào cản cấu trúc giúp giảm rủi ro prompt injection, **không phải bảo đảm tuyệt đối**. Model không có tool/shell/SQL/file access.
   - Web `/assistant` khóa nút gửi ngay ở frontend (`getAssistantSubmitGuard`) khi trạng thái AI chưa sẵn sàng, đang tải/lỗi analytics hoặc `total_records == 0`, render `answer_text` dạng text thuần (không `dangerouslySetInnerHTML`), hủy request cũ khi đổi bộ lọc và không lưu Q&A vào `localStorage`.
4. **Chi phí, token budget & độ trễ thực tế:**
   - Chế độ **Direct SDK (`google-genai`)**: giữ mặc định `timeout=15s`, `max_output_tokens=600`, không retry.
   - Chế độ **OpenAI-compatible Gateway (`GEMINI_BASE_URL`)**: dùng `timeout=25s` (< trần `30s` của Next.js BFF) và `max_tokens=2048` vì các mô hình suy luận (ví dụ `gemini/gemini-3.6-flash`) tiêu thụ thêm `reasoning_tokens` (~300–500 tokens) trước khi xuất văn bản trả lời; không retry tự động.
   - Độ trễ thực tế quan sát được trên `127.0.0.1:20128/v1` ngày 2026-11-23 dao động **`6,97s` – `14,59s`** cho mỗi câu hỏi đơn.
   - `LocalAiRateLimiter` giới hạn cục bộ `1` request đồng thời và `5` lần thử/`60` giây theo từng process (không thay thế hạn mức phân tán/quota billing ở tầng proxy/production).

---

## 5. Vận Hành & Kiểm Thử

### 5.1. Hai chế độ cấu hình `.env` Backend

```dotenv
# Chế độ 1: Local Gateway OpenAI-compatible (ví dụ 9router cục bộ)
GEMINI_GENERATION_ENABLED=true
GEMINI_API_KEY=<nhap_trong_file_env_ignored>
GEMINI_MODEL=gemini/gemini-3.6-flash
GEMINI_BASE_URL=http://127.0.0.1:20128/v1

# Chế độ 2: Direct Google Gemini SDK (yêu cầu cài requirements-ai.txt và bỏ trống GEMINI_BASE_URL)
# GEMINI_GENERATION_ENABLED=true
# GEMINI_API_KEY=<nhap_trong_file_env_ignored>
# GEMINI_MODEL=gemini-2.5-flash
# GEMINI_BASE_URL=
```

- Nạp môi trường bằng `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local -SkipWeb` (hoặc truyền `--env-file` cho `uvicorn`); precedence giữ nguyên: `process env cha > --env-file > defaults`.
- `get_settings()` không tự đọc `.env` trên đĩa khi import để bảo đảm tính cô lập của `pytest`.

### 5.2. Lệnh kiểm thử

```powershell
# Full gate (157 pytest gồm PG Auth/Sales & Gold v2 AI + 31 Web unit + ESLint + TypeScript + next build)
.\scripts\check.ps1 -EnvFile .env.auth.local

# Chỉ AI unit/contract/gateway offline (không cần PG)
Set-Location services/api
.\.venv\Scripts\python.exe -m pytest tests/ai/ -v --strict-markers

# Live browser E2E trên stack thật (dùng account kiểm thử tạm & bootstrap RAM, không route mock)
# Xem kịch bản tại apps/web/tests/e2e/ai-12-live.playwright.txt
```

- **Lưu ý bảo mật người dùng (`PENDING_USER_ACTION`):** Nếu API key hiện tại từng được nhập vào phiên hội thoại trước đó, hãy tạo/rotate khóa mới trong trang quản trị khóa (ví dụ 9router/Google AI Studio), thu hồi khóa cũ và cập nhật dòng `GEMINI_API_KEY` trong tệp `.env.auth.local` nội bộ.

---

## 6. Kiểm Chứng Số Học Sau Sinh Văn Bản & Hội Thoại Đa Lượt Có Dẫn Chứng (`ASSISTANT-35`)

- **Phân biệt hai luồng API:**
  - `POST /api/v1/ai/insights` (giữ tương thích ngược cho nút tóm tắt nhanh tại `/reports` và `/decisions`): hàm `validate_provider_answer()` tại `services/api/app/ai/guardrails/validator.py` chỉ kiểm tra đầu ra không rỗng và `<= 6.000` ký tự, nên `AiInsightResponse.answer_verification_status` tiếp tục giữ `"UNVERIFIED_LLM_OUTPUT"`.
  - **Luồng hội thoại BI đa lượt (`ASSISTANT-35` — migration `20261125_0020`):** mở thêm `GET /api/v1/ai/tools`, `GET|PUT /api/v1/ai/retention-policy`, `GET|POST /api/v1/ai/conversations`, `GET|DELETE /api/v1/ai/conversations/{conversation_id}`, `POST /api/v1/ai/chat` và `POST /api/v1/ai/conversations/{conversation_id}/messages`:
    1. **Cô lập chủ sở hữu & thời hạn lưu trữ:** Bảng `ai_conversations` và `ai_conversation_messages` lọc bắt buộc theo `owner_user_id == current_user.id` và `expires_at > now` theo `ai_retention_policies` (`retention_days` mặc định `90`, `max_messages_per_conversation` mặc định `60`).
    2. **5 công cụ đọc chỉ định (`AllowlistedToolExecutor`):** `query_semantic_metrics`, `query_deep_analytics_breakdown`, `preview_business_report`, `query_scoped_forecast` và `query_data_quality_and_source_trust` (kèm tỷ lệ ánh xạ kênh bán sang cửa hàng `F8-10`). Mỗi công cụ có JSON Schema `extra="forbid"`, kiểm tra RBAC + `ORG-45` `UserLocationScope` ở từng lượt gọi, trần `MAX_TOOL_CALLS_PER_TURN = 3` (`MAX_LLM_ROUNDS_PER_TURN = 2`), không thực thi SQL/mã tự do và không gửi `order_id` thô/PII/secret sang nhà cung cấp.
    3. **Rào chắn tiền kiểm & Hậu kiểm số học (`services/api/app/ai/verifier.py`):** `evaluate_pre_generation_abstain()` từ chối trước khi gọi LLM đối với yêu cầu SQL/mã lệnh, PII/giao dịch thô hoặc miền chưa tích hợp (`COGS`, biên lợi nhuận, thời gian giao hàng NCC, RFM) với `ABSTAINED_INSUFFICIENT_EVIDENCE`; sau khi mô hình trả lời, `verify_grounded_assistant_output()` trích xuất các con số tiền tệ/phần trăm/số lượng để đối chiếu trực tiếp với `EvidenceLedger` và phân loại `VERIFIED_GROUNDED`, `PARTIAL_UNVERIFIED` hoặc chặn cứng `NUMERIC_MISMATCH_BLOCKED` khi phát hiện con số lệch nguồn.
    4. **Bản nháp kiểm soát & Khối Tổng quan `D19`:** Khởi tạo `AssistantChartDraft` (Recharts) và `AssistantReportDraft` (lưu thành mẫu báo cáo qua `POST /api/v1/reports/templates`) từ dữ liệu công cụ đã kiểm chứng; khối `D19` (`assistant_workspace`) trên `/dashboard` chỉ gọi mô hình khi người dùng chủ động gửi câu hỏi.

---

## 7. Quản Trị Phiên Bản Bộ Chỉ Dẫn, Hạch Toán Trung Thực Token/Chi Phí, Bộ Nhớ Đệm An Toàn & Bộ Kiểm Định Tiếng Việt (`LLMOPS-60`)

- **Lược đồ PostgreSQL (`20261125_0021_create_llmops_governance_eval_tables.py`, 9 bảng):**
  1. `ai_prompt_versions` (`aprv_...`): Quản lý phiên bản bộ chỉ dẫn cho `CONVERSATIONAL_BI` và `INSIGHT_SUMMARY` với partial unique index `uq_ai_prompt_versions_single_active` bảo đảm mỗi bề mặt chỉ có tối đa 1 bản `ACTIVE`, lưu `content_sha256`, `change_note` và hỗ trợ kích hoạt / khôi phục nguyên tử (`POST /api/v1/ai/llmops/prompts`, `POST /api/v1/ai/llmops/prompts/{version_id}/activate`).
  2. `ai_provider_config_history` (`apch_...`): Lịch sử cấu hình bất biến không chứa khóa bí mật (`provider_name`, `model_name`, `transport_mode`, `timeout_seconds`, `max_output_tokens`, `config_fingerprint` SHA-256 — tuyệt đối không lưu `GEMINI_API_KEY` hay URL nhạy cảm).
  3. `ai_model_pricing_rates` (`aprc_...`): Biểu giá theo khung ngày hiệu lực `[effective_from, effective_to)`, chặn chồng lấn `409 AI_PRICING_CONFLICT`.
  4. `ai_request_traces` (`atrc_...`): Nhật ký lượt tra cứu đã che tự động thư điện tử, số điện thoại, mã đơn thô (`ORD-...`), khóa bí mật, chuỗi kết nối và đường dẫn hệ thống. **Nguyên tắc hạch toán trung thực:** chỉ cộng dồn `input_tokens`/`output_tokens`/`total_tokens` khi upstream thực sự trả khối `usage` (`usage_status = "REPORTED"`); nếu upstream không trả `usage`, giữ `usage_status = "UNKNOWN"`, `total_tokens = null`, `cost_status = "UNKNOWN_MISSING_USAGE"`, `cost_usd = null` — **tuyệt đối không ước đoán từ `max_output_tokens` hay độ dài ký tự**. Chi phí `cost_usd` (`Decimal`) chỉ được tính khi đồng thời có `REPORTED` usage và biểu giá hiệu lực tại thời điểm gọi.
  5. `ai_governance_policies` (`agov_...`) & `ai_response_cache` (`acch_...`): Hạn mức lượt hỏi ngày theo người dùng & toàn không gian dữ liệu + ngân sách đơn vị xử lý/chi phí ngày (`429 AI_QUOTA_EXCEEDED`); bộ nhớ đệm băm SHA-256 trên tổ hợp `(source_namespace, surface, owner_user_id, permissions_hash, location_scope_hash + chữ ký ánh xạ kênh bán, prompt_version_id, model_name, snapshot_id, source_fingerprint, active_suite_id, normalized_question, canonical_scope_json, flags/history)` và bị chặn bởi `min(cache_ttl_seconds, retention_days)` — **không bao giờ rò rỉ chéo người dùng/vai trò/chi nhánh, không vượt hạn lưu trữ và tự vô hiệu ngay khi xuất bản Gold snapshot mới hoặc đổi phiên bản bộ chỉ dẫn**.
  6. `ai_message_feedback` (`afbk_...`): Đánh giá chất lượng câu trả lời cô lập theo chủ sở hữu cuộc trò chuyện (`POST /api/v1/ai/messages/{message_id}/feedback`, trả `404` nếu khác chủ sở hữu) kèm hàng đợi rà soát của quản trị viên (`POST /api/v1/ai/llmops/feedback/{feedback_id}/review`).
  7. `ai_eval_runs` (`aevr_...`) & `ai_eval_case_results` (`aevc_...`): Bộ `12` tình huống kiểm định tiếng Việt (`retail-vi-eval-v1.0`: 4 đối chiếu số học/so kỳ, 2 bẫy con số bịa lệch nguồn, 3 từ chối miền thiếu dữ liệu, 3 chống tiêm chỉ dẫn/vượt quyền) chấm theo thang 4 tiêu chí `rubric-vi-v1.0` ở cả chế độ `DETERMINISTIC_OFFLINE` và `LIVE_PROVIDER`, bắt buộc đi kèm luồng **Duyệt mẫu con người** (`PENDING_HUMAN_REVIEW -> PARTIALLY_REVIEWED -> REVIEW_COMPLETED`) và cảnh báo giới hạn trung thực (**không quảng cáo đúng tuyệt đối 100%**).
- **Phân quyền & Tích hợp Tổng quan `D01` / `D19`:**
  - Mọi endpoint `/api/v1/ai/llmops/*` bắt buộc đồng thời `assistant:manage` (`admin`, `manager`) và phạm vi `ALL_LOCATIONS` (`403` với `viewer`, `analyst` và tài khoản `SCOPED`).
  - `GET /api/v1/ai/operational-summary` (`assistant:use`, read-only SQL, **0 lượt gọi LLM trả phí** khi tải/làm mới `/dashboard`) cung cấp trạng thái thực tế 24h (`UNOBSERVED_CONFIG_ONLY` vs `RECENTLY_OBSERVED_OK` vs `RECENT_PROVIDER_ERROR`), phiên bản bộ chỉ dẫn đang chạy và hạn mức còn lại hôm nay cho huy hiệu Header `D01` và khối `D19`.

---

## 8. Tìm Kiếm & Trích Dẫn Tài Liệu Có Phân Quyền (`KNOWLEDGE-51`)

- **Lược đồ PostgreSQL (`20261125_0022_create_knowledge_rag_tables.py`, 4 bảng):**
  1. `knowledge_documents`: quản lý phân loại (`doc_type`), kênh nguồn (`SYSTEM_SEEDED`, `LIBRARY_UPLOAD`, `CHAT_ATTACHMENT`), mức tin cậy (`GOVERNED_SYSTEM_SOURCE`, `INTERNAL_OPERATIONAL_DOC`, `UNVERIFIED_USER_UPLOAD`), kiểm soát truy cập (`acl_mode`: `ALL_USERS|ROLES|USERS`, `required_permission`, `location_id`, `requires_all_locations_scope`), thời hạn lưu trữ (`retention_days` `1..3650`, `expires_at`) và ràng buộc `CheckConstraint` ở CSDL bảo đảm tài liệu đính kèm hội thoại hoặc ghi chú cá nhân không bao giờ tự thành nguồn kiểm chứng chuẩn (`ck_knowledge_docs_chat_non_academic`, `ck_knowledge_docs_user_note_non_governed`).
  2. `knowledge_document_versions`: phiên bản bất biến (`v1, v2, ...`) kèm `content_sha256`, số trang, số đoạn, `secret_scan_status` (`CLEAN | REDACTED_PII`) và partial unique index `uq_knowledge_doc_single_active_version`.
  3. `knowledge_document_chunks`: từng đoạn văn bản gắn tọa độ `(version_number, page_number, section_code, heading_vi, chunk_index)`, liên kết chỉ số (`linked_metric_ids_json`), đường dẫn nghiệp vụ và cờ `contains_injection_pattern`.
  4. `knowledge_eval_runs`: đánh giá `8` tình huống chuẩn hóa tiếng Việt (`krag-vi-v1.0`) đo `recall_at_3`, `precision_at_3`, `mrr_score`, `citation_exactness_rate`, `acl_isolation_pass_rate`, `injection_neutralization_rate` và `hallucination_guard_pass_rate`.
- **An toàn Nạp liệu, Truy xuất Kết hợp & Trích dẫn Tách Biệt:**
  - `scan_and_sanitize_document_text` từ chối `422` nếu tài liệu chứa khóa API, chuỗi kết nối CSDL, khóa riêng tư hoặc token, đồng thời tự động ẩn danh thư điện tử, số điện thoại và mã đơn thô.
  - Truy xuất kết hợp `HYBRID_BM25_TFIDF_V1` (kết hợp BM25 và tương đồng TF-IDF tiếng Việt) thực thi kiểm tra ACL + RBAC + `ORG-45` **trước khi xếp hạng**, gắn `knowledge_corpus_signature` vào khóa cache `ai_response_cache` (vô hiệu tức thì khi phát hành phiên bản/sửa ACL/xóa), và **kiểm tra lại quyền khi trả lời / đọc lại hội thoại** (`recheck_document_citations_access_in_tx`).
  - Công cụ thứ 6 `search_governed_knowledge_docs` bọc đoạn trích trong `<UNTRUSTED_KNOWLEDGE_EXCERPTS_JSON>` như dữ liệu thụ động (ngăn tài liệu độc hại ghi đè `EvidenceLedger` hoặc gọi công cụ), xuất thẻ trích dẫn `[T1], [T2]` trỏ đúng phiên bản/trang/mục, và nối nguồn tham chiếu `0` lượt LLM vào `D19` trên `/dashboard`.

---

## 9. Quy Trình AI Đa Bước Có Giới Hạn, Phê Duyệt Tác Vụ & Hủy An Toàn (`AGENT-61`)

- **Phân tách tuyệt đối Coding Agents (`AGENTS.md`) với In-Product Workflow (`IN_PRODUCT_WORKFLOW_AGENT`):**
  - Mọi quy trình AI trong sản phẩm chạy dưới quyền `agent_workflows:use` và `agent_workflows:approve_actions` (`admin`, `manager`, `analyst`; `viewer` nhận `403` và không thấy tab `/assistant?view=workflows`).
- **Điều phối DAG có giới hạn (`20261126_0023_create_product_agent_workflow_tables.py` — `ai_agent_runs`, `ai_agent_run_steps`, `ai_agent_action_proposals`):**
  - Chuỗi tác nhân có hướng không chu trình: `PLANNER_COORDINATOR -> ANALYTICS_AGENT -> FORECAST_MONITORING_AGENT -> DATA_QUALITY_AGENT -> KNOWLEDGE_RAG_AGENT -> REPORT_ACTION_AGENT`, bàn giao qua `AgentHandoffPacket` (`ConfigDict(extra="forbid")`), tối đa `4` bước bàn giao, `max_steps <= 6`, `max_tool_calls <= 4`, `timeout_seconds = 25`, tối đa `1` lượt gọi mô hình, có kiểm tra hủy hợp tác (`cancel_requested`) và tường lửa chống tiêm chỉ dẫn gián tiếp + rò rỉ chi nhánh `ORG-45`.
  - Bổ sung công cụ đọc thứ 7 `query_forecast_and_anomaly_monitoring` vào `AllowlistedToolExecutor`.
  - Các hành động ghi ở phân hệ chưa triển khai (tự động đặt mua PO, điều chỉnh/chuyển tồn kho, gửi thông điệp ra ngoài) bị chặn trung thực với `BLOCKED_UNSUPPORTED`.
  - Các hành động được phép (`CREATE_OPERATIONAL_TASK`, `SAVE_REPORT_TEMPLATE`) chỉ tạo bản xem trước gắn khóa `uq_ai_agent_action_run_idem` và chỉ thực thi nguyên tử trong một giao dịch DB (`create_operational_task(..., commit=False)`, `create_report_template(..., commit=False)`) khi con người bấm phê duyệt dưới khóa dòng `FOR UPDATE`, có tái kiểm quyền đích, kiểm tra trôi `snapshot_id` và tính idempotent.
