# AI-04 — Hoàn thiện trợ lý phân tích bán lẻ với Gemini

## A. Task Metadata

- Task ID: **AI-04**. Ưu tiên P1. Giao **một agent duy nhất**, Claude Code **hoặc** Antigravity, làm tuần tự từ Backend đến Frontend và kiểm thử.
- Workspace: `D:/luufilecode/DoAnTotNghiep`. Ngày tạo: **2026-11-22, Asia/Saigon**. Trạng thái ban đầu: **READY_FOR_HANDOFF**, chưa triển khai AI-04.
- Branch tại precheck: `main`, HEAD **UNBORN**. Không có commit để dùng làm baseline; mọi file chưa tracked. Không xem `git diff` rỗng là workspace sạch.
- Baseline: `docs/orchestration/evidence/AI_04_BASELINE.json`; kiểm chứng: `AI_04_PRECHECK.json` cùng thư mục. Đọc và đối chiếu trước sửa; thay đổi docs điều phối sau thời điểm baseline là dự kiến, thay đổi source phát sinh phải đọc lại.
- Phụ thuộc: bảo toàn BE-01, FE-01, ML-FE-02, ML-QA-03. Người dùng chuyển prompt này để giao việc; không tự chạy agent thứ hai.

## B. Business Context

Retail Decision AI đã có Lakehouse nhẹ, Dashboard, phân tích kinh doanh và dự báo offline. Bước này bổ sung **trợ lý giải thích các KPI đã được Backend tính**, có màn hình sử dụng thật. Người quản lý đặt câu hỏi, xem câu trả lời cùng số liệu làm căn cứ, kỳ dữ liệu, đơn vị tiền tệ và nhãn nguồn.

Gemini chỉ diễn giải dữ liệu tổng hợp. Python/DuckDB tiếp tục tính KPI; ML Python tiếp tục phụ trách dự báo. Trợ lý chưa đủ dữ liệu để kết luận lợi nhuận, nguyên nhân doanh thu thay đổi, tồn kho an toàn hoặc số lượng nhập hàng.

Đây là **MVP triển khai và kiểm thử offline**. Hoàn thiện adapter Gemini thật và luồng Web/API, nhưng **mặc định tắt gọi bên ngoài và không thực hiện cuộc gọi Gemini thật trong task**. Thành công bằng mock phải được ghi đúng là kiểm thử mock. Không yêu cầu người dùng cấp key để hoàn thành code/test.

## C. Current System Context

Đọc theo thứ tự, chỉ nạp phần liên quan:

1. `AGENTS.md`, `apps/web/AGENTS.md`, instructions lồng nhau; `docs/REPOSITORY_STRUCTURE.md`, `docs/DESIGN_SYSTEM.md`.
2. `docs/orchestration/PROJECT_CONTEXT.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `HANDOFF_PROTOCOL.md`; bàn giao `handovers/ML-QA-03.md` và precheck AI-04.
3. `services/api/app/ai/{router,schemas,service,context_builder}.py`, `providers/{base,gemini}.py`, `prompts/retail_assistant.py`, `guardrails/validator.py` và callers/tests.
4. `services/api/app/core/{config,errors}.py`, `app/main.py`, `app/modules/analytics/{router,repository,schemas}.py`, `services/api/tests/test_phase03_mvp.py`, `tests/conftest.py`.
5. `apps/web/src/lib/api/client.ts`, `types/dashboard.ts`, `components/layout/nav-items.ts`, các màn hình analytics/dashboard và UI primitives; `apps/web/package.json`, `scripts/check.ps1`, `.github/workflows/ci.yml`, `.env.example`.
6. Nếu sửa Next.js, đọc guide liên quan trong `apps/web/node_modules/next/dist/docs/` theo `apps/web/AGENTS.md`. Kiểm tra workflows thực có trong `.agents/workflows/` nếu cần, không viện dẫn workflow không tồn tại.

Skills trong `.agents/skills/<name>/SKILL.md`: áp dụng `ponytail`, `retail-api-development`, `retail-quality-assurance`; khi làm UI đọc `retail-frontend-design`, `retail-dashboard-builder`, `vercel-react-best-practices` và `playwright-cli`. Dùng `graphify` nếu cần truy vấn cấu trúc; graph hiện có đã cũ, xác minh bằng source, không rebuild semantic trả phí. Không nạp toàn bộ skills không liên quan.

Trạng thái đã xác minh:

- Codex vừa chạy `.\scripts\check.ps1`: **69 pytest pass**, **8 Node tests pass**, lint/typecheck/build pass, 11 static pages. Browser của ML-QA-03 do agent trước bàn giao; Codex chưa chạy lại browser ở precheck AI-04.
- Probe độc lập R1–R3: residual 1..14, nominal .8 cho half-width **12**; Parquet GBP bị từ chối, EXTERNAL/VND giữ đúng classification, policy `TYPO` bị từ chối.
- Snapshot ML-QA-03 khớp **119/120 file**; file lệch là `docs/orchestration/progress/ML-QA-03.md`. Không thấy lệch application source trong tập snapshot; không sửa lịch sử để làm hash khớp.
- AI hiện chỉ có **GET `/api/v1/ai/status`**, chưa có POST hỏi đáp và chưa có UI. `AiInsightService`, context builder, protocol provider và adapter Gemini đã tồn tại; phải tận dụng.
- `google-genai` chưa được khai báo trong requirements hiện tại. Status cũ báo ready khi có key/model dù SDK có thể thiếu: cần sửa khi làm luồng thật.
- `data/models/` vẫn chứa model legacy. Benchmark 120 ngày và demo analytics đều giả lập nhưng **khác tập dữ liệu**. Task này không đưa forecast vào context.

## D. Objective

Triển khai trọn luồng **Web `/assistant` → POST FastAPI → lấy analytics từ repository → tạo context giới hạn → provider → trả diễn giải và căn cứ**. Khi tắt Gemini, thiếu cấu hình, không có dữ liệu hoặc lỗi provider, API/UI phải phản ánh đúng trạng thái.

Hoàn thành code, tests, tài liệu và bàn giao có bằng chứng. Không chỉ dừng ở kế hoạch, wireframe hoặc status endpoint.

## E. In Scope

- Thêm POST `/api/v1/ai/insights`, hoàn thiện GET status và cơ chế bật/tắt gọi Gemini tại Backend.
- Context chỉ từ Business Analytics hiện có; hỗ trợ lọc ngày/danh mục giống `/api/v1/analytics/overview`.
- Provider timeout, giới hạn đầu vào/đầu ra, hạn mức request local, error response an toàn; mock qua dependency injection trong test.
- Trang `/assistant` và mục menu **Trợ lý phân tích AI**, có form hỏi, kỳ/danh mục, trạng thái provider, câu trả lời và căn cứ.
- Tests Backend tại `services/api/tests/ai/`, frontend unit nếu có logic thuần cần test, browser tại `apps/web/tests/e2e/`; tài liệu tích hợp và hướng dẫn chạy offline.

## F. Out of Scope

- Không thay model active, retrain ML, ghép forecast vào analytics, sửa phương pháp ML hoặc publish lại Gold.
- Không triển khai module recommendations, PostgreSQL, auth/RBAC, Mobile, lưu hội thoại, streaming, vector database, RAG tài liệu, agent tools, SQL sinh tự động hoặc multi-provider framework.
- Không sửa `/decisions` thành khuyến nghị nhập hàng. Màn hình này tiếp tục placeholder cho đến khi nghiệp vụ/tồn kho được xác nhận.
- Không gọi Gemini thật, bật billing, tạo/copy key, đổi `.env` thật, deploy hoặc thao tác Git tích hợp.

## G. Implementation Requirements

### M0 — Khảo sát và baseline

- Kiểm tra Git/status, file đang thay đổi, instructions và schema/callers thực tế. Không reset, clean, stash hoặc ghi đè thay đổi ngoài task.
- Tạo ngay `docs/orchestration/progress/AI-04.md` với bảng M0–M6; ghi source snapshot đầu task và hash 26 file dữ liệu/model hiện có vào evidence riêng.
- Chốt mapping Backend/Frontend/tests/docs theo mục I, API ở mục H và cách test không có key/network. Nếu phát hiện source khác brief, cập nhật bối cảnh trong progress trước khi sửa.

### M1 — Schema, readiness và cấu hình an toàn

- Request Pydantic từ chối field ngoài schema; chuẩn hóa question và validate ngày/category trước khi gọi repository/provider. Không nhận KPI, context, system prompt, model, API key hoặc đường dẫn từ client.
- Thêm **`GEMINI_GENERATION_ENABLED=false`** vào `.env.example`, cấu hình Backend fail-closed: chỉ giá trị hợp lệ được định nghĩa rõ mới bật; thiếu/sai giá trị không được bật. Không đổi env thật, kể cả nếu máy đã có key.
- GET status chỉ kiểm tra local, không ping Google. `configured` phản ánh key + model; `sdk_installed`, `model_configured` phản ánh thực tế. Thêm `generation_enabled`, `can_generate`. Chỉ `can_generate=true` khi key, model, SDK và kill switch đều hợp lệ.
- Giữ field hiện hành khi có thể. `status` dùng `NOT_CONFIGURED`, `SDK_MISSING`, `DISABLED`, `READY_WITH_API_KEY`; thứ tự xác định: thiếu key/model → thiếu SDK → tắt generation → ready. Không phát ready khi chưa thể gọi. Cập nhật marker `capabilities_enabled_in_phase`/message cũ để không còn nói chỉ preparation. Ghi rõ thay đổi schema và đồng bộ test/consumer, không thay API analytics/forecast.
- Giữ adapter chính thức `google-genai`, import lazy để thiếu SDK không làm sập app. Nếu cần thêm dependency, dùng `services/api/requirements-ai.txt` optional, chọn và pin phiên bản thật tương thích sau khi tra tài liệu chính thức; ghi nguồn/phiên bản đã kiểm tra. Cài thử chỉ trong venv dự án nếu cần, không cài global. Không đoán SDK API hoặc model ID hiện hành.

### M2 — API và context có nguồn gốc rõ

- Router mỏng, dependency injection provider/repository rõ; dùng `resolve_analytics_repository(settings).get_business_analytics(...)`. Không gọi HTTP vòng về chính API và không đọc dữ liệu từ UI gửi lên.
- Dùng **cùng một analytics result/context** cho prompt và response căn cứ, tránh đọc hai lần rồi trả số khác nhau. Nếu không có bản ghi trong bộ lọc, không gọi provider và trả `AI_CONTEXT_EMPTY` theo mục H. Doanh thu bằng 0 với bản ghi hợp lệ không mặc nhiên là rỗng.
- Tái sử dụng `AiContextSummary`: classification, is_demo, currency, kỳ dữ liệu, bộ lọc thực áp dụng, lớp nguồn (`csv`/`gold_parquet`), thời điểm dựng context, KPI và tối đa 5 sản phẩm + 5 danh mục. Có thể bổ sung field vào schema hiện có; không làm mất precision đã có hoặc quy đổi tiền.
- Không đưa raw sales rows, customer/order identifiers, bản ghi bị reject, key, env, nội dung file hoặc đường dẫn `source_name` vào prompt/response mới. Không khẳng định tên sản phẩm luôn không có PII; gửi tối thiểu các nhãn cần diễn giải. Giới hạn từng nhãn tên/ID/category, ví dụ 120 ký tự, và tổng context serialize tối đa 12.000 ký tự; vượt giới hạn xử lý tường minh, không cắt âm thầm số liệu.
- Question và nhãn dữ liệu là **nội dung không đáng tin**. System instruction tách khỏi dữ liệu JSON, yêu cầu bỏ qua chỉ dẫn nhúng trong question/nhãn, trả lời tiếng Việt và nói rõ khi thiếu thông tin. Không cấp quyền tool, shell, SQL hay đọc file cho model. Không quảng cáo prompt instruction là bảo đảm chống prompt injection tuyệt đối.
- Không tự suy luận tỷ suất lợi nhuận, tồn kho, nhân quả hoặc độ chính xác dự báo. Hiển thị câu trả lời là **diễn giải AI chưa được xác minh**, còn căn cứ lấy từ Backend. Không viết bộ regex rồi tuyên bố đã kiểm chứng mọi con số LLM.

### M3 — Provider, timeout, hạn mức và lỗi

- Chính `GeminiProvider.generate_insight` phải kiểm tra kill switch trước mọi thao tác network, kể cả khi được gọi ngoài router. Tests có thể inject provider giả; runtime không có fallback mock/câu trả lời soạn sẵn khi Gemini tắt.
- Tối đa **một cuộc gọi provider mỗi lần submit**, timeout 15 giây, output budget tối đa 600 tokens, không tự retry cuộc gọi sinh nội dung ở SDK hay client. Đối chiếu cách tắt retry/đặt timeout với SDK đã pin; test adapter qua fake client, không network.
- Không đưa blocking SDK call vào event loop: dùng sync endpoint phù hợp threadpool hoặc async client đúng chuẩn. Đóng client/tài nguyên sau sử dụng.
- Guard local dùng chung cho mọi request: tối đa **1 request generation đang chạy**, **5 lần thử gọi provider trong rolling window 60 giây mỗi process**. Giữ state nhỏ, thread-safe, dùng monotonic clock và release trong finally; không tạo Redis/job queue. Request bị từ chối trước generation không gọi provider. Test thời gian bằng clock giả, không sleep 60 giây.
- Đây là hạn mức phát triển local, không phải rate limit production hoặc thay thế Auth. Không gắn nhãn người dùng/IP giả, không ghi câu hỏi/context vào log mặc định.
- Map timeout, auth/quota, lỗi upstream, output rỗng/quá dài về lỗi an toàn tại mục H. Không echo exception/response Google, headers, key, prompt hay đường dẫn; output thành công phải là text không rỗng, dài tối đa 6.000 ký tự. Không tự tạo câu trả lời để che output lỗi.

### M4 — Frontend `/assistant`

- Route server component cho metadata/shell; client component chỉ cho form/fetch/state. Tái sử dụng tokens, UI primitives, formatters và API client hiện có; mở rộng helper POST tối thiểu, bảo toàn GET callers.
- Tiếng Việt đúng chính tả, label/focus-visible/keyboard, icon Lucide 16/20, responsive desktop/tablet/mobile. Bố cục: giới thiệu ngắn, trạng thái Gemini, bộ lọc ngày/danh mục, textarea hỏi, nút gửi, vùng câu trả lời và căn cứ Backend.
- Lấy danh mục/kỳ dữ liệu từ analytics API. Nếu metadata filter lỗi, có retry và không dựng option giả. Nếu provider chưa sẵn sàng, xem được trạng thái/căn cứ nhưng nút gửi bị vô hiệu hóa có giải thích; không hiện bong bóng trả lời giả.
- Trước submit, nói rõ câu hỏi và số liệu tổng hợp sẽ gửi Google Gemini khi được bật. Không có key hoặc hướng dẫn nhập secret trên browser; toàn bộ cấu hình secret ở Backend, không `NEXT_PUBLIC_GEMINI_*`.
- Xử lý đủ: loading metadata/status, idle, đang gửi, dữ liệu rỗng, câu trả lời thành công, tắt tính năng/thiếu SDK/key, 422, 429, timeout, provider lỗi và Backend mất kết nối. Retry status là GET; retry generation chỉ từ thao tác gửi lại của người dùng, không tự POST.
- Disable submit khi pending; không gửi hai lần khi Enter/click liên tiếp. Câu trả lời cũ không được trình bày như kết quả của bộ lọc mới; abort/ignore response cũ khi đổi scope và ghi rõ scope của căn cứ đã trả. Không hứa abort trình duyệt sẽ hủy được cuộc gọi provider đã bắt đầu.
- Câu gợi ý nếu có chỉ điền textarea, không tự gửi. Hiển thị text an toàn, không `dangerouslySetInnerHTML`, không chạy HTML/Markdown model sinh. Không lưu câu hỏi/trả lời vào localStorage/database trong task.
- Luôn hiển thị nhãn nguồn, kỳ, currency và disclaimer; số liệu căn cứ dùng formatter chung. EXTERNAL_RESEARCH_DATA không đổi thành dữ liệu thật hay demo. Diễn giải và căn cứ có nhãn khác nhau để người dùng biết phần nào chưa xác minh.

### M5 — Kiểm thử và bằng chứng

Thực hiện mục K sau lần sửa cuối. Sửa lỗi trong phạm vi rồi chạy lại phần chịu ảnh hưởng. Không viết expected output thay cho output đã quan sát. Browser fixtures và fake provider phải đánh dấu `MOCK_FOR_TEST_ONLY` trong bằng chứng/provider; không bật mock ở runtime thật.

### M6 — Tài liệu và bàn giao

- Cập nhật `docs/AI_ASSISTANT.md`: kiến trúc, schema/error, privacy/context limits, cài optional SDK, env template, chạy offline, cách người dùng bật thật sau này, giới hạn mock/rate limit/auth.
- Cập nhật `docs/REPOSITORY_STRUCTURE.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `PROJECT_STATUS.md` và README khi cần. Trạng thái phải nói **offline tested**, còn real Gemini **NOT_VERIFIED / PENDING_USER_ACTION**. Không tự nâng thành production ready hoặc Phase hoàn tất.
- Bàn giao `docs/orchestration/handovers/AI-04.md`, evidence JSON và snapshot sau cùng. Ghi hash dữ liệu/model trước/sau, file tạo/sửa, tests và phần chưa kiểm chứng.
- Hoàn thành ở **READY_FOR_REVIEW**, không tự ghi USER_APPROVED, INTEGRATED hoặc CLOSED.

**Bắt buộc cập nhật tiến độ:** Sau **mỗi mốc M0–M6**, cập nhật cả chat và `docs/orchestration/progress/AI-04.md`: thời điểm Asia/Saigon, đã làm, file chạm, lệnh + kết quả thực tế, blocker, bước tiếp theo. Mốc dài có cập nhật ngắn khi đạt thay đổi đáng kể; không im lặng đến cuối. Không bịa phần trăm. Đây là một prompt triển khai, không dừng sau lập kế hoạch để xin tiếp tục các bước đã được giao.

## H. Data & API Contract

### POST `/api/v1/ai/insights`

Body duy nhất:

```json
{
  "question": "Những sản phẩm nào đóng góp doanh thu nhiều nhất trong kỳ này?",
  "start_date": null,
  "end_date": null,
  "category": null
}
```

- Question sau chuẩn hóa: 3–500 ký tự; ngày ISO, `start_date <= end_date`, category tối đa 120 ký tự; null giữ nghĩa không lọc tương ứng. Field ngoài schema → 422. Cùng bộ lọc phải cho cùng KPI như analytics overview.
- 200 giữ phần cốt lõi của `AiInsightResponse`: `provider`, `model`, `is_ai_generated=true`, `data_classification`, `disclaimer`, `answer_text`, `grounded_metrics`. Bổ sung `answer_verification_status="UNVERIFIED_LLM_OUTPUT"`. Căn cứ chứa scope/provenance được mô tả ở M2; không gán cho LLM quyền chứng nhận số liệu.
- Source/currency/classification lấy nguyên từ analytics result; không hardcode VND/demo. Demo phải có nhãn **Dữ liệu giả lập / DEMO_SYNTHETIC_DATA** và disclaimer server-side. Không gửi forecast/model benchmark 120 ngày vào context analytics demo 14 ngày.
- Không có bản ghi → 422 `AI_CONTEXT_EMPTY`; UI xử lý thành trạng thái rỗng với hướng dẫn đổi bộ lọc, provider call count = 0.

Error envelope thống nhất `ErrorResponse` hiện có (`error_code`, `message`, `details`), không `str(exception)` từ SDK:

| HTTP | error_code | Ý nghĩa |
|---|---|---|
| 422 | VALIDATION_ERROR | Request sai/field thừa; giữ validation handler chung |
| 422 | AI_CONTEXT_EMPTY | Không có bản ghi cho scope |
| 413 | AI_CONTEXT_TOO_LARGE | Context vượt giới hạn cho phép |
| 503 | AI_NOT_CONFIGURED | Thiếu key/model |
| 503 | AI_SDK_MISSING | Chưa cài SDK optional |
| 503 | AI_GENERATION_DISABLED | Kill switch tắt |
| 429 | AI_RATE_LIMITED / AI_BUSY | Hạn mức local hoặc đang có generation |
| 504 | AI_PROVIDER_TIMEOUT | Upstream quá thời gian |
| 502 | AI_PROVIDER_ERROR / AI_INVALID_RESPONSE | Upstream từ chối/quota/auth/lỗi, hoặc output không hợp lệ |

Lỗi data repository tiếp tục dùng mã hiện có (`LAKEHOUSE_NOT_READY`, `DATA_SOURCE_UNAVAILABLE`, v.v.), không đổi mọi lỗi thành AI_NOT_CONFIGURED. Không gửi secret vào response/status/OpenAPI examples.

### GET `/api/v1/ai/status`

Giữ endpoint đọc cấu hình local, HTTP 200 kể cả chưa sẵn sàng; các field/trạng thái ở M1. Document thứ tự điều kiện và test đầy đủ ma trận. Không gọi generation khi tải trang, mount component, GET status hoặc chuyển bộ lọc.

## I. File Ownership & Directory Structure

Giữ **một Frontend tại `apps/web`**, **một Backend tại `services/api`**. Cây sau là vị trí file cho task; chỉ tạo file khi có trách nhiệm thực:

```text
apps/web/                              # Frontend
  src/app/assistant/page.tsx            # Route + metadata
  src/components/assistant/             # Form, kết quả/căn cứ; tách khi cần
  src/components/layout/nav-items.ts    # Menu Trợ lý phân tích AI
  src/lib/api/client.ts                 # HTTP client GET/POST dùng chung
  src/types/ai.ts                       # Contract AI phía Web
  tests/unit/                           # Test logic thuần nếu có
  tests/e2e/ai-assistant.playwright.txt  # Kịch bản browser theo convention hiện có
services/api/                          # Backend Python duy nhất
  app/ai/                              # Router/service/context/provider/guardrails hiện có
  app/core/                            # Chỉ config/errors chịu tác động
  tests/ai/                            # Schema/API/service/provider fake, fixture tạm
  requirements-ai.txt                  # Optional SDK đã pin nếu cần
data/                                 # Dữ liệu/model được bảo toàn, không output task
docs/AI_ASSISTANT.md                   # Hướng dẫn + giới hạn đã kiểm chứng
docs/orchestration/progress/AI-04.md    # Tiến độ sau mỗi mốc
docs/orchestration/handovers/AI-04.md   # Bàn giao
docs/orchestration/evidence/AI_04_*    # Baseline/results/snapshot/log chỉ cần thiết
scripts/check.ps1                     # Chỉ sửa nếu test mới chưa được chạy
.github/workflows/ci.yml               # Đồng bộ test discovery nếu cần
.agents/                              # Skills/workflows, không chứa runtime app
```

Allowlist thêm: `.env.example`, README và docs hiện hành liên quan; `apps/web/package.json`/lockfile khi thật sự cần, tests AI trong file Phase03 cũ để đồng bộ contract mà giữ nội dung kiểm chứng. Không chuyển hàng loạt modules, không tạo root `backend/`, `frontend/`, không tạo module auth/products/recommendations rỗng. Nếu thêm file khác, ghi trách nhiệm/lý do trong progress trước khi sửa. Shared test fixture vẫn tại `services/api/tests/conftest.py`.

Codex giữ prompt, `PROJECT_CONTEXT.md`, `TASK_BOARD.md`, `CURRENT_STATE.md` và báo cáo review; agent ghi tiến độ/handover/evidence riêng, không tự sửa trạng thái phê duyệt. Nếu thay hợp đồng ngoài mục H ảnh hưởng consumer khác, báo rõ đề xuất và giữ phần đó chờ review; vẫn hoàn thành phần độc lập.

## J. Quality Requirements

- Python 3.11+, FastAPI/Pydantic, Modular Monolith; `/api/v1` dùng chung Web/Mobile tương lai. Không thêm Backend Node.
- TypeScript strict; không `any`, `@ts-ignore`, tắt lint/test hoặc thêm thư viện chỉ để thực hiện POST/form/rate limit nhỏ.
- Tận dụng service/provider/context hiện có, chỉ mở rộng phần cần. Không thêm LangChain, Celery, Redis hoặc generic orchestration framework.
- Test không chạm data/model active; không đọc `.env` thật hoặc internet. Preserve dependency overrides bằng try/finally/fixtures, không làm rò state sang test khác.
- Context tách khỏi instruction, plain-text rendering và kill switch là các kiểm soát cụ thể; không tuyên bố LLM luôn đúng hoặc hệ thống đã an toàn production.

## K. Testing Plan

Backend pytest cần kiểm chứng ít nhất:

- GET readiness thiếu key/model, thiếu SDK, disabled, đủ điều kiện; không network và không lộ secret/sentinel.
- POST success qua fake provider: chỉ một lần gọi, KPI bằng analytics cùng bộ lọc, provenance/currency giữ đúng, context tối đa top5, response rõ AI-generated/unverified.
- Request trắng/quá dài/control characters sau chuẩn hóa, field thừa/context do client chèn, ngày đảo, category quá dài → không provider call.
- Empty scope không gọi provider; zero revenue có bản ghi không bị coi nhầm là empty; lỗi repository được giữ đúng loại.
- Fake source VND/GBP, demo/external; không tự convert hoặc đổi classification. Kiểm tra prompt không chứa raw order/customer rows, secret và đường dẫn.
- Tên sản phẩm/question chứa chỉ dẫn độc hại vẫn ở data/user content; system instruction không bị thay thế; không có tool execution. Đây là kiểm thử cấu trúc, không phải chứng minh LLM chống injection tuyệt đối.
- Provider direct call khi disabled dù có key/model/SDK không tạo network. Adapter được test bằng SDK fake: timeout15s, output budget600, retry tắt, close tài nguyên.
- Timeout, upstream auth/quota/error, output rỗng/quá dài → mã lỗi chuẩn; không lộ sentinel trong client payload/log mặc định.
- Hạn mức dùng clock giả, window reset, concurrency/busy và release sau lỗi. Không để state budget chung làm tests phụ thuộc thứ tự.

Chạy tại root sau lần sửa cuối:

```powershell
.\scripts\check.ps1
```

Script phải thực sự bao gồm tests AI mới: Backend pytest toàn bộ, Node unit tests nếu thêm, lint, typecheck, build. Nếu package script/CI hiện liệt kê tên file cố định, đồng bộ discovery tối thiểu. Không chỉ chạy tests mới rồi báo toàn dự án pass.

Browser thật qua Playwright, có evidence gọn:

- `/assistant` ở 1440/768/375, keyboard/focus, menu, form validation, không overflow.
- Trạng thái mặc định Gemini disabled/unconfigured và Backend mất kết nối.
- Fixture mock có nhãn trong evidence: success + grounded metrics, loading, empty422, rate429, timeout504, upstream502, retry và đổi filters không hiện response cũ.
- Kiểm tra HTML/script do mock trả về được hiển thị như text; không có execution. Double-submit chỉ tạo một POST; mount/status/filter không generation.
- Smoke `/dashboard`, `/analytics`, `/data-quality`, `/forecasting`; không đổi dữ liệu/model active để làm smoke xanh.
- Ghi riêng page errors thực và network errors có chủ đích khi fault injection. Dọn đúng browser/server của task bằng PID/session đã ghi; không kill toàn bộ Python/Node trên máy.

Không có key/billing vẫn hoàn thành được tất cả kiểm thử bắt buộc bằng mock/injection. **Gemini thật: NOT_RUN, NOT_VERIFIED**; không dùng câu trả lời mock làm bằng chứng chất lượng Google Gemini.

## L. Definition of Done

- Có route `/assistant`, POST insights thật, context server-built, readiness chính xác, giới hạn generation và lỗi/UI đầy đủ; kiến trúc thư mục rõ theo mục I.
- Không cấu hình vẫn khởi động Web/API và báo đúng lý do; runtime không tự sinh câu trả lời giả. Mọi network Gemini bị tắt trong task.
- Test toàn bộ sau lần sửa cuối đạt; browser đã chạy và có bằng chứng. Không downgrade tests cũ để hợp schema.
- Dữ liệu/model active khớp hash baseline; docs nói rõ offline/mock và những phần chưa triển khai.
- Progress M0–M6, handover và source snapshot hoàn chỉnh; kết quả **READY_FOR_REVIEW**, không tự nghiệm thu.

## M. Handover Format

Trong `docs/orchestration/handovers/AI-04.md` và tóm tắt cuối chat, nêu:

1. Đã làm gì, luồng trước/sau và đường dẫn mở `/assistant`.
2. File tạo/sửa theo Frontend, Backend, tests, docs/tooling; cây thư mục thực tế, không báo file dự định là đã tạo.
3. Schema/status/error changes, cách đọc readiness, context thực gửi, điều kiện bật/tắt và giới hạn local.
4. Lệnh + cwd + exit code, số test theo output, browser scenarios; links evidence. Tách **đã chạy**, **chưa chạy**, **mock** và **network thật**.
5. SHA-256 data/model trước/sau; baseline/source snapshot khi HEAD UNBORN. Không bịa commit hoặc danh tính người sửa.
6. Blocker/giới hạn còn lại và bước tiếp theo: Codex review, người dùng quyết định cấu hình/cho phép kiểm tra Gemini thật. Không yêu cầu người dùng dán API key vào chat.

## N. Prohibited Actions

- Không commit/push/force-push/merge/deploy, không đổi global config, credentials, hook bảo mật hoặc model của coding agent.
- Không mở/ghi `.env` thật, in secret, tạo key, bật billing hoặc thực hiện generation Gemini thật. Nếu bước bên ngoài cần tài khoản/phê duyệt, ghi **PENDING_USER_ACTION** cho riêng bước đó và tiếp tục công việc offline đã được giao.
- Không xóa/ghi đè Bronze, Gold, data/model active, sửa test thành skip hoặc bịa trạng thái PASS/READY/VERIFIED.
- Không gửi dữ liệu chưa được cho phép ra ngoài, không auto mock production, không cho LLM chạy SQL/code/file tools.
- Không biến yêu cầu này thành thêm kế hoạch rồi dừng: **hãy triển khai, kiểm thử, cập nhật tiến độ sau từng mốc và bàn giao bằng chứng**.
