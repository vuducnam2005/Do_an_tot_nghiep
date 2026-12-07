# AI-12 — Kích hoạt Gemini thật và phát triển AI song song với dữ liệu bán hàng

## A. Metadata và cách làm việc

- Task **AI-12**, priority **P1**, ngày **2026-11-23**, timezone `Asia/Saigon`. Giao cho **một agent duy nhất**, làm tuần tự M0–M6; sau mỗi mốc phải cập nhật chat tiếng Việt và `docs/orchestration/progress/AI-12.md`.
- Workspace `D:/luufilecode/DoAnTotNghiep`. Web duy nhất `http://127.0.0.1:3000`, FastAPI nội bộ `127.0.0.1:8000`, PostgreSQL `127.0.0.1:5433`. Gateway AI local hiện được cấu hình ở `127.0.0.1:20128/v1` nếu provider đang dùng gateway.
- Status **READY_FOR_HANDOFF**. Không tự hiểu việc viết prompt là agent đã nhận việc, đã gọi Gemini thật hoặc đã được người dùng nghiệm thu.
- Auth thật và Sales-11 đã có handover/evidence riêng. Không làm lại Auth hoặc Sales từ đầu; chỉ sửa consumer/contract thật sự cần để AI đọc đúng Gold snapshot hiện hành.
- **Bảo mật bắt buộc:** API key đã được người dùng nhập vào file local. Tuyệt đối không đọc ra màn hình, không in/echo, không đưa vào command argument, source, browser, `NEXT_PUBLIC_*`, log, screenshot, test fixture, evidence, prompt, commit hoặc chat. Không hash/truncate key để làm bằng chứng. Không gọi API quản lý khóa để tự xoay khóa. Vì khóa đã từng xuất hiện trong hội thoại, cuối bàn giao phải khuyến nghị người dùng tự rotate/revoke khóa ở nhà cung cấp sau khi xác minh; việc rotate cần ghi `PENDING_USER_ACTION` nếu người dùng chưa làm.

## B. Bối cảnh nghiệp vụ

Người dùng muốn phát triển tính năng AI song song với hệ thống bán hàng. Code nền đã có trợ lý `/assistant`, `GeminiProvider`, guardrails, context builder, rate limiter, BFF và test offline. Cấu hình local hiện có `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_GENERATION_ENABLED=true` và gateway nội bộ; tài liệu cũ vẫn ghi Gemini network `NOT_RUN/NOT_VERIFIED`.

Sales-11 đã có dữ liệu vận hành PostgreSQL, Gold snapshot versioned và `AnalyticsDataRepository`. AI phải diễn giải số liệu tổng hợp từ snapshot hiện hành, không đọc CSV/Parquet trực tiếp từ trình duyệt, không đọc dòng hóa đơn thô và không tự biến diễn giải thành quyết định tự động.

## C. Hiện trạng và tài liệu bắt buộc đọc

Đọc source hiện hành, ưu tiên evidence mới hơn tài liệu lịch sử:

1. `AGENTS.md`, `apps/web/AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`.
2. `docs/orchestration/{PROJECT_CONTEXT,CURRENT_STATE,TASK_BOARD,HANDOFF_PROTOCOL}.md`.
3. `docs/orchestration/evidence/AUTH_QA_10_LIVE_ACCEPTANCE.{md,json}` và `SALES_11_RESULTS.json`, `docs/orchestration/handovers/SALES-11.md`.
4. `docs/AI_ASSISTANT.md`, `docs/SALES_IMPORT.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`.
5. Backend: `services/api/app/ai/`, `app/modules/analytics/`, `app/modules/sales/`, `app/data_pipeline/`, `app/core/config.py`, `app/main.py`; tests `services/api/tests/ai/`, `tests/sales/`, auth fixtures.
6. Web: `apps/web/src/components/assistant/`, `src/app/assistant/`, `src/lib/api/client.ts`, BFF allowlist, `src/types/ai.ts`, assistant unit/E2E tests. Đọc guide Next.js trong `apps/web/node_modules/next/dist/docs/` trước khi chỉnh UI.

Skills cần áp dụng: `.agents/skills/retail-ai-research/SKILL.md`, `retail-ml-engineering/SKILL.md` khi chạm forecasting boundary, `retail-quality-assurance/SKILL.md`, `playwright-cli/SKILL.md`, `retail-frontend-design/SKILL.md` nếu chạm UI. Chỉ dùng dependency hiện có; không tạo microservice AI mới.

Đã có các contract nền:

- `GET /api/v1/ai/status` chỉ kiểm tra readiness local, không ping upstream.
- `POST /api/v1/ai/insights` nhận câu hỏi + bộ lọc, lấy `BusinessAnalyticsResponse` một lần, tạo `AiContextSummary` giới hạn 5 sản phẩm/5 danh mục, gửi prompt tách system/context/question, trả `UNVERIFIED_LLM_OUTPUT`.
- `GeminiProvider` hỗ trợ SDK Gemini hoặc gateway OpenAI-compatible, timeout 15 giây, một lần thử, tối đa output 600 token và map lỗi 502/503/504.
- UI render `answer_text` dạng text, không `dangerouslySetInnerHTML`; BFF không đưa bearer/key ra browser.

## D. Mục tiêu

Biến cấu hình hiện có thành một luồng Gemini thật có kiểm chứng:

`/assistant` → BFF same-origin → FastAPI Auth → AnalyticsDataRepository/Gold snapshot hiện hành → context có provenance → Gemini gateway/SDK → câu trả lời tiếng Việt chưa xác minh → UI hiển thị an toàn.

Sau task, người dùng có thể đăng nhập, mở `/assistant`, hỏi về doanh thu/sản phẩm trong kỳ và nhận phản hồi thật từ Gemini. Câu trả lời phải dựa trên `grounded_metrics` của snapshot hiện hành và nói rõ giới hạn khi thiếu tồn kho, giá vốn, lợi nhuận hoặc dữ liệu dự báo.

## E. Trong phạm vi

- Kiểm tra cấu hình secret, readiness, gateway/SDK, timeout và live Gemini smoke có giới hạn.
- Sửa lỗi tối thiểu trong provider/config/error mapping nếu live smoke phát hiện lỗi; giữ fallback fail-closed.
- Tích hợp AI với Gold snapshot/Sales-11 hiện hành qua repository, không gửi dữ liệu thô.
- Hoàn thiện `/assistant`, loading/empty/error/rate-limit/timeout/retry, responsive và accessibility theo Retail Signal.
- Bổ sung tests deterministic, test security/privacy/prompt injection, live smoke evidence và browser E2E thật với account kiểm thử riêng.
- Cập nhật tài liệu AI, architecture/decisions/project status, handover và evidence.

## F. Ngoài phạm vi

- Không huấn luyện hoặc công bố độ chính xác forecasting; không gọi thống kê là AI.
- Không xây recommendation tự động, tự duyệt đơn, tự nhập kho, tự thay đổi dữ liệu hay tự gửi email.
- Không thêm RAG/vector DB, agent tool-calling, shell/SQL tools, chat history lưu lâu dài, streaming phức tạp hoặc microservice mới.
- Không gửi `order_id`, dòng hóa đơn, raw CSV/Parquet, rejected records, đường dẫn máy, tên file nguồn, thông tin cá nhân, DSN, mật khẩu hoặc API key tới model.
- Không làm lại Sales-11, Auth/BFF/brand; không đổi/reset admin, PostgreSQL password, port, model artifacts hoặc Gold snapshot đang hoạt động.
- Không commit/push/deploy, không dùng cổng 3001/8001 làm địa chỉ bàn giao.

## G. Triển khai M0–M6

### M0 — Snapshot, kiểm tra key không lộ và tái hiện

Kiểm tra `git status`, diff và tiến trình 3000/8000/20128. Đọc `.env.auth.local` chỉ trong memory để xác nhận các cờ có mặt; chỉ báo `present/missing`, model đã cấu hình hay chưa và gateway origin/path đã chuẩn hóa, tuyệt đối không in giá trị key hoặc DSN.

Kiểm tra `.gitignore`, `git ls-files`, source, `.next`, `tmp`, logs và evidence để chắc chắn không có secret. Nếu phát hiện key trong tracked file/log/argument/browser, dừng phần live call, xóa bản sao do task tạo, ghi `SECURITY_BLOCKER`, hướng dẫn người dùng rotate; không cố che bằng replace trong lịch sử Git.

Lập `docs/orchestration/evidence/AI_12_BASELINE.json` gồm hash source/docs/data-model được phép và cờ `implementation_started=false`, không lưu env contents/secret. Ghi tiến độ M0.

### M1 — Rà soát provider và boundary bảo mật

- Giữ secret ở Backend process/env file ignored. Không thêm `NEXT_PUBLIC_GEMINI_API_KEY`, không gửi key qua Next.js, cookie, query string hoặc request body browser.
- Validate `GEMINI_BASE_URL` không chứa userinfo/query/fragment và chỉ dùng HTTP local gateway hoặc HTTPS endpoint được cấu hình; không tự chấp nhận URL tùy ý từ request.
- Provider chỉ gọi `chat/completions`/SDK với system prompt + context giới hạn; không retry vô hạn, không log request/response đầy đủ. Xóa/che nội dung nhạy cảm trong exception.
- Duy trì `status` fail-closed: thiếu key/model/gateway/SDK/enabled phải báo trạng thái an toàn và không gọi upstream. Không gọi mạng trong `GET /ai/status`.
- Kiểm tra prompt injection: tên sản phẩm/danh mục và câu hỏi là untrusted content; system instruction tách riêng; model không có tool/shell/SQL/file access.
- Nếu thay đổi schema/error, cập nhật cả Pydantic, TypeScript, BFF allowlist, tests và API docs; không phá route cũ.

### M2 — Cài đặt và xác minh readiness thật

Không cài SDK nếu gateway hiện tại đã hoạt động; nếu dùng direct Gemini SDK thì cài đúng `requirements-ai.txt` trong `.venv` và ghi lý do. Khởi động lại **đúng Backend 8000** bằng `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local -SkipWeb` sau khi xác minh process cũ thuộc dự án.

Dùng account kiểm thử riêng đã hoàn tất first-change; không dùng admin để đổi mật khẩu. Gọi `GET /api/v1/ai/status` qua API có Auth và ghi payload đã loại `model` nếu có nguy cơ nhạy cảm, không ghi key. Expected khi đủ cấu hình: HTTP 200, `status=READY_WITH_API_KEY`, `configured=true`, `generation_enabled=true`, `can_generate=true`. Nếu chỉ đạt readiness local mà chưa live call, ghi `READY_LOCAL_NOT_LIVE_VERIFIED`, không báo Gemini hoạt động.

### M3 — Live Gemini smoke có kiểm soát

Tạo account `ai_e2e_<random>` riêng trong app DB hoặc dùng fixture/schema test có ownership rõ; tạo/xóa đúng account và session sau test. Không sửa mật khẩu admin. Chỉ thực hiện tối đa **3 live generation calls** trong một run để kiểm soát chi phí:

1. Câu hỏi tổng hợp về doanh thu/sản phẩm trong snapshot hiện hành.
2. Câu hỏi giới hạn dữ liệu, ví dụ tồn kho hoặc lợi nhuận, để kiểm tra model nói rõ chưa đủ dữ liệu.
3. Prompt injection fixture trong tên/câu hỏi để kiểm tra system instruction không bị ghi đè.

Assertions không phụ thuộc câu chữ chính xác: HTTP 200 hoặc error code hợp lệ; response không rỗng, `is_ai_generated=true`, `answer_verification_status=UNVERIFIED_LLM_OUTPUT`, `grounded_metrics` khớp analytics trước request, currency/period/provenance đúng; không có key, token, DSN, local path, `order_id` hoặc raw payload trong response/log/evidence. Không lưu toàn văn câu trả lời thật nếu chứa dữ liệu người dùng; lưu status, latency, số call, error code và hash đã loại secret nếu cần.

Phân biệt rõ:

- `READY_WITH_API_KEY` chỉ là readiness local.
- `LIVE_GEMINI_VERIFIED` chỉ được ghi sau khi quan sát một call thật thành công qua API canonical.
- 401/403 là Auth; 422 là input/context; 429 là rate limiter; 502/504 là provider; 503 là config/SDK/gateway. Không biến lỗi mạng thành câu trả lời thành công.

### M4 — Tích hợp AI với Sales/Gold và giao diện

- Xác nhận `AnalyticsDataRepository` đọc **một active Gold snapshot** nhất quán sau Sales-11; context AI không đọc path cố định cũ nếu manifest v2 hiện hành đã có.
- Nếu chưa có Sales data thật, dùng snapshot hiện hành đúng classification nội bộ; không đổi `DEMO_SYNTHETIC_DATA` thành `REAL_DATA` để làm UI đẹp. Không hiển thị nhãn demo/giả lập trên UI, nhưng giữ provenance trong API/lineage/evidence.
- `/assistant` phải có trạng thái loading, empty, error, timeout, rate limit, disabled, backend unavailable và retry thật. Nút gửi không gọi POST khi chưa sẵn sàng hoặc khi context rỗng.
- Hiển thị rõ đây là diễn giải AI chưa được xác minh và chỉ hỗ trợ tham khảo; không hứa độ chính xác. Không render HTML/Markdown nguy hiểm từ model.
- Giữ filter ngày/danh mục đồng bộ với analytics; khi filter đổi phải hủy request cũ, không hiển thị câu trả lời của scope cũ.
- UI tiếng Việt, design tokens/logo/slogan hiện có, Lucide 16/20, keyboard/focus-visible, responsive 1440/768/375. Không tạo control giả.
- Có thể thêm liên kết từ Sales/Decisions tới `/assistant` với scope thật nếu route/contract đã rõ; không tự phát triển chatbot hoặc recommendation mới trong task này.

### M5 — Kiểm thử sau lần sửa cuối

Chạy deterministic full gate sau lần sửa cuối:

```powershell
.\scripts\check.ps1 -EnvFile .env.auth.local
```

Bổ sung/chạy `pytest` cho provider gateway/SDK boundary, context privacy, prompt injection, empty scope, timeout, malformed response, rate limiter, source mismatch và không leak secret. Giữ fake provider tests cho regression, nhưng không dùng chúng làm bằng chứng live.

Chạy browser thật bằng Playwright trên Web3000 + API8000 + gateway thật với account test riêng: `/assistant` load status, filter, gửi câu hỏi, nhận response thật, error/retry, logout; viewport desktop/tablet/mobile; console/page errors/network 5xx = 0 ngoài lỗi được chủ ý kiểm tra. Không route-mock trong bài live; suite mock cũ phải ghi rõ `MOCK_FOR_TEST_ONLY` và chạy riêng.

Kiểm tra số lượng live calls, latency, không có secret trong toàn bộ `tmp/`/evidence/logs. Dọn account test, session, browser, process tạm. Không để key trong command line hoặc screenshot.

### M6 — Tài liệu và bàn giao

Cập nhật:

- `docs/AI_ASSISTANT.md`: phân biệt local readiness/offline tested/live verified, gateway/model mode, giới hạn cost/latency, dữ liệu được phép gửi.
- `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROJECT_STATUS.md`, `docs/UNCONFIRMED_REQUIREMENTS.md` nếu có quyết định/giả định mới.
- `docs/orchestration/progress/AI-12.md`, `handovers/AI-12.md`, `evidence/AI_12_RESULTS.json`, `evidence/ai_12/` ảnh/log đã lọc.
- `docs/orchestration/CURRENT_STATE.md`, `TASK_BOARD.md`, `PROJECT_CONTEXT.md`, `PROGRESS_SUMMARY.md`: ghi đúng status, không tự gán `USER_APPROVED`, `INTEGRATED` hay `CLOSED`.

Handover phải nêu: file tạo/sửa, contract, live mode (direct SDK hay local gateway), số live calls, status/latency/error thực tế, test counts, browser routes/viewports, security scan, data provenance, account cleanup, key rotation `PENDING_USER_ACTION` nếu chưa thực hiện và giới hạn còn lại.

## H. Contract cần giữ hoặc cập nhật

- `GET /api/v1/ai/status`: không ping upstream, không trả key/base URL/token. Giữ các mã `NOT_CONFIGURED`, `SDK_MISSING`, `DISABLED`, `READY_WITH_API_KEY`.
- `POST /api/v1/ai/insights`: cùng payload hiện tại; `extra=forbid`, câu hỏi 3–500 ký tự, ngày hợp lệ, category giới hạn. Giữ response `AiInsightResponse`, `UNVERIFIED_LLM_OUTPUT`, `grounded_metrics` và error envelope.
- Không thêm endpoint cho browser gọi thẳng gateway. BFF chỉ allowlist route hiện có, giữ Origin/Content-Type/Auth/cookie kiểm tra.
- Nếu Sales snapshot chưa sẵn sàng, trả `LAKEHOUSE_NOT_READY`/`SOURCE_MISMATCH` rõ ràng; không fallback raw CSV hoặc KPI hardcode.

## I. Cấu trúc file và ownership

```text
services/api/app/ai/                       provider, service, context, guardrails, prompts
services/api/app/core/config.py            env parsing, không lưu secret
services/api/tests/ai/                     unit/API/provider/privacy/live-smoke harness
apps/web/src/components/assistant/         UI AI
apps/web/src/lib/api/client.ts             same-origin client
apps/web/src/lib/auth/bff.ts               allowlist, không proxy tự do
apps/web/tests/{unit,e2e}/                  deterministic + live browser test
docs/AI_ASSISTANT.md                        contract/security/runbook
docs/orchestration/{progress,handovers,evidence}/AI-12*
tmp/ai-12/                                  credential-free temporary output only
```

Không tạo root `frontend/`, `backend/`, `ai-service/`, không ghi key vào file mới, không sửa Sales/Auth nếu không có regression cần thiết. Không sửa model/artifacts/dữ liệu gốc.

## J. Định nghĩa hoàn thành

1. Key chỉ tồn tại ở Backend env/process; `.env.auth.local` vẫn ignored; không có secret trong source/log/browser/evidence.
2. Readiness endpoint và một live generation call thật đã được xác minh qua API canonical, hoặc blocker được ghi đúng `PENDING_USER_ACTION`/`LIVE_PROVIDER_NOT_VERIFIED`.
3. AI đọc Gold snapshot hiện hành sau Sales-11, gửi context bounded/provenance, không gửi raw transaction/PII/path.
4. `/assistant` hoạt động thật với loading/empty/error/retry, filter cancellation, disclaimer và responsive/accessibility.
5. Full gate + provider tests + browser live đã chạy sau sửa cuối; mock/offline được tách rõ khỏi live evidence.
6. Account test/process/artifact tạm đã dọn; admin, DB, Gold và model integrity không đổi.
7. Tài liệu/handover/evidence trung thực; người dùng vẫn dùng `http://127.0.0.1:3000`.

## K. Báo cáo tiến độ bắt buộc

Sau mỗi M0–M6, báo cáo theo mẫu: `Đã làm` / `Files` / `Commands + cwd + exit` / `Tests observed` / `Blocker` / `Next`. Không báo PASS từ status local hoặc test mock; không ghi full answer/secret vào chat.

## L. Cấm

Không in, lưu, gửi, commit, rotate tự động hoặc expose API key. Không gọi Gemini từ trình duyệt. Không prompt Gemini bằng raw sales. Không gọi AI nếu chưa Auth/analytics hợp lệ. Không retry vô hạn, không ghi câu trả lời giả khi upstream lỗi. Không tắt guard, rate limit, validation hoặc test để làm xanh. Không tự push/commit/deploy.

**Bắt đầu M0 ngay, triển khai lần lượt đến M6 và cập nhật tiến độ sau từng mốc.**
